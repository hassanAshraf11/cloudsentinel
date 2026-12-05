import io
from contextlib import redirect_stdout
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from agent.linux_agent import Queue, drain, endpoint
from agent.linux_records import auth_record, normalize


def record(message, cursor="cursor-1", program="sshd", **extra):
    return dict(__CURSOR=cursor, __REALTIME_TIMESTAMP="1704067200000000",
                MESSAGE=message, _COMM=program, **extra)


def event(entry):
    return normalize(entry, "linux-fixture", "lab.example", ["audit-collector.service"], ["root"])


class LinuxRecords(unittest.TestCase):
    def test_ssh(self):
        failed = event(record("Failed password for invalid user root from 192.0.2.9 port 1234 ssh2"))
        self.assertEqual((failed["username"],failed["source_ip"],failed["severity"]),("root","192.0.2.9","high"))
        self.assertEqual(failed["occurred_at"],"2024-01-01T00:00:00+00:00")
        accepted = event(record("Accepted publickey for alex from 2001:db8::9 port 1234 ssh2"))
        self.assertEqual((accepted["event_type"],accepted["source_ip"]),("authentication_success","2001:db8::9"))
        self.assertEqual(failed["source_event_id"],accepted["source_event_id"])

    def test_bad_records(self):
        self.assertIsNone(event({"MESSAGE":"incomplete"}))
        self.assertIsNone(event(record("unrelated")))
        self.assertIsNone(event(record("Accepted password for alex from 192.0.2.9 port 1") | {"__REALTIME_TIMESTAMP":"bad"}))
        unknown_ip = event(record("Failed password for alex from invalid port 1234"))
        self.assertIsNone(unknown_ip["source_ip"])

    def test_others(self):
        created = event(record("new user: name=alex, UID=2000", program="useradd"))
        grant = event(record("user admin added", program="sudo"))
        self.assertEqual(created["event_type"],"user_created")
        self.assertIsNone(grant)
        grant = event(record("user root add 'alex' to group 'sudo'",program="gpasswd"))
        self.assertEqual(grant["event_type"],"privilege_granted")
        self.assertNotIn("authorization",grant["raw_metadata"])
        for message_id, expected in [
            ("39f53479d3a045ac8e11786248231fbf","service_started"),
            ("9d1aaa27d60140bd96365438aad20286","service_stopped"),
        ]:
            stop = event(record("Service state changed",program="systemd",_PID="1",
                                MESSAGE_ID=message_id,UNIT="audit-collector.service"))
            self.assertEqual(stop["event_type"],expected)
            self.assertEqual(stop["raw_metadata"]["service_name"],"audit-collector")

    def test_auth_file_sample(self):
        entry = auth_record("2024-01-01T02:00:00+02:00 lab sshd[123]: Failed password for alex from 192.0.2.10 port 1","file:1")
        self.assertEqual(event(entry)["occurred_at"],"2024-01-01T00:00:00+00:00")
        self.assertIsNone(auth_record("Jan  1 12:00:00 lab sshd[1]: Failed password","file:2"))

    def test_endpoint(self):
        self.assertEqual(endpoint("https://ingest.example/api/v1/events").scheme,"https")
        with self.assertRaises(ValueError):
            endpoint("http://ingest.example/api/v1/events")


class QueueTests(unittest.TestCase):
    def test_restart_and_redelivery(self):
        with tempfile.TemporaryDirectory(dir=".") as directory:
            path = Path(directory)/"state"
            queue = Queue(path,"identity")
            queue.capture("a",{"message":"fixture"})
            with self.assertRaises(RuntimeError):
                queue.capture("b",None)
            queue.db.close()
            queue = Queue(path,"identity")
            stop = threading.Event()
            fake_key = "test-placeholder"
            with (patch("agent.linux_agent.deliver",side_effect=[OSError(fake_key),(200,True)]) as transmit,
                  patch.object(stop,"wait") as wait, redirect_stdout(io.StringIO()) as logs):
                drain(queue, None, fake_key, stop)
            self.assertEqual(transmit.call_args_list[0],transmit.call_args_list[1])
            wait.assert_called_once_with(1)
            self.assertNotIn(fake_key,logs.getvalue())
            self.assertEqual(queue.read(),("a",None))
            with self.assertRaises(ValueError):
                queue.capture("b",{"message":"x"*32768})
            self.assertEqual(queue.read(),("a",None))
            queue.db.close()
