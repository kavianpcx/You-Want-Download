"""Live Chromium page selection test. Worker/native transport is tested separately in Node."""
import html
import os
import re
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from playwright.sync_api import sync_playwright, expect

SCRIPT = (Path(__file__).resolve().parents[1] / "browser-extension" / "selection-button.js").read_text()
HTML = b'''<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="/fixture.css">
<div><span>File: </span><a id="direct" href="https://files.example.org/book.zip?sig=a+b%2B!">Direct download link</a></div>
<div><span>File: </span><a id="other" href="https://cdn.example.org/picture.png">Another download link</a></div>
<div><span>File: </span><a id="private" href="http://127.1/private.zip">Private loopback link</a></div>
<div id="plain">Plain text without a download link</div>
<div><a id="article" href="https://files.example.org/article">Read normal article</a></div>
<div><a id="explicit" href="https://files.example.org/fetch?item=1" download="demo.zip">Download named file</a></div>
<div><a id="external" target="_blank" href="https://files.example.org/other.zip">Open in new tab</a></div>
<div><a id="fallback" href="https://files.example.org/unavailable.zip">Browser fallback test</a></div>
<div><a id="unknown" href="https://files.example.org/uncertain.zip">Unknown delivery</a></div>'''
CSS = b'body{margin:60px;font:18px Arial, sans-serif} div{padding:10px 0}'

PLAIN_LINKS = [f"https://files.example.org/part-{i}.zip?sig=a+b%2B!&size={i}" for i in range(7)]
PLAIN_HTML = ('<!doctype html><meta charset="utf-8"><main><span>Selected file links</span><br><pre>' + html.escape(
    "\n".join(PLAIN_LINKS + ["http://127.1/private.zip", PLAIN_LINKS[0]] + ["ordinary words"] * 80)
    ) + '</pre></main>').encode()


class Fixture(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/css" if self.path == "/fixture.css" else "text/html")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'self'")
        self.end_headers()
        self.wfile.write(CSS if self.path == "/fixture.css" else PLAIN_HTML if self.path == "/plain-links" else HTML)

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


def exercise_plain_links(page, port):
    page.goto(f"http://127.0.0.1:{port}/plain-links")
    page.evaluate("""() => {
      window.sentLinks=[];
      const originalAttach=Element.prototype.attachShadow;
      Element.prototype.attachShadow=function(options){
        const root=originalAttach.call(this,options);
        if(this.dataset && [...this.attributes].some(a=>a.name.startsWith('data-ywd-browser-review-'))){
          window.plainReviewShadow=root;
        }
        return root;
      };
      window.chrome ||= {};
      window.chrome.runtime={sendMessage:async msg=>{sentLinks.push(msg);return {ok:true};}};
      // Implement select-all inside this fixture so headless Chromium's
      // platform accelerator binding is not part of this key-order regression.
      window.addEventListener('keydown', e => {
        if (e.isTrusted && e.ctrlKey && e.key.toLowerCase()==='a') {
          const content=document.querySelector('pre').firstChild;
          getSelection().setBaseAndExtent(document.querySelector('main'),0,content,content.length);
        }
      });
    }""")
    assert page.evaluate(SCRIPT) is True
    page.mouse.click(12, 14)
    # Hold the A key until after Ctrl is released, as on a physical keyboard.
    page.keyboard.down("Control")
    page.keyboard.down("a")
    page.keyboard.up("Control")
    page.keyboard.up("a")
    assert page.evaluate("getSelection().toString().includes('ordinary words')")
    assert page.evaluate("""() => {
      const selection=getSelection(), caret=document.createRange();
      caret.setStart(selection.focusNode,selection.focusOffset);caret.collapse(true);
      return caret.getBoundingClientRect().bottom > innerHeight;
    }"""), "fixture must have an offscreen selection endpoint"
    logo=page.locator("span[style*='2147483647']").first
    expect(logo).to_be_visible()
    rect=logo.bounding_box()
    assert rect["y"]+rect["height"] <= 500
    assert page.evaluate("sentLinks") == []
    # A Ctrl+A scan can redraw between a visibility check and a coordinate click.
    # Wait for the semantically correct button and click its live bounds with a real pointer.
    button=page.wait_for_function("""() => {
      const button=window.plainReviewShadow?.querySelector('button.action');
      if(!button || button.disabled || !button.getAttribute('aria-label')?.startsWith('Review 7 '))return null;
      const r=button.getBoundingClientRect();
      return r.width && r.height ? {x:r.x+r.width/2,y:r.y+r.height/2} : null;
    }""").json_value()
    page.mouse.click(button['x'],button['y'])
    expect(logo).to_be_hidden()
    assert page.evaluate("sentLinks") == [{"type":"ywd-inline-review","links":PLAIN_LINKS}]
    assert len(page.context.pages)==1
    print("PASS: seven exact plain URLs via real Ctrl+A and logo, offscreen endpoint, duplicate and private filtering, no extra tab")


def exercise_one_popup(page, port):
    page.goto(f"http://127.0.0.1:{port}/")
    page.evaluate("""() => {
      const attach=Element.prototype.attachShadow;
      window.popupShadows=[];
      Element.prototype.attachShadow=function(o){
        const s=attach.call(this,o); popupShadows.push(s); return s;
      };
      window.sentLinks=[];
      window.chrome ||= {};
      window.chrome.runtime={sendMessage:async msg=>{sentLinks.push(msg);return {ok:true};}};
    }""")
    marker='[data-ywd-browser-review-bbgoclldighafaailfbnaobahnoagabm]'
    popup=page.locator(marker)
    assert page.evaluate(SCRIPT) is True
    drag(page,"#direct","#other")
    expect(popup).to_be_visible()
    assert page.evaluate(SCRIPT) is True
    expect(popup).to_have_count(1)
    original=popup.bounding_box()
    text=page.evaluate("getSelection().toString()")
    grip=page.evaluate("popupShadows.at(-1).querySelector('.grip').getBoundingClientRect().toJSON()")
    page.mouse.move(grip["x"]+grip["width"]/2,grip["y"]+grip["height"]/2)
    page.mouse.down()
    page.mouse.move(grip["x"]+140,grip["y"]+50,steps=8)
    page.mouse.up()
    moved=popup.bounding_box()
    assert moved["x"] > original["x"]+100 and moved["y"] > original["y"]+30, (original,moved)
    assert page.evaluate("getSelection().toString()")==text
    assert page.evaluate("sentLinks")==[], "Dragging the corner must not send links"
    assert page.evaluate("__ywdReviewNotice('Desktop review unavailable')") is True
    expect(popup).to_have_count(1)
    dismiss=page.evaluate("popupShadows.at(-1).querySelector('.dismiss').getBoundingClientRect().toJSON()")
    page.mouse.click(dismiss["x"]+dismiss["width"]/2,dismiss["y"]+dismiss["height"]/2)
    expect(popup).to_be_hidden()
    assert page.evaluate("__ywdReviewNotice('late status')") is False
    assert page.evaluate("sentLinks")==[]

    # Recreate an isolated-world Reload: the former controller and overlay
    # DOM were not taken down, and even its registered listeners are still live.
    page.evaluate("getSelection().removeAllRanges()")
    drag(page,"#direct","#other")
    expect(popup).to_be_visible()
    page.evaluate("window.oldPopup=__ywdSelectionBubble; delete window.__ywdSelectionBubble")
    assert page.evaluate(SCRIPT) is True
    expect(popup).to_have_count(0)
    page.evaluate("getSelection().removeAllRanges()")
    drag(page,"#direct","#other")
    expect(popup).to_be_visible()
    expect(popup).to_have_count(1)
    assert page.evaluate("oldPopup.signal.aborted")
    assert page.evaluate("sentLinks")==[]
    print("PASS: one popup across duplicate injection and Reload, shared status, close, and drag without changing selection or sending")


def run(port):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, executable_path=os.environ.get("CHROMIUM_EXECUTABLE"),
                                     args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": 790, "height": 500})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"http://127.0.0.1:{port}/")
        page.evaluate("""() => {
          const realAttach=Element.prototype.attachShadow;
          window.testShadows=[];
          Element.prototype.attachShadow=function (opts) {
            const shadow=realAttach.call(this, opts);
            testShadows.push(shadow);
            return shadow;
          };
          window.sentMessages=[]; window.bridgeOK=true;
          window.chrome ||= {};
          window.chrome.runtime={sendMessage:async msg=>{
            sentMessages.push(msg);
            if(msg.type==='ywd-inline-click' && window.holdDirect)
              await new Promise(resolve=>window.releaseDirect=resolve);
            return {ok:window.bridgeOK,reason:window.bridgeReason || 'unavailable'};
          }};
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
        assert 40 <= bubble.bounding_box()["height"] <= 44
        assert bubble.bounding_box()["width"] <= 160
        # Oversized system glyphs must not enlarge the on-page control.
        page.evaluate("""() => {
          const shadow=testShadows[0], oversized=new CSSStyleSheet();
          oversized.replaceSync('button:first-child span { font-size: 30px; }');
          shadow.adoptedStyleSheets=[...shadow.adoptedStyleSheets, oversized];
        }""")
        assert bubble.bounding_box()["width"] <= 160, bubble.bounding_box()
        page.evaluate("testShadows[0].adoptedStyleSheets=testShadows[0].adoptedStyleSheets.slice(0,1)")
        page.wait_for_function("""() => {
          const mark=testShadows[0]?.querySelector('.brand canvas');
          if(!mark)return false;
          const ctx=mark.getContext('2d');
          const pixel=(x,y)=>Array.from(ctx.getImageData(x,y,1,1).data);
          const near=(p,expected)=>p.every((channel,index)=>Math.abs(channel-expected[index])<=4);
          return mark.width===128 && mark.height===128 && pixel(0,0)[3]===0 &&
            near(pixel(32,32),[244,248,255,255]) &&
            near(pixel(48,80),[53,183,255,255]) &&
            near(pixel(105,64),[22,135,248,255]);
        }""")
        assert page.evaluate("""() => {
          const [action, close]=testShadows[0].querySelectorAll('button');
          return action.getAttribute('aria-label')==='Review 1 selected download link in You Want Download' &&
            close.getAttribute('aria-label')==='Dismiss download review' &&
            action.querySelector('canvas') && action.querySelector('.count').textContent==='1' && action.querySelector('.selection-caption').textContent==='link' &&
            action.querySelector('.selection-summary').getBoundingClientRect().width <= 36 && !!close.querySelector('svg') && [action,close].every(by=>
              by.offsetWidth>=24 && by.offsetHeight>=24);
        }""")
        rect = bubble.bounding_box()
        endpoint = page.evaluate("""() => {
          const focus=getSelection(), caret=document.createRange();
          caret.setStart(focus.focusNode,focus.focusOffset);caret.collapse(true);
          return caret.getBoundingClientRect().toJSON();
        }""")
        assert abs(endpoint["x"] - rect["x"]) <= 2
        assert 4 <= rect["y"] - endpoint["bottom"] <= 6
        page.mouse.click(rect["x"]+13, rect["y"]+rect["height"]/2)
        page.wait_for_function("() => sentMessages.length >= 1")
        assert page.evaluate("sentMessages[0]") == {
            "type":"ywd-inline-review","links":["https://files.example.org/book.zip?sig=a+b%2B!"]}
        expect(bubble).to_be_hidden()
        page.evaluate("getSelection().removeAllRanges()")
        drag(page, "#direct", "#other")
        expect(bubble).to_be_visible()
        rect = bubble.bounding_box()
        page.mouse.click(rect["x"]+13, rect["y"]+rect["height"]/2)
        page.wait_for_function("() => sentMessages.length >= 2")
        assert page.evaluate("sentMessages[1].links") == [
            "https://files.example.org/book.zip?sig=a+b%2B!", "https://cdn.example.org/picture.png"]
        page.evaluate("getSelection().removeAllRanges()")
        drag(page, "#direct")
        expect(bubble).to_be_visible()
        page.keyboard.press("Escape")
        expect(bubble).to_be_hidden()
        assert len(page.evaluate("sentMessages")) == 2
        # Keep the control inside a narrow viewport and above a bottom-edge selection.
        page.evaluate("getSelection().removeAllRanges()")
        page.set_viewport_size({"width":270,"height":330})
        # Move the whole line, including the text before the link. Moving
        # only the anchor can turn the drag into a cross-line selection.
        page.locator("#direct").evaluate("""a=>Object.assign(a.parentElement.style,{
          position:'fixed',bottom:'8px',right:'4px',whiteSpace:'nowrap',
          padding:'0',fontSize:'14px'
        })""")
        drag(page, "#direct")
        expect(bubble).to_be_visible()
        rect = bubble.bounding_box()
        line = page.locator("#direct").bounding_box()
        assert 0 <= rect["x"] and rect["x"] + rect["width"] <= 270
        assert 0 <= rect["y"] and rect["y"] + rect["height"] <= line["y"]
        page.evaluate("testShadows[0].querySelector('button.dismiss').focus()")
        page.keyboard.press("Enter")
        expect(bubble).to_be_hidden()
        assert len(page.evaluate("sentMessages")) == 2
        page.locator("#direct").evaluate("a=>a.parentElement.removeAttribute('style')")
        page.set_viewport_size({"width":790,"height":500})
        # Browser-native navigation is observed without leaving the local test fixture.
        page.evaluate("window.__ywdDirectClicks=true")
        page.evaluate("""() => {
          window.normalClicks=[];
          window.addEventListener('click', event => {
            const link=event.target.closest('a');
            if(link) {normalClicks.push([link.id,event.defaultPrevented]);event.preventDefault();}
          });
        }""")
        page.evaluate("getSelection().removeAllRanges()")
        page.locator("#article").click()
        page.locator("#external").click()
        page.locator("#direct").click(modifiers=["Control"])
        page.locator("#direct").evaluate("(a)=>a.click()")
        assert page.evaluate("normalClicks") == [
            ["article", False], ["external", False], ["direct", False], ["direct", False]]
        assert len(page.evaluate("sentMessages")) == 2
        # Token-bearing and opaque links stay browser-owned, even in opt-in mode.
        page.locator("#direct").click()
        page.locator("#explicit").click()
        assert page.evaluate("normalClicks.slice(-2)") == [["direct", False], ["explicit", False]]
        assert len(page.evaluate("sentMessages")) == 2

        # A first genuine click reaches native, while a repeated click cannot
        # run the site's click handlers or start another native request.
        page.evaluate("window.holdDirect=true")
        page.locator("#other").click()
        page.locator("#other").click()
        assert len(page.evaluate("sentMessages")) == 3
        packet=page.evaluate("sentMessages.at(-1)")
        assert re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}",packet.pop("requestId"))
        assert packet == {"type":"ywd-inline-click", "links":["https://cdn.example.org/picture.png"]}
        assert page.evaluate("normalClicks.every(r=>r[0] !== 'other')")
        page.evaluate("holdDirect=false; releaseDirect()")
        page.locator("#other").click()
        assert len(page.evaluate("sentMessages")) == 3

        page.evaluate("window.bridgeOK=false")
        page.locator("#fallback").click()
        # A known failure may offer the browser, but must not start it automatically.
        direct_notice=page.locator("span[data-ywd-browser-review-bbgoclldighafaailfbnaobahnoagabm=direct]")
        expect(direct_notice).to_be_visible()
        assert page.evaluate("location.hostname") == "127.0.0.1"
        assert page.evaluate("normalClicks.every(r=>r[0] !== 'fallback')")
        assert direct_notice.bounding_box()["width"] > 170
        page.keyboard.press("Escape")
        expect(direct_notice).to_be_hidden()
        page.evaluate("window.bridgeReason='unconfirmed'")
        page.locator("#unknown").click()
        expect(direct_notice).to_be_visible()
        unknown_box=direct_notice.bounding_box()
        assert unknown_box["width"] > 200
        count=page.evaluate("sentMessages.length")
        page.locator("#unknown").click()
        assert page.evaluate("sentMessages.length")==count
        assert page.evaluate("normalClicks.every(r=>r[0] !== 'unknown')")
        page.keyboard.press("Escape")
        expect(direct_notice).to_be_hidden()
        page.evaluate("window.bridgeOK=true")
        assert page.evaluate(SCRIPT) is True  # duplicate injection is harmless
        page.evaluate("globalThis.__ywdSelectionBubble.abort(); delete globalThis.__ywdSelectionBubble")
        expect(bubble).to_have_count(0)
        page.locator("#direct").click()
        assert page.evaluate("normalClicks.at(-1)") == ["direct", False]
        # A failed batch gets explicit same-page instructions and Retry, with
        # no new browser tab, navigation, or automatic re-send.
        page.evaluate("window.bridgeOK=false; getSelection().removeAllRanges()")
        assert page.evaluate(SCRIPT) is True
        drag(page, "#direct", "#other")
        expect(bubble).to_be_visible()
        rect=bubble.bounding_box()
        count=page.evaluate("sentMessages.length")
        page.mouse.click(rect["x"]+13,rect["y"]+rect["height"]/2)
        expect(bubble).to_be_visible()
        page.wait_for_function("""testShadows.at(-1).querySelector('p[role=status]')
            ?.textContent.includes('Open You Want Download')""")
        assert page.evaluate("testShadows.at(-1).querySelector('button .count').textContent")=="2"
        assert page.evaluate("testShadows.at(-1).querySelector('button').getAttribute('aria-label')")=="Retry download review"
        assert page.evaluate("sentMessages.length")==count+1
        assert len(page.context.pages)==1
        page.evaluate("window.bridgeOK=true")
        rect=bubble.bounding_box()
        page.mouse.click(rect["x"]+13,rect["y"]+15)
        expect(bubble).to_be_hidden()
        assert page.evaluate("sentMessages.length")==count+2
        # Simulate the extension's persistent toolbar checkbox state in the
        # fixture, not a page message. A disabled popup must not submit links.
        page.evaluate("""() => {
          getSelection().removeAllRanges();
          globalThis.__ywdSelectionBubble.abort();
          delete globalThis.__ywdSelectionBubble;
          window.popupSetting=false;
          window.chrome.storage={
            local:{get:async()=>({'ywd-selection-popup':popupSetting})},
            onChanged:{addListener:fn=>{window.popupChanged=fn;},removeListener:()=>{}}
          };
        }""")
        assert page.evaluate(SCRIPT) is True
        drag(page, "#direct")
        expect(bubble).to_have_count(0)
        page.evaluate("""() => {
          popupSetting=true;
          popupChanged({'ywd-selection-popup':{newValue:true}},'local');
          getSelection().removeAllRanges();
        }""")
        drag(page, "#direct")
        expect(bubble).to_be_visible()
        page.evaluate("popupChanged({'ywd-selection-popup':{newValue:false}},'local')")
        expect(bubble).to_be_hidden()
        assert page.evaluate("sentMessages.length")==count+2
        exercise_plain_links(page, port)
        exercise_one_popup(page, port)
        assert not errors, errors
        print("PASS: opt-in, real drag, public/private link separation, explicit click, multiple links, dismissal, eligible native clicks, ordinary navigation, no-tab failure and successful retry")


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            run(server.server_port)
        finally:
            server.shutdown()
