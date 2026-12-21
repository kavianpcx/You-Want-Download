"""Exercise both shipped Downloads renderers (stubbed native bridge)."""
from functools import partial
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright
from everyday_ui_smoke import BRIDGE, QuietHandler

BASE = Path(__file__).resolve().parents[1]
with ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=BASE / "frontend" / "dist")) as server:
    Thread(target=server.serve_forever, daemon=True).start()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.environ.get("CHROMIUM_EXECUTABLE"), args=["--no-sandbox"]
        )
        for mode, cap in (("original", 220), ("v2", 272)):
            page = browser.new_page(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
            page.add_init_script(BRIDGE + f"\nwindow.go.main.App.InterfaceDesign=async()=>'{mode}';")
            page.goto(f"http://127.0.0.1:{server.server_port}/?existing")
            row = page.locator('#download-list [data-id="older"]')
            expect(row).to_be_visible()
            if mode == "v2":
                expect(row.locator(".v2-card-transfer")).to_be_visible()
                expect(page.locator('#download-list [data-id="complete"] .v2-card-transfer')).to_be_hidden()
            track = row.locator(".bar-track")
            mark = row.get_by_role("checkbox")
            for width in (800, 1440, 1920):
                page.set_viewport_size({"width": width, "height": 720})
                for language in ("en", "fa"):
                    page.evaluate("(lang)=>window.ywdSetLanguage(lang)", language)
                    for theme in ("classic", "cinema", "light", "cute", "matrix", "black"):
                        page.evaluate("""theme=>{
                            if(theme==='classic') delete document.documentElement.dataset.theme;
                            else document.documentElement.dataset.theme=theme;
                        }""", theme)
                        if theme == "cute":
                            # An accessibility name or tooltip is not a visible caption.
                            add = page.locator("#new-download > span")
                            assert add.evaluate("""label => {
                                const box = label.getBoundingClientRect(), style = getComputedStyle(label);
                                const button = label.parentElement.getBoundingClientRect();
                                return box.width > 8 && style.clipPath === 'none' &&
                                    box.left >= button.left && box.right <= button.right;
                            }"""), (mode, theme, language, width, "Add URL caption")
                        b = track.bounding_box()
                        assert b and b["height"] == 4 and 0 < b["width"] <= cap, (mode, theme, language, width, b)
                        before = mark.bounding_box()
                        mark.press("Space")
                        expect(mark).to_be_checked()
                        expect(row).to_have_attribute("aria-selected", "true")
                        after = mark.bounding_box()
                        assert abs(before["x"] - after["x"]) <= .1, (mode, theme, language, width, before, after)
                        mark.press("Space")
                        expect(row).to_have_attribute("aria-selected", "false")
            page.close()
        browser.close()
    print("PASS: real frontend startup, Original/V2 row state and compact tracks, 6 themes × EN/FA × 3 widths")
