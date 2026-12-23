"""Exercise V2 queue navigation, draggable reorder, timeline, and actual Add URL DOM."""
import os
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from playwright.sync_api import expect, sync_playwright

root = Path(__file__).resolve().parents[1]
src = root / "frontend" / "dist"
fixture = (root / "tests" / "queues_ui_smoke.py").read_text().split('page.add_init_script(r"""', 1)[1].split('""")', 1)[0]
fixture += """
test.queues=[{id:'q',name:'Night transfers',concurrency:2},{id:'office',name:'Office assets — نسخهٔ فارسی و English — 週次バックアップ distribution queue with many sections',concurrency:1}];
test.queues.push(...Array.from({length:6},(_,i)=>({id:'extra-'+i,name:'Fixture queue '+i,concurrency:1})));
test.items.slice(0,3).forEach((item,i)=>Object.assign(item,{queueId:'q',queuePosition:i+1,queueHeld:true,status:'held'}));
let app=go.main.App;
app.InterfaceDesign=async()=>'v2';
app.ConfirmInterfaceDesignReady=async()=>{};
app.Clipboard=async()=> 'https://example.net/example.zip';
app.PreviewPastedLinks=async ()=> [{url:'https://example.net/example.zip',status:'valid'}];
app.SaveBatch=async data=>{test.calls.push(['batch',data]);return 'q'};
"""
class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def main():
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=src)) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as pw:
                br = pw.chromium.launch(headless=True, executable_path=os.environ.get("CHROMIUM_EXECUTABLE"), args=["--no-sandbox"])
                page = br.new_page(viewport={"width": 800, "height": 560})
                page.add_init_script(fixture)
                page.goto(f"http://127.0.0.1:{server.server_port}/")
                page.wait_for_function("window.openYwdQueuesInline")
                if not page.evaluate("Boolean(window.ywdDesignV2Queues)"):
                    page.evaluate("document.documentElement.dataset.interfaceDesign='v2'")
                    page.add_style_tag(url="design-v2-dialogs.css")
                    page.add_script_tag(url="design-v2-dialogs.js")
                page.locator("#open-named-queues").click()
                page.locator(".queue-overview-card-open").first.click()
                expect(page.locator("#queues-dialog[open]")).to_be_visible()
                assert not page.locator("#queues-dialog").evaluate("el=>el.matches(':modal')")
                expect(page.locator("#queue-selected-name")).to_have_text("Night transfers")
                assert page.locator("#queue-files-settings").evaluate("el=>![...el.childNodes].some(n=>n.nodeType===3&&n.textContent.trim()==='null')")
                expect(page.locator("#queue-schedule-panel .queue-limit-control")).to_have_count(1)
                page.locator("#queue-tab-schedule").click()
                page.locator("#queue-mode-repeat").check()
                page.locator("#queue-start-enabled").check()
                page.locator("#queue-end-enabled").check()
                page.get_by_role("textbox",name="Start time",exact=True).fill("23:00")
                page.get_by_role("textbox",name="End time",exact=True).fill("05:00")
                expect(page.locator(".queue-timeline-band:visible")).to_have_count(2)
                expect(page.locator(".queue-timeline-marker")).to_have_count(2)
                page.locator("#queue-tab-files").click()
                assert page.evaluate("""() => {
                    const source=document.querySelector('[data-queue-member=one]');
                    const target=document.querySelector('[data-queue-member=active]');
                    const dataTransfer=new DataTransfer();
                    source.dispatchEvent(new DragEvent('dragstart',{bubbles:true,dataTransfer}));
                    const opts={bubbles:true,cancelable:true,dataTransfer,clientY:Math.round(target.getBoundingClientRect().bottom-2)};
                    target.dispatchEvent(new DragEvent('dragover',opts));
                    const after=target.dataset.v2Drop==='after';
                    target.dispatchEvent(new DragEvent('drop',opts));
                    return after&&!target.dataset.v2Drop;
                }""")
                page.wait_for_function("() => test.calls.filter(x=>x[0]==='move').length===2", timeout=2500)
                page.locator("#queue-tab-schedule").click()
                page.set_viewport_size({"width":1440,"height":920})
                expect(page.locator("#queue-files-panel")).to_be_visible()
                expect(page.locator("#queue-schedule-panel")).to_be_visible()
                expect(page.locator("#queue-schedule-panel .queue-limit-control")).to_have_count(1)
                assert page.locator("#queue-files-settings").evaluate("el=>!el.textContent.trim()")
                expect(page.locator("#queue-list")).to_be_hidden()
                expect(page.locator("#queue-summary")).to_contain_text("3 total")
                name = "Office assets — نسخهٔ فارسی و English — 週次バックアップ distribution queue with many sections"
                page.locator(".v2-saved-queue").get_by_text(name, exact=True).click()
                prompt=page.locator('#v3-queue-leave-prompt')
                expect(prompt).to_be_visible()
                prompt.get_by_role('button',name='Discard').click()
                expect(page.locator("#queue-selected-name")).to_have_text(name)
                expect(page.locator("#queue-selected-name")).to_have_attribute("title", name)
                page.locator(".v2-saved-queue").get_by_text("Night transfers",exact=True).click()
                expect(page.locator("#queue-selected-name")).to_have_text("Night transfers")
                assert page.locator("#queue-files-panel").bounding_box()["x"] < page.locator("#queue-schedule-panel").bounding_box()["x"]
                assert page.locator("#queues-dialog").evaluate("el=>el.scrollWidth<=el.clientWidth+1")
                if directory := os.environ.get("YWD_V2_CAPTURE_DIR"):
                    Path(directory).mkdir(parents=True, exist_ok=True)
                    page.screenshot(path=str(Path(directory) / "v2-queues-1440.png"))
                page.set_viewport_size({"width":800,"height":560})
                expect(page.locator("#queue-files-panel")).to_be_hidden()
                expect(page.locator("#queue-list")).to_be_hidden()
                chooser = page.locator("#v3-queue-strip")
                expect(chooser).to_be_visible()
                chooser.get_by_role("tab", name="Fixture queue 0", exact=True).click()
                expect(page.locator("#queue-selected-name")).to_have_text("Fixture queue 0")
                chooser.get_by_role("tab", name="Night transfers", exact=False).click()
                expect(page.locator("#queue-selected-name")).to_have_text("Night transfers")

                captures = os.environ.get("YWD_V2_CAPTURE_DIR")
                if captures:
                    Path(captures).mkdir(parents=True, exist_ok=True)
                    page.screenshot(path=str(Path(captures) / "v2-queues-800.png"))
                page.evaluate("window.openPastedDownloads(false)")
                expect(page.locator("#add-dialog[open]")).to_be_visible()
                expect(page.locator("#paste-batch-mode")).to_be_visible()
                expect(page.locator(".v2-add-scroll #add-url")).to_be_visible()
                assert page.locator("#add-dialog .paste-footer").evaluate("el=>el.getBoundingClientRect().bottom<=innerHeight+1")
                assert page.locator("#add-dialog").evaluate("el=>el.scrollWidth<=el.clientWidth+1")
                if captures:
                    page.screenshot(path=str(Path(captures) / "v2-add-url-800.png"))
                page.locator('#add-dialog [data-paste-dismiss]').first.click()
                page.evaluate("""window.openPastedDownloads(false,'',[
                    {url:'https://downloads.example.net/linux/archive.zip',status:'valid'},
                    {url:'https://downloads.example.net/linux/manual.pdf',status:'valid'}
                ])""")
                expect(page.locator('#add-dialog.browser-batch[open]')).to_be_visible()
                expect(page.locator('.v2-paste-source').first).to_have_text('downloads.example.net')
                expect(page.locator('.v2-paste-size').first).to_have_text('Unknown')
                assert page.locator("#add-dialog").evaluate("el=>el.scrollWidth<=el.clientWidth+1")
                if captures:
                    page.screenshot(path=str(Path(captures) / "v2-browser-import-800.png"))
                page.locator('#add-dialog [data-paste-dismiss]').first.click()
                page.evaluate("""window.openPastedDownloads(false,'',Array.from({length:200},(_,i)=>
                    ({url:'https://downloads.example.net/linux/archive.part'+i+'.rar',status:'valid'})
                ))""")
                expect(page.locator('.v2-paste-group')).to_have_count(1)
                expect(page.locator('#paste-rows .paste-row')).to_have_count(200)
                page.locator('.v2-paste-group input').check()
                expect(page.locator('#paste-rows .paste-row input:checked')).to_have_count(200)
                page.get_by_role('button',name='Collapse multipart group').click()
                expect(page.locator('#paste-rows .paste-row:visible')).to_have_count(0)
                expect(page.locator('#paste-rows .paste-row input:checked')).to_have_count(200)
                page.get_by_role('button',name='Expand multipart group').click()
                page.locator('#paste-rows .paste-row input').first.uncheck()
                assert page.locator('.v2-paste-group input').evaluate('el=>el.indeterminate')
                br.close()
        finally:
            server.shutdown()

if __name__ == "__main__":
    main()
