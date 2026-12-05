"""Browser smoke test with an operator-created, scoped fixture."""
import argparse
import os
from pathlib import Path
import secrets
import subprocess

ORIGIN = "http://127.0.0.1:8000"
COMPOSE = ["docker", "compose", "--env-file", ".env", "-f", "deploy/docker-compose.yml"]
CREATE = """
import json,sys
from app.database import SessionLocal
from app.identity_admin import create
with SessionLocal.begin() as db:
    name,password=json.load(sys.stdin)
    create(db,name,password,'admin',False)
"""
CLEAN = """
import json,sys
from sqlalchemy import text
from app.database import SessionLocal
name=json.load(sys.stdin)
with SessionLocal.begin() as db:
    db.execute(text("DELETE FROM audit_log WHERE actor_id IN (SELECT id FROM users WHERE username IN (:name,:child))"),
               dict(name=name,child=name+'-viewer'))
    db.execute(text("DELETE FROM users WHERE username IN (:name,:child)"),dict(name=name,child=name+'-viewer'))
"""


def inside(code, data):
    subprocess.run([*COMPOSE, "exec", "-T", "backend", "python", "-c", code],
                   input=__import__("json").dumps(data), text=True, check=True)


def main():
    from playwright.sync_api import expect, sync_playwright

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", action="store_true")
    capture = parser.parse_args().screenshots
    root = Path.cwd()
    for key, folder in (("TMPDIR","tmp"),("XDG_CACHE_HOME","cache"),
                        ("XDG_CONFIG_HOME","config"),("PLAYWRIGHT_BROWSERS_PATH","browsers")):
        path = root / ".browser-test" / folder
        path.mkdir(parents=True, exist_ok=True)
        os.environ[key] = str(path)
    name = "qa-" + secrets.token_hex(5)
    password = secrets.token_urlsafe(32)
    inside(CREATE, [name,password])
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(args=["--disable-background-networking","--disable-breakpad"])
            page = browser.new_page(viewport={"width":1440,"height":960})
            page.goto(ORIGIN+"/dashboard")
            expect(page.get_by_label("Username",exact=True)).to_be_visible()
            if capture:
                page.screenshot(path="docs/screenshots/login.png")
            page.get_by_label("Username",exact=True).fill(name)
            page.get_by_label("Password",exact=True).fill(password)
            page.get_by_role("button",name="Open workspace").click()
            page.wait_for_url("**/dashboard")
            page.get_by_role("link",name="Users",exact=True).click()
            page.get_by_label("Username",exact=True).fill(name+"-viewer")
            page.get_by_label("Temporary password",exact=True).first.fill(secrets.token_urlsafe(30))
            page.get_by_role("button",name="Create account").click()
            expect(page.get_by_text(name+"-viewer",exact=True)).to_be_visible()
            if capture:
                page.screenshot(path="docs/screenshots/users.png")
            page.get_by_role("link",name="Profile",exact=True).click()
            expect(page.get_by_role("button",name="Change password")).to_be_visible()
            if capture:
                page.screenshot(path="docs/screenshots/profile.png")
            page.get_by_role("link",name="Audit log",exact=True).click()
            expect(page.get_by_text("create",exact=True)).to_be_visible()
            if capture:
                page.screenshot(path="docs/screenshots/audit.png")
            page.get_by_role("button",name="Sign out").click()
            page.wait_for_url("**/dashboard/login")
            assert page.request.get(ORIGIN+"/api/v1/events").status == 401
            browser.close()
            print("Chromium authenticated, created a viewer, rendered profile and audit log, and revoked the session.")
    finally:
        inside(CLEAN,name)


if __name__ == "__main__":
    main()
