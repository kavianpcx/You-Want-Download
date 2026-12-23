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
          window.test = {calls:[], queues:[], items:[
            {id:'one',fileName:'One.zip',url:'https://example.net/one.zip',status:'paused'},
            {id:'two',fileName:'Two.zip',url:'https://example.net/two.zip',status:'downloading',downloaded:2048},
            {id:'active',fileName:'Active.zip',url:'https://example.net/active.zip',status:'downloading'},
            {id:'complete',fileName:'Complete.zip',url:'https://example.net/complete.zip',status:'completed'}
          ], inbox:[]};
          window.go = {main:{App:{
            State:async()=>({version:'test',settings:{segments:4,downloadDirectory:'/downloads'},items:test.items,queues:test.queues}),
            WindowIsMaximised:async()=>false,
            TakeBrowserLinks:async()=>test.inbox.splice(0,200),
            CreateQueue:async (name,concurrency)=>{
              test.calls.push(['create',name,concurrency]);
              if(test.queues.some(q=>q.name.toLowerCase()===name.toLowerCase()))throw new Error('Queue name already exists');
              const id='created'+test.calls.length;
              test.queues.push({id,name,concurrency});
              return id;
            },
            AssignQueue:async data=>{
              test.calls.push(['assign',data]);
              if(!data.pauseActive && test.items.some(j=>data.ids.includes(j.id)&&j.status==='downloading'))throw new Error('Pause consent required');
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
              test.calls.push(['stop',id]);const q=test.queues.find(q=>q.id===id);q.scheduledAt='';q.stopAt='';delete q.weeklySchedule;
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
            RenameQueue:async (id,name)=>{
              test.calls.push(['rename',id,name]);test.queues.find(q=>q.id===id).name=name;
            },
            DeleteQueue:async id=>{
              test.calls.push(['delete',id]);test.queues=test.queues.filter(q=>q.id!==id);
              for(const j of test.items.filter(j=>j.queueId===id)){delete j.queueId;j.queueHeld=false;j.status='paused'}
            },
            ScheduleQueueWindow:async (id,when,stop)=>{
              test.calls.push(['window',id,when,stop]);const q=test.queues.find(q=>q.id===id);
              q.scheduledAt=when;q.stopAt=stop;delete q.weeklySchedule;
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
        manager = page.get_by_role("dialog", name="Queues")
        open_queues = page.get_by_role("button", name="Queues", exact=True)
        page.evaluate("window.openYwdQueues()")
        expect(manager.get_by_role("tab", name="Schedule")).not_to_be_visible()
        expect(manager.get_by_role("button", name="Start selected queue")).not_to_be_visible()
        expect(manager.get_by_role("heading", name="No queues yet")).to_be_visible()
        expect(manager.get_by_text("Group downloads to start them together or on a schedule.")).to_be_visible()
        compact_box=manager.bounding_box()
        assert compact_box["width"]<=416 and compact_box["height"]<200, compact_box
        expect(manager.get_by_role("button", name="New queue")).to_be_focused()
        manager.get_by_role("button", name="New queue").click()
        create = manager.locator("#queue-create-form")
        expect(create.get_by_role("textbox", name="Queue name")).to_be_focused()
        expect(create.get_by_role("combobox")).to_have_count(0)
        create.get_by_role("button", name="Cancel").click()
        expect(create).not_to_be_visible()
        expect(manager.get_by_role("button", name="New queue")).to_be_focused()
        manager.get_by_role("button", name="Close queues").click()

        # Real row context menu: when there are zero queues, create and assign in one operation.
        grid = page.get_by_role("grid", name="Downloads")
        grid.get_by_role("row", name="One.zip", exact=False).click(button="right")
        page.get_by_role("menuitem", name="Add to queue…").click()
        assignment = page.get_by_role("dialog", name="Add to queue")
        parent_menu=page.locator('#download-context')
        expect(parent_menu).to_be_visible()
        parent_box, child_box=parent_menu.bounding_box(), assignment.bounding_box()
        assert child_box["x"]>=parent_box["x"]+parent_box["width"]
        assert child_box["width"]<=214
        arrow=parent_menu.locator("button[aria-expanded=true]").bounding_box()
        assert abs(child_box["y"]+24-arrow["y"]-arrow["height"]/2)<3
        assignment.get_by_role("button", name="Create queue").click()
        name=assignment.get_by_role("textbox", name="Queue name")
        expect(name).to_be_focused()
        assert name.evaluate("(el)=>getComputedStyle(el).appearance")=="none"
        name.fill("Work files")
        name.press("Enter")
        expect(assignment).not_to_be_visible()
        assert page.evaluate("test.calls.at(-1)") == [
            "assign",{"ids":["one"],"queueId":"","queueName":"Work files","concurrency":1,"pauseActive":True}
        ]
        page.set_viewport_size({"width":590,"height":520})
        grid.get_by_role("row", name="Two.zip", exact=False).click(button="right")
        running_add=page.get_by_role("menuitem",name="Add to queue…")
        expect(running_add).to_be_enabled()
        running_add.press("ArrowRight")
        expect(parent_menu).to_be_visible()
        parent_box, child_box=parent_menu.bounding_box(), assignment.bounding_box()
        assert child_box["x"]>=parent_box["x"]+parent_box["width"]
        assert child_box["x"]+child_box["width"]<=590
        page.set_viewport_size({"width":790,"height":500})
        expect(assignment.get_by_text("Active downloads pause; progress stays.")).to_be_visible()
        expect(assignment.get_by_role("button", name="Create queue")).not_to_be_visible()
        assignment.get_by_role("button", name="Work files").click()
        expect(assignment).not_to_be_visible()
        assert page.evaluate("test.calls.at(-1)") == [
            "assign",{"ids":["two"],"queueId":"q2","queueName":"","concurrency":1,"pauseActive":True}
        ]

        assert page.evaluate("test.items.find(j=>j.id==='two').downloaded")==2048
        expect(parent_menu).not_to_be_visible()
        page.evaluate("window.openYwdQueues()")
        expect(manager.get_by_text("2 held · 2 total")).to_be_visible()
        edit = manager.get_by_role("button", name="Rename queue: Work files")
        expect(edit.locator("svg use")).to_have_attribute("href","#i-queue-edit")
        edit.click()
        create.get_by_role("textbox", name="Queue name").fill("Work renamed")
        create.get_by_role("button", name="Rename", exact=True).click()
        expect(manager.get_by_role("heading", name="Work renamed")).to_be_visible()
        expect(manager.get_by_text("2 held · 2 total")).to_be_visible()
        start = manager.get_by_role("checkbox", name="Start downloads at")
        end = manager.get_by_role("checkbox", name="Stop downloads at")
        start.check()
        end.check()
        assert manager.locator("#queue-date").get_attribute("type") == "hidden"
        assert manager.locator("#queue-time").get_attribute("type") == "hidden"
        manager.locator("#queue-calendar-toggle").click()
        calendar = manager.get_by_role("group", name="Calendar")
        expect(calendar).to_be_visible()
        manager.get_by_role("button", name="Next month").click()
        calendar.locator("#queue-calendar-days button").first.click()
        expect(calendar).not_to_be_visible()
        date = manager.locator("#queue-date").input_value()

        def clock(label, hour, minute):
            for unit,value in [("hour",hour),("minute",minute)]:
                manager.get_by_role("combobox", name=f"{label} {unit}", exact=True).click()
                manager.get_by_role("option", name=value, exact=True).click()

        clock("Start","23","15")
        clock("End","02","30")
        timeline = manager.locator("#queue-timeline")
        expect(timeline.locator(".queue-timeline-band:visible")).to_have_count(2)
        expect(timeline.locator('[data-queue-event="start"] bdi')).to_have_text("23:15")
        expect(timeline.locator('[data-queue-event="stop"] bdi')).to_have_text("02:30")
        expect(timeline.locator("#queue-timeline-next")).to_be_visible()
        assert timeline.locator(".queue-timeline-scale").evaluate("el=>getComputedStyle(el).direction") == "ltr"
        manager.get_by_role("button", name="Save schedule").click()
        expect(manager.get_by_text("Schedule saved.")).to_be_visible()
        assert page.evaluate("test.calls.at(-1)") == [
            "window","q2",
            page.evaluate("(date)=>new Date(date+'T23:15').toISOString()",date),
            page.evaluate("(date)=>{const d=new Date(date+'T02:30');d.setDate(d.getDate()+1);return d.toISOString()}",date)
        ]
        manager.get_by_role("button", name="Clear schedule").click()
        page.locator('#queue-clear-prompt').get_by_role('button',name='Clear schedule').click()
        expect(manager.get_by_text("No schedule set.")).to_be_visible()
        end.check()
        manager.get_by_role("radio", name="Repeat on selected days").check()
        for day in ("Monday","Friday"):
            manager.get_by_role("checkbox", name=day).check()
        clock("End","20","45")
        expect(timeline.locator(".queue-timeline-band:visible")).to_have_count(0)
        expect(timeline.locator(".queue-timeline-marker:visible")).to_have_count(1)
        expect(timeline.locator('[data-queue-event="stop"] bdi')).to_have_text("20:45")
        manager.get_by_role("button", name="Save schedule").click()
        expect(manager.get_by_text("Weekly schedule saved.")).to_be_visible()
        assert page.evaluate("test.calls.at(-1)") == [
            "weekly","q2",{"localTime":"","endLocalTime":"20:45","weekdays":[1,5],"timeZone":"Asia/Tehran"}
        ]
        manager.get_by_role("button", name="Clear schedule").click()
        page.locator('#queue-clear-prompt').get_by_role('button',name='Clear schedule').click()
        retry = manager.get_by_role("checkbox", name="Retry temporary failures automatically")
        expect(retry).not_to_be_visible()
        manager.locator("#queue-advanced > summary").click()
        expect(retry).to_be_visible()
        retries = manager.get_by_role("spinbutton", name="Retries per file")
        save_retry = manager.get_by_role("button", name="Save retry settings")
        expect(retries).not_to_be_visible()
        retry.check()
        retries.fill("3")
        save_retry.click()
        expect(manager.get_by_text("Automatic retry enabled: up to 3 per file.")).to_be_visible()
        retry.uncheck()
        save_retry.click()
        expect(manager.get_by_text("Automatic retry disabled.")).to_be_visible()
        manager.get_by_role("tab", name="Files in the queue").click()
        table = manager.get_by_role("table", name="Downloads in selected queue")
        for heading in ["File name","Size","Status","Actions"]:
            expect(table.get_by_role("columnheader",name=heading)).to_be_visible()
        expect(table.get_by_role("columnheader",name="Time left")).not_to_be_visible()
        # A known-size live job should restore the ETA column, not remount rows.
        page.evaluate("""() => {let item=test.items.find(i=>i.fileName==='Two.zip');item._original={...item};Object.assign(item,{status:'downloading',queueHeld:false,total:1000,downloaded:100,speed:100});window.syncNamedQueueState({queues:test.queues,items:test.items})}""")
        expect(table.get_by_role("columnheader",name="Time left")).to_be_visible()
        expect(table.get_by_role("cell",name="9 s")).to_be_visible()
        page.evaluate("""() => {let item=test.items.find(i=>i.fileName==='Two.zip');const original=item._original;for(const k of Object.keys(item))delete item[k];Object.assign(item,original);window.syncNamedQueueState({queues:test.queues,items:test.items})}""")
        expect(table.get_by_role("columnheader",name="Time left")).not_to_be_visible()
        expect(manager.get_by_role("button",name="Add links",exact=True)).to_have_count(0)
        manager.get_by_role("button", name="Add downloads", exact=True).click()
        import_dialog=page.get_by_role("dialog",name="Import downloads")
        expect(import_dialog.get_by_role("checkbox",name="Active.zip",exact=False)).to_be_enabled()
        expect(import_dialog.get_by_role("checkbox",name="Complete.zip",exact=False)).to_have_count(0)
        page.evaluate("test.items.push({id:'extra',fileName:'Available.zip',status:'paused'});window.syncNamedQueueState({queues:test.queues,items:test.items})")
        import_dialog.get_by_role("checkbox", name="Available.zip", exact=False).check()
        import_dialog.get_by_role("button", name="Import selected").click()
        expect(import_dialog).not_to_be_visible()
        expect(table.get_by_role("rowheader",name="Available.zip")).to_be_visible()
        move_down = table.locator("tbody tr").first.locator("button[data-move='1']").last
        move_down.press("Enter")
        expect(manager.get_by_text("Queue order saved.",exact=False)).to_be_visible()
        assert page.evaluate("test.calls.at(-1)[0]") == "move"
        if os.environ.get("QUEUE_UI_SCREENSHOT"):
            manager.screenshot(path=os.environ["QUEUE_UI_SCREENSHOT"], animations="disabled")
        delete = manager.get_by_role("button", name="Delete queue: Work renamed")
        expect(delete.locator("svg use")).to_have_attribute("href","#i-queue-trash")
        delete.click()
        page.get_by_role("dialog", name="Delete queue?").get_by_role("button",name="Cancel").click()
        expect(table.get_by_role("rowheader",name="Available.zip")).to_be_visible()
        delete.click()
        page.get_by_role("dialog", name="Delete queue?").get_by_role("button",name="Delete queue").click()
        expect(manager.get_by_role("tab", name="Schedule")).not_to_be_visible()
        expect(manager.get_by_role("button", name="New queue")).to_be_focused()
        assert page.evaluate("test.items.find(j=>j.id==='one').status") == "paused"

        manager.get_by_role("button",name="New queue").click()
        create.get_by_role("textbox",name="Queue name").fill("Later")
        create.get_by_role("button", name="Create", exact=True).click()
        expect(manager.get_by_role("heading",name="Later")).to_be_visible()
        assert page.evaluate("test.calls.at(-1)") == ["create","Later",1]
        expect(manager.get_by_role("button",name="Start selected queue")).to_be_disabled()

        # Each sidebar row owns its controls, including when another queue is selected.
        manager.get_by_role("button",name="New queue").click()
        create.get_by_role("textbox",name="Queue name").fill("Second")
        create.get_by_role("button",name="Create",exact=True).click()
        expect(manager.get_by_role("heading",name="Second")).to_be_visible()
        sidebar=manager.get_by_role("complementary",name="Saved queues")
        inactive=sidebar.get_by_role("button",name="Rename queue: Later")
        expect(inactive).to_be_visible()
        inactive.click()
        expect(create.get_by_role("textbox",name="Queue name")).to_have_value("Later")
        expect(manager.get_by_role("heading",name="Later")).to_be_visible()
        create.get_by_role("button",name="Cancel").click()
        expect(inactive).to_be_focused()
        sidebar.get_by_role("button",name="Later",exact=True).press("ArrowDown")
        expect(sidebar.get_by_role("button",name="Second",exact=True)).to_be_focused()
        expect(manager.get_by_role("heading",name="Second")).to_be_visible()

        assert not errors, errors
        browser.close()
        print("PASS: zero state, context assignment, rename/delete, date and time pickers, retries, imports and ordering")


if __name__ == "__main__":
    main()
