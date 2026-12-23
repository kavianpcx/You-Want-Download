"""P14 source renderer supplemental textbox gesture test. Not native Windows proof."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import json,os
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE
from next_phase2_features_ui import PHASE2
ROOT=Path(__file__).resolve().parents[1]
OUT=Path(os.environ.get('P14_TEXTBOX_OUT','p14-textbox-source'))
OUT.mkdir(parents=True,exist_ok=True)
results=[]
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT/'frontend/dist')) as server:
 Thread(target=server.serve_forever,daemon=True).start()
 origin=f'http://127.0.0.1:{server.server_port}'
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
  for shell in ('original','v2'):
   for width,height in ((800,560),(1440,900)):
    context=browser.new_context(viewport={'width':width,'height':height})
    context.grant_permissions(['clipboard-read','clipboard-write'],origin=origin)
    page=context.new_page()
    page.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{shell}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};window.go.main.App.ReviewPastedLinks=async()=>[];")
    page.goto(origin+'/?existing')
    expect(page.locator('[data-id=older]')).to_be_visible()
    page.keyboard.press('Control+n')
    link=page.get_by_role('textbox',name='Links')
    expect(link).to_be_focused()
    expect(link).to_have_value('')
    page.keyboard.press('Shift+Tab')
    expect(page.get_by_role('button',name='Close Add links')).to_be_focused()
    page.keyboard.press('Tab')
    expect(link).to_be_focused()
    prefix=f'{shell}-{width}x{height}'
    page.screenshot(path=OUT/f'{prefix}-01-tab.png')
    page.keyboard.press('Shift+Tab');link.click()
    expect(link).to_be_focused()
    page.keyboard.type('alpha beta',delay=25)
    expect(link).to_have_value('alpha beta')
    page.keyboard.press('Control+End')
    page.keyboard.press('Shift+ArrowLeft');page.keyboard.press('Shift+ArrowLeft');page.keyboard.press('Shift+ArrowLeft');page.keyboard.press('Shift+ArrowLeft')
    page.keyboard.type('gamma')
    expect(link).to_have_value('alpha gamma')
    page.evaluate("navigator.clipboard.writeText(' / delta')")
    page.keyboard.press('Control+End')
    page.keyboard.press('Control+v')
    expect(link).to_have_value('alpha gamma / delta')
    page.keyboard.press('Control+Home')
    for _ in range(5):page.keyboard.press('Shift+ArrowRight')
    page.keyboard.press('Control+c')
    assert page.evaluate('navigator.clipboard.readText()')=='alpha'
    page.keyboard.type('prefix')
    expect(link).to_have_value('prefix gamma / delta')
    page.screenshot(path=OUT/f'{prefix}-02-edited.png')
    link.click()
    page.keyboard.press('Control+End')
    page.keyboard.type('z')
    expect(link).to_have_value('prefix gamma / deltaz')
    page.keyboard.press('Control+a');page.keyboard.press('Backspace')
    expect(link).to_have_value('')
    page.screenshot(path=OUT/f'{prefix}-03-clear.png')
    page.keyboard.press('Escape')
    expect(page.locator('#add-dialog')).not_to_be_visible()
    results.append({'shell':shell,'viewport':[width,height],'status':'pass','desktop_native':False})
    context.close()
  browser.close()
(OUT/'report.json').write_text(json.dumps(results,indent=2))
print('PASS',len(results))
