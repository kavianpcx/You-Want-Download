"""Live Chromium page selection test. Worker/native transport is tested separately in Node."""
import os
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from playwright.sync_api import sync_playwright, expect

SCRIPT = (Path(__file__).resolve().parents[1] / "browser-extension" / "selection-button.js").read_text()
HTML = b'''<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="/fixture.css">
<div><span>File: </span><a id="direct" href="https://files.example.org/book.zip?sig=a+b%2B!">Direct download link</a></div>
<div><span>File: </span><a id="other" href="https://cdn.example.org/picture.png">Another download link</a></div>
<div><span>File: </span><a id="private" href="http://127.1/private.zip">Private loopback link</a></div>
<div id="plain">Plain text without a download link</div>'''
CSS = b'body{margin:60px;font:18px Arial, sans-serif} div{padding:10px 0}'


class Fixture(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/css" if self.path == "/fixture.css" else "text/html")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'self'")
        self.end_headers()
        self.wfile.write(CSS if self.path == "/fixture.css" else HTML)

    def log_message(self, *_):
        pass


def drag(page, selector, last_selector=None):
    start = page.locator(selector).bounding_box()
    stop = page.locator(last_selector or selector).bounding_box()
    page.mouse.move(start["x"]-9 if selector != "#plain" else start["x"]+2, start["y"] + start["height"] / 2)
    page.mouse.down()
    page.mouse.move(stop["x"]+stop["width"]-2, stop["y"]+stop["height"]/2, steps=10)
    page.mouse.up()


def select(page, selector):
    page.evaluate("""selector=>{
      const r=document.createRange(), s=getSelection();
      r.selectNodeContents(document.querySelector(selector)); s.removeAllRanges(); s.addRange(r);
    }""", selector)


def run(port):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, executable_path=os.environ.get("CHROMIUM_EXECUTABLE"),
                                     args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": 790, "height": 500})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"http://127.0.0.1:{port}/")
        page.evaluate("""() => {
          window.sentMessages=[];
          window.chrome ||= {};
          window.chrome.runtime={sendMessage:async msg=>{sentMessages.push(msg);return {ok:true};}};
        }""")
        bubble = page.locator("span[style*='2147483647']")
        drag(page, "#direct")
        expect(bubble).to_have_count(0)  # opt-in via toolbar injection
        page.evaluate("getSelection().removeAllRanges()")
        assert page.evaluate(SCRIPT) is True
        select(page, "#direct")  # page-created selection must not summon the bubble
        expect(bubble).to_have_count(0)
        page.evaluate("getSelection().removeAllRanges()")
        drag(page, "#private")
        expect(bubble).to_have_count(0)
        drag(page, "#plain")
        expect(bubble).to_have_count(0)
        drag(page, "#direct")
        expect(bubble).to_be_visible()
        assert page.evaluate("sentMessages") == []
        rect = bubble.bounding_box()
        page.mouse.click(rect["x"]+22, rect["y"]+rect["height"]/2)
        assert page.evaluate("sentMessages[0]") == {
            "type":"ywd-inline-review","links":["https://files.example.org/book.zip?sig=a+b%2B!"]}
        expect(bubble).to_be_hidden()
        page.evaluate("getSelection().removeAllRanges()")
        drag(page, "#direct", "#other")
        expect(bubble).to_be_visible()
        rect = bubble.bounding_box()
        page.mouse.click(rect["x"]+22, rect["y"]+rect["height"]/2)
        assert page.evaluate("sentMessages[1].links") == [
            "https://files.example.org/book.zip?sig=a+b%2B!", "https://cdn.example.org/picture.png"]
        page.evaluate("getSelection().removeAllRanges()")
        drag(page, "#direct")
        expect(bubble).to_be_visible()
        page.keyboard.press("Escape")
        expect(bubble).to_be_hidden()
        assert len(page.evaluate("sentMessages")) == 2
        assert page.evaluate(SCRIPT) is False
        expect(bubble).to_have_count(0)
        assert not errors, errors
        print("PASS: opt-in, real drag, public/private link separation, explicit click, multiple links, dismissal")


with ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as server:
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        run(server.server_port)
    finally:
        server.shutdown()
