"""Audit the main renderer across supported window sizes and all six themes."""
from functools import partial
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright

from everyday_ui_smoke import BRIDGE, QuietHandler

THEMES = ("classic", "cinema", "light", "cute", "matrix", "black")
SETTINGS = ("general", "connection", "save", "downloads", "proxy")


def fits(page, selector):
    element = page.locator(selector)
    expect(element).to_be_visible()
    assert element.evaluate(
        """el => {
            const b = el.getBoundingClientRect();
            return b.left >= -1 && b.right <= innerWidth + 1 &&
                   b.top >= -1 && b.bottom <= innerHeight + 1;
        }"""
    ), selector


def themed(page, selector):
    control = page.locator(selector)
    expect(control).to_be_visible()
    assert control.evaluate("el => getComputedStyle(el).appearance") == "none", selector
    assert control.evaluate("el => el.getBoundingClientRect().width") >= 14, selector


def run(browser, url):
    for theme in THEMES:
        for width, height in ((790, 500), (1010, 660), (1180, 650), (1440, 900)):
            page = browser.new_page(viewport={"width": width, "height": height}, reduced_motion="reduce")
            failures = []
            page.on("pageerror", lambda error: failures.append(str(error)))
            page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(url) else route.abort())
            page.add_init_script(
                BRIDGE + f'\nlocalStorage.setItem("ywd.appearance.v1", JSON.stringify({{theme:"{theme}",language:"en"}}));'
                "\nwindow.go.main.App.InterfaceDesign = async () => 'original';"
            )
            page.goto(url + "?existing&system-icons")
            for selector, size in ((".brand-icon", 32), (".window-app-icon", 19)):
                fits(page, selector)
                box = page.locator(selector).bounding_box()
                assert box["width"] == box["height"] == size, (theme, width, selector, box)
            # Real table headings and sidebar captions are informative text,
            # not disabled controls: contrast must meet 4.5:1.
            for label in page.locator(".table-header .sort-head:visible, .table-header .col-actions:visible, .rail .nav-caption:visible, .brand small:visible, #app-version:visible").all():
                ratio = label.evaluate(r"""el => {
                    const relative = rgb => rgb.match(/[\d.]+/g).slice(0, 3).map(Number)
                        .map((x, i) => {
                            x /= 255;
                            return [.2126,.7152,.0722][i] *
                                (x <= .04045 ? x/12.92 : ((x+.055)/1.055)**2.4);
                        }).reduce((a,b) => a+b,0);
                    const base = el.closest(".table-header, .rail");
                    const x = relative(getComputedStyle(el).color);
                    const y = relative(getComputedStyle(base).backgroundColor);
                    return (Math.max(x,y)+.05)/(Math.min(x,y)+.05);
                }""")
                assert ratio >= 4.5, (theme, width, label.inner_text(), ratio)
            for view in ("all", "downloading", "completed", "error"):
                page.locator(f'.nav-btn[data-view="{view}"]').click()
                fits(page, "#downloads-screen")
                fits(page, ".table-wrap")
                fits(page, "#file-type-control .select-trigger")
                assert page.locator("#file-type-control .select-trigger").evaluate("e => getComputedStyle(e).fontWeight === '400' && getComputedStyle(e.querySelector('.select-value')).fontWeight === '400'")
                fits(page, ".searchbox")
                assert page.locator("#file-type-control > span").first.is_visible()
                assert page.locator("#file-type-control .select-trigger").evaluate(
                    "el => getComputedStyle(el).fontSize") == "12px"
                themed(page, "#select-visible")
            page.locator('.nav-btn[data-view="all"]').click()
            picker = page.locator("#file-type-control .select-trigger")
            page.keyboard.press("Tab")
            picker.focus()
            assert picker.evaluate("el => getComputedStyle(el).outlineStyle === 'solid'"), theme
            checkbox = page.locator("#select-visible")
            checkbox.check()
            assert checkbox.evaluate("""el => {
                const expected = document.createElement('span');
                expected.style.backgroundColor = 'var(--theme-action,#8bbaff)';
                document.body.append(expected);
                const match = getComputedStyle(el).backgroundColor === getComputedStyle(expected).backgroundColor;
                expected.remove();
                return match && getComputedStyle(el, '::after').content === 'none';
            }"""), (theme, "checkbox theme and single checkmark")
            checkbox.uncheck()
            # Force four different digit lengths without inserting thousands of
            # rows, then measure all actual labels and aligned count columns.
            assert page.locator("#navigation").evaluate("""nav => {
                const buttons = [...nav.querySelectorAll(".nav-btn")];
                const values = ["9847", "912", "87", "9"];
                const counters = buttons.map(button => button.querySelector(".nav-number"));
                const originals = counters.map(counter => counter.textContent);
                counters.forEach((counter, i) => { counter.textContent = values[i]; });
                const edges = counters.map(counter => counter.getBoundingClientRect().right);
                const fits = buttons.every((button, i) => {
                    const label = button.querySelector("span");
                    return label.scrollWidth <= label.clientWidth + 1 &&
                           counters[i].scrollWidth <= counters[i].clientWidth + 1 &&
                           label.getBoundingClientRect().right < counters[i].getBoundingClientRect().left;
                }) && Math.max(...edges) - Math.min(...edges) <= 1;
                counters.forEach((counter, i) => { counter.textContent = originals[i]; });
                return fits;
            }"""), (theme, width, "navigation overflow")
            for menu in page.locator(".app-menu details").all():
                menu.locator("summary").click()
                expect(menu.locator(".menu-pop")).to_be_visible()
                assert menu.locator(".menu-pop").evaluate("el=>el.getBoundingClientRect().right<=innerWidth+1")
                menu.locator("summary").click()
            page.locator('.nav-btn[data-view="settings"]').click()
            for tab in SETTINGS:
                page.locator(f'[data-settings-tab="{tab}"]').click()
                fits(page, "#settings-scroll")
                fits(page, ".setting-savebar")
                assert page.locator("#settings-scroll").evaluate("el => el.scrollWidth <= el.clientWidth + 1"), tab
                for checkbox in page.locator("#settings-scroll input:is([type=checkbox],[type=radio]):visible").all():
                    assert checkbox.evaluate("el=>getComputedStyle(el).appearance") == "none", tab
            page.locator('[data-settings-tab="appearance"]').click()
            appearance = page.locator("#appearance-settings")
            expect(appearance).to_be_visible()
            for theme_id, asset_name in (
                ("classic", "classic"), ("cinema", "cinema"), ("light", "light"),
                ("cute", "pink"), ("matrix", "matrix"), ("black", "pure-black"),
            ):
                swatch = appearance.locator(f".swatch-{theme_id}")
                assert swatch.evaluate(
                    "(el, file)=>getComputedStyle(el,'::before').backgroundImage.includes(file)",
                    f"application-brand-{asset_name}.svg"
                ), (theme, width, theme_id, "preview keeps its own logo")
            assert appearance.evaluate("""el => {
                const b=el.getBoundingClientRect(), scroll=document.querySelector('#settings-scroll');
                const s=scroll.getBoundingClientRect();
                return b.left >= s.left-1 && b.right <= s.right+1 && scroll.scrollWidth <= scroll.clientWidth+1;
            }"""), (theme, width, 'appearance horizontal bounds')
            # The compact panel is intentionally scrollable. Verify that its
            # last control can be brought above the pinned Save footer.
            last_choice = appearance.locator('input[name="app-language"]').last
            last_choice.scroll_into_view_if_needed()
            assert last_choice.evaluate("""el => {
                const b=el.getBoundingClientRect(), screen=document.querySelector('#settings-scroll').getBoundingClientRect();
                const footer=document.querySelector('.setting-savebar').getBoundingClientRect();
                return b.top >= screen.top-1 && b.bottom <= Math.min(screen.bottom,footer.top)+1;
            }"""), (theme, width, 'last appearance control reachable')
            fits(page, ".setting-savebar")
            assert page.locator('#appearance-settings input[name="app-theme"]:checked').evaluate(r"""el => {
                const relative = rgb => rgb.match(/[\d.]+/g).slice(0, 3).map(Number)
                    .map((x, i) => {
                        x /= 255;
                        return [.2126,.7152,.0722][i] *
                            (x <= .04045 ? x/12.92 : ((x+.055)/1.055)**2.4);
                    }).reduce((a,b) => a+b);
                const contrast = (a,b) => {
                    const x=relative(a), y=relative(b);
                    return (Math.max(x,y)+.05)/(Math.min(x,y)+.05);
                };
                const other = el.closest('fieldset').querySelector('input:not(:checked)');
                const checked = getComputedStyle(el), neutral = getComputedStyle(other);
                const surface = getComputedStyle(other.closest('label')).backgroundColor;
                return contrast(checked.color,checked.backgroundColor) >= 3 &&
                    contrast(neutral.borderTopColor,surface) >= 3;
            }"""), (theme, width, 'visible form selection indicator')
            save_caption = page.locator(".save-settings > span")
            assert save_caption.evaluate("""el => {
                const b = el.getBoundingClientRect();
                const style = getComputedStyle(el);
                return b.width > 35 && b.height > 8 && style.clipPath === 'none';
            }"""), (theme, width, 'visible Save settings label')
            assert page.locator('#settings-scroll').evaluate(
                "el => el.scrollWidth <= el.clientWidth + 1"), (theme, width)
            if width == 1440:
                assert page.locator("#settings-form").bounding_box()["width"] > 900, theme
            page.locator('.nav-btn[data-view="updates"]').click()
            fits(page, "#updates-screen")
            fits(page, "#check-update")
            assert page.locator("#check-update > span").evaluate("""label => {
                const b=label.getBoundingClientRect(), button=label.parentElement.getBoundingClientRect();
                return b.width > 20 && b.height > 8 && getComputedStyle(label).clipPath === 'none' &&
                    b.left >= button.left && b.right <= button.right;
            }"""), (theme, width, 'visible Check for updates caption')
            page.locator('.nav-btn[data-view="all"]').click()
            archive = page.get_by_role("row", name="Sample.RAR", exact=False)
            expect(archive.locator(".file-icon img")).to_be_visible()
            # Browser-import renderer contains both action radios and the themed
            # select once the user elects to add to an existing queue.
            assert page.evaluate("openYwdSingleLink('https://files.example/sample.rar')")
            fits(page, "#add-dialog")
            themed(page, "#paste-now")
            themed(page, "#paste-queue")
            page.keyboard.press("Escape")
            archive.click(button="right")
            page.get_by_role("menuitem",name="Properties…").click()
            fits(page, "#download-properties")
            # Reveal the same warning/control used when partial data cannot be
            # resumed; no actual transfer modification is submitted.
            page.locator("#properties-restart-row").evaluate("el => el.hidden = false")
            themed(page, "#properties-restart")
            assert not failures, (theme, width, failures)
            page.close()
            print(f"{theme}: {width}×{height} main views, menus, five Settings tabs and dialogs passed", flush=True)


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1] / "frontend" / "dist"
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=root)) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                executable_path=os.getenv("CHROMIUM") or os.getenv("CHROMIUM_EXECUTABLE"),
                args=["--no-sandbox"],
            )
            run(browser, f"http://127.0.0.1:{server.server_port}/")
            browser.close()
        server.shutdown()
