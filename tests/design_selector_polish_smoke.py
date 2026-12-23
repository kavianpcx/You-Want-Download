"""Test production design cards and the existing desktop restart entry point."""
from functools import partial
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright
from design_v2_settings_smoke import Handler, shell, select_native_language_control


def verify_geometry(card, width, locale):
    metrics = card.evaluate("""card => {
      const box = card.getBoundingClientRect();
      const bounds = el => {
       const r = el.getBoundingClientRect();
       return [r.left, r.right, r.top, r.bottom];
      };
      return {bounds: bounds(card), preview: bounds(card.querySelector('.v2-design-art')),
              label: bounds(card.querySelector('strong')),
              row: bounds(card.querySelector('.v2-design-option-heading')), help: bounds(card.querySelector('.v2-design-help')),
              horizontalOverflow: card.scrollWidth - card.clientWidth, width: box.width};
    }""")
    box, preview, label, row, help_box = [metrics[key] for key in ('bounds','preview','label','row','help')]
    assert metrics['horizontalOverflow'] <= 1, (width, locale, metrics)
    assert metrics['width'] >= 155, (width, locale, metrics)
    # Original is intentionally side-by-side at large viewport widths and
    # either design may be vertically stacked. Preview and all copy must be
    # disjoint in either arrangement; title must always precede help.
    assert row[3] <= help_box[2], (width, locale, metrics)
    assert (preview[3] <= row[2] or
            preview[1] <= min(row[0],help_box[0]) or
            preview[0] >= max(row[1],help_box[1])), (width, locale, metrics)
    for left, right, top, bottom in [preview, label, help_box]:
        assert box[0] - 1 <= left < right <= box[1] + 1 and box[2] - 1 <= top < bottom <= box[3] + 1, (width, locale, metrics)


def capture(page, name, selector=None):
    if output := os.environ.get('YWD_SELECTOR_CAPTURE_DIR'):
        target = Path(output)
        target.mkdir(parents=True, exist_ok=True)
        surface = page.locator(selector) if selector else page
        surface.screenshot(path=str(target/f'{name}.png'), animations='disabled')


def verify(base):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, executable_path=os.environ.get('CHROMIUM_EXECUTABLE'), args=['--no-sandbox'])
        for is_v2 in (False, True):
            page = shell(base,browser,is_v2)
            page.locator('[data-settings-tab="appearance"]').click()
            picker = page.locator('#v2-design-picker')
            cards = picker.locator('.v2-design-option')
            expect(cards).to_have_count(2)
            current = cards.nth(1 if is_v2 else 0)
            alternate = cards.nth(0 if is_v2 else 1)
            expect(current).to_be_disabled()
            expect(current).to_have_attribute('aria-pressed','true')
            expect(current.locator('.v2-design-active')).to_have_text('In use')
            expect(picker.locator('.v2-design-default,.v2-design-marker')).to_have_count(0)
            expect(alternate).to_have_attribute('aria-pressed','false')
            expect(alternate).to_be_enabled()
            expect(picker.locator('.v2-design-art-original .v2-design-scene-inspector')).to_have_count(0)
            expect(picker.locator('.v2-design-art-v2 .v2-design-scene-inspector')).to_have_count(1)
            for width in (800,1024,1440):
                page.set_viewport_size({'width':width,'height':660 if width < 1440 else 900})
                for card in cards.all():
                    verify_geometry(card,width,'en')
            capture(page, 'v2-appearance' if is_v2 else 'original-appearance')
            alternate.focus()
            expect(alternate).to_be_focused()
            alternate.press('Enter')
            modal = page.get_by_role('dialog', name='Change interface design?')
            expect(modal).to_have_attribute('aria-describedby','v2-switch-note')
            expect(modal.locator('.v2-switch-target strong')).to_have_text('Original' if is_v2 else 'Version 2')
            cancel = modal.get_by_role('button',name='Cancel')
            expect(cancel).to_be_focused()
            capture(page, 'v2-switch-confirm' if is_v2 else 'original-switch-confirm')
            cancel.click()
            expect(modal).to_have_count(0)
            expect(alternate).to_be_focused()
            assert page.evaluate("!fixture.calls.some(([op])=>op==='switch')")
            alternate.click()
            modal.get_by_role('button',name='Apply and restart').click()
            target = 'original' if is_v2 else 'v2'
            page.wait_for_function("target=>fixture.calls.filter(([op,value])=>op==='switch'&&value===target).length===1",arg=target)
            page.close()

        page = shell(base,browser,True)
        page.set_viewport_size({'width':800,'height':650})
        for locale in ('fa','ar','de','fr','es','tr','ja','ko','zh-Hans'):
            page.locator('[data-settings-tab="general"]').click()
            select_native_language_control(page, locale)
            expect(page.locator('html')).to_have_attribute('lang',locale)
            page.locator('[data-settings-tab="appearance"]').click()
            picker = page.locator('#v2-design-picker')
            expect(picker.locator('.v2-design-intro')).not_to_have_text('Choose the layout you prefer.')
            expect(picker.locator('.v2-design-help').first).not_to_have_text('Classic layout with a menu bar and a compact download list.')
            for card in picker.locator('.v2-design-option').all():
                verify_geometry(card,800,locale)
        page.close()
        browser.close()


if __name__ == '__main__':
    directory = Path(__file__).resolve().parents[1]/'frontend'/'dist'
    server = ThreadingHTTPServer(('127.0.0.1',0),partial(Handler,directory=str(directory)))
    worker = Thread(target=server.serve_forever,daemon=True)
    worker.start()
    try:
        verify(f'http://127.0.0.1:{server.server_port}/')
        print('Original and V2 selector geometry, nine translations, keyboard, Cancel and Apply verified.')
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=3)
