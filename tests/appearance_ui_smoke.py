"""Appearance preferences in the actual desktop renderer at 790×500."""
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
    panel = page.locator('#appearance-settings')
    expect(panel).to_be_visible()
    expect(panel.locator('input[value=classic]')).to_be_checked()
    colors, icons = {}, {}
    for theme in ['classic', 'cinema', 'light', 'cute']:
        panel.locator(f'input[value={theme}]').check()
        colors[theme] = page.evaluate('getComputedStyle(document.documentElement).getPropertyValue("--bg").trim()')
        icons[theme] = page.locator('.nav-btn[data-view=all]').evaluate("el=>getComputedStyle(el,'::before').maskImage")
        assert page.evaluate('document.documentElement.dataset.theme') == (None if theme == 'classic' else theme)
    assert len(set(colors.values())) == 4, colors
    assert icons['classic'] == icons['light'] == 'none', icons
    assert icons['cinema'] != 'none' and icons['cute'] not in ['none', icons['cinema']], icons
    assert page.evaluate("CSS.supports('scrollbar-width: thin') && [...document.querySelectorAll('.settings-screen, .main, #settings-form')].some(el=>getComputedStyle(el).scrollbarWidth==='thin')")

    heading = panel.locator('h2')
    sidebar = page.locator('.rail')
    main = page.locator('.main')
    x_before = (sidebar.bounding_box()['x'], main.bounding_box()['x'])
    expect(heading).to_have_text('Appearance')
    panel.locator('input[value=fa]').check()
    expect(page.locator('html')).to_have_attribute('lang', 'fa')
    assert page.evaluate("getComputedStyle(document.documentElement).direction") == 'ltr'
    expect(heading).not_to_have_text('Appearance')
    assert (sidebar.bounding_box()['x'], main.bounding_box()['x']) == x_before
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')

    page.reload()
    expect(page.locator('html')).to_have_attribute('data-theme', 'cute')
    expect(page.locator('html')).to_have_attribute('lang', 'fa')
    page.locator('.nav-btn[data-view=settings]').click()
    expect(panel.locator('input[value=cute]')).to_be_checked()
    expect(panel.locator('input[value=fa]')).to_be_checked()
    panel.locator('input[value=en]').check()
    expect(heading).to_have_text('Appearance')
    expect(page.locator('html')).to_have_attribute('lang', 'en')
    page.locator('.nav-btn[data-view=all]').click()
    expect(page.get_by_text('Design-assets.zip', exact=True)).to_be_visible()
    assert not errors, errors


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[1] / 'frontend' / 'dist'
    with ThreadingHTTPServer(('127.0.0.1', 0), partial(QuietHandler, directory=root)) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ.get('CHROMIUM') or os.environ.get('CHROMIUM_EXECUTABLE'), args=['--no-sandbox'])
            run(browser.new_page(viewport={'width': 790, 'height': 500}), f'http://127.0.0.1:{server.server_port}')
            browser.close()
        server.shutdown()
    print('PASS: theme switching, persistence, Persian with LTR layout, scrollbar styling and original filenames')
