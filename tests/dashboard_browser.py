"""Live Chromium acceptance and optional screenshots. Run from project root."""
import argparse
import json
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright
from agent.config import credential
from tests.test_phase3 import COMPOSE, FIXTURE_DB, request

ORIGIN="http://127.0.0.1:8000"


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--empty",action="store_true",help="Assert empty overview before loading a demo")
    p.add_argument("--screenshots",metavar="DEMO_RUN",help="Capture all main pages with a loaded demo")
    args=p.parse_args()
    root=Path.cwd()
    for key,folder in (("TMPDIR","tmp"),("XDG_CACHE_HOME","cache"),("XDG_CONFIG_HOME","config"),
                       ("PLAYWRIGHT_BROWSERS_PATH","browsers")):
        path=root/".browser-test"/folder
        path.mkdir(parents=True,exist_ok=True)
        os.environ[key]=str(path)
    run=str(uuid4())
    source="phase3-test-"+run
    from tests.identity_fixture import session
    sender = credential("INGEST_API_KEY")
    reader = session("viewer")
    manager = session("analyst")
    secrets = [sender, reader.split("=",1)[1], manager.split("=",1)[1]]
    errors=[]
    try:
        with sync_playwright() as driver:
            browser=driver.chromium.launch(args=["--disable-breakpad","--disable-background-networking"])
            print("Chromium",browser.version)
            ctx=browser.new_context(viewport={"width":1440,"height":960},reduced_motion="reduce")
            page=ctx.new_page()
            page.on("pageerror",lambda e:errors.append(type(e).__name__))
            page.goto(ORIGIN+"/dashboard")
            expect(page.get_by_role("heading",name="Workspace access")).to_be_visible()
            if args.screenshots:
                snaps=root/"docs"/"screenshots"
                snaps.mkdir(exist_ok=True)
                page.screenshot(path=str(snaps/"login.png"))
            def browser_session(cookie):
                ctx.add_cookies([{"name":"cs_dashboard","value":cookie.split("=",1)[1],
                                  "url":ORIGIN,"httpOnly":True,"sameSite":"Strict"}])
            browser_session(reader)
            page.goto(ORIGIN+"/dashboard")
            expect(page.locator("#connections")).to_have_text("Backend online · Database connected")
            if args.empty:
                expect(page.locator("#recent-empty")).to_have_text("No alerts in this time range.")
                expect(page.locator("[data-value=events]")).to_have_text("0")
            page.locator("#theme").click()
            expect(page.locator("html")).to_have_attribute("data-bs-theme","light")
            page.locator("#theme").click()
            page.select_option("#hours","6")
            expect(page.locator("#overview")).to_have_attribute("aria-busy","false")
            page.select_option("#hours","24")
            expect(page.locator("#overview")).to_have_attribute("aria-busy","false")
            page.select_option("#interval","0")
            # Hold a refresh until the disabled/loading state has been observed, then simulate network failure.
            held=[]
            page.route("**/dashboard/data/overview?*",lambda route:held.append(route))
            page.locator("#refresh").click()
            expect(page.locator("#overview")).to_have_attribute("aria-busy","true")
            expect(page.locator("#refresh")).to_be_disabled()
            assert len(held)==1
            held[0].abort()
            expect(page.locator("#notice")).to_contain_text("refresh failed")
            page.unroute("**/dashboard/data/overview?*")
            page.locator("#refresh").click()
            expect(page.locator("#notice")).to_be_empty()

            payload=dict(source=source,source_event_id="browser",host="qa.example",event_type="authentication_failure",
                         severity="medium",username="demo-admin",occurred_at=datetime.now(UTC).isoformat(),
                         message="Literal <log-marker> from synthetic input",raw_metadata={"markup":"<log-marker>"})
            code,event=request("POST",key=sender,payload=payload)
            assert code==201
            page.goto(ORIGIN+"/dashboard/events?source="+source+"&q=log-marker")
            expect(page.get_by_text(payload["message"],exact=True)).to_be_visible()
            assert page.locator("log-marker").count()==0
            page.get_by_role("link",name="#"+str(event["id"]),exact=True).click()
            expect(page.locator("pre")).to_contain_text("markup")
            page.goto(ORIGIN+"/dashboard/alerts?source="+source)
            page.locator(".title-link").first.click()
            expect(page.get_by_role("heading",name="Observed evidence")).to_be_visible()
            expect(page.locator(".timeline")).to_contain_text(payload["message"])
            aid=page.url.rsplit("/",1)[-1]
            expect(page.locator("#transition")).to_have_count(0)
            browser_session(manager)
            page.goto(ORIGIN+"/dashboard/alerts/"+aid)
            page.once("dialog",lambda d:d.accept())
            page.locator("#transition").click()
            expect(page.locator("#notice")).to_contain_text("updated to acknowledged")
            for path in ("/dashboard/rules","/dashboard/status"):
                page.goto(ORIGIN+path)
                expect(page.locator("h1")).to_be_visible()
            assert not errors,errors
            # Remove the browser fixture before recording demo evidence.
            cleanup(run)
            if args.screenshots:
                data=request("GET","/api/v1/alerts?source=dashboard-demo-"+args.screenshots,reader)[1]
                alert=next(a for a in data if a["rule"]=="CS-002")
                event_id=request("GET",f"/api/v1/alerts/{alert['id']}",reader)[1]["events"][0]["id"]
                snaps=root/"docs"/"screenshots"
                snaps.mkdir(exist_ok=True)
                for name,path in [("overview",""),("events","/events"),("event-details",f"/events/{event_id}"),
                                  ("alerts","/alerts"),("investigation",f"/alerts/{alert['id']}"),
                                  ("rules","/rules"),("status","/status")]:
                    page.goto(ORIGIN+"/dashboard"+path)
                    if name=="overview":
                        expect(page.locator("#connections")).to_have_text("Backend online · Database connected")
                    page.evaluate("document.fonts.ready")
                    for secret in secrets:
                        assert secret not in page.content(),"Credential in document"
                    page.screenshot(path=str(snaps/(name+".png")),full_page=True)
            page.set_viewport_size({"width":1024,"height":768})
            page.goto(ORIGIN+"/dashboard")
            expect(page.locator("#connections")).to_have_text("Backend online · Database connected")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.set_viewport_size({"width":390,"height":844})
            page.goto(ORIGIN+"/dashboard")
            expect(page.locator("#connections")).to_have_text("Backend online · Database connected")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            if args.screenshots:page.screenshot(path=str(snaps/"overview-mobile.png"),full_page=True)
            page.get_by_role("button",name="Toggle navigation").click()
            page.locator("#rail").get_by_role("link",name="Events",exact=True).click()
            expect(page.locator("h1")).to_have_text("Event explorer")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert not errors,errors
            browser.close()
            print("Browser checks passed: session, refresh loading/failure/recovery, escaped log content, evidence, viewer restrictions, analyst transition and mobile navigation.")
    finally:
        cleanup(run)


def cleanup(run):
    result=subprocess.check_output([*COMPOSE,"exec","-T","backend","python","-c",FIXTURE_DB,"cleanup",run],text=True)
    assert int(result)==0


if __name__=="__main__":
    main()
