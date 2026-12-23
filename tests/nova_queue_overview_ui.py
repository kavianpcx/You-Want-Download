"""Live Chromium interactions through the production renderer with a disposable Wails fixture."""
from functools import partial
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread
from playwright.sync_api import expect, sync_playwright
from everyday_ui_smoke import QuietHandler

BASE = Path(__file__).resolve().parents[1] / "frontend" / "dist"


def queue_schedule_contrast(browser, url):
    """Measure production schedule-chip text in all six themes and both
    layouts, with checked and unchecked options visible together."""
    for mode in ("original", "v2"):
        for theme in ("classic", "cinema", "light", "cute", "matrix", "black"):
            page = browser.new_page(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
            page.add_init_script(f"""(() => {{
              localStorage.setItem("ywd.appearance.v1", JSON.stringify({{theme:"{theme}",language:"en"}}));
              window.go={{main:{{App:{{
                InterfaceDesign:async()=>"{mode}",ScheduleQueueWeekly:async()=>0,ScheduleQueueWindow:async()=>0,
                State:async()=>({{queues:[{{id:"q",name:"Scheduled transfers",concurrency:1}}],
                  items:[],version:"0.5.39",settings:{{concurrency:3,segments:4,interfaces:[],networkMode:"system"}}}})
              }}}}}};
            }})();""")
            page.set_default_timeout(7000)
            page.goto(url)
            page.evaluate("window.ywdStartupReady")
            page.locator("#open-named-queues").click()
            page.locator(".queue-overview-card-open").click()
            if not page.locator("#queue-schedule-panel").is_visible():
                page.locator("#queue-tab-schedule").click()
            page.locator("label:has(#queue-mode-repeat)").click()
            page.locator("#queue-start-enabled").check()
            expect(page.locator(".scheduler-weekdays")).to_be_visible()
            page.locator(".scheduler-weekdays label").first.click()
            contrast = page.locator("#queue-schedule-panel :is(.scheduler-choice,.scheduler-weekdays) label").evaluate_all(
                r"""els=>els.map(el=>{
                  const rgba=s=>s.match(/[\d.]+/g).map(Number);
                  const luminance=c=>c.slice(0,3).map(v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4;})
                    .reduce((a,v,i)=>a+v*[.2126,.7152,.0722][i],0);
                  const over=(top,bottom)=>{
                    const opacity=top[3]??1;
                    return top.slice(0,3).map((value,i)=>value*opacity+bottom[i]*(1-opacity));
                  };
                  const layers=[];
                  for(let p=el;p;p=p.parentElement){layers.push(rgba(getComputedStyle(p).backgroundColor));}
                  const bg=layers.reverse().reduce((base,layer)=>over(layer,base),[255,255,255]);
                  const fg=over(rgba(getComputedStyle(el).color),bg);
                  const a=luminance(fg),b=luminance(bg);
                  return {text:el.textContent.trim(),checked:el.querySelector('input').checked,ratio:(Math.max(a,b)+.05)/(Math.min(a,b)+.05),fg,bg};
                })""")
            assert len(contrast) == 9, (mode, theme, contrast)
            assert any(row["checked"] for row in contrast) and any(not row["checked"] for row in contrast)
            assert min(row["ratio"] for row in contrast) >= 4.5, (mode, theme, contrast)
            print(f"PASS: {mode}, {theme}, schedule-chip contrast ≥ {min(row['ratio'] for row in contrast):.2f}:1", flush=True)
            for width in (800,1024,1440):
                page.set_viewport_size({"width":width,"height":900})
                if not page.locator("#queue-schedule-panel").is_visible():
                    page.locator("#queue-tab-schedule").click()
                rows=page.locator(".scheduler-weekdays label").evaluate_all("""els=>{
                    const rows=new Map();
                    for(const e of els){const r=e.getBoundingClientRect();const y=Math.round(r.top);rows.set(y,(rows.get(y)||0)+1);}
                    return [...rows.values()];
                }""")
                assert rows in ([7],[4,3]), (mode,theme,width,rows)
            page.close()


def queue_actions(browser, url):
    """Distinguish a future schedule from active/released transfers, in both modes."""
    for mode in ("original", "v2"):
        page = browser.new_page(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
        page.add_init_script(f"""(() => {{
            const q={{id:"q",name:"Scheduled transfers",concurrency:1,scheduledAt:"2099-01-01T10:00:00Z"}};
            const job={{id:"file-a",fileName:"File.zip",queueId:"q",queueHeld:true,status:"held",total:100}};
            const data={{queues:[q],items:[job],version:"0.5.39",settings:{{concurrency:3,segments:4,interfaces:[],networkMode:"system"}}}};
            window.queueCalls=[];window.queueFixture={{q,job}};
            window.go={{main:{{App:{{
                InterfaceDesign:async()=>"{mode}",State:async()=>data,
                ScheduleQueueWindow:async(id,start,end)=>{{window.queueCalls.push(["clear",id,start,end]);q.scheduledAt=start;q.stopAt=end;}},
                StartQueue:async id=>{{window.queueCalls.push(["start",id]);q.scheduledAt="";job.queueHeld=false;job.status="queued";return 1;}},
                StopQueue:async id=>{{window.queueCalls.push(["stop",id]);q.scheduledAt="";job.queueHeld=true;job.status="held";return 1;}}
            }}}}}};
        }})();""")
        page.goto(url)
        page.evaluate("window.ywdStartupReady")
        page.locator("#open-named-queues").click()
        card = page.locator(".queue-overview-card")
        expect(card.locator(".queue-card-status")).to_have_text("Scheduled")
        card.locator("summary").click()
        expect(card.get_by_role("button", name="Stop queue", exact=True)).to_be_disabled()
        expect(card.get_by_role("button", name="Clear schedule", exact=True)).to_be_enabled()
        card.locator("summary").click()
        card.locator(".queue-overview-card-open").click()
        start, stop, clear = [page.locator("#queue-"+x) for x in ("start","stop","clear")]
        expect(start).to_be_enabled()
        expect(stop).to_be_disabled()
        expect(clear).to_be_enabled()
        if not clear.is_visible():
            page.locator("#queue-tab-schedule").click()
        clear.click()
        confirm=page.locator('#queue-clear-prompt')
        expect(confirm).to_be_visible()
        confirm.get_by_role('button',name='Cancel').click()
        expect(clear).to_be_enabled()
        assert page.evaluate("window.queueCalls")==[]
        clear.click();expect(confirm).to_be_visible()
        confirm.get_by_role('button',name='Clear schedule').click()
        expect(clear).to_be_disabled()
        expect(stop).to_be_disabled()
        assert page.evaluate("window.queueCalls") == [["clear","q","",""]]
        start.click()
        expect(start).to_be_disabled()
        expect(stop).to_be_enabled()
        stop.click()
        expect(start).to_be_enabled()
        expect(stop).to_be_disabled()
        assert page.evaluate("window.queueCalls") == [["clear","q","",""],["start","q"],["stop","q"]]
        page.evaluate("""() => {const {q,job}=window.queueFixture;q.scheduledAt="2099-01-01T10:00:00Z";job.queueHeld=false;job.status="queued";window.syncNamedQueueState({queues:[q],items:[job]});}""")
        expect(stop).to_have_text("Stop and clear schedule")
        expect(stop).to_be_enabled()
        stop.click()
        expect(stop).to_be_disabled()
        assert page.evaluate("window.queueCalls.at(-1)")==["stop","q"]
        page.close()
        print(f"PASS: {mode}, held/scheduled versus released start/stop/clear semantics", flush=True)


def original_pointer_reorder(browser, url):
    page=browser.new_page(viewport={"width":1440,"height":900})
    page.add_init_script("""(() => {
      const jobs=["one","two","three"].map((id,i)=>({id,fileName:id+".zip",queueId:"q",queueHeld:true,status:"held",total:100,queuePosition:i+1}));
      window.moves=[];
      window.go={main:{App:{
        InterfaceDesign:async()=>"original",
        State:async()=>({queues:[{id:"q",name:"Order fixture",concurrency:1}],items:jobs,version:"0.5.39",settings:{concurrency:3,segments:4,interfaces:[],networkMode:"system"}}),
        MoveQueueJob:async(q,id,delta)=>{
          const ordered=[...jobs].sort((a,b)=>a.queuePosition-b.queuePosition);
          const index=ordered.findIndex(j=>j.id===id), next=index+delta;
          [ordered[index].queuePosition,ordered[next].queuePosition]=[ordered[next].queuePosition,ordered[index].queuePosition];
          window.moves.push([q,id,delta]);
        }
      }}};
    })();""")
    page.goto(url)
    page.evaluate("window.ywdStartupReady")
    page.locator("#open-named-queues").click()
    page.locator(".queue-overview-card-open").click()
    if not page.locator("#queue-files-panel").is_visible():
        page.locator("#queue-tab-files").click()
    assert page.evaluate("""() => {
      const source=document.querySelector('[data-queue-member=one]');
      const target=document.querySelector('[data-queue-member=three]');
      if(!source.draggable||!target.draggable)return false;
      const dataTransfer=new DataTransfer();
      source.dispatchEvent(new DragEvent('dragstart',{bubbles:true,dataTransfer}));
      const opts={bubbles:true,cancelable:true,dataTransfer,clientY:Math.round(target.getBoundingClientRect().bottom-2)};
      target.dispatchEvent(new DragEvent('dragover',opts));
      const after=target.dataset.originalDrop==='after';
      target.dispatchEvent(new DragEvent('drop',opts));
      return after&&!target.dataset.originalDrop;
    }""")
    page.wait_for_function("window.moves.length===2")
    expect(page.locator("#queue-jobs tr[data-queue-member]").last).to_have_attribute("data-queue-member","one")
    assert page.evaluate("window.moves")==[["q","one",1],["q","one",1]]
    page.close()
    print("PASS: Original drag marker, drop, persisted order through MoveQueueJob and refreshed rows",flush=True)


def original_table_height(browser,url):
    page=browser.new_page(viewport={"width":1440,"height":900})
    page.add_init_script("""(() => {
      const jobs=Array.from({length:6},(_,i)=>({id:"row"+i,fileName:"File "+i+".zip",queueId:"q",queueHeld:true,status:"held",total:100,queuePosition:i+1}));
      window.go={main:{App:{
        InterfaceDesign:async()=>"original",
        State:async()=>({queues:[{id:"q",name:"Desktop space fixture",concurrency:1}],items:jobs,version:"0.5.39",settings:{concurrency:3,segments:4,interfaces:[],networkMode:"system"}})
      }}};
    })();""")
    page.goto(url)
    page.evaluate("window.ywdStartupReady")
    page.locator("#open-named-queues").click()
    page.locator(".queue-overview-card-open").click()
    if not page.locator("#queue-files-panel").is_visible():
        page.locator("#queue-tab-files").click()
    expect(page.locator("#queue-jobs tr[data-queue-member]")).to_have_count(6)
    scroll=page.locator(".queue-table-scroll")
    metrics=scroll.evaluate("el=>({client:el.clientHeight,scroll:el.scrollHeight})")
    assert metrics['client']>=metrics['scroll']-1, metrics
    assert scroll.evaluate("el=>el.getBoundingClientRect().bottom<=document.querySelector('.scheduler-footer').getBoundingClientRect().top"), metrics
    page.close()
    print("PASS: Original six queue file rows visible without unnecessary nested scroll at 1440x900",flush=True)


def queue_refinement(browser, url):
    """Check actual queue workspace navigation and draft isolation."""
    for mode in ("original", "v2"):
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.add_init_script(f"""(() => {{
            const q={{id:"q",name:"Night",concurrency:1,weeklySchedule:{{localTime:"22:00",endLocalTime:"06:00",weekdays:[1],timeZone:"UTC"}}}};
            window.calls=[];
            window.go={{main:{{App:{{
                InterfaceDesign:async()=>"{mode}",
                State:async()=>({{queues:[q],items:[{{id:"f",fileName:"Held.zip",queueId:"q",queueHeld:true,status:"queued",total:100}}],version:"0.5.39",settings:{{concurrency:3,segments:4,interfaces:[],networkMode:"system"}}}}),
                ScheduleQueueWeekly:async(id,schedule)=>{{calls.push([id,schedule]);q.weeklySchedule=schedule;}},
                ScheduleQueueWindow:async()=>0, CreateQueue:async()=>0
            }}}}}};
        }})();""")
        page.goto(url)
        page.evaluate("window.ywdStartupReady")
        page.locator("#open-named-queues").click()
        page.locator(".queue-overview-card-open").click()
        expect(page.locator("#queue-timeline-next")).to_be_visible()
        expect(page.locator("#queue-draft-status")).not_to_be_visible()
        expect(page.locator("#queue-current .queue-saved-caption")).to_have_text("Saved schedule")
        expect(page.locator("#queue-current .queue-saved-value")).to_contain_text("22:00 – 06:00 (next day)")
        if mode=="original":
            expect(page.locator("#queue-tabs")).not_to_be_visible()
            expect(page.locator("#queue-schedule-panel-heading")).to_be_visible()
            expect(page.locator("#queue-files-panel-heading")).to_be_visible()
        else:
            expect(page.locator("#queue-new")).not_to_be_visible()
        page.locator(".queue-timeline-marker[data-event=start]").press("ArrowRight")
        expect(page.locator("#queue-draft-status")).to_have_text("Unsaved schedule changes")
        expect(page.locator("#queue-current .queue-saved-value")).to_contain_text("22:00")
        expect(page.locator('.queue-timeline-key [data-queue-event=start] bdi')).to_have_text("22:01")
        assert page.evaluate("window.calls")==[]
        if os.getenv("YWD_QUEUE_REFINEMENT_SCREENSHOTS"):
            dest=Path(os.environ["YWD_QUEUE_REFINEMENT_SCREENSHOTS"]);dest.mkdir(parents=True,exist_ok=True)
            page.locator("#queue-draft-status").scroll_into_view_if_needed()
            page.screenshot(path=dest/f"{mode}-draft.png")
        page.locator("#queue-set").click()
        expect(page.locator("#queue-draft-status")).not_to_be_visible()
        assert page.evaluate("calls[0][1].localTime")=="22:01"
        expect(page.locator("#queue-current .queue-saved-value")).to_contain_text("22:01 – 06:00 (next day)")
        assert page.locator("#queue-draft-status").evaluate("e => e.closest('#queue-timeline') !== null")
        # Invalid drafts must leave the saved schedule untouched.
        start=page.locator(".queue-timeline-marker[data-event=start]")
        stop=page.locator(".queue-timeline-marker[data-event=stop]")
        start.press("Home")
        [start.press("PageUp") for _ in range(6)]
        expect(page.locator("#queue-draft-status")).to_have_text("Choose a different stop time.")
        expect(page.locator("#queue-set")).to_be_disabled()
        expect(page.locator("#queue-current .queue-saved-value")).to_contain_text("22:01 – 06:00 (next day)")
        start.press("ArrowRight")
        for day in page.locator(".scheduler-weekdays input:checked").all():
            day.uncheck()
        expect(page.locator("#queue-draft-status")).to_have_text("Choose at least one weekday.")
        expect(page.locator("#queue-set")).to_be_disabled()
        assert page.evaluate("calls.length")==1
        page.set_viewport_size({"width":800,"height":560})
        expect(page.locator("#queue-tabs")).to_be_visible()
        page.locator("#queue-tab-schedule").click()
        expect(page.locator("#queue-schedule-panel")).to_be_visible()
        expect(page.locator("#queue-files-panel")).not_to_be_visible()
        page.locator("#queue-tab-files").click()
        expect(page.locator("#queue-files-panel")).to_be_visible()
        expect(page.locator("#queue-schedule-panel")).not_to_be_visible()
        page.close()
        print(f"PASS: {mode}, wide/compact queue navigation and overnight draft isolation", flush=True)


def run(browser, url):
    queue_schedule_contrast(browser, url)
    queue_refinement(browser,url)
    queue_actions(browser,url)
    original_pointer_reorder(browser,url)
    original_table_height(browser,url)
    for mode in ("original", "v2"):
        for count in (0, 1, 5, 20, 100):
            page = browser.new_page(viewport={"width":800 if count % 2 == 0 else 1440, "height":720})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.add_init_script(f"""(() => {{
              const queues=Array.from({{length:{count}}},(_,i)=>({{id:'q'+i,name:i===0?'Night transfers with a deliberately long queue title':'Queue '+i,concurrency:1}}));
              const items={count}?[{{id:'file-a',fileName:'Sample file.zip',url:'http://127.0.0.1:1/sample',queueId:'q0',status:'paused',total:2048,downloaded:1024}}]:[];
              const state={{queues,items,version:'0.5.39',settings:{{concurrency:3,segments:4,interfaces:[],networkMode:'system'}}}};
              let created=0;
              window.go={{main:{{App:{{InterfaceDesign:async()=>"{mode}",State:async()=>state,
                DownloadTypeIconAt:async ext=>ext==='zip'?'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZsAAAAASUVORK5CYII=':'',
                CreateQueue:async name=>{{const id='new'+created++;queues.push({{id,name,concurrency:1}});return id;}},
                RenameQueue:async(id,name)=>{{queues.find(q=>q.id===id).name=name;}},
                DeleteQueue:async id=>{{queues.splice(queues.findIndex(q=>q.id===id),1);}},
                StartQueue:async()=>0,StopQueue:async()=>0
              }}}}}};
            }})();""")
            page.goto(url)
            page.evaluate("window.ywdStartupReady")
            main = page.locator("#open-named-queues")
            main.click()
            overview = page.locator("#queue-overview-screen")
            expect(overview).to_be_visible()
            expect(page.locator("#queues-dialog")).not_to_be_visible()
            cards = overview.locator(".queue-overview-card")
            expect(cards).to_have_count(count)
            assert overview.evaluate("el=>el.scrollWidth<=el.clientWidth+1")
            if count:
                card = cards.first
                if count == 1:
                    if mode == 'v2':
                        # Premium retains one modest card in a responsive grid.
                        width=card.evaluate("el=>el.getBoundingClientRect().width")
                        # A single compact overview may use a wider horizontal
                        # identity/status arrangement without stretching across the page.
                        assert 280<=width<=641 and width<page.locator('#queue-overview-list').bounding_box()['width'],width
                    else:
                        # Original is intentionally a compact full-width list,
                        # not a copy of the premium queue-card design.
                        assert card.evaluate("el=>Math.abs(el.getBoundingClientRect().width-el.parentElement.clientWidth)<=1 && el.getBoundingClientRect().height<=85")
                expect(card.locator(".queue-card-stats")).to_have_text("1 file · 2.00 KB")
                expect(card.locator(".queue-card-progress")).not_to_be_visible()
                card.locator("summary").click()
                expect(overview).to_be_visible()
                card.get_by_role("button", name="Rename queue", exact=True).click()
                overview.locator("#queue-overview-name").fill("Renamed queue")
                overview.get_by_role("button", name="Rename", exact=True).click()
                expect(card.locator(".queue-card-name")).to_have_text("Renamed queue")
                card.locator(".queue-overview-card-open").press("Enter")
                expect(page.locator("#queues-dialog")).to_be_visible()
                expect(page.locator("#queue-selected-name")).to_have_text("Renamed queue")
                if not page.locator("#queue-files-panel").is_visible():
                    page.locator("#queue-tab-files").click()
                glyph = page.locator("#queue-jobs [data-native-file-icon=zip] img")
                expect(glyph).to_be_visible()
                assert glyph.evaluate("img => img.complete && img.naturalWidth > 0")
                page.locator("#queue-overview-back").click()
                expect(overview).to_be_visible()
                expect(card.locator(".queue-overview-card-open")).to_be_focused()
                card.locator("summary").click()
                card.get_by_role("button", name="Delete queue", exact=True).click()
                confirm = page.get_by_role("dialog", name="Delete queue?")
                expect(confirm.get_by_text("Downloads and partial progress will stay in the app.", exact=False)).to_be_visible()
                confirm.get_by_role("button", name="Delete queue", exact=True).click()
                expect(cards).to_have_count(count-1)
            else:
                expect(overview.get_by_role("heading",name="No queues yet")).to_be_visible()
            overview.get_by_role("button",name="New queue").click()
            overview.locator("#queue-overview-name").fill("Fresh queue")
            overview.get_by_role("button", name="Create",exact=True).click()
            expect(overview.get_by_text("Fresh queue", exact=True)).to_be_visible()
            overview.get_by_role("button", name="Open queue: Fresh queue").click()
            if not page.locator("#queue-files-panel").is_visible():
                page.locator("#queue-tab-files").click()
            empty = page.locator("#queue-jobs .queue-file-empty")
            expect(empty).to_contain_text("No downloads in this queue yet.")
            expect(empty.locator(".queue-file-empty-icon svg")).to_be_visible()
            assert not errors, (mode,count,errors)
            page.close()
            print(f"PASS: {mode}, {count} queues, overflow and keyboard navigation/management", flush=True)


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=BASE)) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_EXECUTABLE") or None, args=["--no-sandbox"])
            run(browser, f"http://127.0.0.1:{server.server_port}/")
            browser.close()
        server.shutdown()
