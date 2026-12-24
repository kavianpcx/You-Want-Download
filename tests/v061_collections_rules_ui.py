"""Renderer only: targeted collection menu refresh and rule editor regressions.
Native package/UIA and actual filesystem receipts remain independent gates.
"""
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
def in_window(p,loc):
    expect(loc).to_be_visible();r=loc.bounding_box();v=p.viewport_size
    assert r and r['x']>=-1 and r['y']>=-1 and r['x']+r['width']<=v['width']+1 and r['y']+r['height']<=v['height']+1,(r,v)
    assert loc.evaluate('el=>{const r=el.getBoundingClientRect();return el.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))}'), 'Control not actually hittable'
def shot(p,design,name):
    if os.getenv('SHOT_DIR'):p.screenshot(path=str(Path(os.getenv('SHOT_DIR'))/(design+'-'+name+'.png')))
def run(p,url,design):
 p.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+f"""
 window.go.main.App.InterfaceDesign=async()=>'{design}';
 window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{window.designReady=true}};
 fixture.collections=[{{id:'sample',name:'Documents',kind:'manual',jobIds:['older']}},...Array.from({{length:10}},(_,i)=>({{id:'m'+i,name:'Fixture '+i,kind:'manual',jobIds:[]}}))];
 fixture.collections.push({{id:'smart',name:'A particularly long independently created smart collection for the layout test',kind:'smart',rule:{{statuses:['completed']}},jobIds:[]}});
 window.go.main.App.ListVirtualCollections=async()=>[{{id:'large',name:'Large files',kind:'virtual',jobIds:[],explanation:'Large downloads with a long descriptive label for the shared row.'}}];
 window.go.main.App.ListDownloadCategories=async()=>[{{name:'Existing category',jobIds:[]}}];
 window.go.main.App.InspectSmartRuleDestination=async path=>{{fixture.calls.push(['inspect-folder',path]);if(path.includes('denied'))throw Error('Destination permission denied');return {{path,exists:true,parent:path}}}};
 """)
 p.goto(url+'?existing');expect(p.locator('[data-id=older]')).to_be_visible()
 p.locator('[data-view=collections]').click();cards=p.locator('.next-collection-card');expect(cards).to_have_count(14)
 assert cards.filter(has_text='Large files').locator('.next-collection-menu').count()==0
 # Verify equal heights within each grid row, even with mixed explanation/title lengths.
 if design=='v2':
    for w,h in [(1440,900),(1024,660),(800,560)]:
      p.set_viewport_size({'width':w,'height':h})
      rows=cards.evaluate_all('cards=>{const rows={};for(const e of cards){const r=e.getBoundingClientRect(),key=Math.round(r.y);(rows[key]??=[]).push(Math.round(r.height))}return Object.values(rows)}')
      assert all(max(v)-min(v)<=1 for v in rows),(w,rows)
      shot(p,design,f'grid-{w}')
 p.set_viewport_size({'width':800,'height':560})
 # Reproduce same-view refresh (baseline removes whole list and loses open menu).
 trigger=p.get_by_role('button',name='Manage collection: Fixture 9',exact=True);trigger.click();expect(trigger).to_have_attribute('aria-expanded','true')
 menu=p.locator('#next-active-collection-menu');delete=menu.get_by_role('button',name='Delete collection: Fixture 9',exact=True)
 in_window(p,delete);in_window(p,menu);expect(menu.get_by_role('button',name='Add selected downloads')).to_be_disabled()
 p.evaluate("window.originalTrigger=document.querySelector('[aria-label=\"Manage collection: Fixture 9\"]')")
 p.locator('[data-view=collections]').evaluate('b=>b.click()');p.wait_for_timeout(150)
 assert p.evaluate("window.originalTrigger===document.querySelector('[aria-label=\"Manage collection: Fixture 9\"]')")
 expect(trigger).to_have_attribute('aria-expanded','true');in_window(p,delete);shot(p,design,'menu')
 p.keyboard.press('Escape');expect(trigger).to_be_focused();expect(trigger).to_have_attribute('aria-expanded','false');expect(menu).to_have_count(0)
 trigger.press('Space');expect(menu).to_be_visible();expect(menu.get_by_role('button',name='Edit collection: Fixture 9')).to_be_focused()
 p.keyboard.press('ArrowDown');expect(delete).to_be_focused();p.keyboard.press('Enter')
 dlg=p.locator('dialog[open]');expect(dlg).to_contain_text('Downloaded files and download history are kept.');dlg.get_by_role('button',name='Cancel').click();expect(trigger).to_be_focused()
 trigger.press('Enter');delete.click();dlg.get_by_role('button',name='Delete collection').click()
 expect(trigger).to_have_count(0);assert p.evaluate("fixture.calls.filter(c=>c[0]==='delete-collection').length===1 && fixture.calls.every(c=>c[0]!=='remove')")
 # Opening a different card closes previous menu; edit does not navigate.
 manual=p.get_by_role('button',name='Manage collection: Documents');manual.click()
 menu.get_by_role('button',name='Edit collection: Documents').click();expect(dlg).to_be_visible();dlg.get_by_role('button',name='Cancel').click()
 assert p.locator('#next-heading').inner_text()=='Collections'
 # Rule editor: stable real header/footer and single scroll body.
 p.get_by_role('button',name='Smart rules').click();p.get_by_role('button',name='New rule').click()
 d=p.locator('dialog.next-rule-editor[open]');expect(d).to_be_visible()
 save=d.get_by_role('button',name='Save rule');cancel=d.get_by_role('button',name='Cancel')
 for w,h in [(800,560),(1024,660),(1440,900)]:
    p.set_viewport_size({'width':w,'height':h});in_window(p,save);in_window(p,cancel)
    assert d.evaluate("e=>e.scrollHeight<=e.clientHeight+1")
    d.locator('.next-rule-body').evaluate('e=>e.scrollTop=e.scrollHeight');in_window(p,save)
    d.locator('.next-rule-body').evaluate('e=>e.scrollTop=0');in_window(p,save)
    shot(p,design,f'rule-{w}')
 name=d.get_by_role('textbox',name='Name',exact=True);name.fill('Fixture ZIP')
 save.click();expect(d).to_contain_text('Choose at least one match condition.')
 d.get_by_role('textbox',name='File extensions (comma separated)').fill('.ZIP, zip')
 d.get_by_role('combobox',name='Add condition').select_option('minimum');d.get_by_role('combobox',name='Add condition').select_option('maximum');d.get_by_role('spinbutton',name='Minimum size').fill('100');d.get_by_role('spinbutton',name='Maximum size').fill('99');save.click();expect(d).to_contain_text('Enter a valid file-size interval')
 d.get_by_role('spinbutton',name='Maximum size').fill('200');save.click();expect(d).to_contain_text('Choose at least one rule action.')
 picker=d.get_by_role('combobox',name='Add action');expect(picker).to_be_visible();expect(d.locator('.next-rule-action-row:visible')).to_have_count(1)
 d.get_by_role('button',name='Browse').click();expect(d.get_by_role('textbox',name='Destination')).to_have_value('/selected folder')
 picker.select_option('category');d.get_by_role('combobox',name='Category',exact=True).select_option('known:0')
 d.get_by_role('combobox',name='Category',exact=True).select_option('custom');d.get_by_role('textbox',name='Custom category name').fill('Custom documents')
 picker.select_option('tags');tags=d.get_by_role('textbox',name='Tags',exact=True);tags.fill('Books, Games');d.get_by_role('button',name='Remove tag Games').click();expect(tags).to_have_value('Books')
 d.get_by_role('textbox',name='Destination').fill('/denied');save.click();expect(d).to_contain_text('Destination permission denied');expect(save).to_be_enabled();d.get_by_role('button',name='Browse').click()
 cancel.click();expect(d).to_contain_text('Discard unsaved rule changes?');d.get_by_role('button',name='Continue editing').click();expect(name).to_have_value('Fixture ZIP')
 save.click();expect(d).to_have_count(0)
 assert p.evaluate("fixture.rules[0].match.extensions.join(',')==='zip' && fixture.rules[0].match.minBytes===100*1048576 && fixture.rules[0].action.category==='Custom documents' && fixture.rules[0].action.destination==='/selected folder' && fixture.rules[0].action.tagNames.join(',')==='Books'")
 assert p.evaluate("fixture.calls.every(c=>c[0]!=='batch'&&c[0]!=='single') && fixture.calls.filter(c=>c[0]==='inspect-folder').length===2 && fixture.calls.filter(c=>c[0]==='save-rule').length===1")
 p.set_viewport_size(dict(width=800,height=560))
 p.locator('#next-rule-list').get_by_role('button',name='Edit',exact=True).first.click()
 name.fill('Draft only');d.get_by_role('button',name='Revert').click()
 expect(name).to_have_value('Fixture ZIP')
 name.fill('Still a draft');d.get_by_role('button',name='Close',exact=True).click()
 d.get_by_role('button',name='Discard changes').click();expect(d).to_have_count(0)
 assert p.evaluate("fixture.rules[0].name==='Fixture ZIP'")
 p.locator('#next-rule-list').get_by_role('button',name='Edit',exact=True).first.click()
 d.get_by_role('button',name='Delete rule').click()
 confirm=p.locator('dialog.next-rule-dialog[open]:not(.next-rule-editor)')
 confirm.get_by_role('button',name='Cancel').click();expect(d).to_be_visible()
 assert p.evaluate('fixture.rules.length===1')
 d.get_by_role('button',name='Delete rule').click()
 confirm.get_by_role('button',name='Delete rule').click();expect(d).to_have_count(0)
 assert p.evaluate("!fixture.rules.length && fixture.calls.filter(c=>c[0]==='delete-rule').length===1")
 print('PASS saved rule revert, discard, cancel deletion and confirmed deletion',design)
 print('PASS',design,'menu geometry, no lost refresh identity, scoped deletion, keyboard focus/escape, rule footer at all sizes, validation and typed category/tags',flush=True)
if __name__=='__main__':
 with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT/'frontend/dist')) as server:
  Thread(target=server.serve_forever,daemon=True).start()
  with sync_playwright() as pw:
   b=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
   for design in ['original','v2']:
    p=b.new_page(viewport={'width':1024,'height':660});run(p,f'http://127.0.0.1:{server.server_port}/',design);p.close()
   b.close()
