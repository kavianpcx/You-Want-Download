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
        window.startupFixture={writes:[], reads:0, enabled:false, fail:false, supported:location.search!=='?unsupported',
          offered:new URLSearchParams(location.search).has('offer')&&sessionStorage.getItem('startup-choice')!=='seen',dismissals:0};
        window.go={main:{App:{
          State:async()=>({version:'0.5.6',items:[],settings:{segments:4,concurrency:3,retries:2,downloadDirectory:'/downloads'}}),
          WindowIsMaximised:async()=>false,
          NetworkInterfaces:async()=>[],
          WindowsStartupState:async()=>{startupFixture.reads++;return {supported:startupFixture.supported,enabled:startupFixture.enabled,offer:startupFixture.offered,tray:true}},
          SetWindowsStartup:async enabled=>{
            startupFixture.writes.push(enabled);
            if(startupFixture.fail)throw new Error('Current account cannot change startup settings.');
            startupFixture.enabled=enabled;sessionStorage.setItem('startup-choice','seen');return enabled;
          },
          DismissWindowsStartupOffer:async()=>{startupFixture.dismissals++;sessionStorage.setItem('startup-choice','seen');},
          UpdateSettings:async()=>{},
        }}};
        """)
        page.goto(url)
        assert page.evaluate("startupFixture.writes.length") == 0
        page.get_by_role("button", name="Settings", exact=True).click()
        toggle=page.get_by_role("checkbox", name="Start with Windows")
        expect(toggle).not_to_be_checked()
        # A clean settings draft has no Save operation.
        expect(page.get_by_role("button", name="Save settings")).to_be_disabled()
        assert page.evaluate("startupFixture.writes.length") == 0
        toggle.check()
        assert page.evaluate("startupFixture.writes") == []
        save=page.get_by_role("button", name="Save settings")
        save.click()
        expect(page.get_by_text("Enabled for your Windows account.")).to_be_visible()
        expect(toggle).to_be_checked()
        page.evaluate("startupFixture.fail=true")
        toggle.uncheck()
        save.click()
        expect(page.get_by_text("Current account cannot change startup settings.",exact=False)).to_be_visible()
        expect(toggle).not_to_be_checked()
        assert page.evaluate("startupFixture.enabled") is True
        page.evaluate("startupFixture.fail=false")
        save.click()
        expect(page.get_by_text("Removed from Windows Startup apps.")).to_be_visible()
        assert page.evaluate("startupFixture.writes") == [True,False,False]
        page.goto(url+"?unsupported")
        page.get_by_role("button", name="Settings", exact=True).click()
        page.wait_for_function("() => startupFixture.reads >= 2")
        expect(toggle).to_have_count(0)
        page.evaluate("sessionStorage.removeItem('startup-choice')")
        offer=page.get_by_role("complementary",name="Windows startup preference")
        page.goto(url+"?offer")
        expect(offer).to_be_visible()
        toolbar = page.locator('.action-strip')
        assert offer.bounding_box()['y'] + offer.bounding_box()['height'] <= toolbar.bounding_box()['y']
        assert page.evaluate("startupFixture.writes") == []
        offer.get_by_role("button",name="No thanks").click()
        expect(offer).to_be_hidden()
        assert page.evaluate("startupFixture.writes") == []
        assert page.evaluate("startupFixture.dismissals") == 1
        page.reload()
        page.wait_for_function("startupFixture.reads >= 1")
        expect(offer).to_be_hidden()
        page.evaluate("sessionStorage.removeItem('startup-choice')")
        page.reload()
        expect(offer).to_be_visible()
        offer.get_by_role("button",name="Start with Windows").click()
        expect(offer).to_be_hidden()
        assert page.evaluate("startupFixture.writes") == [True]
        browser.close()
        print("PASS Windows-only sign-in prompt and checkbox, no implicit writes, persistent dismissal, failed-write rollback, opt-out")


if __name__ == "__main__":
    directory = Path(__file__).resolve().parents[1] / "frontend" / "dist"
    with ThreadingHTTPServer(("127.0.0.1",0),partial(QuietHandler,directory=directory)) as server:
        Thread(target=server.serve_forever,daemon=True).start()
        try:
            run(f"http://127.0.0.1:{server.server_port}/")
        finally:
            server.shutdown()
