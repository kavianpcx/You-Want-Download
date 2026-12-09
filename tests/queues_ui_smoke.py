"""Chromium interaction test for the production batch/queue UI with a mocked Wails bridge."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def main():
    directory = Path(__file__).resolve().parents[1] / "frontend" / "dist"
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=directory)) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            run(server.server_port)
        finally:
            server.shutdown()


def run(port):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            headless=True, executable_path=os.environ.get("CHROMIUM_EXECUTABLE"), args=["--no-sandbox"]
        )
        page = browser.new_page(viewport={"width": 790, "height": 500}, timezone_id="Asia/Tehran")
        page.set_default_timeout(7000)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.add_init_script(r"""
          window.test = {calls:[], queues:[], items:[], inbox:[]};
          window.go = {main:{App:{
            State:async()=>({version:'test',settings:{segments:4,downloadDirectory:'/downloads'},items:test.items,queues:test.queues}),
            WindowIsMaximised:async()=>false,
            TakeBrowserLinks:async()=>test.inbox.splice(0,200),
            ReviewBatch:async urls=>urls.map((url,i)=>({url,error:!url.startsWith('https://')?'Invalid HTTP(S) link':urls.indexOf(url)<i?'Duplicate link':''})),
            ChooseDirectory:async()=>'/selected folder',
            SaveBatch:async data=>{
              test.calls.push(['save',data]);
              const id=data.queueId||'q';
              if(!data.queueId)test.queues.push({id,name:data.queueName});
              test.items.push(...data.urls.map((url,i)=>({id:String(i),queueId:id,queueHeld:true,fileName:url.split('/').at(-1),status:'queued'})));
              return id;
            },
            CreateQueue:async (name,concurrency)=>{
              test.calls.push(['create',name,concurrency]);
              if(test.queues.some(q=>q.name.toLowerCase()===name.toLowerCase()))throw new Error('Queue name already exists');
              const id='created'+test.queues.length;
              test.queues.push({id,name,concurrency});
              return id;
            },
            AssignQueue:async data=>{
              test.calls.push(['assign',data]);
              const id=data.queueId||'q2';
              if(!data.queueId)test.queues.push({id,name:data.queueName,concurrency:data.concurrency});
              test.items.filter(j=>data.ids.includes(j.id)).forEach(j=>{
                j.queueId=id;j.queueHeld=true;j.status='held';
              });
              return id;
            },
            MoveQueueJob:async (queue,id,delta)=>{
              test.calls.push(['move',queue,id,delta]);
              const ordered=test.items.filter(j=>j.queueId===queue).reverse().sort((a,b)=>(a.queuePosition||0)-(b.queuePosition||0));
              const i=ordered.findIndex(j=>j.id===id);
              [ordered[i],ordered[i+delta]]=[ordered[i+delta],ordered[i]];
              ordered.forEach((j,i)=>j.queuePosition=i+1);
            },
            SetQueueConcurrency:async (id,count)=>{
              test.calls.push(['limit',id,count]);
              test.queues.find(q=>q.id===id).concurrency=count;
            },
            StopQueue:async id=>{
              test.calls.push(['stop',id]);test.queues.find(q=>q.id===id).scheduledAt='';
              const jobs=test.items.filter(j=>j.queueId===id&&!j.queueHeld);
              jobs.forEach(j=>{j.queueHeld=true;j.status='held'});return jobs.length;
            },
            RemoveFromQueue:async ids=>{
              test.calls.push(['remove-queue',ids]);
              for(const j of test.items.filter(j=>ids.includes(j.id))){
                delete j.queueId;j.queueHeld=false;j.status='paused';
              }
            },
            SetQueueRetryLimit:async (id,count)=>{
              test.calls.push(['retry-limit',id,count]);
              test.queues.find(q=>q.id===id).retryLimit=count;
            },
            ScheduleQueue:async (id,when)=>{
              test.calls.push(['schedule',id,when]);const q=test.queues.find(q=>q.id===id);
              q.scheduledAt=when;delete q.weeklySchedule;
            },
            ScheduleQueueWeekly:async (id,policy)=>{
              test.calls.push(['weekly',id,policy]);const q=test.queues.find(q=>q.id===id);
              q.weeklySchedule={...policy,nextAt:'2035-02-02T19:00:00Z'};delete q.scheduledAt;
            },
            StartQueue:async id=>{
              test.calls.push(['start',id]);
              const jobs=test.items.filter(j=>j.queueId===id&&j.queueHeld);
              jobs.forEach(j=>{j.queueHeld=false;j.status='queued'});test.queues.find(q=>q.id===id).scheduledAt='';
              return jobs.length;
            }
          }}};
        """)
        page.goto(f"http://127.0.0.1:{port}/")
        page.get_by_role("button", name="Save to queue").click()
        dialog = page.get_by_role("dialog", name="Add multiple links")
        dialog.locator("#batch-input").fill(
            "https://example.net/one.zip\nfile:///ignored\nhttps://example.net/two.zip\nhttps://example.net/one.zip"
        )
        dialog.get_by_role("button", name="Review links").click()
        expect(dialog.get_by_text("0 selected · 2 invalid or duplicate")).to_be_visible()
        expect(dialog.get_by_role("button", name="Save selected links")).to_be_disabled()
        expect(dialog.get_by_role("checkbox", name="file:///ignored")).to_be_disabled()
        expect(dialog.locator("#batch-rows li").last.get_by_role("checkbox")).to_be_disabled()
        dialog.locator("#batch-filter").fill("two.zip")
        dialog.get_by_role("checkbox", name="Check all visible valid links").press("Space")
        expect(dialog.get_by_text("1 selected · 2 invalid or duplicate")).to_be_visible()
        expect(dialog.get_by_role("checkbox", name="https://example.net/one.zip")).not_to_be_visible()
        dialog.locator("#batch-filter").fill("")
        expect(dialog.locator("#batch-rows li").first.get_by_role("checkbox")).not_to_be_checked()
        expect(dialog.get_by_role("checkbox", name="https://example.net/two.zip")).to_be_checked()
        dialog.get_by_role("button", name="Browse").click()
        expect(dialog.locator("#batch-folder")).to_have_value("/selected folder")
        dialog.get_by_label("New queue name").fill("Work files")
        assert page.evaluate("test.calls") == []
        dialog.get_by_role("button", name="Save selected links").click()
        manager = page.get_by_role("dialog", name="Queues")
        expect(manager.get_by_text("1 held · 1 total")).to_be_visible()
        assert page.evaluate("test.calls") == [
            ["save", {"urls": ["https://example.net/two.zip"], "directory": "/selected folder",
                      "queueId": "", "queueName": "Work files"}]
        ]
        expect(manager.get_by_role("tab", name="Files in the queue")).to_have_attribute("aria-selected","true")
        manager.get_by_role("tab", name="Files in the queue").press("ArrowLeft")
        expect(manager.get_by_role("tab", name="Schedule")).to_be_focused()
        expect(manager.get_by_text("Asia/Tehran")).to_be_visible()
        manager.locator("#queue-date").fill("2035-02-01")
        manager.get_by_role("button", name="Open calendar").click()
        expect(manager.get_by_role("group", name="Calendar")).to_be_visible()
        day = manager.get_by_role("button", name="Thursday, February 1, 2035")
        expect(day).to_be_focused()
        day.press("ArrowRight")
        expect(manager.get_by_role("button", name="Friday, February 2, 2035")).to_be_focused()
        page.keyboard.press("Escape")
        expect(manager.get_by_role("group", name="Calendar")).not_to_be_visible()
        expect(manager).to_be_visible()
        manager.locator("#queue-time").fill("22:30")
        manager.locator("#queue-date").fill("2035-02-30")
        manager.get_by_role("button", name="Save schedule").click()
        expect(manager.get_by_text("That local date or time does not exist.", exact=False)).to_be_visible()
        assert page.evaluate("test.calls.length") == 1
        manager.locator("#queue-date").fill("2035-02-01")
        manager.get_by_role("button", name="Save schedule").click()
        expect(manager.get_by_text("Scheduled once for", exact=False)).to_be_visible()
        assert page.evaluate("test.calls.at(-1)") == ["schedule", "q", "2035-02-01T19:00:00.000Z"]
        manager.get_by_role("button", name="Clear schedule").click()
        expect(manager.get_by_text("No start scheduled.")).to_be_visible()
        assert not page.evaluate("test.calls.some(x=>x[0]==='start')")
        start_queue = manager.get_by_role("button", name="Start selected queue")
        expect(start_queue.locator("svg use")).to_have_attribute("href","#i-play")
        start_queue.click()
        expect(start_queue.locator("svg use")).to_have_attribute("href","#i-play")
        expect(manager.get_by_text("0 held · 1 total")).to_be_visible()
        assert page.evaluate("test.calls.at(-1)") == ["start", "q"]

        # Native inbox polling leaves the request queued while a dialog is open.
        page.evaluate("test.inbox.push('https://example.net/browser.zip')")
        page.wait_for_timeout(1700)
        assert page.evaluate("test.inbox.length") == 1
        manager.get_by_role("button", name="Close queues").click()
        expect(dialog.get_by_role("checkbox", name="https://example.net/browser.zip")).to_be_visible()
        expect(dialog.get_by_role("checkbox", name="https://example.net/browser.zip")).not_to_be_checked()
        expect(dialog.get_by_role("button", name="Save selected links")).to_be_disabled()
        assert len(page.evaluate("test.calls")) == 4
        dialog.get_by_role("button", name="Close batch review").click()
        page.evaluate("test.items.push({id:'paused',fileName:'Paused.zip',url:'https://example.net/paused.zip',status:'paused'})")
        page.evaluate("window.openYwdQueueAssignment(['0','paused'])")
        assignment = page.get_by_role("dialog", name="Add downloads to queue")
        expect(assignment.get_by_text("Move 2 selected downloads", exact=False)).to_be_visible()
        assignment.get_by_label("New queue name").fill("Personal files")
        assignment.get_by_role("combobox", name="Simultaneous downloads").press("ArrowDown")
        expect(assignment.get_by_role("option",name="2 at a time")).to_be_visible()
        page.keyboard.press("ArrowDown")
        page.keyboard.press("Enter")
        assignment.get_by_role("button", name="Add to queue").click()
        expect(assignment).not_to_be_visible()
        assert page.evaluate("test.calls.at(-1)") == [
            "assign",{"ids":["0","paused"],"queueId":"","queueName":"Personal files","concurrency":2}
        ]
        page.locator("#open-named-queues").click()
        expect(manager.get_by_text("2 held · 2 total")).to_be_visible()
        manager.get_by_role("tab", name="Files in the queue").click()
        expect(manager.locator("#queue-limit")).to_have_value("2")
        limit = manager.get_by_role("spinbutton", name="Simultaneous downloads")
        manager.get_by_role("button", name="Increase simultaneous downloads").click()
        limit.press("ArrowUp")
        expect(limit).to_have_value("4")
        manager.get_by_role("button", name="Save limit").click()
        expect(manager.get_by_text("Saved.", exact=False)).to_be_visible()
        assert page.evaluate("test.calls.at(-1)") == ["limit","q2",4]
        table = manager.get_by_role("table", name="Downloads in selected queue")
        for heading in ["File name", "Size", "Status", "Time left"]:
            expect(table.get_by_role("columnheader", name=heading)).to_be_visible()
        expect(table.get_by_role("rowheader", name="two.zip")).to_be_visible()
        manager.get_by_role("button", name="Start selected queue").click()
        expect(manager.get_by_text("0 held · 2 total")).to_be_visible()
        assert page.evaluate("test.calls.at(-1)") == ["start","q2"]

        page.evaluate("""
          Object.assign(test.items.find(j=>j.fileName==='two.zip'),
            {status:'downloading',total:8388608,downloaded:2097152,speed:1048576});
          window.syncNamedQueueState({queues:test.queues,items:test.items});
        """)
        active_row = table.get_by_role("row", name="two.zip", exact=False)
        expect(active_row.get_by_role("cell", name="8.00 MB")).to_be_visible()
        expect(active_row.get_by_role("cell", name="Downloading · 25%")).to_be_visible()
        expect(active_row.get_by_role("cell", name="6 s")).to_be_visible()

        page.evaluate("""test.items.push(
            {id:'import1',fileName:'Available.zip',status:'paused'},
            {id:'active',fileName:'Active.zip',status:'downloading'},
            {id:'complete',fileName:'Complete.zip',status:'completed'}
        ); window.syncNamedQueueState({queues:test.queues,items:test.items})""")
        manager.get_by_role("button", name="Add existing downloads").press("Enter")
        pick = manager.get_by_role("checkbox", name="Available.zip", exact=False)
        expect(pick).to_be_focused()
        expect(manager.get_by_text("Active.zip")).not_to_be_visible()
        expect(manager.get_by_text("Complete.zip")).not_to_be_visible()
        pick.press("Space")
        manager.get_by_role("button", name="Add selected downloads").click()
        expect(manager.get_by_text("1 held · 3 total")).to_be_visible()
        assert page.evaluate("test.calls.at(-1)") == [
            "assign",{"ids":["import1"],"queueId":"q2","queueName":"","concurrency":1}
        ]
        lead = manager.locator("#queue-jobs tr").first
        old = lead.inner_text()
        move_down = lead.locator("button[data-move='1']").last
        move_down.press("Enter")
        expect(manager.get_by_text("Queue order saved.", exact=False)).to_be_visible()
        assert lead.inner_text() != old
        assert page.evaluate("test.calls.at(-1)[0]") == "move"

        manager.get_by_role("button", name="Stop queue").click()
        expect(manager.get_by_text("Partial data kept.", exact=False)).to_be_visible()
        expect(manager.get_by_role("button", name="Stop queue")).to_be_disabled()
        assert page.evaluate("test.calls.at(-1)") == ["stop","q2"]
        manager.get_by_role("button", name="Remove Available.zip from queue").click()
        expect(manager.get_by_text("Removed from this queue.",exact=False)).to_be_visible()
        expect(table.get_by_role("rowheader",name="Available.zip")).not_to_be_visible()
        assert page.evaluate("test.items.find(j=>j.id==='import1').status") == "paused"
        manager.get_by_role("button", name="Close queues").click()
        page.evaluate("test.queues=[]; test.items=[]")
        page.locator("#open-named-queues").click()
        expect(manager.get_by_text("Choose an existing queue or create a new one.")).to_be_visible()
        new_queue = manager.get_by_role("button", name="New queue")
        new_queue.press("Enter")
        create_form = manager.locator("#queue-create-form")
        queue_name = create_form.get_by_role("textbox", name="Queue name")
        expect(queue_name).to_be_focused()
        create_form.get_by_role("button", name="Cancel").click()
        expect(new_queue).to_be_focused()
        expect(create_form).not_to_be_visible()
        new_queue.click()
        queue_name.fill("  Later  ")
        limit_new=create_form.get_by_role("combobox", name="Download limit for new queue")
        limit_new.click()
        manager.get_by_role("option",name="2 at a time").click()
        create_form.get_by_role("button", name="Create queue").click()
        expect(manager.get_by_text("No downloads in this queue yet.")).to_be_visible()
        expect(manager.locator("#queue-select")).to_have_value("created0")
        expect(manager.locator("#queue-limit")).to_have_value("2")
        expect(manager.get_by_role("button", name="Start selected queue")).to_be_disabled()
        expect(manager.get_by_role("button", name="Add existing downloads")).to_be_enabled()
        assert page.evaluate("test.calls.at(-1)") == ["create", "Later", 2]
        new_queue.click()
        queue_name.fill("later")
        create_form.get_by_role("button", name="Create queue").click()
        expect(create_form.get_by_text("Queue name already exists")).to_be_visible()
        expect(queue_name).to_be_focused()
        expect(queue_name).to_have_value("later")
        assert page.evaluate("test.queues.length") == 1
        create_form.get_by_role("button", name="Cancel").click()
        manager.get_by_role("tab", name="Schedule").click()
        manager.get_by_role("radio", name="Repeat on selected days").check()
        expect(manager.locator("#queue-date")).not_to_be_visible()
        manager.get_by_role("checkbox", name="Monday").check()
        manager.get_by_role("checkbox", name="Friday").check()
        manager.locator("#queue-time").fill("20:45")
        manager.get_by_role("button", name="Save schedule").click()
        expect(manager.get_by_text("Weekly schedule saved.")).to_be_visible()
        assert page.evaluate("test.calls.at(-1)") == [
            "weekly", "created0", {"localTime":"20:45","weekdays":[1,5],"timeZone":"Asia/Tehran"}
        ]
        manager.get_by_role("button", name="Close queues").click()
        page.locator("#open-named-queues").click()
        expect(manager.get_by_text("Repeats Mon, Fri at 20:45", exact=False)).to_be_visible()
        expect(manager.get_by_role("checkbox", name="Monday")).to_be_checked()
        if os.environ.get("QUEUE_UI_SCREENSHOT"):
            manager.screenshot(path=os.environ["QUEUE_UI_SCREENSHOT"], animations="disabled")
        manager.get_by_role("button", name="Clear schedule").click()
        expect(manager.get_by_text("No start scheduled.")).to_be_visible()
        retry = manager.get_by_role("checkbox", name="Retry temporary failures automatically")
        retries = manager.get_by_role("spinbutton", name="Retries per file")
        save_retry = manager.get_by_role("button", name="Save retry settings")
        expect(retry).not_to_be_checked()
        expect(retries).to_be_disabled()
        retry.check()
        retries.fill("3")
        save_retry.click()
        expect(manager.get_by_text("Automatic retry enabled: up to 3 per file.")).to_be_visible()
        assert page.evaluate("test.calls.at(-1)") == ["retry-limit","created0",3]
        manager.get_by_role("button", name="Close queues").click()
        page.locator("#open-named-queues").click()
        expect(retry).to_be_checked()
        expect(retries).to_have_value("3")
        retry.uncheck()
        save_retry.click()
        expect(manager.get_by_text("Automatic retry disabled.")).to_be_visible()
        assert page.evaluate("test.calls.at(-1)") == ["retry-limit","created0",0]

        # Dynamic list refresh uses app-styled options, not native popup menus.
        manager.get_by_role("tab", name="Files in the queue").click()
        manager.get_by_role("button", name="Add links").click()
        dialog.locator("#batch-input").fill("https://example.net/test.zip")
        dialog.get_by_role("button",name="Review links").click()
        menu=dialog.get_by_role("combobox",name="Queue",exact=True)
        menu.click()
        expect(dialog.get_by_role("option",name="Later")).to_be_visible()
        page.evaluate("""test.queues.push({id:'extra',name:'Extra'});window.syncNamedQueueState({queues:test.queues,items:test.items})""")
        expect(menu).to_have_attribute("aria-expanded","false")
        menu.click()
        expect(dialog.get_by_role("option",name="Extra")).to_be_visible()
        page.keyboard.press("Escape")
        expect(menu).to_have_attribute("aria-expanded","false")
        expect(dialog).to_be_visible()

        assert not errors, errors
        browser.close()
        print("PASS: review/filter/keyboard, folder, explicit queue consent, timezone, and browser inbox")


if __name__ == "__main__":
    main()
