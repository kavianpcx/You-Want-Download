"""Real Chromium menu/dialog tests against the same HTML/CSS/JS shipped in Wails.
Mocked native bridge is used only for the OS APIs and download data.
"""
from pathlib import Path
from playwright.sync_api import expect, sync_playwright
import os
import re

UI = Path(__file__).resolve().parents[1] / 'frontend' / 'dist' / 'index.html'


def assert_selected_option(page, trigger, value):
    popup = page.locator('#' + trigger.get_attribute('aria-controls'))
    selected = popup.locator('[role="option"][aria-selected="true"]')
    actual = selected.all_text_contents()
    assert actual == [value], ("YWD dropdown selected indicator regression", value, actual)
    # This application paints a visible checkmark using the selected attribute.
    assert selected.evaluate(
        "(node) => getComputedStyle(node, '::after').borderRightStyle"
    ) == 'solid'


def choose_option(page, label, value):
    trigger = page.get_by_role('combobox', name=label)
    trigger.click()
    page.get_by_role('option', name=value, exact=True).click()
    assert trigger.get_attribute('aria-expanded') == 'false'
    trigger.click()
    assert_selected_option(page, trigger, value)
    trigger.press('Escape')


def main():
    html = UI.read_text()
    css = (UI.parent / 'styles.css').read_text()
    list_css = (UI.parent / 'download-list.css').read_text()
    js = (UI.parent / 'app.js').read_text().replace("const preview = params.has('preview');", 'const preview = true;')
    updates_js = (UI.parent / 'updates.js').read_text()
    paste_css = (UI.parent / 'paste.css').read_text()
    paste_js = (UI.parent / 'paste.js').read_text()
    html = re.sub(r'<meta http-equiv="Content-Security-Policy"[^>]+>', '', html)
    html = html.replace('<link rel="stylesheet" href="styles.css">', '<style>' + css + '</style>')
    html = html.replace('<link rel="stylesheet" href="download-list.css">', '<style>' + list_css + '</style>')
    html = html.replace('<link rel="stylesheet" href="paste.css">', '<style>' + paste_css + '</style>')
    for script in ('updates.js', 'app.js', 'paste.js'):
        html = html.replace(f'<script defer src="{script}"></script>', '')
    review_fixture = "mock.ReviewPastedLinks = async value => [{url: value.trim(), status: 'valid'}];"
    html = html.replace('</body>', '<script>' + updates_js + '\n' + js + '\n' + review_fixture + '\n' + paste_js + '</script></body>')
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, executable_path=os.environ.get('CHROMIUM_EXECUTABLE'), args=['--no-sandbox'])
        page = browser.new_page(viewport={'width': 1080, 'height': 720}, device_scale_factor=1)
        page.set_default_timeout(5500)
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.set_content(html, wait_until='load')
        assert page.locator('.download-row').count() == 4
        assert page.locator('.window-chrome').is_visible()
        page.get_by_role('button', name='Maximize').click()
        assert page.get_by_role('button', name='Restore').is_visible()
        page.get_by_role('button', name='Restore').click()
        assert page.get_by_role('button', name='Maximize').is_visible()
        assert page.locator('.window-title').evaluate("element => getComputedStyle(element).getPropertyValue('--wails-draggable').trim()") == 'drag'
        page.locator('.window-title').dblclick()
        assert page.get_by_role('button', name='Restore').is_visible()
        page.get_by_role('button', name='Restore').click()
        page.get_by_role('button', name='Minimize').click()
        page.get_by_role('button', name='Close app window',exact=True).click()
        # Navigate all library views and ensure true display switching.
        for label,title in [('Downloading','Downloading'),('Completed','Completed'),('Failed','Failed'),('All downloads','All downloads')]:
            page.get_by_role('navigation', name='Main sections').get_by_role('button', name=label).click()
            assert page.locator('#page-title').text_content() == title, (label, page.locator('#page-title').text_content(), errors)
            assert page.locator('.nav-btn.selected').count() == 1
        page.locator('.menu').filter(has=page.locator('summary',has_text='View')).locator('summary').click()
        page.get_by_role('button',name='Waiting or paused').click()
        assert page.locator('#page-title').text_content() == 'Waiting or paused'
        page.get_by_role('button',name='All downloads',exact=True).click()
        # Test each actual top-level application menu; buttons must do something.
        for top in ['Tasks', 'Downloads', 'View', 'Tools', 'Help']:
            menu = page.locator('.menu').filter(has=page.locator('summary',has_text=top))
            menu.locator('summary').click()
            assert menu.get_attribute('open') is not None, f'{top} menu did not open'
            assert menu.locator('.menu-pop button').count() >= 2
            menu.locator('summary').click()
        page.locator('.menu').filter(has=page.locator('summary',has_text='Tools')).locator('summary').click()
        page.locator('[data-command=connection]').click()
        assert page.locator('#settings-screen').is_visible()
        assert page.locator('[data-setting-group=connection]').is_visible()
        assert page.locator('#settings-segments').input_value() == '4'
        choose_option(page, 'Default connections per file', '8')
        choose_option(page, 'Network routing mode', 'Combine adapters')
        assert page.locator('#network-controls').is_visible()
        assert page.locator('#network-adapters .adapter-item').count() == 2
        page.locator('#network-adapters input').first.check()
        page.locator('#refresh-adapters').click()
        assert page.locator('#network-adapters input').first.is_checked()
        connection_picker = page.get_by_role('combobox', name='Default connections per file')
        connection_picker.click()
        popup = page.locator('#' + connection_picker.get_attribute('aria-controls'))
        assert popup.is_visible()
        assert popup.evaluate("element => getComputedStyle(element).backgroundColor") == 'rgb(28, 38, 52)'
        connection_picker.press('Escape')
        assert connection_picker.get_attribute('aria-expanded') == 'false'
        connection_picker.press('ArrowDown')
        connection_picker.press('ArrowDown')
        connection_picker.press('Enter')
        assert page.locator('#settings-segments').input_value() == '10'
        connection_picker.click()
        assert_selected_option(page, connection_picker, '10')
        connection_picker.press('Escape')
        page.get_by_role('tab', name='Save To').click()
        assert page.locator('#settings-download-dir').input_value()
        page.locator('#choose-download-dir').click()
        assert page.locator('#settings-download-dir').input_value() == 'C:\\Selected Downloads'
        page.locator('#settings-separate-programs').check()
        page.locator('#choose-programs-dir').click()
        assert page.locator('#settings-programs-dir').input_value() == 'C:\\Selected Downloads'
        page.get_by_role('tab', name='Downloads').click()
        choose_option(page, 'Retries per segment', '3')
        page.locator('#settings-speed-limit').fill('512')
        page.get_by_role('tab', name='Proxy / SOCKS').click()
        assert page.locator('#settings-proxy').is_visible()
        page.get_by_role('button', name='Save settings').click()
        expect(page.locator('#toast')).to_be_visible()
        assert 'saved' in page.locator('#toast').text_content().lower()
        assert 'saved' in page.locator('#toast-status').text_content().lower()
        expect(page.locator('#toast')).not_to_be_visible(timeout=3400)
        assert 'saved' in page.locator('#settings-saved-hint').text_content().lower()
        page.get_by_role('button', name='Updates').click()
        page.locator('#check-update').click()
        assert 'Preview only' in page.locator('#update-status').text_content()
        page.get_by_role('button', name='All downloads').click()
        # URL-only modal auto-fills from native clipboard, advanced options are hidden.
        page.locator('#new-download').click()
        assert page.locator('#add-dialog').is_visible()
        assert page.locator('#add-url').input_value() == 'https://example.com/from-clipboard.zip'
        assert page.locator('#add-advanced').get_attribute('open') is None
        page.locator('#add-url').fill('https://example.com/my-archive.zip')
        expect(page.locator('#paste-rows bdi')).to_have_text('https://example.com/my-archive.zip')
        page.locator('#add-advanced summary').click()
        assert page.locator('#add-connections').input_value() == '10'
        choose_option(page, 'Connections per file', '2 connections')
        page.locator('#add-checksum').evaluate('(field, value) => { field.value = value; }', 'a' * 64)
        page.get_by_role('button', name='Start selected now').click()
        assert page.locator('.download-row').count() == 5
        page.get_by_role('grid', name='Downloads').locator('.download-row').first.locator('.file-text').click()
        assert page.locator('#details').is_visible()
        assert page.locator('#detail-connections').input_value() == '2'
        assert page.locator('#detail-name').text_content() == 'my-archive.zip'
        assert page.locator('#detail-checksum').text_content() == 'SHA-256 supplied'
        choose_option(page, 'Connections for selected download', '4')
        assert page.locator('#details').is_visible(), 'Escape should close only this dropdown'
        page.locator('#save-connections').click()
        assert page.locator('#detail-connections').input_value() == '4'
        page.locator('#action-pause').click()
        page.locator('#action-resume').click()
        page.locator('#search').evaluate("field => { field.value = 'Project-backup'; field.dispatchEvent(new Event('input', {bubbles:true})); }")
        assert page.locator('.download-row').count() == 1
        page.locator('#search').evaluate("field => { field.value = ''; field.dispatchEvent(new Event('input', {bubbles:true})); }")
        assert page.locator('.download-row').count() == 5
        # Working Tasks-menu Add from Clipboard, then Downloads-menu Pause All.
        page.locator('.menu').filter(has=page.locator('summary',has_text='Tasks')).locator('summary').click()
        page.locator('[data-command=clipboard]').click()
        assert page.locator('#add-url').input_value() == 'https://example.com/from-clipboard.zip'
        page.locator('[data-paste-dismiss]').first.click()
        page.locator('.menu').filter(has=page.locator('summary',has_text='Downloads')).locator('summary').click()
        page.locator('[data-command=pause-all]').click()
        assert page.locator('.download-row').count() == 5
        assert errors == [], errors
        browser.close()
        print('UI PASS: all sections, five menus, clipboard prefill, advanced dialog, five settings tabs, adapters, settings persistence, queue controls, details, search')

if __name__ == '__main__':
    main()
