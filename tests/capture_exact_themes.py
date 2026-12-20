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
          ('Pink','pink'), ('Matrix','matrix'), ('Pure Black','pure-black'))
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
                                    'Public 0.5.38 Portable, actual Windows UIA: '+folder)
            manifest.flush()
            with tempfile.TemporaryDirectory(prefix='nova-themes-',ignore_cleanup_errors=True) as scratch:
                profile=Path(scratch)
                cfg,_=install_fixture(profile)
                (cfg/'interface-design').write_text(flag+'\n',encoding='ascii')
                env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(profile/'Local'),
                         USERPROFILE=str(profile),WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'))
                process=subprocess.Popen([str(exe)],cwd=profile,env=env,
                                         stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
                try:
                    win=wait(lambda:next((w for w in desk.windows(title='You Want Download')
                        if w.is_visible() and w.element_info.process_id == process.pid),None),'App failed to start',35)
                    pick(win,'All downloads',('Button',),True,25)
                    assert user32.SetWindowPos(ctypes.c_void_p(win.handle),0,15,12,1440,900,0x04)
                    win.set_focus()
                    click(win,'Settings',prefix=False)
                    if flag=='v2':
                        click(win,'Appearance',('TabItem','Button'),prefix=True)
                    else:
                        click(win,'General',('TabItem','Button'),prefix=True)
                    for title,key in THEMES:
                        try:
                            control=pick(win,title,('RadioButton',),True,10)
                            try:
                                control.iface_scroll_item.ScrollIntoView()
                            except Exception:
                                control.set_focus()
                            time.sleep(.2)
                            control.click_input()
                            wait(lambda:selected(control),'Radio was not selected: '+title,6)
                            box=win.rectangle()
                            mouse.move(coords=(max(0,box.left-3),max(0,box.top-3)))
                            time.sleep(.25)
                            image=out/(key+'.png')
                            win.capture_as_image().save(image)
                            manifest.add_window(image,win,folder+' theme '+title,key,'en')
                            manifest.flush()
                        except Exception as error:
                            errors.append({'interface':folder,'theme':key,'error':str(error)})
                except Exception as error:
                    errors.append({'interface':folder,'error':str(error)})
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
