"""Renderer interaction proof for state-scope, collections, rules and notice refinements. Native package acceptance remains separate."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os,json
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE
from next_phase2_features_ui import PHASE2
ROOT=Path(__file__).resolve().parents[1]
OUT=Path(os.environ.get("SHOT_DIR",ROOT/"followup-shell-evidence"))
OUT.mkdir(parents=True,exist_ok=True)
SEED=r"""
fixture.jobs=[
 {id:'paused',fileName:'Paused.bin',status:'paused',url:'https://fixture.example/paused?secret=do-not-show',total:1000,downloaded:100,speed:0},
 {id:'held',fileName:'Held.zip',status:'paused',queueHeld:true,url:'https://fixture.example/held',total:1000,downloaded:0,speed:0},
 {id:'active',fileName:'Active.zip',status:'downloading',url:'https://fixture.example/active',total:1000,downloaded:100,speed:2000},
 {id:'failed',fileName:'Failed.zip',status:'error',url:'https://fixture.example/failed',total:1000,downloaded:100,speed:0,error:'Fixture failure'},
 {id:'completed',fileName:'Complete.zip',status:'completed',url:'https://fixture.example/completed',total:1000,downloaded:1000,speed:0}
];
fixture.collections=[{id:'sample',name:'Documents',kind:'manual',jobIds:['paused'],count:1,rule:{}}];
fixture.pendingRule=[];
Object.assign(go.main.App,{
 ListVirtualCollections:async()=>Array.from({length:8},(_,i)=>({id:'built'+i,kind:'virtual',name:'Built in '+i,jobIds:[]})),
 OpenFile:async id=>fixture.calls.push(['open-file',id]),
 StartDownloadFirst:async(id,force)=>{fixture.calls.push(['start-held',id,force]);const j=fixture.jobs.find(j=>j.id===id);j.queueHeld=false;j.status='downloading';fixture.emit();return true;},
 PreviewSmartRules:async q=>{fixture.calls.push(['rule-preview',q]);return new Promise(ok=>fixture.pendingRule.push(()=>ok({destination:q.explicitDestination||'/rules',matchedRuleNames:[q.fileName]})))}
});
"""
def shot(p,mode,name):p.screenshot(path=str(OUT/(mode+'-'+name+'.png')))
def run(p,url,mode):
 p.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+SEED+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{mode}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
 p.goto(url+'?existing')
 expect(p.locator('[data-id=paused]')).to_be_visible()
 p.locator('[data-id=paused] .row-select').check()
 expect(p.locator('#action-resume')).to_be_visible();expect(p.locator('#action-resume')).to_have_accessible_name('Resume')
 assert p.locator('#action-start-held').is_hidden() and p.locator('#action-pause').is_hidden()
 expect(p.locator('#selection-count')).to_have_text('1 selected')
 shot(p,mode,'paused-only')
 p.locator('[data-id=held] .row-select').check();p.locator('[data-id=failed] .row-select').check();p.locator('[data-id=active] .row-select').check();p.locator('[data-id=completed] .row-select').check()
 for id,name in [('action-start-held','Start 1 of 5'),('action-resume','Resume 1 of 5'),('action-pause','Pause 1 of 5'),('action-retry','Retry 1 of 5')]:
  expect(p.locator('#'+id)).to_be_visible();expect(p.locator('#'+id)).to_have_accessible_name(name)
 shot(p,mode,'mixed-actions')
 p.locator('#action-retry').click();assert p.evaluate("fixture.calls.filter(c=>c[0]==='resume')")==[['resume','failed']]
 p.locator('#action-start-held').click();assert p.evaluate("fixture.calls.filter(c=>c[0]==='start-held')")==[['start-held','held',False]]
 p.evaluate("selectOnly(null);renderList()");p.locator('[data-id=completed] .row-transfer').click()
 assert p.evaluate("fixture.calls.filter(c=>c[0]==='open-file')")==[['open-file','completed']]
 p.evaluate("go.main.App.CompletedFileActions=async()=>({fileExists:false})")
 p.locator('[data-id=completed] .row-transfer').click()
 locate=p.locator('#missing-file-dialog[open]');expect(locate).to_contain_text('The saved file cannot be opened')
 locate.get_by_role('button',name='Show containing folder').click()
 assert p.evaluate("fixture.calls.filter(c=>c[0]==='open-file').length===1 && fixture.calls.filter(c=>c[0]==='show file').length===1")
 p.locator('[data-view=collections]').click();expect(p.locator('#next-collections-list .next-collection-card')).to_have_count(1)
 expect(p.locator('#next-built-in-views .next-built-in-row')).to_have_count(8)
 expect(p.locator('#next-smart-views')).to_be_visible()
 p.set_viewport_size({'width':800,'height':560})
 p.locator('#next-traffic-mode').select_option('background')
 expect(p.locator('#next-traffic-note')).to_be_visible();expect(p.locator('#toast')).to_be_hidden()
 assert p.locator('#next-traffic-note').evaluate("e=>e.getBoundingClientRect().top>=document.querySelector('#next-screen').getBoundingClientRect().bottom-1")
 shot(p,mode,'traffic-compact')
 p.get_by_role('button',name='Smart rules').click();p.get_by_role('button',name='New rule').click()
 dialog=p.locator('dialog.next-rule-editor[open]');expect(dialog).to_be_visible()
 expect(p.locator('#next-traffic-note')).to_be_hidden()
 expect(dialog.locator('.next-rule-condition-choice:visible')).to_have_count(1)
 expect(dialog.locator('.next-rule-action-row:visible')).to_have_count(1)
 expect(dialog.get_by_role('button',name='Save rule')).to_be_visible()
 shot(p,mode,'rule-compact')
 dialog.get_by_role('button',name='Cancel').click();p.get_by_role('button',name='Test rules').click()
 dialog=p.locator('dialog.next-rule-editor[open]')
 urlbox=dialog.get_by_role('textbox',name='URL',exact=True)
 urlbox.fill('https://files.example/old%20file.zip?token=redacted');dialog.get_by_role('button',name='Preview').click()
 p.wait_for_function('fixture.pendingRule.length===1')
 urlbox.fill('https://files.example/new.zip?token=redacted');dialog.get_by_role('button',name='Preview').click()
 p.wait_for_function('fixture.pendingRule.length===2')
 p.evaluate('fixture.pendingRule[0]()')
 expect(dialog.locator('#next-rule-preview-result')).to_be_empty()
 p.evaluate('fixture.pendingRule[1]()')
 expect(dialog.locator('#next-rule-preview-result')).to_contain_text('new.zip')
 expect(dialog.locator('#next-rule-preview-result')).not_to_contain_text('redacted')
 assert p.evaluate("fixture.calls.filter(c=>c[0]==='rule-preview').map(c=>c[1].fileName)")==['old file.zip','new.zip']
 assert p.evaluate("fixture.calls.every(c=>c[0]!=='batch'&&c[0]!=='single')")
 dialog.get_by_role('button',name='Close').click()
 print('PASS',mode,'mixed eligibility, no zero-count action, explicit held same-ID start, compact collection notice, one If/Then rule, stale preview rejected')
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT/'frontend/dist')) as server:
 Thread(target=server.serve_forever,daemon=True).start()
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
  for mode in ('original','v2'):
   p=b.new_page(viewport={'width':1440,'height':900});run(p,f'http://127.0.0.1:{server.server_port}/',mode);p.close()
  b.close()
