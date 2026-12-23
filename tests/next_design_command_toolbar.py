"""Actual renderer command and toolbar behavior; not a native Windows claim."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE
ROOT=Path(__file__).resolve().parents[1]

def menu(page,name='View'):
    page.locator('.menu summary').filter(has_text=name).click()

def toolbar(page):
    menu(page);page.locator('#next-toolbar-customize').click()
    dialog=page.get_by_role('dialog',name='Customize Original toolbar');expect(dialog).to_be_visible();return dialog

def run(page,url,design):
    print("Testing",design,flush=True)
    page.add_init_script(BRIDGE+NEXT_BRIDGE+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{window.designReady=true}};window.go.main.App.ListDownloadTags=async()=>[{{name:'Fixture tag',jobIds:['older']}}];window.go.main.App.ListDownloadCategories=async()=>[{{name:'Fixture category',jobIds:['complete']}}];")
    page.goto(url+'?existing');expect(page.locator('[data-id=older]')).to_be_visible()
    if design=='original':
        menu(page)
        commands=page.get_by_role('button',name='Commands Ctrl+K',exact=True)
        expect(commands.locator('svg use')).to_have_attribute('href','#i-search')
        expect(commands.locator('svg')).to_have_attribute('aria-hidden','true')
        customize=page.get_by_role('button',name='Customize toolbar…',exact=True)
        expect(customize.locator('svg use')).to_have_attribute('href','#i-sliders')
        expect(customize.locator('svg')).to_have_attribute('aria-hidden','true')
        commands.click()
        palette=page.get_by_role('dialog',name='Commands');expect(palette).to_be_visible();expect(palette.get_by_role('combobox')).to_be_focused()
        expect(palette.get_by_role('option',name='Create queue Queue')).to_be_visible();expect(palette.get_by_role('option',name='Review a media link Downloads')).to_be_visible()
        palette.get_by_role('combobox').press('Escape');expect(palette).to_have_count(0);expect(page.locator('.menu summary').filter(has_text='View')).to_be_focused()
        page.get_by_role('checkbox',name='Select Existing.zip',exact=True).check();dialog=toolbar(page);expect(dialog.get_by_role('button',name='Apply')).to_be_disabled();expect(dialog.get_by_role('button',name='Reset')).to_be_disabled()
        dialog.get_by_role('checkbox',name='Pause and resume controls').uncheck();dialog.get_by_role('button',name='Cancel').click();expect(page.locator('.action-strip .transfer-actions')).to_be_visible()
        dialog=toolbar(page);dialog.get_by_role('checkbox',name='Pause and resume controls').uncheck();dialog.get_by_role('checkbox',name='Current speed in toolbar').uncheck();dialog.get_by_role('button',name='Apply').click();expect(dialog).to_have_count(0)
        expect(page.locator('.action-strip .transfer-actions')).to_be_hidden();expect(page.locator('#global-speed')).to_be_hidden();expect(page.locator('#new-download')).to_be_visible()
        page.reload();expect(page.locator('[data-id=older]')).to_be_visible();page.get_by_role('checkbox',name='Select Existing.zip',exact=True).check();expect(page.locator('.action-strip .transfer-actions')).to_be_hidden()
        menu(page,'Downloads');expect(page.locator('button[data-command="pause-all"]')).to_be_visible();page.locator('.menu summary').filter(has_text='Downloads').click()
        dialog=toolbar(page);dialog.get_by_role('button',name='Reset').click();expect(dialog.get_by_role('button',name='Apply')).to_be_enabled();dialog.get_by_role('button',name='Apply').click();expect(page.locator('.action-strip .transfer-actions')).to_be_visible()
    # Named views guarantee one visible actual row, not only a scope heading.
    for title,filename,other in (('Fixture tag','Existing.zip','Complete.zip'),('Fixture category','Complete.zip','Existing.zip')):
        page.locator('[data-view=collections]').click()
        card=page.locator('.next-collection-card').filter(has_text=title)
        expect(card).to_contain_text('1 file')
        expect(card.get_by_role('button',name='Delete')).to_have_count(0)
        card.get_by_role('button',name='View downloads: '+title).click()
        expect(page.locator('#next-collection-scope')).to_contain_text('Collection: '+title)
        expect(page.locator('.v2-download-heading h1' if design=='v2' else '#page-title')).to_have_text(title)
        expect(page.locator('.nav-btn[data-view=collections]')).to_have_attribute('aria-current','page')
        expect(page.locator('.nav-btn[data-view=all]')).not_to_have_attribute('aria-current','page')
        expect(page.get_by_role('checkbox',name='Select '+filename,exact=True)).to_be_visible()
        expect(page.get_by_role('checkbox',name='Select '+other,exact=True)).to_have_count(0)
        expect(page.get_by_role('checkbox',name='Select Failed.zip',exact=True)).to_have_count(0)
        expect(page.locator('#download-list .download-row')).to_have_count(1)
        page.get_by_role('button',name='Show all downloads').click()
    # Global search must reset both explicit collection scope and local type filter.
    page.locator('[data-view=collections]').click();page.locator('.next-collection-card').filter(has_text='Documents').get_by_role('button',name='View downloads').click()
    expect(page.locator('#next-collection-scope')).to_be_visible();expect(page.locator('[data-id=failed]')).to_have_count(0)
    page.locator('#file-type-filter').evaluate("el=>{el.value='documents';el.dispatchEvent(new Event('change',{bubbles:true}))}")
    page.keyboard.press('Control+k');palette=page.locator('#next-original-command-palette' if design=='original' else '#v2-command-palette');expect(palette).to_be_visible()
    field=palette.get_by_role('combobox');field.evaluate('(el)=>{el.value="Failed.zip";el.dispatchEvent(new Event("input",{bubbles:true}))}');expect(field).to_have_value('Failed.zip');option=palette.get_by_role('option',name='Search downloads' if design=='original' else 'Match downloads');option.click()
    if design=='v2':
        expect(page.locator('[data-id=failed]')).to_have_count(0);expect(page.locator('#next-collection-scope')).to_be_visible();expect(page.locator('#file-type-filter')).to_have_value('documents');expect(page.locator('#search')).to_have_value('Failed.zip')
        expect(page.get_by_role('button',name='Clear search',exact=True)).to_be_visible();page.get_by_role('button',name='Clear search',exact=True).click();expect(page.locator('#search')).to_have_value('');expect(page.get_by_role('button',name='Clear search',exact=True)).not_to_be_visible()
        expect(page.locator('.v2-quiet-search')).to_be_hidden()
    else:
        expect(page.locator('[data-id=failed]')).to_be_visible();expect(page.locator('#next-collection-scope')).to_be_hidden();expect(page.locator('#file-type-filter')).to_have_value('all');expect(page.locator('#search')).to_have_value('Failed.zip')
    assert not page.evaluate("fixture.calls.some(c=>['remove','confirmed-media'].includes(c[0]))")

with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT/'frontend/dist')) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
        for design in ('original','v2'):
            page=browser.new_page(viewport={'width':1024,'height':690});run(page,f'http://127.0.0.1:{server.server_port}/',design);page.close()
        browser.close()
print('PASS: Original discoverable command palette, group/keyboard/focus, toolbar cancel/apply/reset/reload and preserved menu actions; named tag/category scope exposes only its exact file checkbox, and global search across hidden collection/type filters in both designs.')
