"""Renderer only: actual Ctrl+K, literal keyboard input and Mini Mode activation."""
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import os,re
from playwright.sync_api import sync_playwright,expect
from everyday_ui_smoke import BRIDGE,QuietHandler
from next_generation_ui import NEXT_BRIDGE
ROOT=Path(os.environ.get('YWD_NEXT_TEST_ROOT',Path(__file__).resolve().parents[1]))
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT/'frontend/dist')) as server:
 Thread(target=server.serve_forever,daemon=True).start()
 with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
    for design in ('original','v2'):
      page=browser.new_page(viewport={'width':1440,'height':900})
      page.add_init_script(BRIDGE+NEXT_BRIDGE+f"\nwindow.go.main.App.InterfaceDesign=async()=>'{design}';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{{}};window.go.main.App.SetMiniMode=async enabled=>({{enabled,alwaysOnTop:false}});")
      page.goto(f'http://127.0.0.1:{server.server_port}/?existing')
      expect(page.locator('[data-id=older]')).to_be_visible()
      page.keyboard.press('Control+k')
      d=page.locator('#next-original-command-palette' if design=='original' else '#v2-command-palette')
      expect(d).to_be_visible()
      field=d.get_by_role('combobox');expect(field).to_be_focused()
      field.click();page.keyboard.type('Mini Mode',delay=35);expect(field).to_have_value('Mini Mode')
      selected=d.get_by_role('option',name=re.compile(r"^Mini Mode(?: Tools)?$"))
      expect(selected).to_have_count(1);expect(selected).to_have_attribute('aria-selected','true')
      field.press('Enter');expect(page.locator('#mini-mode-panel')).to_be_visible()
      expect(page.get_by_role('button',name='Restore main window')).to_be_focused()
      page.get_by_role('button',name='Restore main window').click();expect(page.locator('#mini-mode-panel')).to_be_hidden()
      print('PASS',design)
      page.close()
    browser.close()
