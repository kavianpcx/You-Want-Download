"""Chromium Windows-style UI fixture for larger adapter inventories."""
from functools import partial
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright
from everyday_ui_smoke import QuietHandler


INIT = """
window.fixture={refreshes:0,interfaces:[]};
const inventory=Array.from({length:34},(_,i)=>({id:'adapter-'+(i+1),label:'Adapter '+(i+1)}));
const settings={segments:16,concurrency:3,retries:2,downloadDirectory:'/downloads',networkMode:'combine'};
window.runtime={EventsOn:()=>{}};
window.go={main:{App:{
    State:async()=>({version:'test',items:[],settings,queues:[]}),
    WindowIsMaximised:async()=>false,
    NetworkInterfaces:async()=>{fixture.refreshes++;return inventory},
    UpdateSettings:async saved=>{fixture.interfaces=saved.interfaces;Object.assign(settings,saved)},
}}};
"""


def run(base):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_EXECUTABLE"),
                                     args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = browser.new_page(viewport={"width": 790, "height": 500})
        page.add_init_script(INIT)
        page.goto(base)
        page.get_by_role("button", name="Settings", exact=True).click()
        page.get_by_role("tab", name="Connection", exact=True).click()
        summary = page.locator("#network-adapter-summary")
        expect(summary).to_have_text("Auto · up to 32 active adapters")
        refresh = page.get_by_role("button", name="Refresh adapters", exact=True)
        expect(refresh.locator("svg")).to_be_visible()
        refresh.click()
        expect(page.get_by_role("checkbox", name="Adapter 34", exact=True)).to_be_visible()
        assert page.evaluate("fixture.refreshes") == 2
        for i in range(1, 33):
            page.get_by_role("checkbox", name=f"Adapter {i}", exact=True).check()
        expect(summary).to_have_text("32 of 32 selected")
        extra = page.get_by_role("checkbox", name="Adapter 33", exact=True)
        extra.click()
        expect(extra).not_to_be_checked()
        page.get_by_role("button", name="Save settings", exact=True).click()
        assert page.evaluate("fixture.interfaces") == [f"adapter-{i}" for i in range(1, 33)]
        page.locator("#auto-adapters").click()
        expect(summary).to_have_text("Auto · up to 32 active adapters")
        expect(page.get_by_role("checkbox", name="Adapter 1", exact=True)).not_to_be_checked()
        page.get_by_role("button", name="Save settings", exact=True).click()
        assert page.evaluate("fixture.interfaces") == []
        browser.close()


if __name__ == "__main__":
    directory = Path(__file__).resolve().parents[1] / "frontend" / "dist"
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=directory)) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            run(f"http://127.0.0.1:{server.server_port}/")
            print("PASS: adapters refresh, icons, cap, and selection save")
        finally:
            server.shutdown()
