"""Collect selected system journal records with a durable one-event queue."""
import argparse
from contextlib import closing
import fcntl
import http.client
import json
import os
import signal
import sqlite3
import ssl
import subprocess
import threading
from urllib.parse import urlsplit

from agent.config import credential
from agent.linux_records import auth_record, normalize


class Queue:
    def __init__(self, path, identity):
        self.db = sqlite3.connect(path)
        self.db.execute("""CREATE TABLE IF NOT EXISTS state (
            slot INTEGER PRIMARY KEY CHECK(slot=1), identity TEXT NOT NULL,
            cursor TEXT, pending TEXT)""")
        self.db.execute("INSERT OR IGNORE INTO state VALUES (1,?,NULL,NULL)", (identity,))
        self.db.commit()
        if self.db.execute("SELECT identity FROM state").fetchone()[0] != identity:
            raise ValueError("Checkpoint belongs to another source or host")

    def read(self):
        return self.db.execute("SELECT cursor,pending FROM state").fetchone()

    def capture(self, cursor, event):
        payload = json.dumps(event, ensure_ascii=False) if event is not None else None
        if payload and len(payload.encode()) > 32768:
            raise ValueError("Normalized event exceeds ingestion limit")
        with self.db:
            updated = self.db.execute("UPDATE state SET cursor=?,pending=? WHERE pending IS NULL",
                                      (cursor,payload))
            if updated.rowcount != 1:
                raise RuntimeError("Queue already contains an undelivered event")

    def acknowledge(self, payload):
        with self.db:
            self.db.execute("UPDATE state SET pending=NULL WHERE pending=?", (payload,))


def endpoint(value):
    url = urlsplit(value)
    if (not url.hostname or url.username is not None or url.password is not None
            or url.query or url.fragment or url.path != "/api/v1/events"
            or (url.scheme != "https" and (url.scheme != "http" or url.hostname != "127.0.0.1"))):
        raise ValueError("Use HTTPS or literal loopback HTTP")
    return url


def deliver(url, payload, key):
    if url.scheme == "https":
        conn = http.client.HTTPSConnection(url.hostname, url.port, timeout=8,
                                           context=ssl.create_default_context())
    else:
        conn = http.client.HTTPConnection(url.hostname, url.port, timeout=8)
    with closing(conn):
        conn.request("POST", url.path, payload.encode(), {
            "Content-Type":"application/json", "X-API-Key":key})
        response = conn.getresponse()
        if response.status not in (200,201):
            return response.status, False
        receipt = json.loads(response.read(1024))
        return response.status, (isinstance(receipt,dict) and type(receipt.get("id")) is int
                                 and receipt.get("duplicate") is (response.status == 200))


def drain(queue, url, key, stop):
    _, payload = queue.read()
    delay = 1
    while payload and not stop.is_set():
        try:
            status, accepted = deliver(url,payload,key)
        except (OSError, ValueError, http.client.HTTPException):
            status, accepted = None, False
        if accepted:
            queue.acknowledge(payload)
            return
        if status is not None and 400 <= status < 500 and status not in (408,429):
            print(f"Ingestion returned HTTP {status}. Event retained. Correct configuration before restarting.",flush=True)
            raise SystemExit(2)
        print("Delivery unavailable. Queued event retained.",flush=True)
        stop.wait(delay)
        delay = min(delay*2,60)


def collect(options, queue, url, key, stop):
    import selectors
    while not stop.is_set():
        drain(queue,url,key,stop)
        if stop.is_set():
            return
        cursor,_ = queue.read()
        args = ["journalctl","--no-pager","--output=json","--follow","--lines=all"]
        args += ["--after-cursor",cursor] if cursor else ["--since",options.since]
        with subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as journal:
            try:
                with selectors.DefaultSelector() as ready:
                    ready.register(journal.stdout,selectors.EVENT_READ)
                    # Read one chunk at a time without blocking on a partial journal record.
                    pending = b""
                    while not stop.is_set():
                        if not ready.select(0.5):
                            continue
                        chunk = os.read(journal.stdout.fileno(),8192)
                        if not chunk:
                            break
                        pending += chunk
                        if len(pending) > 1048576:
                            raise ValueError("Journal record exceeds collector read limit")
                        while b"\n" in pending and not stop.is_set():
                            line,pending = pending.split(b"\n",1)
                            try:
                                record = json.loads(line)
                            except (ValueError,RecursionError):
                                print("Skipped malformed journal JSON.",flush=True)
                                continue
                            token = record.get("__CURSOR") if isinstance(record,dict) else None
                            if isinstance(token,str) and token:
                                queue.capture(token,normalize(record,options.source,options.host,
                                                              options.unit,options.privileged))
                                drain(queue,url,key,stop)
            finally:
                journal.terminate()
                try:
                    journal.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    journal.kill()
                    journal.wait()
        if not stop.is_set():
            print("Journal stream closed. Reopening from the saved checkpoint.",flush=True)
            stop.wait(5)


def collect_file(options, queue, url, key, stop):
    """Follow one regular auth log, stopping on rotation or truncation."""
    import stat
    with open(options.auth_file, "rb") as stream:
        original = os.fstat(stream.fileno())
        if not stat.S_ISREG(original.st_mode):
            raise ValueError("Authentication input must be a regular file")
        identity = f"file:{original.st_dev}:{original.st_ino}:"
        cursor,_ = queue.read()
        if cursor:
            if not cursor.startswith(identity):
                raise ValueError("Checkpoint belongs to another log file")
            stream.seek(int(cursor.removeprefix(identity)))
        while not stop.is_set():
            drain(queue,url,key,stop)
            if stop.is_set():
                return
            offset = stream.tell()
            current = os.stat(options.auth_file)
            if (current.st_dev,current.st_ino) != (original.st_dev,original.st_ino) or current.st_size < offset:
                raise ValueError("Auth file rotated or truncated")
            line = stream.readline(1048577)
            if len(line) > 1048576:
                raise ValueError("Auth record exceeds collector read limit")
            if not line.endswith(b"\n"):
                stream.seek(offset)
                stop.wait(1)
                continue
            cursor = identity + str(stream.tell())
            entry = auth_record(line.decode("utf-8",errors="replace"),cursor)
            if entry is None:
                print("Skipped unsupported authentication log format.",flush=True)
            queue.capture(cursor,normalize(entry,options.source,options.host,options.unit,options.privileged))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",required=True)
    parser.add_argument("--host",required=True)
    parser.add_argument("--state",required=True)
    parser.add_argument("--endpoint",default="http://127.0.0.1:8000/api/v1/events")
    parser.add_argument("--auth-file", help="Optional RFC3339 authentication file instead of journald")
    parser.add_argument("--since",default="1 hour ago")
    parser.add_argument("--unit",action="append",default=[])
    parser.add_argument("--privileged",action="append",default=["root"])
    options = parser.parse_args()
    options.source, options.host = options.source.strip(), options.host.strip().lower()
    if not (0 < len(options.source)<=128 and 0 < len(options.host)<=253):
        parser.error("Use a valid source and host identifier")
    if any(not unit.endswith(".service") or not 0 < len(unit.removesuffix(".service")) <= 128 for unit in options.unit):
        parser.error("Use valid .service unit names")
    os.umask(0o077)
    stop = threading.Event()
    for sig in (signal.SIGTERM,signal.SIGINT):
        signal.signal(sig,lambda *_: stop.set())
    try:
        url = endpoint(options.endpoint)
        key = credential("INGEST_API_KEY")
        with open(options.state + ".lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            queue = Queue(options.state,json.dumps([options.source,options.host,options.auth_file]))
            with closing(queue.db):
                collector = collect_file if options.auth_file else collect
                collector(options,queue,url,key,stop)
    except (OSError,ValueError,sqlite3.Error,RuntimeError):
        raise SystemExit("Linux collector stopped. Check configuration, journal access and checkpoint state.") from None


if __name__ == "__main__":
    main()
