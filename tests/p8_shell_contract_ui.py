"""C1/C2/C5 renderer evidence, both interfaces. Fixture-only transport/clipboard."""
from functools import partial
from pathlib import Path
from http.server import ThreadingHTTPServer
from threading import Thread
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE
from next_phase2_features_ui import PHASE2
import os,json
ROOT=Path(__file__).resolve().parents[1]
OUT=Path(os.environ.get('SHOT_DIR',ROOT/'p8-shell-evidence'));OUT.mkdir(parents=True,exist_ok=True)
SEED=r"""
fixture.jobs=Array.from({length:6},(_,n)=>({id:'waiting-'+n,fileName:'Waiting '+n+'.zip',status:'queued',queueHeld:true,queueId:'fixture-q',total:4096,downloaded:0,speed:0,url:'https://files.example/'+n+'.zip',directory:'C:\\Downloads with spaces',target:'C:\\Downloads with spaces\\Waiting '+n+'.zip'}));
fixture.next=()=>fixture.jobs.push(...Array.from({length:90},(_,n)=>({id:'transfer-'+n,fileName:'Transfer '+n+'.bin',status:n%3===0?'downloading':n%3===1?'paused':'completed',total:1000,downloaded:n%3===2?1000:n,speed:n%3===0?100:0,url:'https://files.example/'+n+'.bin'})));
Object.assign(go.main.App,{
 ListSmartRules:async()=>[],
 PreviewSmartRules:async q=>{fixture.calls.push(['rules-preview',q]);return {matchedRuleNames:['QA ZIP rule'],destination:q.explicitDestination||'/rules/archive',priority:'high'}},
 Clipboard:async()=>fixture.clipboard,
 ChooseDirectory:async()=>'/selected folder'
});
fixture.clipboard='';
runtime.ClipboardSetText=async s=>{fixture.copy=s;return true};
"""
def shot(p,mode,name):p.wait_for_timeout(220);p.screenshot(path=str(OUT/(mode+'-'+name+'.png')))
def run(p,url,mode):
 p.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+SEED+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{mode}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};")
 p.goto(url+'?existing')
 expect(p.locator('[data-id=waiting-0]')).to_be_visible()
 # P8 native reproduction: six queue-held jobs, compact 800x560.
 # Measure the child inside the actual clipped chip and column in both designs;
 # a child can have a non-clipped intrinsic scrollWidth but still be cut by its
 # parent's overflow. Check the real DOM geometry, not only textContent.
 prefix='v2' if mode=='v2' else 'original'
 def assert_compact(lang='en'):
  for n in range(6):
   pill=p.locator(f'[data-id=waiting-{n}] .status-chip')
   short=pill.locator('.'+prefix+'-status-short');full=pill.locator('.'+prefix+'-status-full')
   expect(short).to_be_visible();expect(full).to_be_hidden()
   actual=short.text_content()
   if lang=='en':
    expect(short).to_have_text('Waiting')
    expect(pill).to_have_attribute('aria-label','Waiting to start')
   else:assert actual and actual!='Waiting',(lang,actual)
   geom=short.evaluate("""e=>{const r=e.getBoundingClientRect(),pill=e.parentElement.getBoundingClientRect(),cell=e.closest('.status-cell').getBoundingClientRect();return {h:r.height,line:parseFloat(getComputedStyle(e).lineHeight),w:r.width,scroll:e.scrollWidth,left:r.left,right:r.right,pillLeft:pill.left,pillRight:pill.right,cellLeft:cell.left,cellRight:cell.right}}""")
   # Original uses an inline child whose browser-computed line-height may be
   # 'normal'; actual bounding height and containing chip/cell prove no clipping.
   assert (geom['line'] is None or geom['h']<=geom['line']+2) and geom['w']>=geom['scroll']-1,geom
   assert geom['left']>=max(geom['pillLeft'],geom['cellLeft'])-1 and geom['right']<=min(geom['pillRight'],geom['cellRight'])+1,geom
   if mode=='v2':
    button=p.locator(f'[data-id=waiting-{n}] .row-more')
    assert button.bounding_box()['width']>=32
 if mode=='v2':
  measured=p.locator('#downloads-screen').evaluate("e=>e.style.getPropertyValue('--v2-compact-status-width')")
  assert measured.endswith('px') and float(measured[:-2])>30,measured
 assert_compact();shot(p,mode,'compact-waiting')
 # Real keyboard-forward/reverse traversal of the blank modal must never
 # visit the browser/WebView host during wrap. Test translated names too.
 for lang,close,cancel in [('en','Close Add links','Cancel'),('fa','بستن افزودن لینک‌ها','لغو')]:
  p.evaluate('lang=>window.ywdSetLanguage(lang)',lang)
  p.keyboard.press('Control+n')
  blank=p.locator('#add-dialog')
  field=blank.locator('#add-url');close_button=blank.get_by_role('button',name=close,exact=True);cancel_button=blank.get_by_role('button',name=cancel,exact=True)
  expect(field).to_be_focused()
  for key,target in [('Tab',cancel_button),('Tab',close_button),('Tab',field),('Shift+Tab',close_button),('Shift+Tab',cancel_button)]:
   p.keyboard.press(key);expect(target).to_be_focused()
  p.keyboard.press('Escape');expect(blank).to_be_hidden()
 p.evaluate("window.ywdSetLanguage('en')")
 for lang in ['de','fa']:
  p.evaluate('lang=>window.ywdSetLanguage(lang)',lang)
  assert_compact(lang)
  if lang=='fa':assert p.locator('html').get_attribute('dir')==('rtl' if mode=='v2' else 'ltr')
  shot(p,mode,'compact-waiting-'+lang)
 p.evaluate("window.ywdSetLanguage('en')")
 p.set_viewport_size({'width':1440,'height':900})
 expect(p.locator('[data-id=waiting-0] .'+prefix+'-status-full')).to_be_visible()
 expect(p.locator('[data-id=waiting-0] .'+prefix+'-status-short')).to_be_hidden()
 p.set_viewport_size({'width':800,'height':560})
 row=p.locator('[data-id=waiting-0]')
 row.click(position={'x':120,'y':20});expect(p.locator('#details')).to_be_visible()
 if mode=='v2':
  # Verify names reflect exact clipboard targets, not similar glyphs.
  details=p.locator('#details')
  for name,value in [('Copy filename','Waiting 0.zip'),('Copy folder path','C:\\Downloads with spaces'),('Copy source URL','https://files.example/0.zip')]:
   button=details.get_by_role('button',name=name,exact=True)
   expect(button).to_have_count(1);expect(button).to_have_attribute('title',name)
   button.click();p.wait_for_function('x=>fixture.copy===x',arg=value)
  expect(details.locator('#detail-path')).to_have_text('C:\\Downloads with spaces')
 shot(p,mode,'inspector-copy-targets')
 p.get_by_role('button',name='Close details').click();expect(row).to_be_focused()
 # Legacy persisted record with only target still exposes a folder, never the full filename.
 if mode=='v2':
  p.evaluate("fixture.jobs[0].directory='';fixture.emit()")
  row.click(position={'x':120,'y':20})
  p.locator('#details').get_by_role('button',name='Copy folder path',exact=True).click()
  p.wait_for_function("fixture.copy==='C:\\\\Downloads with spaces'")
  expect(p.locator('#detail-path')).to_have_text('C:\\Downloads with spaces')
  p.keyboard.press('Escape');expect(row).to_be_focused()
  assert p.evaluate('window.scrollY===0')
 p.keyboard.press('Control+n')
 d=p.locator('#add-dialog[open]');f=d.get_by_role('textbox',name='Links',exact=True)
 expect(f).to_be_focused();expect(d.locator('#paste-help')).to_have_text('Paste one link per line');shot(p,mode,'links-empty')
 f.fill('https://files.example/first.zip');f.press('Enter');expect(f).to_have_value('https://files.example/first.zip\n')
 f.fill('not a link');f.press('Control+Enter');expect(d.get_by_role('button',name='Continue')).to_be_disabled()
 f.fill('https://files.example/archive.final.zip');f.press('Control+Enter')
 expect(f).to_be_hidden();expect(d.get_by_role('button',name='Download now')).to_be_enabled()
 assert p.evaluate("!fixture.calls.some(c=>['batch','single'].includes(c[0]))")
 expect(d.locator('.paste-direct-name')).to_have_text('archive.final.zip')
 expect(d.get_by_role('button',name='Edit link')).to_be_visible()
 # Folder and transfer settings are two aligned disclosures, no redundant path.
 expect(d.locator('.paste-folder-options>summary')).to_have_text('Organize into subfolders')
 expect(d.locator('#add-advanced>summary')).to_have_text('Filename, schedule and verification')
 shot(p,mode,'direct-compact')
 # Direct review boundary: last visible timing button wraps to first
 # visible header action; reverse traversal wraps back, without submitting.
 first=d.get_by_role('button',name='Edit link',exact=True)
 last=d.get_by_role('button',name='Choose download timing',exact=True)
 expect(first).to_be_visible();expect(last).to_be_visible()
 last.focus();p.keyboard.press('Tab');expect(first).to_be_focused()
 p.keyboard.press('Shift+Tab');expect(last).to_be_focused()
 d.get_by_role('button',name='Change folder').click()
 d.locator('.paste-folder-options>summary').click()
 d.locator('.next-folder-organization select').select_option('Archives')
 expect(d.locator('#add-directory')).to_have_value('/selected folder/Archives')
 expect(d.locator('.next-folder-organization p')).to_be_hidden()
 copy=d.get_by_role('button',name='Copy destination path');copy.focus();copy.press('Enter')
 p.wait_for_function("fixture.copy==='/selected folder/Archives/archive.final.zip'")
 expect(d.get_by_role('button',name='Edit link')).to_be_visible();d.get_by_role('button',name='Edit link').click();expect(f).to_be_focused()
 expect(f).to_have_value('https://files.example/archive.final.zip')
 long_name='long-filename-'*11+'archive.tar.gz'
 f.fill('https://files.example/'+long_name);f.press('Control+Enter');expect(f).to_be_hidden()
 name=d.locator('.paste-direct-name');suffix=name.locator('.paste-name-extension');stem=name.locator('.paste-name-stem')
 expect(name).to_have_attribute('title',long_name);expect(suffix).to_have_text('.tar.gz')
 assert stem.evaluate('e=>e.scrollWidth>e.clientWidth')
 x=suffix.bounding_box();part=name.bounding_box();assert x['x']+x['width']<=part['x']+part['width']+1,(x,part)
 shot(p,mode,'long-filename-suffix')
 d.get_by_role('button',name='Cancel',exact=True).click()
 # Ordinary paste/editors unaffected: no job or path created by inspection.
 assert p.evaluate("!fixture.calls.some(c=>['batch','single'].includes(c[0]))")
 p.locator('[data-view=collections]').click();expect(p.locator('#next-heading')).to_have_text('Collections')
 expect(p.locator('#next-description')).to_have_text('Collections organize existing downloads without moving or deleting files.')
 expect(p.locator('#next-collection-summary')).to_be_hidden();shot(p,mode,'collections-compact')
 p.get_by_role('button',name='Smart rules').click();p.get_by_role('button',name='Test rules').click()
 test=p.locator('dialog.next-rule-editor[open]');sample=test.locator('.next-rule-sample-details')
 expect(sample).to_have_js_property('open',False);test.get_by_role('textbox',name='URL',exact=True).fill('https://files.example/fixture.zip')
 sample.locator('summary').click();filename=test.get_by_role('textbox',name='Filename',exact=True);filename.fill('fixture.zip')
 dest=test.get_by_role('textbox',name='Explicit destination (optional)');dest.fill('/explicit/example');test.get_by_role('button',name='Preview').click()
 result=test.locator('#next-rule-preview-result');expect(result).to_contain_text('QA ZIP rule');expect(result).to_contain_text('Destination: /explicit/example');expect(result).to_be_focused()
 expect(sample).to_have_js_property('open',True);expect(filename).to_have_value('fixture.zip');expect(dest).to_have_value('/explicit/example')
 rb=result.bounding_box();body=test.locator('.next-rule-body').bounding_box();assert rb['y']+rb['height']<=body['y']+body['height']+2,(rb,body)
 shot(p,mode,'rule-result');test.get_by_role('button',name='Close').click()
 assert p.evaluate("!fixture.calls.some(c=>['batch','single','save-rule','save-collection'].includes(c[0]))")
 # Exercise stable IDs and progress behavior while the list virtualizes.
 p.locator('[data-view=all]').first.click();p.evaluate('fixture.next();fixture.emit()')
 expect(p.locator('[data-id=transfer-0]')).to_be_visible()
 listbox=p.locator('#download-list')
 kind='v2Progress' if mode=='v2' else 'originalProgress'
 for state in ['stalled','resumed','completed']:
  expression=({'stalled':"{speed:0,downloaded:200}",'resumed':"{speed:100,downloaded:360}",'completed':"{status:'completed',speed:0,downloaded:1000}"})[state]
  p.evaluate("Object.assign(fixture.jobs.find(j=>j.id==='transfer-0'),"+expression+");fixture.emit()")
  for offset in [9999,0,550,0]:
   listbox.evaluate("(e,y)=>{e.scrollTop=y;e.dispatchEvent(new Event('scroll'))}",offset);p.wait_for_timeout(65)
  target=p.locator('[data-id=transfer-0]');expect(target).to_be_visible()
  expected='none' if state=='completed' else 'active'
  assert target.evaluate(f"e=>e.dataset.{kind}")==expected,(state,target.evaluate(f"e=>e.dataset.{kind}"))
  assert p.evaluate("""([key])=>Array.from(document.querySelectorAll('#download-list .download-row')).filter(e=>e.dataset.id?.startsWith('waiting-')).every(e=>e.dataset[key]==='none')""",[kind])
  shot(p,mode,'progress-'+state)
 print('PASS',mode,'C1 typed Ctrl+Enter/newline/no premature admission, exact copied target; C2 waiting/focus/virtual state, C5 collection intro and preserved rule preview input')
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT/'frontend/dist')) as server:
 Thread(target=server.serve_forever,daemon=True).start()
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
  for mode in ('original','v2'):
   p=b.new_page(viewport={'width':800,'height':560});p.set_default_timeout(10000);run(p,f'http://127.0.0.1:{server.server_port}/',mode);p.close()
  b.close()
