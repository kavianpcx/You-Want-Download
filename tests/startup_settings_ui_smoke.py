"""Test the explicit Settings consent and OS-specific display in production HTML."""
import os
from pathlib import Path
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

from playwright.sync_api import expect, sync_playwright


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def run(url):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, executable_path=os.environ.get("CHROMIUM_EXECUTABLE"), args=["--no-sandbox"])
        page = browser.new_page(viewport={"width":790, "height":500})
        page.add_init_script("""
        localStorage.setItem('browser-offer-seen','1');
        window.startupFixture={writes:[], reads:0, enabled:false, fail:false, supported:!location.search};
        window.go={main:{App:{
          State:async()=>({version:'0.5.6',items:[],settings:{segments:4,concurrency:3,retries:2,downloadDirectory:'/downloads'}}),
          WindowIsMaximised:async()=>false,
          NetworkInterfaces:async()=>[],
          WindowsStartupState:async()=>{startupFixture.reads++;return {supported:startupFixture.supported,enabled:startupFixture.enabled}},
          SetWindowsStartup:async enabled=>{
            startupFixture.writes.push(enabled);
            if(startupFixture.fail)throw new Error('Current account cannot change startup settings.');
            startupFixture.enabled=enabled;return enabled;
          },
          UpdateSettings:async()=>{},
        }}};
        """)
        page.goto(url)
        assert page.evaluate("startupFixture.writes.length") == 0
        page.get_by_role("button", name="Settings", exact=True).click()
        toggle=page.get_by_role("checkbox", name="Start with Windows")
        expect(toggle).not_to_be_checked()
        page.get_by_role("button", name="Save settings").click()
        assert page.evaluate("startupFixture.writes.length") == 0
        toggle.check()
        expect(page.get_by_text("Enabled for your Windows account.")).to_be_visible()
        expect(toggle).to_be_checked()
        page.evaluate("startupFixture.fail=true")
        toggle.click()
        expect(page.get_by_text("Current account cannot change startup settings.")).to_be_visible()
        expect(toggle).to_be_checked()
        page.evaluate("startupFixture.fail=false")
        toggle.uncheck()
        expect(page.get_by_text("Removed from Windows Startup apps.")).to_be_visible()
        assert page.evaluate("startupFixture.writes") == [True,False,False]
        page.goto(url+"?unsupported")
        page.get_by_role("button", name="Settings", exact=True).click()
        page.wait_for_function("() => startupFixture.reads === 1")
        expect(toggle).to_have_count(0)
        browser.close()
        print("PASS Windows-only sign-in checkbox, explicit writes, failed-write rollback, opt-out")


if __name__ == "__main__":
    directory = Path(__file__).resolve().parents[1] / "frontend" / "dist"
    with ThreadingHTTPServer(("127.0.0.1",0),partial(QuietHandler,directory=directory)) as server:
        Thread(target=server.serve_forever,daemon=True).start()
        try:
            run(f"http://127.0.0.1:{server.server_port}/")
        finally:
            server.shutdown()
