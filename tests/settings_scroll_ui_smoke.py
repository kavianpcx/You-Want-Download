"""Check compact Settings layout through the desktop renderer entry point."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def run(page, base):
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(base.rstrip('/') + '/?preview')
    page.locator('.nav-btn[data-view=settings]').click()
    scroll = page.locator('#settings-scroll')
    footer = page.locator('.setting-savebar')
    general = page.locator('[data-settings-tab=general]')
    save = page.locator('.save-settings')
    language = page.locator('input[name=app-language][value=fa]')
    scrollbar_colors = set()

    for theme in ['classic', 'cinema', 'light', 'cute', 'black', 'matrix']:
        page.locator(f'input[name=app-theme][value={theme}]').check()
        assert scroll.evaluate('el => el.scrollHeight > el.clientHeight')
        assert scroll.evaluate("el => getComputedStyle(el).scrollbarWidth") == 'thin'
        scrollbar_colors.add(scroll.evaluate("el => getComputedStyle(el).scrollbarColor"))
        prior = footer.bounding_box()
        scroll.evaluate('el => el.scrollTop = 0')
        autopaste = page.locator('#settings-autopaste')
        autopaste.focus()
        assert scroll.evaluate('el => el.scrollTop') == 0
        # Tab from an early setting to the last group without a mouse. The
        # browser must scroll the viewport to keep focused controls usable.
        for _ in range(12):
            if language.evaluate('el => el === document.activeElement'):
                break
            # The language radio group has one Tab stop; Right picks Persian.
            if page.locator('input[name=app-language][value=en]').evaluate(
                'el => el === document.activeElement'
            ):
                page.keyboard.press('ArrowRight')
                break
            page.keyboard.press('Tab')
        expect(language).to_be_focused()
        assert scroll.evaluate('el => el.scrollTop') > 0
        language.evaluate("el => el.closest('fieldset').scrollIntoView({block:'end'})")
        bounds = scroll.bounding_box()
        assert bounds['y'] + bounds['height'] <= footer.bounding_box()['y'] + 1
        assert footer.bounding_box() == prior
        assert page.locator('#settings-screen').evaluate('el => el.scrollTop') == 0
        assert language.bounding_box()['y'] + language.bounding_box()['height'] < prior['y']
        page.keyboard.press('ArrowLeft')
        # With no meaningful changes the Save control is correctly disabled.
        # Create a real draft to verify that keyboard navigation reaches it.
        if save.is_disabled():
            page.keyboard.press('ArrowRight')
            expect(save).to_be_enabled()
        page.keyboard.press('Tab')
        expect(save).to_be_focused()
        page.locator('input[name=app-language][value=en]').check()

        # Short tabs should not move the fixed footer, and a real dropdown
        # must still open and accept selection outside the scroll clipping.
        page.locator('[data-settings-tab=downloads]').click()
        combo = page.get_by_role('combobox', name='Retries per segment')
        combo.focus()
        page.keyboard.press('Space')
        expect(page.get_by_role('listbox', name='Retries per segment')).to_be_visible()
        page.get_by_role('option', name='4', exact=True).click()
        assert page.locator('#settings-retries').input_value() == '4'
        assert footer.bounding_box() == prior
        general.click()

    assert len(scrollbar_colors) == 6, scrollbar_colors
    assert not errors, errors


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[1] / 'frontend' / 'dist'
    with ThreadingHTTPServer(('127.0.0.1', 0), partial(QuietHandler, directory=root)) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                executable_path=os.environ.get('CHROMIUM') or os.environ.get('CHROMIUM_EXECUTABLE'),
                args=['--no-sandbox'],
            )
            run(browser.new_page(viewport={'width': 790, 'height': 500}), f'http://127.0.0.1:{server.server_port}')
            browser.close()
        server.shutdown()
    print('PASS: compact Settings footer, scrolling, keyboard and dropdown across all six themes')
