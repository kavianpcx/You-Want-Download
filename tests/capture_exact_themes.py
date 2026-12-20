"""Capture all six real themes in Original and V2 from the published binary."""
import ctypes
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from pywinauto import Desktop, mouse
import win32api
from windows_design_v2_qa import click, pick, screen_mode, wait
from windows_portable_capture import NativeManifest, require_expected_receipt, write_json
from windows_premium_compact_queue import install_fixture

THEMES = (('Classic','classic'), ('Cinema','cinema'), ('Light','light'),
          ('Pink','cute'), ('Matrix','matrix'), ('Pure Black','black'))
PIN = ('eb8c3aac401c8ded91a359368723e00c83376916',
       'f0c3723b2c9a73040551494cc0272933eef6179ca7ea89cde1119aa58fc3953d')


def selected(control):
    try:
        return bool(control.iface_selection_item.CurrentIsSelected)
    except Exception:
        return control.iface_toggle.CurrentToggleState == 1


def capture(exe, root):
    require_expected_receipt(exe, PIN)
    original_mode = screen_mode()
    user32 = ctypes.windll.user32
    desk = Desktop(backend='uia')
    errors = []
    try:
        for folder, flag in (('Original','original'), ('Version-2','v2')):
            out=root/folder
            out.mkdir(parents=True,exist_ok=True)
            manifest=NativeManifest(out/'CAPTURE-MANIFEST.json', exe,
                                    'Public 0.5.38 Portable, actual Windows capture with accessibility controls: '+folder)
            manifest.flush()
            with tempfile.TemporaryDirectory(prefix='nova-themes-',ignore_cleanup_errors=True) as scratch:
                profile=Path(scratch)
                cfg,_=install_fixture(profile)
                (cfg/'interface-design').write_text(flag+'\n',encoding='ascii')
                env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(profile/'Local'),
                         USERPROFILE=str(profile),WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'))
                process=subprocess.Popen([str(exe)],cwd=profile,env=env,creationflags=subprocess.CREATE_NO_WINDOW,
                                         stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
                try:
                    win=wait(lambda:next((w for w in desk.windows(title='You Want Download')
                        if w.is_visible() and w.element_info.process_id == process.pid),None),'App failed to start',35)
                    pick(win,'All downloads',('Button',),True,25)
                    assert user32.SetWindowPos(ctypes.c_void_p(win.handle),0,15,12,1440,900,0x04)
                    win.set_focus()
                    time.sleep(2)
                    def open_appearance():
                        b=pick(win,'Settings',('Button',),True,8)
                        try:
                            b.iface_invoke.Invoke()
                        except Exception:
                            b.click_input()
                        tab=pick(win,'Appearance',('TabItem','Button'),True,8)
                        try:
                            tab.iface_invoke.Invoke()
                        except Exception:
                            tab.click_input()
                        win.capture_as_image().save(out/'diagnostic-appearance.png')
                    open_appearance()
                    for title,key in THEMES:
                        try:
                            radio=pick(win,title,('RadioButton',),True,8)
                            try:
                                radio.iface_scroll_item.ScrollIntoView()
                            except Exception:
                                radio.set_focus()
                            time.sleep(.2)
                            try:
                                radio.iface_selection_item.Select()
                            except Exception:
                                radio.click_input()
                            wait(lambda:selected(radio),'Theme radio did not activate',5)
                            box=win.rectangle()
                            mouse.move(coords=(max(0,box.left-3),max(0,box.top-3)))
                            time.sleep(.25)
                            display_key={'cute':'pink','black':'pure-black'}.get(key,key)
                            image=out/(display_key+'.png')
                            win.capture_as_image().save(image)
                            manifest.add_window(image,win,folder+' theme '+title,display_key,'en')
                            manifest.flush()
                        except Exception as error:
                            errors.append({'interface':folder,'theme':key,'error':str(error)})
                except Exception as error:
                    errors.append({'interface':folder,'error':str(error)})
                    if 'win' in locals():
                        try:
                            win.capture_as_image().save(out/'diagnostic-failure.png')
                            write_json(out/'diagnostic-controls.json',
                                       [{'type':c.element_info.control_type,'name':c.window_text()}
                                        for c in win.descendants() if c.is_visible()])
                        except Exception:
                            pass
                finally:
                    subprocess.run(['taskkill','/PID',str(process.pid),'/T','/F'],
                                   capture_output=True,check=False)
                    manifest.flush()
            if len(manifest.entries) != 6:
                errors.append({'interface':folder,'captured':len(manifest.entries),'expected':6})
    finally:
        if original_mode:
            win32api.ChangeDisplaySettings(original_mode,0)
    write_json(root/'result.json',{'candidate':PIN[0],'published_portable_sha256':PIN[1],
                                  'expected_pngs':12,'errors':errors})
    assert not errors,errors


if __name__=='__main__':
    if os.name!='nt' or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted':
        raise RuntimeError('Disposable hosted Windows only')
    capture(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve())
