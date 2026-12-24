"""Scheduler mode and anchored date picker behavior at the smallest app size."""
import os
from datetime import datetime
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def check(page, base):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.add_init_script("""
    localStorage.setItem('browser-offer-seen','1');
    window.fixture={calls:[],q:{id:'test',name:'QA',concurrency:1}};
    window.go={main:{App:{
      State:async()=>({version:'test',settings:{segments:4,downloadDirectory:'/downloads'},queues:[fixture.q],items:[
        {id:'held',queueId:'test',queueHeld:true,fileName:'Sample file',status:'held'}
      ]}),
      WindowIsMaximised:async()=>false,
      ScheduleQueueWindow:async(id,start,end)=>{
        fixture.calls.push(['once',id,start,end]);
        delete fixture.q.weeklySchedule;fixture.q.scheduledAt=start;fixture.q.stopAt=end;
      },
      ScheduleQueueWeekly:async(id,option)=>{
        fixture.calls.push(['weekly',id,option]);fixture.q.weeklySchedule=option;
      }
    }}};
    """)
    page.goto(base)
    page.evaluate("window.openYwdQueues()")
    dialog = page.get_by_role("dialog", name="Queues")
    once = dialog.get_by_role("radio", name="Once")
    repeat = dialog.get_by_role("radio", name="Repeat on selected days")
    start = dialog.get_by_role("checkbox", name="Start downloads at")
    stop = dialog.get_by_role("checkbox", name="Stop downloads at")
    choose = dialog.locator("#queue-calendar-toggle")
    calendar = dialog.get_by_role("group", name="Calendar")
    dialog.get_by_role("tab", name="Settings").click()
    expect(once).to_be_checked()
    expect(repeat).to_be_visible()
    expect(choose).to_be_hidden()
    expect(start).not_to_be_checked()
    expect(stop).not_to_be_checked()
    expect(dialog.get_by_role("textbox", name="Start time")).to_be_disabled()
    expect(dialog.locator("#queue-end-time-editor")).to_be_hidden()
    assert once.bounding_box()["y"] < start.bounding_box()["y"]
    repeat.check()
    expect(repeat).to_be_checked()
    expect(start).not_to_be_checked()
    expect(stop).not_to_be_checked()
    monday = dialog.get_by_role("checkbox", name="Monday")
    expect(monday).to_be_hidden()
    assert dialog.locator("#queue-repeat-fields input").count() == 7
    expect(dialog.locator("#queue-set")).to_be_disabled()
    assert page.evaluate("fixture.calls.length") == 0
    stop.check()
    expect(dialog.get_by_role("textbox", name="End time")).to_be_enabled()
    expect(dialog.get_by_role("textbox", name="Start time")).to_be_disabled()
    expect(dialog.get_by_role("checkbox", name="Monday")).to_be_visible()
    monday.check()
    expect(monday).to_be_checked()
    once.check()
    expect(monday).to_be_hidden()
    repeat.check()
    expect(monday).to_be_checked()
    once.check()
    expect(dialog.locator("#queue-end-detail").get_by_text("Stop date")).to_be_visible()
    start.check()
    expect(dialog.locator("#queue-start-detail").get_by_text("Date range")).to_be_visible()
    expect(dialog.get_by_role("textbox",name="Start time")).to_be_enabled()
    start.uncheck()
    expect(dialog.locator("#queue-end-detail").get_by_text("Stop date")).to_be_visible()
    expect(dialog.get_by_role("checkbox", name="Monday")).to_be_hidden()

    def geometry():
        data = page.evaluate("""() => [...document.querySelectorAll('#queue-work,#queue-schedule-panel,.scheduler-footer,.scheduler-grid')]
           .map(el=>{const r=el.getBoundingClientRect();return [r.x,r.y,r.width,r.height,el.scrollTop]})""")
        return data

    before = geometry()
    choose.press("Enter")
    expect(calendar).to_be_visible()
    expect(choose).to_have_attribute("aria-expanded", "true")
    assert before == geometry(), (before, geometry())
    width = calendar.bounding_box()
    anchor = choose.bounding_box()
    assert width["width"] <= 268
    assert width["x"] >= 0 and width["x"] + width["width"] <= 790, width
    assert width["y"] >= 0 and width["y"] + width["height"] <= 500, width
    assert abs(width["x"] - anchor["x"]) <= 30, (width, anchor)
    assert page.evaluate("CSS.supports('selector(:popover-open)') ? document.querySelector('#queue-calendar').matches(':popover-open') : true")
    focused = page.locator("#queue-calendar-days button:focus")
    expect(focused).to_be_focused()
    label = focused.get_attribute("aria-label")
    focused.press("ArrowRight")
    assert focused.get_attribute("aria-label") != label
    focused.press("Escape")
    expect(calendar).to_be_hidden()
    expect(dialog).to_be_visible()
    expect(choose).to_be_focused()
    expect(choose).to_have_attribute("aria-expanded", "false")
    choose.click()
    expect(calendar).to_be_visible()
    files_tab = dialog.get_by_role("tab", name="Files in the queue")
    tabs = files_tab.bounding_box()
    floating = calendar.bounding_box()
    assert tabs and floating and floating["y"] >= tabs["y"] + tabs["height"], (tabs, floating)
    files_tab.click()
    expect(calendar).to_be_hidden()
    dialog.get_by_role("tab", name="Settings").click()
    choose.click()
    dialog.get_by_role("button", name="Next month").click()
    calendar.locator("#queue-calendar-days button").first.press("Enter")
    expect(calendar).to_be_hidden()
    expect(choose).to_be_focused()
    dialog.get_by_role("button", name="Save schedule").click()
    expect(dialog.get_by_text("Schedule saved.")).to_be_visible()
    call = page.evaluate("fixture.calls.at(-1)")
    assert call[:3] == ["once","test",""] and call[3].endswith("Z"), call
    styles = dialog.locator(".scheduler-grid").evaluate("el=>[getComputedStyle(el).scrollbarColor,getComputedStyle(el).scrollbarWidth]")
    assert styles[0] != "auto" and styles[1] == "thin", styles
    # Clear the chosen date without changing persisted state until Save.
    page.clock.set_fixed_time(datetime.fromisoformat('2031-02-05T05:30:00+00:00'))
    date_input = dialog.locator("#queue-date")
    auto = dialog.get_by_role("button", name="Clear date")
    assert date_input.input_value()
    count = page.evaluate('fixture.calls.length')
    auto.click()
    assert date_input.input_value() == ''
    assert page.evaluate('fixture.calls.length') == count
    expect(choose).to_be_focused()

    def set_clock(kind, hours, minutes):
        dialog.get_by_role("textbox",name=f"{kind} time",exact=True).fill(f'{hours:02}:{minutes:02}')

    def save_call():
        dialog.get_by_role("button", name="Save schedule").click()
        return page.evaluate("fixture.calls.at(-1)")

    # Asia/Tehran: 05:30 UTC is 09:00 system time.
    set_clock("End", 8, 0)
    assert save_call() == ["once","test","","2031-02-06T04:30:00.000Z"]
    auto.click()
    start.check()
    set_clock("Start", 23, 30)
    set_clock("End", 1, 0)
    assert save_call() == ["once","test","2031-02-05T20:00:00.000Z","2031-02-05T21:30:00.000Z"]
    auto.click()
    stop.uncheck()
    set_clock("Start", 9, 0)
    assert save_call() == ["once","test","2031-02-06T05:30:00.000Z",""]
    repeat.check()
    expect(choose).to_be_hidden()
    if not monday.is_checked():
        monday.check()
    assert save_call() == ["weekly", "test", {"localTime":"09:00","endLocalTime":"","weekdays":[1],"timeZone":"Asia/Tehran"}]
    once.check()
    stop.check()
    set_clock("End",1,0)
    if auto.is_visible(): auto.click()
    count=page.evaluate('fixture.calls.length')
    choose.click()
    dialog.get_by_role("button", name="Next month").click()
    calendar.locator("#queue-calendar-days button").nth(3).click()
    page.keyboard.press("ArrowRight")
    page.keyboard.press("ArrowRight")
    page.keyboard.press("Enter")
    expect(calendar).to_be_hidden()
    assert page.evaluate('fixture.calls.length') == count
    actual=save_call()
    assert actual == ["once","test","2031-03-04T05:30:00.000Z","2031-03-05T21:30:00.000Z"], actual
    expect(date_input).to_have_value("2031-03-04")
    start.uncheck()
    expect(date_input).to_have_value("2031-03-06")
    start.check()
    expect(date_input).to_have_value("2031-03-04")
    auto.click()
    assert page.evaluate('fixture.calls.length') == count+1
    assert not errors, errors


if __name__ == "__main__":
    directory = Path(__file__).resolve().parents[1] / "frontend" / "dist"
    with ThreadingHTTPServer(("127.0.0.1",0),partial(QuietHandler,directory=directory)) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True,executable_path=os.environ.get("CHROMIUM_EXECUTABLE"),args=["--no-sandbox"])
                page = browser.new_page(viewport={"width":790,"height":500},timezone_id="Asia/Tehran",reduced_motion="reduce")
                check(page,f"http://127.0.0.1:{server.server_port}/")
                browser.close()
                print("PASS 790×500: always-first mode, end-only, anchored calendar, keyboard and outside dismissal, themed scrollbars")
        finally:
            server.shutdown()
