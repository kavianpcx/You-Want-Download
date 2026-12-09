"""Desktop confirmation for an exact, explicitly handed-off browser URL."""
import os
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


DIST = Path(__file__).resolve().parents[1] / "frontend" / "dist"
URL = "https://example.test/download.zip?signature=keep-exactly!"
BRIDGE = """
window.calls = [];
window.go = {main:{App:{
  State:async()=>({version:'0.5.3', items:[], queues:[], settings:{
    segments:8, concurrency:3, retries:2, autoPaste:true, downloadDirectory:'/saved downloads'
  }}),
  WindowIsMaximised:async()=>false,
  Clipboard:async()=>{calls.push(['clipboard']);return 'https://example.test/unrelated.zip'},
  ChooseDirectory:async()=>{calls.push(['choose']);return '/one-off folder'},
  ReviewBatch:async urls=>urls.map((url,i)=>({url,error:urls.indexOf(url)<i?'Duplicate link':''})),
  AddReviewedDownloads:async req=>{calls.push(['start',req]);return ['fixture-new-id']},
}}};
"""


def run(base):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.environ.get("CHROMIUM"),
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        page = browser.new_page(viewport={"width": 790, "height": 500})
        page.add_init_script(BRIDGE)
        errors, remote = [], []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("request", lambda request: remote.append(request.url) if not request.url.startswith(base) else None)
        page.goto(base)
        expect(page.locator("#app-version")).to_have_text("v0.5.3")
        dialog = page.get_by_role("dialog", name="Add URLs")
        start = dialog.get_by_role("button", name="Start download", exact=True)
        assert not page.evaluate("window.openYwdSingleLink('https://user:pass@example.test/private')")
        assert page.evaluate("url=>window.openYwdSingleLink(url)", URL)
        expect(dialog.get_by_role("textbox", name="Paste links")).to_have_value(URL)
        expect(dialog.locator("#paste-rows bdi")).to_have_text(URL)
        expect(dialog.get_by_role("textbox", name="Save to")).to_have_value("/saved downloads")
        expect(dialog.locator("#paste-defaults")).to_contain_text("8 saved connections")
        expect(start).to_be_enabled()
        assert page.evaluate("calls") == []
        dialog.get_by_role("button", name="Cancel", exact=True).click()
        expect(dialog).not_to_be_visible()
        assert page.evaluate("calls") == []
        assert page.evaluate("url=>window.openYwdSingleLink(url)", URL)
        dialog.get_by_role("button", name="Choose another folder").click()
        expect(dialog.get_by_role("textbox", name="Save to")).to_have_value("/one-off folder")
        start.click()
        expect(dialog).not_to_be_visible()
        assert page.evaluate("calls") == [
            ["choose"],
            ["start", {"urls": [URL], "directory": "/one-off folder"}],
        ]
        page.evaluate("window.calls=[]")
        other = "https://example.test/other.odd?signature=plus+%2B!"
        assert page.evaluate("urls=>window.reviewDownloadLinks(urls)", [URL,other,URL])
        expect(dialog.locator("#paste-rows bdi")).to_have_text([URL,other,URL])
        expect(dialog.get_by_text("1 duplicate", exact=False)).to_be_visible()
        expect(dialog.get_by_role("button", name="Start selected now")).to_be_disabled()
        expect(dialog.get_by_role("checkbox", name="Select link 3")).to_be_disabled()
        dialog.get_by_role("checkbox", name="Select link 2").check()
        dialog.get_by_role("button", name="Start selected now").click()
        expect(dialog).not_to_be_visible()
        assert page.evaluate("calls") == [["start", {"urls":[other],"directory":""}]]
        assert page.locator("#batch-dialog").count() == 0
        assert not errors, errors
        assert not remote, remote

        cold = browser.new_page(viewport={"width": 790, "height": 500})
        cold.add_init_script(BRIDGE + '''
let savedState = window.go.main.App.State;
let defaultsGate = new Promise(resolve => { window.releaseDefaults = resolve; });
window.go.main.App.State = async () => { await defaultsGate; return savedState(); };
window.go.main.App.TakeBrowserLinks = async () => {
  if(window.tookBrowserLink) return [];
  window.tookBrowserLink=true;
  return ["https://example.test/download.zip?signature=keep-exactly!"];
};
''')
        cold.goto(base)
        cold.wait_for_function("window.tookBrowserLink === true")
        cold_dialog = cold.get_by_role("dialog", name="Add URLs")
        expect(cold_dialog).not_to_be_visible()
        cold.evaluate("window.releaseDefaults()")
        expect(cold_dialog).to_be_visible()
        expect(cold_dialog.get_by_role("textbox", name="Save to")).to_have_value("/saved downloads")
        expect(cold_dialog.locator("#paste-defaults")).to_contain_text("8 saved connections")
        assert cold.evaluate("calls") == []
        print("Browser confirmation: exact signed URLs, batch review without queues, selected starts, cold defaults and folder override")
        browser.close()


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=DIST)) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        run(f"http://127.0.0.1:{server.server_port}/")
