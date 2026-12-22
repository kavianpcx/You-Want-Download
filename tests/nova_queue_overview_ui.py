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
            page.close()


def run(browser, url):
    queue_schedule_contrast(browser, url)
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
                    # At a normal desktop width a single queue keeps the same
                    # column width as a full grid instead of becoming a banner.
                    assert card.evaluate("el=>el.getBoundingClientRect().width") < 420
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
