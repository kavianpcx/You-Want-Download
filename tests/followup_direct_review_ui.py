"""Renderer protocol/geometry checks. Native payload proof remains separate."""
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1]
class Quiet(SimpleHTTPRequestHandler):
 def log_message(self,*_): pass
with ThreadingHTTPServer(('127.0.0.1',0),partial(Quiet,directory=ROOT/'frontend/dist')) as http:
 Thread(target=http.serve_forever,daemon=True).start()
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),headless=True,args=['--no-sandbox'])
  for design in ['original','v2']:
   p=b.new_page(viewport={'width':800,'height':560});p.set_default_timeout(10000);errors=[];remote=[];base=f'http://127.0.0.1:{http.server_port}'
   p.on('pageerror',lambda e:errors.append(str(e)));p.on('request',lambda r:remote.append(r.url) if not r.url.startswith(base) else None)
   p.add_init_script(r"""window.fixture={adds:[],previews:[],head:[],events:{},rules:true};window.runtime={EventsOn:(n,f)=>{fixture.events[n]=f}};window.go={main:{App:{InterfaceDesign:async()=>DESIGN,State:async()=>({version:'test',settings:{segments:8,autoPaste:false,downloadDirectory:'/downloads'},items:[],queues:[{id:'q',name:'Work'}]}),WindowIsMaximised:async()=>false,ReviewPastedLinks:async t=>{const a=t.split(/\s+/).filter(Boolean);if(a.length>200)throw Error('review up to 200 links at a time');return a.map(url=>({url,status:'valid'}));},ListSmartRules:async()=>fixture.rules?[{enabled:true}]:[],PreviewSmartRules:async c=>{fixture.previews.push(c);if(c.url.includes('previous'))await new Promise(r=>setTimeout(r,450));return {fingerprint:c.url+'|'+c.explicitDestination,matchedRuleIds:['rule'],matchedRuleNames:['Archive rule'],destination:c.explicitDestination||'/rules/archive',queueId:c.explicitQueue?c.queueId:'',priority:'normal'}},AddSmartDownload:async r=>{fixture.adds.push(r);return {id:'smart'}},AddReviewedDownloads:async req=>{fixture.adds.push(req);return ['job']},ChooseDirectory:async()=>'/choose/now',SaveBatch:async()=>{},CheckPastedLinks:async urls=>{fixture.head.push(urls);return []},Clipboard:async()=>''}}};""".replace('DESIGN',repr(design)))
   p.goto(base)
   if design=='v2':expect(p.locator('.v2-rail-shell')).to_be_visible()
   p.keyboard.press('Control+n');d=p.locator('#add-dialog');expect(d.get_by_role('heading',name='Add links')).to_be_visible()
   f=d.locator('#add-url');expect(f).to_be_focused();expect(d.get_by_role('button',name='Continue')).to_be_disabled();expect(d.get_by_role('button',name='Choose download timing')).to_be_hidden();expect(d.locator('#paste-rule-preview')).to_be_hidden();expect(d.locator('#add-directory')).to_be_hidden()
   f.fill('https://files.example/previous.zip');p.wait_for_function("()=>fixture.previews.some(c=>c.url.includes('previous'))")
   p.context.grant_permissions(['clipboard-read','clipboard-write'],origin=base)
   p.evaluate("navigator.clipboard.writeText('https://files.example/current.zip?token=sample')");f.focus();p.keyboard.press('Control+a');p.keyboard.press('Control+v')
   expect(f).to_be_hidden();expect(d.get_by_role('button',name='Edit link')).to_be_visible()
   expect(d.locator('.paste-direct-name')).to_have_text('current.zip');expect(d.locator('.paste-direct-size')).to_have_text('Size unknown');expect(d.locator('.paste-direct-label')).to_have_attribute('title','https://files.example/current.zip?…');expect(d.locator('#paste-rows input')).to_be_hidden();expect(d.locator('.paste-check-row')).to_be_hidden();expect(d.locator('.paste-status')).to_be_hidden()
   expect(d.locator('#paste-rule-preview')).to_contain_text('Destination set by rule');expect(d.locator('#add-directory')).to_have_value('/rules/archive')
   d.get_by_role('button',name='Change folder').click();expect(d.locator('#add-directory')).to_have_value('/choose/now')
   d.get_by_role('button',name='Download now').wait_for(state='visible');expect(d.get_by_role('button',name='Download now')).to_be_enabled()
   p.wait_for_timeout(500);assert p.evaluate('fixture.previews.at(-1).explicitDestination')=='/choose/now'
   assert p.evaluate('fixture.adds.length===0&&fixture.head.length===0')
   if os.getenv('YWD_SCREENSHOTS'):p.screenshot(path=Path(os.environ['YWD_SCREENSHOTS'])/f'followup-direct-{design}.png')
   d.get_by_role('button',name='Download now').click();expect(d).not_to_be_visible()
   req=p.evaluate('fixture.adds[0]');assert req['download']['url']=='https://files.example/current.zip?token=sample' and req['context']['explicitDestination']=='/choose/now' and req['previewFingerprint']=='https://files.example/current.zip?token=sample|/choose/now';assert p.evaluate('fixture.adds.length')==1
   p.evaluate('fixture.rules=false');p.keyboard.press('Control+n');expect(d).to_be_visible()
   content='\n'.join('https://files.example/%d.zip' % i for i in range(201));f.fill(content);expect(d.locator('#paste-feedback')).to_have_text('review up to 200 links at a time');expect(f).to_have_value(content);expect(d.get_by_role('button',name='Continue')).to_be_disabled()
   f.fill('https://files.example/held.zip');expect(d.get_by_role('button',name='Download now')).to_be_enabled();d.get_by_role('button',name='Choose download timing').click();d.get_by_role('menuitemradio',name='Add to list').click();assert p.evaluate('fixture.adds.length')==1
   d.get_by_role('button',name='Cancel',exact=True).click();expect(d).not_to_be_visible();assert p.evaluate('fixture.adds.length')==1
   assert not errors,errors;assert not remote,remote;p.close()
  b.close()
  print('PASS: both shells; quiet empty entry; signed URL hidden in row and retained verbatim; no HEAD; stale rule preview ignored; explicit folder wins; one commit; 201 links retain input; cancellation zero new jobs.')
