"""Exercise the actual queue import popup with a Wails bridge fixture."""
from functools import partial
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
import re
import time
from threading import Thread

from playwright.sync_api import expect, sync_playwright
from queues_ui_smoke import QuietHandler


BRIDGE = r"""
const hooks={};
window.runtime={EventsOn:(name, fn)=>{hooks[name]=fn}};
window.fixture={calls:[], failure:false, queues:[
 {id:'later',name:'Later',concurrency:1},
 {id:'scheduled',name:'Tomorrow',concurrency:1,scheduledAt:'2040-01-01T10:00:00Z'}
], items:[
 {id:'active',fileName:'Active.zip',url:'https://files.example/active.zip',status:'downloading',downloaded:54,total:100},
 {id:'paused',fileName:'Paused.png',url:'https://files.example/paused.png',status:'paused'},
 {id:'completed',fileName:'Finished.zip',url:'https://files.example/complete.zip',status:'completed'},
 {id:'held',fileName:'Here.mp4',url:'https://files.example/here.mp4',status:'held',queueId:'later',queueHeld:true},
 {id:'blocked',fileName:'Scheduled.iso',url:'https://files.example/scheduled.iso',status:'held',queueId:'scheduled',queueHeld:true}
]};
const snapshot=()=>({version:'test',items:fixture.items,queues:fixture.queues,settings:{segments:4,concurrency:3,downloadDirectory:'/downloads'}});
fixture.emit=()=>hooks['downloads:changed']?.(snapshot());
window.go={main:{App:{
 State:async()=>snapshot(),
 WindowIsMaximised:async()=>false,
 AssignQueue:async arg=>{
   fixture.calls.push(['import',arg]);
   if(fixture.failure)throw new Error('Could not write saved queue');
   for(const job of fixture.items.filter(j=>arg.ids.includes(j.id))){
      if(job.status==='downloading'&&!arg.pauseActive)throw new Error('No consent to pause a running download.');
      job.status='held';job.queueId=arg.queueId;job.queueHeld=true;
   }
   fixture.emit();
   return arg.queueId;
 },
 StartQueue:async id=>{fixture.calls.push(['start',id]);return 2}
}}};
"""


def exercise(port):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, executable_path=os.environ.get("CHROMIUM_EXECUTABLE"), args=["--no-sandbox"])
        page = browser.new_page(viewport={"width":790,"height":500})
        page.set_default_timeout(7000)
        errors=[]
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.add_init_script(BRIDGE)
        page.goto(f"http://127.0.0.1:{port}/")
        page.get_by_role("button", name="Queues",exact=True).click()
        manager=page.get_by_role("dialog",name="Queues",exact=True)
        manager.get_by_role("tab",name="Files in the queue").click()
        launch=manager.get_by_role("button",name="Add downloads",exact=True)
        expect(launch.locator("svg use")).to_have_attribute("href","#i-plus")
        launch.press("Enter")
        popup=page.get_by_role("dialog",name="Import downloads")
        expect(popup).to_contain_text("Into “Later”")
        expect(popup).to_contain_text("keeps its partial data")
        expect(popup.get_by_role("checkbox",name="Finished.zip",exact=True)).to_have_count(0)
        for filename, reason in [
            ("Here.mp4","Already in this queue"),
            ("Scheduled.iso","Clear the source queue schedule first"),
        ]:
            check=popup.get_by_role("checkbox",name=filename,exact=True)
            expect(check).to_be_disabled()
            expect(check).to_have_accessible_description(re.compile(reason))
        active=popup.get_by_role("checkbox",name="Active.zip",exact=True)
        expect(active).to_be_enabled()
        find=popup.get_by_role("searchbox",name="Find downloads")
        select_visible=popup.get_by_role("checkbox",name="Select this page")
        expect(find).to_be_focused()
        assert find.evaluate("el=>parseFloat(getComputedStyle(el).paddingInlineStart)")>=32, "Magnifier overlaps the search text"
        search_field=find.bounding_box()
        magnifier=popup.locator(".queue-import-search svg").bounding_box()
        assert search_field["x"] < magnifier["x"] < magnifier["x"]+magnifier["width"] < search_field["x"]+32
        active.focus()
        expect(active.locator("..").locator("svg use")).to_have_attribute("href","#i-file-archives")
        confirm=popup.get_by_role("button",name="Import selected",exact=True)
        expect(confirm.locator("svg use")).to_have_attribute("href","#i-download")
        expect(confirm).to_be_disabled()
        active.press("Space")
        expect(active).to_be_checked()
        page.evaluate("fixture.items[0].downloaded += 1; fixture.emit()")
        expect(active).to_be_focused()
        expect(active).to_be_checked()
        page.keyboard.press("Escape")
        expect(popup).not_to_be_visible()
        expect(launch).to_be_focused()
        assert page.evaluate("fixture.calls") == []

        launch.click()
        expect(active).not_to_be_checked()
        expect(find).to_have_value("")
        find.fill("ZIP")
        expect(popup.get_by_role("checkbox",name="Paused.png",exact=True)).not_to_be_visible()
        select_visible.check()
        expect(active).to_be_checked()
        expect(popup.get_by_role("checkbox",name="Finished.zip",exact=True)).to_have_count(0)
        find.fill("no matches")
        expect(popup.get_by_text("No matching downloads.")).to_be_visible()
        expect(select_visible).to_be_disabled()
        expect(popup.get_by_text("1 selected",exact=True)).to_be_visible()
        find.fill("png")
        select_visible.check()
        expect(popup.get_by_text("2 selected",exact=True)).to_be_visible()
        find.clear()
        expect(select_visible).to_be_checked()
        page.evaluate("fixture.failure=true")
        confirm.click()
        expect(popup.get_by_role("status")).to_have_text("Could not write saved queue")
        expect(active).to_be_checked()
        expect(confirm).to_be_focused()
        assert page.evaluate("fixture.items[0].status")=="downloading"
        page.evaluate("fixture.failure=false")
        confirm.press("Enter")
        expect(popup).not_to_be_visible()
        expect(launch).to_be_focused()
        expect(manager.get_by_role("rowheader",name="Active.zip")).to_be_visible()
        expect(manager.get_by_role("rowheader",name="Paused.png")).to_be_visible()
        assert page.evaluate("fixture.calls.map(x=>x[0])")==["import","import"]
        assert page.evaluate("fixture.calls.at(-1)[1]")=={
            "ids":["active","paused"],"queueId":"later","queueName":"","concurrency":1,"pauseActive":True,
        }
        assert page.evaluate("fixture.items[0].downloaded")==55
        page.evaluate("""() => {
            fixture.items.push(...Array.from({length:501},(_,i)=>({
                id:'extra-'+i, fileName:'Extra-'+i+'.zip',status:'paused'
            })));
            fixture.emit();
        }""")
        launch.click()
        find.fill("extra-")
        listing=popup.get_by_role("list",name="Downloads in the app")
        for width, height in ((790,500),(480,390)):
            page.set_viewport_size({"width":width,"height":height})
            assert listing.evaluate("e=>e.scrollHeight>e.clientHeight && e.clientHeight>=55"), (width, height, listing.evaluate("e=>[e.clientHeight,e.scrollHeight,...[...e.closest('.dialog-content').children].map(a=>[a.className,a.getBoundingClientRect().height])]"))
            footer=confirm.bounding_box()
            assert 0<=(footer["y"]+footer["height"])<=height, footer
            listing.hover()
            page.mouse.wheel(0,2000)
            for _ in range(40):
                if listing.evaluate("e=>e.scrollTop")>0:
                    break
                time.sleep(.025)
            assert listing.evaluate("e=>e.scrollTop")>0
            assert confirm.bounding_box()==footer
            assert popup.evaluate("e=>e.scrollTop") == 0
            listing.evaluate("e=>e.scrollTop=0")
        expect(listing.locator("li")).to_have_count(50)
        find.fill("extra-500")
        last=popup.get_by_role("checkbox",name="Extra-500.zip",exact=True)
        last.check()
        expect(popup.get_by_text("1 selected",exact=True)).to_be_visible()
        before=listing.evaluate("e=>e.scrollTop")
        page.evaluate("fixture.items.find(j=>j.id==='extra-499').status='error'; fixture.emit()")
        assert abs(listing.evaluate("e=>e.scrollTop")-before)<2
        expect(last).to_be_checked()
        confirm.click()
        expect(popup).not_to_be_visible()
        assert page.evaluate("fixture.calls.at(-1)[1].ids")==["extra-500"]

        launch.click()
        find.fill("extra-")
        prev=popup.get_by_role("button",name="Previous page")
        next_page=popup.get_by_role("button",name="Next page")
        expect(prev).to_be_disabled()
        for i in range(4):
            select_visible.check()
            expect(popup.get_by_text(f"{50*(i+1)} selected",exact=True)).to_be_visible()
            next_page.click()
        select_visible.click()
        expect(popup.get_by_text("200 selected",exact=True)).to_be_visible()
        expect(select_visible).not_to_be_checked()
        prev.click()
        expect(select_visible).to_be_checked()
        next_page.click()
        expect(popup.get_by_role("status")).to_have_text("Select up to 200 downloads at a time.")
        popup.get_by_role("button",name="Clear selection").click()
        expect(popup.get_by_text("0 selected",exact=True)).to_be_visible()
        expect(confirm).to_be_disabled()
        expect(find).to_be_focused()
        popup.get_by_role("button",name="Close import").click()
        expect(popup).not_to_be_visible()
        page.evaluate("fixture.items = [{id:'only-done',fileName:'Done.zip',status:'completed'}];fixture.emit()")
        launch.click()
        expect(popup.get_by_text("No unfinished downloads to add.")).to_be_visible()
        expect(confirm).to_be_disabled()
        expect(popup.get_by_role("checkbox",name="Done.zip",exact=True)).to_have_count(0)
        page.keyboard.press("Escape")
        assert not errors,errors
        print("PASS queue import popup: 501 scrollable entries, pinned import, stable status updates, exact last row import, search, cap, no start")
        browser.close()


def test_history(port):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, executable_path=os.environ.get("CHROMIUM_EXECUTABLE"), args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": 790, "height": 500})
        page.set_default_timeout(12000)
        issues = []
        page.on("pageerror", lambda exc: issues.append(str(exc)))
        page.add_init_script(BRIDGE + """
        fixture.items = Array.from({length:20000},(_,i)=>({
          id:'large-'+i, fileName:'Clip-'+String(i).padStart(5,'0')+'.zip',
          url:'https://files.example/'+i+'.zip',status:'paused',total:100,downloaded:0
        }));
        """)
        page.goto(f"http://127.0.0.1:{port}/")
        grid = page.get_by_role("grid", name="Downloads")
        expect(grid).to_have_attribute("aria-rowcount", "20001")
        listing = page.locator("#download-list")
        rows = listing.locator(".download-row")
        assert 1 < rows.count() < 45, rows.count()
        expect(rows.first).to_have_attribute("aria-rowindex", "2")
        rows.first.focus()
        rows.first.press("Space")
        rows.first.press("Shift+End")
        last = listing.locator(".download-row").filter(has_text="Clip-19999.zip")
        expect(last).to_have_attribute("aria-rowindex", "20001")
        expect(last).to_be_focused()
        expect(last).to_have_attribute("aria-selected", "true")
        expect(page.locator("#selection-count")).to_have_text("20000 selected")
        assert rows.count() < 45
        assert listing.evaluate("e=>Math.abs(e.scrollHeight-e.scrollTop-e.clientHeight)<3")
        last.press("ArrowUp")
        expect(listing.locator("[data-list-index='19998']")).to_be_focused()

        # A progress update for an unmounted row does not recreate visible elements.
        listing.locator("[data-list-index='19998']").evaluate("e=>{window.endRow=e}")
        page.evaluate("fixture.items[0].downloaded=53;fixture.emit()")
        assert page.evaluate("window.endRow.isConnected")
        expect(listing.locator("[data-list-index='19998']")).to_be_focused()

        listing.evaluate("e=>e.scrollTop=500000")
        expect(rows.first).not_to_have_attribute("aria-rowindex", "2")
        expect(last).to_have_count(0)
        assert rows.count() < 45
        page.locator("#search").fill("clip-19999")
        expect(rows).to_have_count(1)
        expect(rows.first).to_contain_text("Clip-19999.zip")
        expect(rows.first).to_have_attribute("aria-selected", "true")
        page.locator("#search").clear()
        expect(grid).to_have_attribute("aria-rowcount", "20001")
        expect(rows.first).to_have_attribute("aria-rowindex", "2")
        assert not issues, issues
        browser.close()
        print("PASS 20,000 downloads: bounded rows, scroll, keyboard range, end rows, progress and search")


if __name__=="__main__":
    directory=Path(__file__).resolve().parents[1]/"frontend"/"dist"
    with ThreadingHTTPServer(("127.0.0.1",0),partial(QuietHandler,directory=directory)) as server:
        Thread(target=server.serve_forever,daemon=True).start()
        try:
            exercise(server.server_port)
            test_history(server.server_port)
        finally:
            server.shutdown()
