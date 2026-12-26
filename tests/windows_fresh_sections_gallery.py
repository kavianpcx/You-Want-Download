"""Capture key pages across all six themes using the exact packaged Windows executable."""
import ctypes
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from pywinauto import Desktop, mouse
import win32api
from windows_design_v2_qa import pick, screen_mode, wait
from windows_portable_capture import NativeManifest, require_expected_receipt, write_json
from windows_premium_compact_queue import QUEUE, install_fixture

THEMES = (('Classic','classic'), ('Cinema','cinema'), ('Light','light'),
          ('Pink','cute'), ('Matrix','matrix'), ('Pure Black','black'))
PAGES = ('Appearance', 'Network', 'Downloads', 'Updates', 'Queue-Overview', 'Queue-Details', 'General-Settings', 'Downloads-Settings',
         'Files-Settings', 'Browser-Integration', 'Add-Download', 'Proxy-Settings')



def selected(control):
    try:
        return bool(control.iface_selection_item.CurrentIsSelected)
    except Exception:
        return control.iface_toggle.CurrentToggleState == 1


def capture(exe, root):
    commit, sha = require_expected_receipt(exe, (None, None))
    original_mode = screen_mode(prefer_large=True)
    user32 = ctypes.windll.user32
    desk = Desktop(backend='uia')
    errors = []
    try:
        for folder, flag in (('Original','original'), ('Version-2','v2')):
            out=root/folder
            out.mkdir(parents=True,exist_ok=True)
            manifest=NativeManifest(out/'CAPTURE-MANIFEST.json', exe,
                                    'Exact same-run Portable on Windows with accessibility controls: '+folder)
            manifest.flush()
            with tempfile.TemporaryDirectory(prefix='nova-themes-',ignore_cleanup_errors=True) as scratch:
                profile=Path(scratch)
                cfg,_=install_fixture(profile)
                (cfg/'interface-design').write_text(flag+'\n',encoding='ascii')
                env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(profile/'Local'),
                         USERPROFILE=str(profile),WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'))
                process=subprocess.Popen([str(exe)],cwd=profile,env=env,creationflags=subprocess.CREATE_NO_WINDOW,
                                         stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
                win = None
                try:
                    win=wait(lambda:next((w for w in desk.windows(title='You Want Download')
                        if w.is_visible() and w.element_info.process_id == process.pid),None),'App failed to start',35)
                    pick(win,'All downloads',('Button',),True,25)
                    assert user32.SetWindowPos(ctypes.c_void_p(win.handle),0,15,12,1440,900,0x04)
                    win.set_focus()
                    time.sleep(2)
                    def invoke(label, kinds):
                        control=pick(win,label,kinds,True,8)
                        try:
                            control.iface_invoke.Invoke()
                        except Exception:
                            control.click_input()
                    def leave_settings_for_downloads():
                        invoke('All downloads',('Button',))
                        def next_control():
                            search = None
                            for c in win.descendants():
                                if not c.is_visible() or not c.is_enabled():
                                    continue
                                label = c.window_text()
                                if label == 'Save and leave' and c.element_info.control_type == 'Button':
                                    return (c, True)
                                if flag == 'original' and label == 'Search downloads' and c.element_info.control_type == 'Edit':
                                    search = (c, False)
                                # Product v3 intentionally removes the duplicate local
                                # search field in V2. Exact P2 accessibility receipts
                                # expose the Downloads grid and Add URL after navigation.
                                if flag == 'v2' and label == 'Downloads' and c.element_info.control_type == 'DataGrid':
                                    search = (c, False)
                            return search
                        _, blocked = wait(next_control, 'Neither downloads workspace nor save confirmation appeared', 8)
                        if blocked:
                            invoke('Save and leave', ('Button',))
                        readiness = (('Search downloads', ('Edit',)) if flag == 'original'
                                     else ('Downloads', ('DataGrid',)))
                        ready=pick(win,readiness[0],readiness[1],False,8)
                        assert ready.is_enabled(), 'Downloads remains blocked by a dialog'
                        assert pick(win,'Add URL',('Button',),False,8).is_enabled()
                        if blocked:
                            # The real Settings saved toast expires after 2.8s.
                            # Record steady-state pages instead of masking the queue footer.
                            time.sleep(3.1)
                    def appearance():
                        invoke('Settings',('Button',))
                        invoke('Appearance',('TabItem','Button'))
                    def snapshot(key, page):
                        client = win.rectangle()
                        path = out/key/page/f'{client.width()}x{client.height()}.png'
                        path.parent.mkdir(parents=True,exist_ok=True)
                        im = win.capture_as_image().convert('RGB')
                        if not im.getbbox() or all(a == b for a,b in im.getextrema()):
                            raise AssertionError(f'Blank capture: {folder} {key} {page}')
                        im.save(path)
                        manifest.add_window(path,win,folder+' '+page,key,'en')
                        manifest.flush()
                    for title,key in THEMES:
                        try:
                            appearance()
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
                            snapshot(display_key,'Appearance')
                            if key != 'classic':
                                continue
                            invoke('Connection' if flag=='original' else 'Network',('TabItem','Button'))
                            pick(win,'Adaptive connections',('Text','Group','Header','CheckBox','Button'),True,8)
                            time.sleep(.25)
                            snapshot(display_key,'Network')
                            invoke('Proxy / SOCKS' if flag=='original' else 'Network',('TabItem',))
                            pick(win,'HTTP / HTTPS / SOCKS5 proxy' if flag=='original' else 'Proxy URL',
                                 ('Text','Header','Group','Edit'),True,8)
                            if flag == 'v2':
                                proxy_edit=pick(win,'Proxy URL',('Edit',),False,8)
                                assert proxy_edit.rectangle().width() >= 300, 'V2 1440px proxy input must be practically editable'
                                pick(win,'No custom proxy.',('Text','Group'),True,8)
                            snapshot(display_key,'Proxy-Settings')
                            invoke('Downloads',('TabItem',))
                            snapshot(display_key,'Downloads-Settings')
                            invoke('Save To' if flag=='original' else 'Files',('TabItem',))
                            snapshot(display_key,'Files-Settings')
                            invoke('General',('TabItem',))
                            pick(win,'Set up in browser',('Button',),False,8)
                            snapshot(display_key,'General-Settings')
                            invoke('Set up in browser',('Button',))
                            pick(win,'Browser',('ComboBox','Button'),False,8)
                            snapshot(display_key,'Browser-Integration')
                            invoke('Close browser setup',('Button',))
                            leave_settings_for_downloads()
                            snapshot(display_key,'Downloads')
                            invoke('Add URL',('Button',))
                            pick(win,'Close Add links',('Button',),False,8)
                            snapshot(display_key,'Add-Download')
                            invoke('Close Add links',('Button',))
                            invoke('Updates',('Button',))
                            pick(win,'Check for updates',('Button',),False,8)
                            snapshot(display_key,'Updates')
                            invoke('Queues',('Button',))
                            pick(win,'Open queue: '+QUEUE,('Button',),False,8)
                            snapshot(display_key,'Queue-Overview')
                            invoke('Open queue: '+QUEUE,('Button',))
                            # Original wide workspace now exposes real section headings;
                            # at compact effective DPI it retains a tab selector.
                            if flag=='original':
                                pick(win,'Files in the queue',('Text','Heading','Header','TabItem','Button'),False,8)
                                pick(win,'Schedule',('Text','Heading','Header','TabItem','Button'),False,8)
                            from windows_queue_clock_controls import find_clock
                            wait(lambda: all(find_clock(win,kind) is not None for kind in ('start','stop')), 'Native clock fields unavailable', 8)
                            snapshot(display_key,'Queue-Details')
                        except Exception as error:
                            errors.append({'interface':folder,'theme':key,'error':str(error)})
                            win.capture_as_image().save(out/f'diagnostic-{key}.png')
                            write_json(out/f'diagnostic-{key}-controls.json',
                                       [{'type':c.element_info.control_type,'name':c.window_text()}
                                        for c in win.descendants() if c.is_visible()])
                            # Recover only through the actual dialog flow, without discarding the preview theme.
                            dialogs = [c for c in win.descendants(control_type='Button')
                                       if c.is_visible() and c.window_text() == 'Save and leave']
                            if dialogs:
                                dialogs[0].click_input()
                except Exception as error:
                    errors.append({'interface':folder,'error':str(error)})
                    if win is not None:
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
            expected=len(THEMES)-1+len(PAGES)
            if len(manifest.entries) != expected:
                errors.append({'interface':folder,'captured':len(manifest.entries),'expected':expected})
    finally:
        if original_mode:
            win32api.ChangeDisplaySettings(original_mode,0)
    write_json(root/'result.json',{'candidate':commit,'portable_sha256':sha,
                                  'pages':list(PAGES),'expected_pngs':2*(len(THEMES)-1+len(PAGES)),'errors':errors})
    assert any(root.rglob('1440x900.png')), errors


if __name__=='__main__':
    if os.name!='nt' or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted':
        raise RuntimeError('Disposable hosted Windows only')
    capture(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve())
