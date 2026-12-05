"""Load or clean one timestamped CloudSentinel dashboard demonstration."""
import argparse
import json
import subprocess
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode
from urllib.request import Request, build_opener, ProxyHandler

from agent.config import credential, endpoint
from agent.generator import generate, SCENARIOS
from agent.sender import submit

TAG = "cloudsentinel-dashboard-v1"
HOSTS = ("access-gw.example", "ledger-api.example", "audit-node.example", "identity-srv.example")
CLEAN = """
from datetime import datetime
import sys
from sqlalchemy import delete, select
from app.database import SessionLocal
from app.models import Alert, Event, alert_events

run = sys.argv[1]
assert datetime.strptime(run, '%Y%m%dT%H%MZ').strftime('%Y%m%dT%H%MZ') == run
source = 'dashboard-demo-' + run
with SessionLocal.begin() as s:
    ids = select(Event.id).where(Event.source == source, Event.raw_metadata['dataset'].astext == 'cloudsentinel-dashboard-v1',
                                 Event.raw_metadata['run'].astext == run)
    alerts = select(Alert.id).where(Alert.source == source)
    if s.scalar(select(Event.id).where(Event.source == source, Event.id.not_in(ids)).limit(1)) is not None:
        raise SystemExit('Source contains unmarked records. Cleanup cancelled.')
    linked = select(alert_events.c.alert_id).where(alert_events.c.event_id.in_(ids))
    foreign = select(alert_events.c.event_id).where(alert_events.c.alert_id.in_(alerts), alert_events.c.event_id.not_in(ids))
    if (s.scalar(foreign.limit(1)) is not None or
        s.scalar(select(Alert.id).where(Alert.source == source, Alert.id.not_in(linked)).limit(1)) is not None):
        raise SystemExit('Unexpected evidence ownership. Cleanup cancelled.')
    removed_alerts = s.execute(delete(Alert).where(Alert.id.in_(alerts))).rowcount
    removed_events = s.execute(delete(Event).where(Event.id.in_(ids))).rowcount
print(f'Cleaned events={removed_events} alerts={removed_alerts}')
"""


def dataset(run, end):
    source = "dashboard-demo-" + run
    hourly = [2,3,2,4,5,3,8,6,11,7,4,5,8,13,11,9,6,10,8,5]
    for hour, count in enumerate(hourly):
        for i in range(count):
            when = end - timedelta(hours=21-hour, minutes=-(i*3))
            e = next(generate("normal-auth", 1, source, f"{run}:hour:{hour}:{i}", when))
            e.update(host=HOSTS[(hour+i)%4], username=("demo-mira","demo-omar","demo-lee")[i%3],
                     source_ip=f"192.0.2.{10+i}", message="Synthetic workstation sign-in accepted")
            yield e
    for slot, (name,host) in enumerate([("success-after-failures",0),("privileged-failure",3),
                                       ("privileged-creation",1),("critical-service-stop",2)]):
        for e in generate(name,len(SCENARIOS[name]),source,run,end-timedelta(minutes=45-10*slot)):
            e["host"]=HOSTS[host]
            yield e


def load(run,end):
    url=endpoint()
    key=credential("INGEST_API_KEY")
    counts={200:0,201:0}
    for event in dataset(run,end):
        event["raw_metadata"].update(dataset=TAG,run=run)
        status,_=submit(event,url,key)
        counts[status]+=1
    print(f"Run={run} source=dashboard-demo-{run} accepted={counts[201]} duplicates={counts[200]}")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("load","clean"))
    p.add_argument("--run",help="UTC anchor YYYYMMDDTHHMMZ. Required for cleanup.")
    args=p.parse_args()
    if args.action=="clean" and not args.run:
        p.error("Supply the exact run identifier to clean.")
    run=args.run or datetime.now(UTC).strftime("%Y%m%dT%H%MZ")
    try:
        end=datetime.strptime(run,"%Y%m%dT%H%MZ").replace(tzinfo=UTC)
        if end.strftime("%Y%m%dT%H%MZ")!=run: raise ValueError()
    except ValueError:
        p.error("Invalid UTC run identifier.")
    if args.action=="load":
        load(run,end)
    else:
        subprocess.run(["docker","compose","--env-file",".env","-f","deploy/docker-compose.yml",
                        "exec","-T","backend","python","-c",CLEAN,run],check=True)


if __name__=="__main__":
    main()
