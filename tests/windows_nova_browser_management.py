"""Packaged Windows setup UI -> genuine installed browser management address, cold and warm."""
import argparse
import ctypes
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import winreg

import psutil
from pywinauto import Desktop
from pywinauto.keyboard import send_keys
import win32api
import win32clipboard
import win32con
from windows_design_v2_qa import screen_mode, wait
from windows_portable_capture import NativeManifest, WebViewObserver, require_expected_receipt, write_json

BROWSERS={
    'chrome': ('chrome.exe', r'Google\Chrome', 'chrome://extensions/'),
    'edge': ('msedge.exe', r'Microsoft\Edge', 'edge://extensions/'),
    'brave': ('brave.exe', r'BraveSoftware\Brave-Browser', 'brave://extensions/'),
    'vivaldi': ('vivaldi.exe',r'Vivaldi','vivaldi://extensions/'),
    'chromium': ('chrome.exe', 'Chromium', 'chrome://extensions/'),
}
HOST='com.you_want_download.browser'
ORIGIN='chrome-extension://bbgoclldighafaailfbnaobahnoagabm/'


def restore_registration(item):
    key,existed,value=item
    if not existed:
        try:winreg.DeleteKey(winreg.HKEY_CURRENT_USER,key)
        except FileNotFoundError:pass
    else:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key,0,winreg.KEY_SET_VALUE) as registry:
            if value is not None:winreg.SetValueEx(registry,'',0,value[1],value[0])
            else:
                try:winreg.DeleteValue(registry,'')
                except FileNotFoundError:pass


def current_registration(key):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key) as registry:
            try: return key,True,winreg.QueryValueEx(registry,'')
            except FileNotFoundError:return key,True,None
    except FileNotFoundError:return key,False,None


def clipboard_text():
    win32clipboard.OpenClipboard()
    try:
        return win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT) if win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT) else ''
    finally:win32clipboard.CloseClipboard()


def native_address(wnd):
    # Read the address bar of the real browser window, not title nor process
    # arguments. No address is submitted by this capture keyboard sequence.
    wnd.set_focus()
    sequence=ctypes.windll.user32.GetClipboardSequenceNumber()
    send_keys('^l^c')
    wait(lambda:ctypes.windll.user32.GetClipboardSequenceNumber()!=sequence,
         'Browser did not supply a fresh clipboard address',3)
    address=wait(clipboard_text,'Address bar is empty',3)
    send_keys('{ESC}')
    return address


def current_windows(desktop,image):
    result=[]
    for wnd in desktop.windows():
        if not wnd.is_visible() or wnd.rectangle().height()<300:continue
        try:
            if psutil.Process(wnd.element_info.process_id).name().lower()==image: result.append(wnd)
        except (psutil.Error,OSError):pass
    return result


def close_runner_browser(image):
    candidate=[p for p in psutil.process_iter(['name','pid']) if (p.info['name'] or '').lower()==image]
    for process in candidate:
        try:process.terminate()
        except (psutil.NoSuchProcess,psutil.AccessDenied):pass
    _,alive=psutil.wait_procs(candidate,timeout=4)
    if any(p.is_running() for p in alive):
        raise AssertionError('Cannot establish a cold browser process start on this disposable runner')
    return len(candidate)


def run(exe,out):
    if os.name!='nt' or os.getenv('RUNNER_ENVIRONMENT')!='github-hosted':
        raise RuntimeError('Disposable hosted Windows CI only')
    commit,digest=require_expected_receipt(exe,(None,None))
    out.mkdir(parents=True,exist_ok=True)
    manifest=NativeManifest(out/'CAPTURE-MANIFEST.json',exe,'native management address bar and packaged setup UI')
    manifest.flush()
    report=dict(commit=commit,portable_sha256=digest,browsers={},limitations=[
        'Default system browser profile in a disposable Windows CI account.',
        'Management UI is verified through the real omnibox. No inference from launching a process.',
        'Alternative personal profiles and release upgrade are outside this check.'])
    mode=screen_mode()
    try:
        with tempfile.TemporaryDirectory(prefix='ywd-nova-browser-management-',ignore_cleanup_errors=True) as tmp:
            profile=Path(tmp);config=profile/'Roaming'/'YouWantDownload'
            config.mkdir(parents=True); dest=profile/'Downloads';dest.mkdir()
            (config/'interface-design').write_text('v2\n')
            (config/'startup-choice-v1').write_text('dismissed\n')
            write_json(config/'downloads.json',dict(items=[],settings=dict(concurrency=1,segments=1,
                downloadDirectory=str(dest),autoPaste=False)))
            observer=WebViewObserver()
            env=dict(os.environ,APPDATA=str(config.parent),LOCALAPPDATA=str(profile/'Local'),
                     USERPROFILE=str(profile),WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'),**observer.env())
            with (out/'app.log').open('wb') as log:
                proc=subprocess.Popen([str(exe)],cwd=profile,env=env,stdout=log,stderr=subprocess.STDOUT)
            desk=Desktop(backend='uia')
            try:
                app=wait(lambda:next((w for w in desk.windows(title='You Want Download') if w.is_visible()
                    and w.element_info.process_id==proc.pid),None),'Native app window missing',35)
                app.set_focus()
                def open_ui():
                    def show(_,p):
                        p.locator('[data-view="settings"]').click()
                        p.locator('#browser-ext-setup').click()
                        p.locator('#browser-setup-browser option').first.wait_for(state='attached',timeout=8000)
                        return p.locator('#browser-setup-browser option').evaluate_all('(options)=>options.map(o=>o.value)')
                    return observer.observe(show)
                wait(lambda:observer.observe(lambda _,p:p.locator('[data-view="settings"]').count()),'App WebView not ready',12)
                detected=set(open_ui()).intersection(BROWSERS)
                if not detected:raise RuntimeError('No real supported installed browser detected')
                for bid in BROWSERS:
                    image,family,expected=BROWSERS[bid]
                    result=report['browsers'][bid]={}
                    if bid not in detected:
                        result.update(status='not tested',reason='Not detected as a standard installation by packaged app')
                        continue
                    key=fr'Software\{family}\NativeMessagingHosts\{HOST}'
                    previous=current_registration(key)
                    try:
                        result['previous_browser_processes_closed']=close_runner_browser(image)
                        app.set_focus()
                        def prepare(_,p):
                            p.locator('#browser-setup-browser').select_option(value=bid,force=True)
                            p.locator('#browser-setup-open').click()
                            p.locator('#browser-setup-ready').wait_for(state='visible',timeout=12000)
                            return p.locator('#browser-setup-directory').evaluate('(e)=>e.value')
                        folder=Path(observer.observe(prepare))
                        assert folder.is_dir() and folder.is_relative_to(config),folder
                        assert (folder/'manifest.json').is_file(),folder
                        registration=current_registration(key)[2]
                        assert registration, f'Missing native registration for {bid}'
                        packet=json.loads(Path(registration[0]).read_text(encoding='utf-8'))
                        assert packet['name']==HOST and packet['allowed_origins']==[ORIGIN]
                        helper=Path(packet['path'])
                        assert helper.is_file() and helper.is_relative_to(config)
                        result['prepared_extension_version']=json.loads((folder/'manifest.json').read_text())['version']
                        result['registered_helper_sha256']=sha256(helper.read_bytes()).hexdigest()
                        img=out/f'{bid}-native-setup.png';app.capture_as_image().save(img)
                        manifest.add_window(img,app,f'{bid} prepared browser integration','classic','en')
                        launch=lambda:observer.observe(lambda _,p:p.locator('#browser-setup-reopen').click())
                        # Prove the app's separate Copy Address action, not URL hardcoding in the browser.
                        def copy(_,p):
                            p.locator('#browser-setup-address-help summary').click()
                            p.locator('#browser-setup-address-copy').click()
                        observer.observe(copy)
                        copied=wait(clipboard_text,'Application did not place the browser URL on the clipboard',5)
                        assert copied==expected,(bid,copied)
                        result['copy_address']=copied
                        assert not current_windows(desk,image)
                        for phase in ('cold','warm'):
                            known={w.handle for w in current_windows(desk,image)}
                            if phase=='warm':assert known,'Browser was not already open for the warm check'
                            app.set_focus()
                            launch()
                            def found():
                                windows=current_windows(desk,image)
                                return next((w for w in windows if w.handle not in known and
                                    'extensions' in w.window_text().lower()),None)
                            wnd=wait(found,f'{bid} did not expose a new real Extensions window ({phase})',22)
                            address=native_address(wnd)
                            assert address.rstrip('/')==expected.rstrip('/'),(bid,phase,address)
                            img=out/f'{bid}-{phase}-genuine-extensions.png';wnd.capture_as_image().save(img)
                            manifest.add_window(img,wnd,f'{bid} genuine Windows Extensions ({phase})','browser default','en')
                            result[phase]={'address':address,'process_id':wnd.element_info.process_id}
                        result['status']='passed'
                    except Exception as e:
                        result.update(status='failed',error=f'{type(e).__name__}: {e}')
                    finally:
                        restore_registration(previous)
                        close_runner_browser(image)
                assert all(x['status']!='failed' for x in report['browsers'].values()),report['browsers']
            finally:
                if proc.poll() is None:subprocess.run(['taskkill','/pid',str(proc.pid),'/t','/f'],capture_output=True,check=False)
    except Exception as e:
        report['error']=f'{type(e).__name__}: {e}'
        raise
    finally:
        write_json(out/'run-notes.json',report)
        if mode:win32api.ChangeDisplaySettings(mode,0)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('exe',type=lambda x:Path(x).resolve(strict=True))
    cli.add_argument('--out',required=True,type=lambda x:Path(x).resolve())
    args=cli.parse_args()
    run(args.exe,args.out)
