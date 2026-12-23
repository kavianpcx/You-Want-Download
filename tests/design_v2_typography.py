"""Geometry and computed-type checks using the application assets and a local bridge."""
from functools import partial
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright
from design_v2_dialogs import fixture as QUEUE_BRIDGE
from everyday_ui_smoke import BRIDGE, QuietHandler

dist = Path(__file__).resolve().parents[1] / "frontend" / "dist"


def preflight(page, url, bridge):
    page.add_init_script(bridge)
    page.goto(url)
    page.evaluate("window.ywdStartupReady")
    expect(page.locator("html")).to_have_attribute("data-interface-design", "v2")


def style(page, selector):
    return page.locator(selector).first.evaluate("""node => {
        const s=getComputedStyle(node); return [parseFloat(s.fontSize), Number(s.fontWeight), parseFloat(s.lineHeight)];
    }""")


def geometry(page, selector, width):
    assert page.locator(selector).first.evaluate(
        "node=>node.scrollWidth<=node.clientWidth+1"), (selector, width)


def main():
    with ThreadingHTTPServer(('127.0.0.1', 0), partial(QuietHandler, directory=dist)) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        url=f"http://127.0.0.1:{server.server_port}/?existing"
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True, executable_path=os.environ.get("CHROMIUM_EXECUTABLE"), args=["--no-sandbox"])
            downloads=browser.new_page(viewport={"width":1440,"height":900})
            preflight(downloads, url, BRIDGE+"""
                go.main.App.InterfaceDesign=async()=>'v2';
                go.main.App.ConfirmInterfaceDesignReady=async()=>{};
                fixture.jobs.push({id:'type-preview',fileName:'Content notes and documentation with a long sample name.pdf',
                   url:'https://downloads.example.net/docs.pdf',status:'paused',total:400000,downloaded:100000});
            """)
            expect(downloads.locator('#download-list .v2-state-pill').first).to_be_visible()
            assert style(downloads, '#download-list [data-id="type-preview"] .file-text strong') == [14,400,18.9]
            assert style(downloads, '#download-list [data-id="type-preview"] .file-text small') == [12,400,16.2]
            assert style(downloads, '.v2-transfer-speed')[1] == 600
            downloads.locator('.v2-secondary-trigger').click()
            downloads.locator('.v2-filter[data-filter="error"]').click()
            expect(downloads.locator('.v2-row-error').first).to_be_visible()
            for width in (800,1024,1280,1440,1920):
                downloads.set_viewport_size({"width":width,"height":560 if width==800 else 900})
                geometry(downloads,"#download-list",width)
                assert downloads.locator("#download-list .download-row").first.evaluate("""r => {
                    const status=r.querySelector('.status-cell'), file=r.querySelector('.file-cell'), progress=r.querySelector('.v2-card-transfer');
                    const [rb,sb,fb,pb]=[r,status,file,progress].map(e=>e.getBoundingClientRect());
                    return rb.height===58 && sb.top>=rb.top && sb.bottom<=rb.bottom && fb.right<=sb.left && (getComputedStyle(progress).visibility==='hidden' || fb.bottom<=pb.top+1 || fb.right<=pb.left) && pb.right<=sb.left;
                }"""), width

            queues=browser.new_page(viewport={"width":1440,"height":900})
            preflight(queues,url,QUEUE_BRIDGE)
            queues.locator('#open-named-queues').click()
            queues.locator(".queue-overview-card-open").first.click()
            expect(queues.locator('#queues-dialog[open]')).to_be_visible()
            assert style(queues,'.scheduler-header h2') [0:2] == [28,600]
            assert style(queues,'.scheduler-choice label')[0:2] == [13,400]
            assert style(queues,'.queue-note')[0:2] == [12,400]
            for width in (800,1024,1280,1440,1920):
                queues.set_viewport_size({"width":width,"height":560 if width==800 else 900})
                geometry(queues,"#queues-dialog",width)
                geometry(queues,"#queue-schedule-panel",width)
                if width >= 1100:
                    assert queues.locator("#queue-jobs .queue-file-name").first.evaluate("""r=>{
                        const glyph=r.querySelector(':scope > .v2-queue-file-icon').getBoundingClientRect();
                        const title=r.querySelector('.v2-queue-member-label').getBoundingClientRect();
                        return glyph.right<=title.left && glyph.top<title.bottom && title.top<glyph.bottom;
                    }"""), width
                for selector in ('#queue-start-fields .scheduler-window-row','#queue-end-fields .scheduler-window-row'):
                    assert queues.locator(selector).first.evaluate("""r=>{
                        const [a,b]=Array.from(r.children).map(e=>e.getBoundingClientRect());
                        return a.right<=b.left || b.right<=a.left || a.bottom<=b.top || b.bottom<=a.top;
                    }"""), (selector, width)
            browser.close()
        server.shutdown()
    print("PASS: Download and Queue typography, stable row bounds, and 800–1920px layout geometry.")


if __name__ == "__main__":
    main()
