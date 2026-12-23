"""Everyday interactions at the supported minimum window size, with a Wails fixture."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
import re
from pathlib import Path
from threading import Thread
from appearance_ui_smoke import run as appearance_preferences
from settings_scroll_ui_smoke import run as settings_scroll_layout
from playwright.sync_api import expect, sync_playwright


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


BRIDGE = r"""
const hooks={};
window.runtime={EventsOn:(name, fn)=>{hooks[name]=fn}};
const existing = location.search.includes('existing');
const settings={segments:4,concurrency:3,retries:2,downloadDirectory:'/downloads',autoPaste:!existing};
window.fixture={calls:[], clipboard:'https://files.example/single.zip', reject:false, jobs:existing?[
    {id:'older',fileName:'Existing.zip',url:'https://files.example/existing.zip',status:'downloading',downloaded:20,total:100,connections:4},
    {id:'failed',fileName:'Failed.zip',url:'https://files.example/failed.zip',status:'error',error:'Local fixture: connection interrupted',connections:4},
    {id:'complete',fileName:'Complete.zip',url:'https://files.example/complete.zip',status:'completed',connections:4},
]:[]};
const snapshot=()=>({version:'0.5.1',items:fixture.jobs,settings,queues:[]});
fixture.emit=()=>hooks['downloads:changed']?.(snapshot());
fixture.emitShowFailed=()=>hooks['downloads:show-failed']?.();
const transfer=(id,status,action)=>{
    fixture.calls.push([action,id]);
    const job=fixture.jobs.find(j=>j.id===id);
    job.status=status;job.error='';fixture.emit();
};
window.go={main:{App:{
    State:async()=>{
      if(location.search.includes('system-icons')&&!fixture.jobs.some(x=>x.id==='rar'))fixture.jobs.push(
        {id:'rar',fileName:'Sample.RAR',url:'https://files.example/sample.rar',status:'downloading',connections:4},
        {id:'markup',fileName:'Sample.HTML',url:'https://files.example/sample.html',status:'queued',connections:4},
        {id:'arbitrary',fileName:'Sample.url',url:'https://files.example/sample.url',status:'queued',connections:4});
      return snapshot();
    }, WindowIsMaximised:async()=>false,
    DownloadTypeIcon:location.search.includes('system-icons')?async ext=>{
      fixture.calls.push(['icon',ext]);
      return ext==='rar'||ext==='zip'?'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGPQyfv/HwAE/AKZA3hCDgAAAABJRU5ErkJggg==':ext==='html'?'https://example.test/untrusted-logo.png':'';
    }:undefined,
    UpdateSettings:async saved=>{if(fixture.settingReject)throw new Error('Folder is not writable.');fixture.calls.push(['save-settings',saved])},
    Clipboard:async()=>{fixture.calls.push(['clipboard']);return fixture.clipboard},
    ChooseDirectory:async()=>'/selected folder',
    BrowserSetupChoices:async()=>[{id:'chrome',name:'Google Chrome'},{id:'edge',name:'Microsoft Edge'},{id:'manual',name:'Manual setup'}],
    PrepareBrowserExtension:async id=>{
        fixture.calls.push(['prepare-browser',id]);
        return {directory:'/fixture/browser-extension',version:'0.4.3',page:id==='manual'?'':'edge://extensions/',opened:id!=='manual',nativeHandoff:id!=='manual'};
    },
    CopyBrowserSetupPath:async path=>fixture.calls.push(['copy-browser-path',path]),
    CopyBrowserExtensionsAddress:async id=>fixture.calls.push(['copy-browser-address',id]),
    RevealBrowserExtensionFolder:async()=>fixture.calls.push(['reveal-browser-folder']),
    OpenBrowserForExtensionSetup:async id=>{
        fixture.calls.push(['copy-address-and-open-browser',id]);
        if(fixture.rejectBrowserLaunch)throw new Error('Cannot start process');
    },

    ReviewPastedLinks:async input=>[...input.matchAll(/https?:\/\/[^\s,()]+/g)].map(([url])=>({url,status:'valid'})),
    AddReviewedDownloads:async req=>{
        fixture.calls.push(['batch',req]);
        if(fixture.rejectDuplicate&&req.duplicateAction!=='keep')throw new Error('YWD_DUPLICATE:-');
        if(fixture.reject)throw new Error('Local fixture: folder could not be written');
        return ['new'];
    },
    Add:async req=>{fixture.calls.push(['single',req]);return 'new'},
    Pause:async id=>transfer(id,'paused','pause'),
    Resume:async id=>transfer(id,'downloading','resume'),
    ResumePlain:async id=>fixture.calls.push(['resume-plain',id]),
    OpenDownloadInBrowser:async id=>fixture.calls.push(['open-download-browser',id]),
    ResumeOriginalLink:async(id,original,mirror)=>{
        const job=fixture.jobs.find(j=>j.id===id);
        if(job.url!==original || (job.mirrorUrl||'')!==mirror || job.queueHeld)throw new Error('Download changed');
        delete job.mirrorUrl;job.status='downloading';job.error='';
        fixture.calls.push(['original',id,original]);fixture.emit();
    },
    ShowFile:async id=>fixture.calls.push(['show file',id]),
    EditDownload:async (id,edit)=>{
        fixture.calls.push(['edit',id,edit]);
        const item=fixture.jobs.find(j=>j.id===id);
        if(edit.keepPartial&&fixture.rejectResumeLink)throw new Error('Cannot verify the same file. Saved progress was not changed.');
        if(edit.keepPartial)item.status='paused';
        if(edit.keepPartial && new URL(edit.url).origin!==new URL(item.url).origin) {
            item.mirrorUrl=edit.url;
        } else {
            if(edit.keepPartial) delete item.mirrorUrl;
            item.url=edit.url;
        }
        item.fileName=edit.fileName;item.directory=edit.directory;
        fixture.emit();return id;
    },
    RemoveFromQueue:async ids=>{
        fixture.calls.push(['remove-queue',ids]);
        for(const j of fixture.jobs.filter(j=>ids.includes(j.id))){
          delete j.queueId;j.queueHeld=false;j.status='paused';
        }
        fixture.emit();
    },
    Remove:async id=>{fixture.calls.push(['remove',id]);fixture.jobs=fixture.jobs.filter(j=>j.id!==id);fixture.emit()}
}}};
"""


def single_and_bulk(page, base):
    page.goto(base)
    dialog=page.get_by_role('dialog', name='Add links')
    page.get_by_role('button',name='Add URL',exact=False).first.click()
    expect(dialog.locator('#paste-rows bdi[title="https://files.example/single.zip"]')).to_have_text('https://files.example/single.zip')
    page.keyboard.press('Escape')
    expect(dialog).not_to_be_visible()
    page.evaluate("fixture.clipboard='Project links (https://files.example/one.zip) https://files.example/two.zip'")
    page.keyboard.press('Control+Shift+v')
    expect(dialog.locator('#paste-summary')).to_have_text('2 ready to review')
    dialog.locator('#paste-review-toggle').click()
    expect(dialog.locator('#paste-summary')).to_have_text('2 selected')
    toggle=dialog.get_by_role('checkbox', name='Select all addable')
    toggle.press('Space')
    expect(dialog.locator('#paste-summary')).to_have_text('0 selected')
    expect(dialog.get_by_role('button',name='Download now')).to_be_disabled()
    dialog.get_by_role('checkbox',name='Select link 2').press('Space')
    expect(toggle).to_have_js_property('indeterminate',True)
    dialog.get_by_role('button',name='Change folder').click()
    start=dialog.get_by_role('button',name='Download now')
    assert start.evaluate("e=>e.getBoundingClientRect().bottom<=innerHeight"), 'Start clipped at 790×500'
    page.evaluate('fixture.reject=true')
    start.click()
    expect(dialog.get_by_text('Local fixture: folder could not be written')).to_be_visible()
    expect(dialog.get_by_role('checkbox',name='Select link 2')).to_be_checked()
    expect(dialog.get_by_role('textbox', name='Save to')).to_have_value('/selected folder')
    page.evaluate('fixture.reject=false')
    start.click()
    expect(dialog).not_to_be_visible()
    verb,req=page.evaluate("fixture.calls.at(-1)")
    prior=page.evaluate("fixture.calls.at(-2)[1]")
    assert prior['operationId']==req['operationId'] and len(req['operationId'])>=16
    assert verb=='batch' and req.pop("operationId") and req=={'urls':['https://files.example/two.zip'],'directory':'/selected folder','hold':False}


def existing_profile(page, base):
    page.goto(base+'?existing')
    listbox=page.get_by_role('grid',name='Downloads')
    row=listbox.get_by_role('row',name='Existing.zip',exact=False)
    expect(row).to_be_visible()
    row.press('Enter')
    expect(row).to_be_focused(timeout=1000)
    row.evaluate("el=>window.originalDownloadRow=el")
    page.evaluate('fixture.emit()')
    assert row.evaluate("el=>el===window.originalDownloadRow"), 'identical tick replaced the active row'
    page.evaluate('fixture.jobs[0].downloaded=35;fixture.emit()')
    # Original compact mode merges the honest percentage into status; wide
    # table retains the dedicated progress column. Exactly one is visible.
    metric=row.locator('.original-compact-transfer:visible,.progress-description:visible')
    expect(metric).to_have_count(1)
    expect(metric).to_contain_text('35%')
    expect(row).to_be_focused(timeout=1000)
    page.locator('#action-pause').click()
    expect(row.get_by_text('Paused')).to_be_visible()
    page.locator('#action-resume').click()
    expect(row.get_by_text('Downloading')).to_be_visible()
    assert page.evaluate("fixture.calls") == [['pause','older'],['resume','older']]
    page.keyboard.press('Control+n')
    dialog=page.get_by_role('dialog',name='Add links')
    text=dialog.get_by_role('textbox',name='Links')
    expect(text).to_have_value('')
    assert 'clipboard' not in [call[0] for call in page.evaluate('fixture.calls')]
    text.fill('https://files.example/one.zip')
    dialog.locator('#add-advanced summary').click()
    expect(dialog.locator('#add-connections')).to_have_count(0)
    expect(dialog).to_be_visible()


def filtered_actions(page, base):
    page.goto(base+'?existing')
    listbox=page.get_by_role('grid',name='Downloads')
    failed=listbox.get_by_role('row',name='Failed.zip',exact=False)
    failed.click()
    expect(page.locator('#detail-error')).to_have_text('Local fixture: connection interrupted')
    expect(page.locator('#action-resume')).to_be_enabled()
    page.get_by_role('navigation',name='Main sections').get_by_role('button',name='Completed').click()
    expect(failed).not_to_be_visible()
    expect(page.locator('#action-resume')).to_be_disabled(timeout=1000)
    expect(page.locator('#selection-count')).to_have_text('0 selected · 1 hidden by filters')
    page.get_by_role('navigation',name='Main sections').get_by_role('button',name='All downloads').click()
    expect(page.locator('#action-resume')).to_be_enabled()


def completed_double_click(page, base):
    page.goto(base+'?existing')
    complete=page.get_by_role('grid',name='Downloads').get_by_role('row',name='Complete.zip',exact=False)
    complete.dblclick()
    page.wait_for_function("() => fixture.calls.some(c=>c[0]==='show file')", timeout=1000)
    assert page.evaluate('fixture.calls') == [['show file','complete']]
    page.reload()
    complete.click()
    expect(page.locator('#details-title')).to_have_text('Complete.zip', timeout=1500)
    assert page.evaluate('fixture.calls') == []


def command_bar_and_categories(page, base):
    page.goto(base+'?existing')
    listbox=page.get_by_role('grid',name='Downloads')
    page.evaluate("fixture.jobs.push({id:'video',fileName:'Sample.MP4',url:'https://files.example/sample',status:'completed',connections:4});fixture.emit()")
    clip=listbox.get_by_role('row',name='Sample.MP4',exact=False)
    expect(clip).to_be_visible()
    expect(clip.locator('.file-icon')).to_have_attribute('data-file-type','video')
    expect(listbox.get_by_role('row',name='Existing.zip',exact=False).locator('.file-icon')).to_have_attribute('data-file-type','archives')
    expect(page.get_by_role('button',name='Queues',exact=True)).to_have_count(1)
    expect(page.get_by_role('button',name='Named queues',exact=True)).to_have_count(0)
    clip.click()
    clip.get_by_text('Sample.MP4',exact=True).click(button='right')
    expect(page.get_by_role('menuitem',name='Open folder')).to_be_enabled()

    context = page.get_by_role('menu',name='Download actions')
    expect(context.get_by_role('menuitem',name='Pause',exact=True)).to_have_count(0)
    expect(context.get_by_role('menuitem',name='Resume',exact=True)).to_have_count(0)
    for action, glyph in [('Open folder','folder'),('Add to queue…','queue'),('Properties…','info'),('Remove…','trash')]:
        option = context.get_by_role('menuitem',name=action,exact=True)
        expect(option.locator('svg use').first).to_have_attribute('href','#i-'+glyph)
        expect(option.locator('svg').first).to_have_attribute('aria-hidden','true')

    page.keyboard.press('Escape')
    typ=page.get_by_role('combobox',name='File type')
    typ.click()
    page.get_by_role('option',name='Archives',exact=True).click()
    expect(clip).not_to_be_visible()
    expect(page.get_by_role('menu',name='Download actions')).not_to_be_visible()
    expect(page.locator('#select-visible')).not_to_be_checked()
    typ.press('ArrowDown')
    page.get_by_role('option',name='Video',exact=True).click()
    expect(clip).to_be_visible()
    page.get_by_role('textbox',name='Search downloads').fill('does not match')
    expect(clip).not_to_be_visible()
    page.get_by_role('button',name='Clear search and file type').click()
    expect(typ).to_have_text('All types')
    expect(clip).to_be_visible()
    for width in [1010,790,640,480]:
        page.set_viewport_size({'width':width,'height':500})
        for control in [page.locator('#new-download'),page.locator('#open-named-queues'),typ,listbox]:
            expect(control).to_be_visible()
            assert control.evaluate('e=>{const b=e.getBoundingClientRect();return b.left>=0 && b.right<=innerWidth && b.bottom<=innerHeight}'), f'Control clipped at {width}px'
    page.get_by_role('navigation',name='Preferences').get_by_role('button',name='Settings').click()
    expect(typ).to_be_hidden()
    expect(page.get_by_role('button',name='Settings',exact=True)).to_have_attribute('aria-current','page')


def row_actions_and_ten_selected(page, base):
    page.goto(base+'?existing')
    grid=page.get_by_role('grid',name='Downloads')
    existing=grid.get_by_role('row',name='Existing.zip',exact=False)
    existing.get_by_role('button',name='Pause Existing.zip').click()
    expect(existing.get_by_role('button',name='Resume Existing.zip')).to_be_visible()
    existing.get_by_role('button',name='Resume Existing.zip').click()
    expect(existing.get_by_role('button',name='Pause Existing.zip')).to_be_visible()
    expect(existing).to_have_attribute('aria-selected','false')
    page.evaluate('''() => {
      fixture.calls=[];
      for(let n=0;n<10;n++){fixture.jobs.push({id:'group-'+n,fileName:'Queue item '+n+'.zip',url:'https://files.example/'+n,status:'downloading',total:100,downloaded:55});}
      fixture.emit();
    }''')
    grid.get_by_text('Queue item 0.zip',exact=True).click()
    grid.get_by_text('Queue item 9.zip',exact=True).click(modifiers=['Shift'])
    expect(page.locator('#selection-count')).to_have_text('10 selected')
    page.locator('#action-pause').click()
    expect(grid.get_by_role('button',name='Resume Queue item 9.zip')).to_be_visible()
    assert page.evaluate('fixture.calls') == [['pause','group-'+str(n)] for n in range(10)]
    grid.get_by_text('Queue item 4.zip',exact=True).click(button='right')
    menu=page.get_by_role('menu',name='Download actions')
    expect(menu).to_be_visible()
    expect(page.locator('#selection-count')).to_have_text('10 selected')
    page.evaluate("window.openYwdQueueAssignment=ids=>fixture.calls.push(['queue-choice',ids])")
    menu.get_by_role('menuitem',name='Add to queue…').click()
    assert page.evaluate('fixture.calls.at(-1)') == ['queue-choice',['group-'+str(n) for n in range(10)]]
    grid.get_by_role('checkbox',name='Select Queue item 2.zip').uncheck()
    expect(page.locator('#selection-count')).to_have_text('9 selected')
    grid.get_by_text('Queue item 4.zip',exact=True).click(button='right')
    menu.get_by_role('menuitem',name='Remove selected…').click()
    removal = page.get_by_role('dialog', name='Remove from list?')
    expect(removal.get_by_text('Remove 9 downloads from the list?')).to_be_visible()
    expect(removal.get_by_text('Downloaded files will not be deleted.')).to_be_visible()
    expect(removal.get_by_role('button', name='Cancel')).to_be_focused()
    page.keyboard.press('Escape')
    expect(removal).not_to_be_visible()
    assert not page.evaluate("fixture.calls.some(c=>c[0]==='remove')")
    grid.get_by_text('Queue item 4.zip',exact=True).click(button='right')
    menu.get_by_role('menuitem',name='Remove selected…').click()
    removal.get_by_role('button',name='Remove',exact=True).click()
    expect(grid.get_by_text('Queue item 4.zip',exact=True)).not_to_be_visible()
    expect(grid.get_by_text('Queue item 2.zip',exact=True)).to_be_visible()
    complete=grid.get_by_role('row',name='Complete.zip',exact=False)
    complete.press('Shift+F10')
    menu.get_by_role('menuitem',name='Open folder').click()
    assert page.evaluate('fixture.calls.at(-1)') == ['show file','complete']


def file_details_show_only_visible_selected_row(page, base):
    page.goto(base+'?existing')
    grid=page.get_by_role('grid',name='Downloads')
    grid.get_by_role('checkbox',name='Select Failed.zip').check()
    grid.get_by_role('checkbox',name='Select Complete.zip').check()
    page.get_by_role('navigation',name='Main sections').get_by_role('button',name='Failed').click()
    expect(page.locator('#details')).not_to_be_visible()
    grid.get_by_text('Failed.zip',exact=True).click()
    expect(page.locator('#details-title')).to_have_text('Failed.zip')
    expect(page.locator('#detail-connections')).to_have_count(0)
    expect(grid.get_by_role('columnheader').filter(has_text='CONN.')).to_have_count(0)


def native_type_icons(page, base):
    page.goto(base+'?existing&system-icons')
    listing=page.locator('#download-list')
    expect(listing.locator('.windows-file-icon')).to_have_count(4)
    rar=listing.locator('[data-id=rar]')
    expect(rar.get_by_text('Sample.RAR',exact=True)).to_be_visible()
    expect(rar.locator('.windows-file-icon')).to_be_visible()
    assert rar.locator('.windows-file-icon').evaluate("el=>el.complete&&el.naturalWidth===1")
    assert listing.locator('[data-id=markup] .file-icon svg').count() == 1
    assert listing.locator('[data-id=arbitrary] .file-icon svg').count() == 1
    assert page.evaluate("fixture.calls.filter(c=>c[0]==='icon').map(c=>c[1]).sort()") == ['html','rar','zip']
    page.evaluate("fixture.jobs[0].downloaded=35;fixture.emit()")
    expect(listing.locator('.windows-file-icon')).to_have_count(4)
    assert page.evaluate("fixture.calls.filter(c=>c[0]==='icon').length") == 3


def checkboxes_never_open_details(page, base):
    page.goto(base+'?existing')
    grid=page.get_by_role('grid',name='Downloads')
    details=page.locator('#details')
    expect(grid.get_by_text('Existing.zip',exact=True)).to_be_visible()
    page.evaluate("""() => {
        for(let i=1;i<=20;i++) fixture.jobs.push({
            id:'batch-'+i,fileName:'Bulk '+i+'.zip',url:'https://files.example/'+i+'.zip',
            status:'paused',connections:4
        });
        fixture.jobs[1].error='A long detail. '.repeat(60);
        fixture.emit();
    }""")
    first=grid.get_by_role('checkbox',name='Select Existing.zip',exact=True)
    header=page.locator('#select-visible')
    style="el=>[getComputedStyle(el).appearance,getComputedStyle(el).borderRadius,getComputedStyle(el,'::before').content]"
    assert first.evaluate(style)[:2] == ['none','4px']
    assert header.evaluate(style)[:2] == ['none','4px']
    first.press('Space')
    expect(first).to_be_checked()
    expect(header).to_have_js_property('indeterminate',True)
    assert first.evaluate(style)[2] == '""'
    assert header.evaluate(style)[2] == '""'
    assert first.evaluate("el=>el.matches(':focus-visible')")

    expect(details).not_to_be_visible()
    grid.get_by_role('checkbox',name='Select Bulk 17.zip',exact=True).click(modifiers=['Shift'])
    expect(page.locator('#selection-count')).to_have_text('20 selected')
    expect(details).not_to_be_visible()
    page.locator('#select-visible').check()
    expect(page.locator('#selection-count')).to_have_text('23 selected')
    expect(details).not_to_be_visible()
    page.locator('#select-visible').uncheck()
    expect(first).not_to_be_checked()
    failed=grid.get_by_role('row',name='Failed.zip',exact=False)
    failed.press('Space')
    expect(details).not_to_be_visible()
    failed.press('Enter')
    expect(details).to_be_visible()
    expect(page.locator('#details-title')).to_have_text('Failed.zip')
    assert details.evaluate("el=>el.scrollHeight>el.clientHeight&&getComputedStyle(el).scrollbarWidth==='thin'")
    expect(page.locator('[data-view=all] use')).to_have_attribute('href','#i-download-library')
    page.locator('#close-details').click()
    expect(details).not_to_be_visible()
    expect(grid.get_by_role('checkbox',name='Select Failed.zip')).to_be_checked()
    grid.get_by_text('Existing.zip',exact=True).click()
    expect(page.locator('#details-title')).to_have_text('Existing.zip')
    grid.get_by_role('checkbox',name='Select Failed.zip').check()
    first.uncheck()
    page.evaluate("fixture.jobs[0].downloaded += 1; fixture.emit()")
    expect(details).not_to_be_visible()
    expect(grid.get_by_role('checkbox',name='Select Failed.zip')).to_be_checked()


def app_menu_and_settings_chrome(page, base):
    page.goto(base+'?existing')
    expect(page.locator('#browser-offer')).to_have_count(0)
    expect(page.get_by_role('button',name='Set up in browser')).not_to_be_visible()
    expected=['Tasks','Downloads','View','Tools','Help']
    tabs=page.locator('.app-menu summary')
    menu_icons={}
    for index,name in enumerate(expected):
        tab=tabs.nth(index)
        expect(tab).to_have_text(name)
        menu_icons[name]=tab.locator('use').get_attribute('href')
        tab.press('Enter')
        for action in tab.locator('..').get_by_role('button').all():
            expect(action.locator('svg use')).to_have_attribute('href',re.compile(r'^#i-'))
        tab.press('Enter')
    assert len(set(menu_icons.values())) == 5
    tools=tabs.nth(3)
    tools.click()
    page.get_by_role('button',name='Options / Settings').click()
    option=page.locator('#settings-autopaste')
    expect(option).not_to_be_checked()
    assert option.evaluate("el=>getComputedStyle(el).appearance")=='none'
    option.press('Space')
    expect(option).to_be_checked()
    expect(page.get_by_role('button',name='Set up in browser')).to_be_visible()
    page.get_by_role('tab',name='Connection').click()
    expect(page.get_by_role('button',name='Set up in browser')).not_to_be_visible()
    mode=page.get_by_role('combobox',name='Network routing mode')
    mode.press('ArrowDown')
    expect(page.get_by_role('option',name='Combine adapters')).to_be_visible()
    mode.press('End')
    mode.press('Enter')
    expect(mode).to_have_text('Combine adapters')
    page.get_by_role('navigation',name='Preferences').get_by_role('button',name='Updates',exact=True).click()
    page.get_by_role('dialog',name='Unsaved settings').get_by_role('button',name='Leave without saving').click()
    expect(page.get_by_role('button',name='Check for updates').locator('use')).to_have_attribute('href','#i-update-check')


def inline_extension_setup(page, base):
    page.goto(base)
    page.get_by_role('button',name='Settings',exact=True).click()
    page.get_by_role('button',name='Set up in browser').click()
    dialog=page.get_by_role('dialog',name='Browser integration')
    expect(dialog).to_be_visible()
    chooser=dialog.get_by_role('combobox',name='Browser',exact=True)
    expect(chooser).to_be_enabled()
    chooser.press('ArrowDown')
    expect(dialog.get_by_role('option',name='Microsoft Edge')).to_be_visible()
    assert page.evaluate('fixture.calls') == [], 'Preparation began without consent'
    chooser.press('ArrowDown')
    chooser.press('Enter')
    expect(chooser).to_have_text('Microsoft Edge')
    expect(dialog.get_by_text('Load unpacked',exact=False)).to_be_hidden()
    dialog.get_by_role('button',name='Set up extension',exact=True).click()
    expect(dialog.get_by_text('Load unpacked',exact=False)).to_be_visible()
    expect(dialog.locator('#browser-setup-status')).to_have_text('Desktop connector ready. Browser connection not yet verified.')
    assert page.evaluate('fixture.calls') == [['prepare-browser','edge']]
    expect(dialog.get_by_role('textbox',name='Prepared extension folder')).to_have_value('/fixture/browser-extension')
    dialog.get_by_role('button',name='Copy folder path').click()
    expect(dialog.get_by_text('Folder path copied.',exact=False)).to_be_visible()
    expect(dialog.locator('#browser-setup-status')).to_have_text('Desktop connector ready. Browser connection not yet verified.')
    expect(dialog.get_by_role('button',name='Reopen browser')).to_be_hidden()
    dialog.get_by_text('Troubleshooting',exact=True).click()
    dialog.get_by_role('button',name='Show prepared folder').click()
    expect(dialog.get_by_text('Prepared folder opened.',exact=False)).to_be_visible()
    dialog.get_by_role('button',name='Reopen browser').click()
    expect(dialog.locator('#browser-setup-feedback')).to_have_text('Address copied. Paste it into the browser address bar and press Enter.')
    expect(dialog.get_by_role('textbox',name='Extensions address')).to_have_value('edge://extensions/')
    dialog.get_by_role('button',name='Copy address',exact=True).click()
    expect(dialog.locator('#browser-setup-feedback')).to_have_text('Extensions address copied. Paste it into the browser address bar.')
    page.evaluate('fixture.rejectBrowserLaunch=true')
    dialog.get_by_role('button',name='Reopen browser').click()
    expect(dialog.locator('#browser-setup-feedback')).to_have_text('Open the selected browser manually, then copy and paste the Extensions address.')
    expect(dialog.get_by_role('button',name='Copy address',exact=True)).to_be_enabled()
    assert page.evaluate('fixture.calls') == [['prepare-browser','edge'],['copy-browser-path','/fixture/browser-extension'],['reveal-browser-folder'],['copy-address-and-open-browser','edge'],['copy-browser-address','edge'],['copy-address-and-open-browser','edge']]
    page.keyboard.press('Escape')
    expect(dialog).not_to_be_visible()


def manual_extension_preparation(page, base):
    page.goto(base)
    page.get_by_role('button',name='Settings',exact=True).click()
    page.get_by_role('button',name='Set up in browser').click()
    dialog=page.get_by_role('dialog',name='Browser integration')
    chooser=dialog.get_by_role('combobox',name='Browser',exact=True)
    expect(chooser).to_be_enabled()
    chooser.press('ArrowDown')
    chooser.press('End')
    chooser.press('Enter')
    expect(chooser).to_have_text('Manual setup')
    assert page.evaluate('fixture.calls') == []
    dialog.get_by_role('button',name='Prepare extension folder').click()
    expect(dialog.get_by_text('Reload',exact=False)).to_be_visible()
    expect(dialog.get_by_text('Open your browser’s Extensions page',exact=False)).to_be_visible()
    expect(dialog.get_by_role('button',name='Reopen browser')).to_be_hidden()
    expect(dialog.get_by_role('textbox',name='Extensions address')).to_be_hidden()
    assert page.evaluate('fixture.calls') == [['prepare-browser','manual']]



def browser_connection_requires_real_backend_status(page, base):
    page.add_init_script("""Object.assign(window.go.main.App,{
      BrowserSetupChoices:async()=>[
        {id:'chrome',name:'Google Chrome',installed:true,installMode:'guided-local'},
        {id:'opera',name:'Opera GX',installed:true,installMode:'guided-local'},
        {id:'missing',name:'Not Installed',installed:false},
        {id:'manual',name:'Manual setup',installMode:'manual'}
      ],
      SetupBrowserExtension:async id=>{
        fixture.calls.push(['setup',id]);return {state:'native-ready',nativeHandoff:true,directory:'/fixture/extension'};
      },
      BrowserSetupStatus:async id=>{
        fixture.calls.push(['probe',id]);return {registered:!!fixture.registered,connected:!!fixture.hostReply};
      }
    })""")
    page.goto(base)
    page.get_by_role('button',name='Settings',exact=True).click()
    opener=page.get_by_role('button',name='Set up in browser')
    opener.click()
    dialog=page.get_by_role('dialog',name='Browser integration')
    chooser=dialog.get_by_role('combobox',name='Browser',exact=True)
    expect(chooser).to_be_enabled()
    chooser.press('ArrowDown')
    expect(dialog.get_by_role('option',name='Not Installed — Not detected')).to_be_visible()
    dialog.get_by_role('option',name='Not Installed — Not detected').click()
    expect(dialog.locator('#browser-setup-status')).to_contain_text('Installation not detected')
    expect(dialog.get_by_role('button',name='Set up extension')).to_be_disabled()
    assert not page.evaluate("fixture.calls.some(([kind,id])=>id==='missing')")
    chooser.press('ArrowDown')
    dialog.get_by_role('option',name='Opera GX').click()
    expect(chooser).to_have_text('Opera GX')
    assert not page.evaluate("fixture.calls.some(([kind])=>kind==='setup')")
    page.evaluate('fixture.registered=true')
    dialog.get_by_role('button',name='Set up extension',exact=True).click()
    expect(dialog.locator('#browser-setup-status')).to_contain_text('not yet verified')
    button=dialog.get_by_role('button',name='Check connection')
    expect(button).to_be_enabled()
    button.click()
    expect(dialog.locator('#browser-setup-status')).to_contain_text('not yet verified')
    page.evaluate('fixture.hostReply=true')
    button.click()
    expect(dialog.locator('#browser-setup-status')).to_have_text('Browser connection verified.')
    dialog.get_by_role('button',name='Done').click()
    expect(opener).to_be_focused()
    page.reload()
    page.get_by_role('button',name='Settings',exact=True).click()
    opener.click()
    expect(chooser).to_have_text('Opera GX')

def dst_schedule(page,base):
    page.goto(base+'?existing')
    page.keyboard.press('Control+n')
    dialog=page.get_by_role('dialog',name='Add links')
    dialog.get_by_role('textbox',name='Links').fill('https://files.example/later.zip')
    dialog.locator('#add-advanced summary').click()
    schedule=dialog.locator('#add-schedule')
    schedule.fill('2030-03-10T02:30') # DST skips 02:00–02:59 in the browser's timezone.
    dialog.get_by_role('button',name='Schedule download').click()
    expect(dialog.get_by_text('That local time does not exist.',exact=False)).to_be_visible(timeout=1000)
    expect(dialog).to_be_visible()
    assert not page.evaluate('fixture.calls.some(x=>x[0]==="single")')
    schedule.fill('2030-03-10T03:30')
    dialog.get_by_role('button',name='Schedule download').click()
    expect(dialog).not_to_be_visible()
    assert page.evaluate("fixture.calls.at(-1)[1].scheduledAt") == '2030-03-10T07:30:00.000Z'


def download_properties(page, base):
    page.goto(base+'?existing')
    row=page.get_by_role('row',name='Existing.zip',exact=False)
    row.click(button='right')
    page.get_by_role('menuitem',name='Properties…').click()
    dialog=page.get_by_role('dialog',name='Download properties')
    url=dialog.get_by_role('textbox',name='Download URL')
    expect(url).to_have_value('https://files.example/existing.zip')
    expect(url).to_have_js_property('readOnly',True)
    dialog.get_by_role('button',name='Pause to edit').click()
    expect(url).to_be_editable()
    url.fill('https://files.example/refreshed.zip')
    dialog.get_by_role('button',name='Browse').click()
    expect(dialog.get_by_role('textbox',name='Save to folder')).to_have_value('/selected folder')
    save=dialog.get_by_role('button',name='Save changes')
    expect(save).to_be_disabled()
    dialog.get_by_role('checkbox',name='Discard partial data',exact=False).check()
    save.click()
    expect(dialog).not_to_be_visible()
    assert page.evaluate('fixture.calls.slice(-2)') == [
        ['pause','older'],['edit','older',{'url':'https://files.example/refreshed.zip',
            'directory':'/selected folder','fileName':'Existing.zip','restart':True}]
    ]


def settings_save_error_stays_inline(page,base):
    page.goto(base+'?existing')
    page.get_by_role('button',name='Settings',exact=True).click()
    save=page.get_by_role('button',name='Save settings',exact=True)
    page.locator('#settings-autopaste').check()
    page.evaluate('fixture.settingReject=true')
    save.click()
    expect(page.locator('#settings-saved-hint')).to_have_text('Settings not saved: Folder is not writable.')
    expect(page.locator('#toast')).not_to_be_visible()
    expect(save).to_be_enabled()
    page.evaluate('fixture.settingReject=false')
    save.click()
    expect(page.locator('#settings-saved-hint')).to_have_text('Settings saved.')
    expect(page.locator('#toast')).not_to_be_visible()
    page.evaluate("report('Fixture notice')")
    expect(page.locator('#toast')).to_be_visible()
    page.wait_for_function("""() => {
        const footer=document.querySelector('#settings-screen .setting-savebar').getBoundingClientRect();
        const notice=document.querySelector('#toast').getBoundingClientRect();
        return notice.bottom <= footer.top;
    }""")


def settings_guard_keeps_or_discards_drafts(page,base):
    page.goto(base+'?existing')
    setup=page.locator('.nav-btn[data-view=settings]')
    downloads=page.locator('.nav-btn[data-view=all]')
    setup.click()
    appearance=page.locator('#appearance-settings')
    appearance.locator('input[value=cute]').check()
    page.locator('#settings-autopaste').check()
    expect(page.locator('#settings-saved-hint')).to_have_text('Unsaved changes.')
    assert page.evaluate("localStorage.getItem('ywd.appearance.v1')") is None
    assert page.evaluate('fixture.calls') == []
    downloads.click()
    dialog=page.get_by_role('dialog',name='Unsaved settings')
    expect(dialog).to_be_visible()
    dialog.get_by_role('button',name='Keep editing').click()
    expect(dialog).not_to_be_visible()
    expect(page.locator('#settings-autopaste')).to_be_checked()
    downloads.click()
    dialog.get_by_role('button',name='Leave without saving').click()
    expect(downloads).to_have_attribute('aria-current','page')
    assert page.evaluate('document.documentElement.dataset.theme') is None
    assert page.evaluate('fixture.calls') == []
    setup.click()
    expect(page.locator('#settings-autopaste')).not_to_be_checked()
    appearance.locator('input[value=cinema]').check()
    page.locator('#settings-autopaste').check()
    page.evaluate('fixture.settingReject=true')
    downloads.click()
    dialog.get_by_role('button',name='Save and leave').click()
    expect(dialog.get_by_text('Settings not saved: Folder is not writable.')).to_be_visible()
    assert page.evaluate("localStorage.getItem('ywd.appearance.v1')") is None
    page.evaluate('fixture.settingReject=false')
    dialog.get_by_role('button',name='Save and leave').click()
    expect(dialog).not_to_be_visible()
    expect(downloads).to_have_attribute('aria-current','page')
    assert page.evaluate("JSON.parse(localStorage.getItem('ywd.appearance.v1')).theme") == 'cinema'
    assert page.evaluate('fixture.calls.filter(c=>c[0]==="save-settings").length') == 1


def refreshed_url_preserves_progress(page,base):
    page.goto(base+'?existing')
    page.evaluate("Object.assign(fixture.jobs[0],{status:'error',downloaded:2048,total:8192,directory:'/downloads'});fixture.rejectResumeLink=true;fixture.emit()")
    row=page.get_by_role('row',name='Existing.zip',exact=False)
    row.click(button='right')
    page.get_by_role('menuitem',name='Properties…').click()
    dialog=page.get_by_role('dialog',name='Download properties')
    url=dialog.get_by_role('textbox',name='Download URL')
    new_url='https://files.example/existing.zip?token=fresh'
    url.fill(new_url)
    expect(dialog.get_by_role('checkbox',name='Discard partial data',exact=False)).not_to_be_visible()
    save=dialog.get_by_role('button',name='Verify and resume')
    save.click()
    expect(dialog.get_by_role('status')).to_have_text('Cannot verify the same file. Saved progress was not changed. · Trying the original link.')
    assert page.evaluate('fixture.jobs[0].downloaded')==2048
    assert page.evaluate('fixture.jobs[0].url')=='https://files.example/existing.zip'
    assert not page.evaluate("fixture.calls.some(c=>c[0]==='resume')")
    expect(url).to_have_attribute('aria-invalid','true')
    assert page.evaluate('fixture.calls.at(-1)') == ['original','older','https://files.example/existing.zip']
    page.evaluate("fixture.rejectResumeLink=false;Object.assign(fixture.jobs[0],{status:'error',error:'The original server refused access (HTTP 403).'});fixture.emit()")
    expect(dialog.locator('#properties-last-error')).to_contain_text('HTTP 403')
    save.click()
    expect(dialog).not_to_be_visible()
    expect(row.get_by_role('button',name='Pause Existing.zip')).to_be_visible()
    assert page.evaluate('fixture.calls.at(-2)[2].keepPartial') is True
    assert page.evaluate('fixture.calls.at(-2)[2].restart') is False
    assert page.evaluate('fixture.jobs[0].downloaded')==2048
    assert page.evaluate("fixture.calls.at(-1)") == ['resume','older']
    page.evaluate("Object.assign(fixture.jobs[0],{status:'error',error:'The alternate file failed its integrity check.'});fixture.emit()")
    expect(page.locator('#download-failure-notice')).to_be_visible()
    expect(page.locator('#download-failure-heading')).to_have_text('A download needs attention')
    row.get_by_text('Existing.zip',exact=True).click()
    expect(page.locator('#detail-error')).to_have_text('The alternate file failed its integrity check.')


def cross_server_requires_trusted_hash(page,base):
    page.goto(base+'?existing')
    page.evaluate("Object.assign(fixture.jobs[0],{status:'error',downloaded:2048,total:8192,directory:'/downloads'});fixture.emit()")
    row=page.get_by_role('row',name='Existing.zip',exact=False)
    open_props=lambda:(row.click(button='right'),page.get_by_role('menuitem',name='Properties…').click())
    open_props()
    dialog=page.get_by_role('dialog',name='Download properties')
    url=dialog.get_by_role('textbox',name='Download URL')
    mirror='https://alternate.example/files/existing.zip'
    url.fill(mirror)
    save=dialog.get_by_role('button',name='Verify and resume')
    expect(save).to_be_disabled()
    expect(dialog.get_by_text('A link from another server needs',exact=False)).to_be_visible()
    assert not page.evaluate("fixture.calls.some(c=>c[0]==='edit')")
    page.evaluate("fixture.jobs[0].sha256='a'.repeat(64);fixture.emit()")
    expect(save).to_be_enabled()
    expect(dialog.get_by_text('verifies the whole file',exact=False)).to_be_visible()
    save.click()
    expect(dialog).not_to_be_visible()
    assert page.evaluate('fixture.jobs[0].url') == 'https://files.example/existing.zip'
    assert page.evaluate('fixture.jobs[0].mirrorUrl') == mirror
    row.get_by_role('button',name='Pause Existing.zip').click()
    open_props()
    expect(url).to_have_value(mirror)
    expect(dialog.get_by_role('textbox',name='Save to folder')).to_have_js_property('readOnly',True)
    url.fill('https://files.example/existing.zip')
    dialog.get_by_role('button',name='Use original link').click()
    expect(dialog).not_to_be_visible()
    assert page.evaluate('fixture.jobs[0].mirrorUrl===undefined && fixture.jobs[0].downloaded===2048')


def sortable_downloads(page, base):
    page.goto(base+'?existing')
    names=lambda: page.locator('#download-list .file-text strong').all_text_contents()
    expect(page.locator('#download-list .file-text strong').first).to_have_text('Existing.zip')
    head=page.get_by_role('button',name='Sort by Name')
    head.press('Enter')
    assert names() == ['Complete.zip','Existing.zip','Failed.zip']
    select=page.get_by_role('checkbox',name='Select Complete.zip')
    select.click()
    page.get_by_role('checkbox',name='Select Failed.zip').click(modifiers=['Shift'])
    assert page.locator('#download-list [aria-selected=true]').count() == 3
    head.click()
    assert names() == ['Failed.zip','Existing.zip','Complete.zip']
    assert page.locator('[aria-sort=descending]').count() == 1
    page.reload()
    expect(page.locator('#download-list .file-text strong').first).to_have_text('Failed.zip')
    head.click()
    expect(page.locator('#download-list .file-text strong').first).to_have_text('Existing.zip')
    assert page.locator('[aria-sort]').count() == 0
    page.evaluate("Object.assign(fixture.jobs[1],{queueId:'later',queueHeld:true,status:'held'});fixture.emit()")
    row=page.get_by_role('row',name='Failed.zip',exact=False)
    row.click(button='right')
    page.get_by_role('menuitem',name='Remove from queue',exact=True).click()
    expect(row).to_contain_text('Paused')
    assert page.evaluate('fixture.calls.at(-1)') == ['remove-queue',['failed']]



def numeric_columns_stay_separate(page, base):
    page.goto(base+'?existing')
    page.evaluate("""Object.assign(fixture.jobs[0],{total:992345678912345,downloaded:987345678912345,speed:5812345678,connections:16,status:'downloading'});fixture.emit()""")
    row=page.locator('#download-list .download-row').first
    expect(row.locator('.connection-cell')).to_have_count(0)
    for width in [790,900,1010,1350]:
        page.set_viewport_size({'width':width,'height':530})
        assert row.evaluate("""row=>{
          const cells=[...row.children].filter(e=>e.getBoundingClientRect().width);
          const rects=cells.map(e=>e.getBoundingClientRect());
          const header=[...document.querySelector('.table-header').children].filter(e=>e.getBoundingClientRect().width);
          return cells.every((el,i)=>(i===0||rects[i-1].right+3<=rects[i].left) &&
            Math.abs(header[i].getBoundingClientRect().left-rects[i].left)<=1) &&
            [...row.querySelectorAll('.size-cell,.speed-cell')].every(el=>!el.offsetWidth||el.scrollWidth<=el.clientWidth);
        }"""), f"numeric layout at {width}px"
        assert page.locator('#navigation').evaluate("nav=>[...nav.querySelectorAll('.nav-number')].every(badge=>badge.getBoundingClientRect().left-badge.previousElementSibling.getBoundingClientRect().right>=6&&badge.parentElement.getBoundingClientRect().right-badge.getBoundingClientRect().right>=7)"), f"sidebar badge at {width}px"

def settings_owns_the_connection_limit(page, base):
    page.goto(base+'?existing')
    page.evaluate("window.ywdStartupReady")
    assert page.locator('#settings-segments').evaluate("select=>Array.from(select.options).some(option=>option.value==='64')")
    for selector in ('#add-connections', '#detail-connections', '.connection-cell', '.col-connections'):
        expect(page.locator(selector)).to_have_count(0)
    # Legacy data must not display a stale setting or a modal from v0.5.26.
    page.evaluate("fixture.jobs.find(j=>j.id==='failed').singleConnectionOffer=true;fixture.emit()")
    expect(page.get_by_role('dialog', name='Try one connection?')).not_to_be_visible()


def final_download_failures_are_nonblocking(page, base):
    page.goto(base+'?existing')
    page.evaluate("window.ywdStartupReady")
    notice=page.locator('#download-failure-notice')
    expect(notice).to_be_hidden()  # legacy failure in initial snapshot
    page.evaluate("""() => {
      fixture.jobs.push({id:'retry',fileName:'Queue item.zip',url:'https://example.test/a?token=SECRET',
       status:'queued',queueRetryAt:'2035-01-01',error:'HTTP 503',queueId:'queue'});
      fixture.emit();
    }""")
    expect(notice).to_be_hidden()
    page.evaluate("""() => {
       const item=fixture.jobs.find(j=>j.id==='retry');
       item.status='error';item.error='HTTP 403 https://example.test/a?token=SECRET';
       delete item.queueRetryAt;
       fixture.emit();
    }""")
    expect(notice).to_be_visible()
    expect(notice).to_contain_text('The server denied access.')
    expect(notice).not_to_contain_text('SECRET')
    expect(page.get_by_role('dialog')).not_to_be_visible()
    expect(page.get_by_text('Downloading',exact=True).last).to_be_visible()
    notice.get_by_role('button',name='Show affected file').click()
    expect(page.locator('#details-title')).to_have_text('Queue item.zip')
    notice.get_by_role('button',name='OK').click()
    page.evaluate("fixture.emit()")
    expect(notice).to_be_hidden()


def duplicate_requires_explicit_keep(page,base):
    page.goto(base+'?existing')
    page.evaluate("window.ywdStartupReady")
    page.evaluate("fixture.rejectDuplicate=true")
    page.locator('#new-download').click()
    dialog=page.locator('#add-dialog')
    dialog.locator('#add-url').fill('https://files.example/existing.zip')
    expect(dialog.locator('#paste-rows bdi[title="https://files.example/existing.zip"]')).to_have_text('https://files.example/existing.zip')
    dialog.locator('#paste-start').click()
    panel=page.locator('#paste-duplicate')
    expect(panel).to_be_visible()
    expect(panel.get_by_role('button',name='Cancel')).to_be_focused()
    panel.get_by_role('button',name='Cancel').click()
    expect(panel).to_be_hidden()
    assert page.evaluate("fixture.calls.filter(x=>x[0]==='batch').length")==1
    dialog.locator('#paste-start').click()
    panel.get_by_role('button',name='Keep a copy').click()
    expect(dialog).to_be_hidden()
    assert page.evaluate("fixture.calls.filter(x=>x[0]==='batch').at(-1)[1].duplicateAction")=='keep'


def failed_file_transport_choices_use_the_saved_download(page, base):
    page.goto(base+'?existing')
    row=page.locator('[data-id="failed"]')
    row.click(button='right')
    page.get_by_role('menuitem',name='Retry with one connection').click()
    row.click(button='right')
    page.get_by_role('menuitem',name='Open link in browser').click()
    assert page.evaluate('fixture.calls')==[['resume-plain','failed'],['open-download-browser','failed']]


def archive_part_number_remains_visible_on_narrow_rows(page, base):
    page.goto(base+'?existing')
    common='A very long archive title with the same beginning in each download'
    names=[common+suffix for suffix in ('.part01.rar','.part02.rar','.part ۴.rar','.zip.003','.r01')]
    page.evaluate("""names=>{
      names.forEach((fileName,i)=>fixture.jobs.push({id:'multipart-'+i,fileName, url:'https://files.example/'+i, status:'queued'}));
      fixture.emit();
    }""",names)
    for i,name in enumerate(names):
        label=page.locator(f'[data-id="multipart-{i}"] .file-text strong')
        expect(label).to_have_text(name)
        expect(label).to_have_attribute('title',name)
        suffix=('.part01.rar','.part02.rar','.part ۴.rar','.zip.003','.r01')[i]
        tail=label.locator('.multipart-suffix')
        expect(tail).to_have_text(suffix)
        expect(tail).to_have_attribute('dir','ltr')
        assert label.evaluate("""el=>{
          const prefix=el.querySelector('.multipart-prefix'),tail=el.querySelector('.multipart-suffix');
          const a=el.getBoundingClientRect(),b=tail.getBoundingClientRect(),p=prefix.getBoundingClientRect();
          return prefix.scrollWidth>prefix.clientWidth && b.width>0 && b.left>=a.left-1 && b.right<=a.right+1 && Math.abs(p.right-b.left)<2;
        }"""), name
    normal=page.locator('[data-id="failed"] .file-text strong')
    expect(normal).to_have_text('Failed.zip')
    expect(normal.locator('.multipart-suffix')).to_have_text('.zip')
    assert normal.evaluate("""el=>Math.abs(el.querySelector('.multipart-prefix').getBoundingClientRect().right-el.querySelector('.multipart-suffix').getBoundingClientRect().left)<2""")


def native_failure_notice_opens_unfiltered_failed_list(page, base):
    page.goto(base+'?existing')
    page.evaluate("window.ywdStartupReady")
    page.locator('#search').fill('exclude all filenames')
    page.evaluate("fixture.emitShowFailed()")
    expect(page.locator('#page-title')).to_have_text('Failed')
    expect(page.locator('#search')).to_have_value('')
    expect(page.locator('[data-id="failed"]')).to_be_visible()
    expect(page.locator('[data-id="complete"]')).to_have_count(0)


def run(port):
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
        base=f'http://127.0.0.1:{port}/'
        fails=[]
        for case in [native_failure_notice_opens_unfiltered_failed_list,archive_part_number_remains_visible_on_narrow_rows,failed_file_transport_choices_use_the_saved_download,duplicate_requires_explicit_keep,final_download_failures_are_nonblocking,settings_owns_the_connection_limit,single_and_bulk,existing_profile,filtered_actions,completed_double_click,command_bar_and_categories,row_actions_and_ten_selected,file_details_show_only_visible_selected_row,checkboxes_never_open_details,app_menu_and_settings_chrome,inline_extension_setup,manual_extension_preparation,browser_connection_requires_real_backend_status,dst_schedule,download_properties,settings_save_error_stays_inline,settings_guard_keeps_or_discards_drafts,refreshed_url_preserves_progress,cross_server_requires_trusted_hash,sortable_downloads,numeric_columns_stay_separate,appearance_preferences,native_type_icons,settings_scroll_layout]:
            page=browser.new_page(viewport={'width':790,'height':500}, timezone_id='America/New_York')
            errors, remote=[],[]
            page.on('pageerror',lambda error: errors.append(str(error)))
            page.on('request',lambda request: remote.append(request.url) if not request.url.startswith(base) else None)
            page.add_init_script(BRIDGE)
            try:
                label = case.__module__ if case.__name__ == 'run' else case.__name__
                case(page,base)
                assert not errors,errors
                assert not remote,remote
                print('PASS:',label)
            except Exception as error:
                fails.append(label)
                print('FAIL:',label,repr(error))
            finally:
                page.close()
        browser.close()
        assert not fails, fails


if __name__=='__main__':
    directory=Path(__file__).resolve().parents[1]/'frontend'/'dist'
    with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=directory)) as server:
        Thread(target=server.serve_forever,daemon=True).start()
        try:
            run(server.server_port)
        finally:
            server.shutdown()
