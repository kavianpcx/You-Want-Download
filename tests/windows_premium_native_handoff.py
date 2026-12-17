"""Actual installed Chromium extension -> exact clean Windows native review. QA only."""
import argparse
from contextlib import contextmanager
import ctypes
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import tempfile
from threading import Thread
import time
import winreg

from playwright.sync_api import sync_playwright
import psutil
from pywinauto import Desktop
import win32api
import win32con
from windows_design_v2_qa import pick, screen_mode, wait
from windows_portable_capture import NativeManifest, record_region, require_receipt, write_json

CANDIDATE='01fadbc7255514f2aad809b5f0268269c77c8b85'
OWNER_SHA='c1ed73f5b21ffb68f015ec48417dd5cfc0b615956fe9940f39dd3af234806e72'
ORIGIN='chrome-extension://bbgoclldighafaailfbnaobahnoagabm/'
ATTR='data-ywd-browser-review-bbgoclldighafaailfbnaobahnoagabm'
TITLE='You Want Download'
REVIEW=TITLE+' - Review browser downloads'
NATIVE_KEY='com.you_want_download.browser'
COUNT=13


class Fixture(BaseHTTPRequestHandler):
    def log_message(self,*_):pass

    def do_GET(self):
        if self.path not in ('/light','/dark'):self.send_error(404);return
        dark=self.path=='/dark'
        lang, direction=('fa','rtl') if dark else ('en','ltr')
        bg,panel,text,link=('#090f1a','#141f31','#eef3ff','#82aaff') if dark else ('#edf1f8','#ffffff','#182130','#164ac5')
        heading='گروه پیوندهای نمونه' if dark else 'Archive selection fixture'
        note='سیزده بخش آرشیو برای بازبینی. فایلی دانلود نمی‌شود.' if dark else 'Thirteen archive volumes for review. No transfer starts.'
        names=''.join(f'<a href="/qa-dataset.part{i:02d}.rar">{("بخش آرشیو" if dark else "Archive volume")} {i:02d}</a>' for i in range(1,COUNT+1))
        html=(f'<!doctype html><html lang="{lang}" dir="{direction}"><meta charset=utf-8><title>YWD handoff fixture</title>'
              f'<style>body{{background:{bg};color:{text};font:16px Segoe UI,sans-serif;padding:28px}}'
              f'main{{max-width:680px;margin:auto;padding:20px 28px;background:{panel};border-radius:14px}}'
              f'a{{display:block;color:{link};padding:4px;line-height:20px}}</style>'
              f'<main><h1>{heading}</h1><p>{note}</p>{names}</main>').encode('utf-8')
        self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8')
        self.send_header('Content-Length',str(len(html)));self.end_headers();self.wfile.write(html)


@contextmanager
def temporary_native_registration(path):
    previous=[]
    locations=[fr'Software\{family}\NativeMessagingHosts\{NATIVE_KEY}' for family in ('Chromium',r'Google\Chrome')]
    try:
        for location in locations:
            existed=True
            value=None
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER,location) as key:
                    try:value=winreg.QueryValueEx(key,'')
                    except FileNotFoundError:pass
            except FileNotFoundError:existed=False
            previous.append((location,existed,value))
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER,location) as key:
                winreg.SetValueEx(key,'',0,winreg.REG_SZ,str(path))
        yield
    finally:
        for location,existed,value in reversed(previous):
            if not existed:
                try:winreg.DeleteKey(winreg.HKEY_CURRENT_USER,location)
                except FileNotFoundError:pass
                continue
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,location,0,winreg.KEY_SET_VALUE) as key:
                if value is not None:winreg.SetValueEx(key,'',0,value[1],value[0])
                else:
                    try:winreg.DeleteValue(key,'')
                    except FileNotFoundError:pass


def run(exe,helper,source,out):
    if os.name!='nt' or os.getenv('RUNNER_ENVIRONMENT')!='github-hosted':
        raise RuntimeError('Disposable hosted Windows CI only')
    if require_receipt(exe)!=(CANDIDATE,OWNER_SHA):
        raise ValueError('Not the expected exact clean 01fadbc Windows portable')
    if subprocess.check_output(['git','-C',str(source),'rev-parse','HEAD'],text=True).strip()!=CANDIDATE:
        raise ValueError('Extension source checkout must match the portable source SHA')
    subprocess.run(['git','-C',str(source),'diff','--quiet','HEAD','--','browser-extension','cmd/ywd-browser-host','internal/browserinbox','go.mod','go.sum'],check=True)
    extension=source/'browser-extension'
    out.mkdir(parents=True,exist_ok=False)
    manifest=NativeManifest(out/'CAPTURE-MANIFEST.json',exe,'Windows UI Automation + installed Chromium MV3 extension')
    manifest.flush()
    desktop=Desktop(backend='uia')
    if any(x.is_visible() for x in desktop.windows(title=TITLE)):
        raise RuntimeError('An unrelated downloader window is already open; no overwrite')
    report=dict(commit=CANDIDATE,exe_sha256=OWNER_SHA,native_helper_sha256=sha256(helper.read_bytes()).hexdigest(),
        extension_source_commit=CANDIDATE,checks={},failures={},recordings=[],limits=[
        'Isolated headed Playwright Chromium and this exact portable only. Edge and physical DPI changes not claimed.',
        'Controlled selected URLs on loopback. Native import authentic; nothing submitted for download.'])
    orig=screen_mode()
    app=None
    with tempfile.TemporaryDirectory(prefix='ywd-clean-true-handoff-',ignore_cleanup_errors=True) as tmp, ThreadingHTTPServer(('127.0.0.1',0),Fixture) as server:
        Thread(target=server.serve_forever,daemon=True).start()
        profile=Path(tmp)
        local=profile/'Local'
        local.mkdir()
        config=profile/'Roaming'/'YouWantDownload'
        config.mkdir(parents=True)
        dst=profile/'Downloads';dst.mkdir()
        (config/'interface-design').write_text('v2\n')
        (config/'startup-choice-v1').write_text('dismissed\n')
        write_json(config/'downloads.json',dict(items=[],settings=dict(concurrency=2,segments=1,downloadDirectory=str(dst),autoPaste=False)))
        # Every participant gets identical APPDATA/USERPROFILE. No startup or
        # empty-profile switching, no diagnostic browser args in WebView2.
        env=dict(os.environ,APPDATA=str(config.parent),LOCALAPPDATA=str(local),USERPROFILE=str(profile),
                 WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'))
        for key in ('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS','WEBVIEW2_PIPE_FOR_SCRIPT_DEBUGGER'):
            env.pop(key,None)
        server_url=f'http://127.0.0.1:{server.server_port}'
        native_manifest=profile/'native-host.json'
        try:
            subprocess.run([str(helper),'--manifest',str(native_manifest)],env=env,check=True)
            generated=json.loads(native_manifest.read_text())
            assert generated['name']==NATIVE_KEY and generated['allowed_origins']==[ORIGIN]
            assert Path(generated['path']).resolve()==helper and generated['type']=='stdio'
            app=subprocess.Popen([str(exe)],cwd=profile,env=env,
                stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
            main=wait(lambda:next((w for w in desktop.windows(title=TITLE) if w.is_visible() and w.element_info.process_id==app.pid),None),
                    'Exact app did not open',35)
            pick(main,'Search or paste a link',('Button',),True,25)
            report['checks']['exact-v2-isolated-profile']='pass'
            with temporary_native_registration(native_manifest), sync_playwright() as pw:
                context=pw.chromium.launch_persistent_context(str(profile/'Chromium'),headless=False,no_viewport=True,env=env,
                  args=['--start-maximized','--no-default-browser-check','--no-first-run',
                    f'--load-extension={extension}',f'--disable-extensions-except={extension}'])
                try:
                    page=context.pages[0]
                    marker=page.locator(f'[{ATTR}="selection"]')
                    def display(mode):
                        page.goto(server_url+'/'+mode,wait_until='domcontentloaded')
                        page.bring_to_front()
                        page.locator(f'[{ATTR}-controller="on"]').wait_for(state='attached',timeout=8000)
                        return wait(lambda:next((w for w in desktop.windows() if w.is_visible() and
                            w.window_text().startswith('YWD handoff fixture') and
                            psutil.Process(w.element_info.process_id).name().lower() in ('chrome.exe','chromium.exe','chrome-for-testing.exe')),None),
                            'Headed fixture Chromium window unavailable',10)
                    def chrome_capture(chrome,name,mode):
                        chrome.set_focus()
                        img=out/(name+'.png')
                        chrome.capture_as_image().save(img)
                        metrics=page.evaluate('() => ({width:innerWidth,height:innerHeight,dpr:devicePixelRatio})')
                        manifest.add_window(img,chrome,name,mode,'fa' if mode=='dark' else 'en',css=metrics)
                    accessibility=context.new_cdp_session(page)
                    def select():
                        page.keyboard.press('Control+a');marker.wait_for(state='visible',timeout=8000)
                        # The trusted extension has a closed shadow root. Read
                        # its real browser accessibility tree rather than
                        # assuming "DOM host visible" proves a ready count.
                        caption=f'Review {COUNT} selected download links in You Want Download'
                        wait(lambda:any(node.get('name',{}).get('value')==caption and
                            node.get('role',{}).get('value')=='button' and not node.get('ignored')
                            for node in accessibility.send('Accessibility.getFullAXTree')['nodes']),
                            'The genuine toolbar did not report the expected ready link count',8)
                        selection=page.evaluate('getSelection().toString()')
                        assert selection,'Page links were not selected'
                        return selection
                    chrome=display('dark')
                    select();chrome_capture(chrome,'installed-windows-chromium-dark-rtl-toolbar','dark')
                    assert page.locator('html').get_attribute('dir')=='rtl'
                    report['checks']['dark-rtl-toolbar']='pass'
                    chrome=display('light'); r=chrome.rectangle()
                    # Maximized Chrome can report an outer resize border
                    # extending beyond the physical display. Restrict desktop
                    # capture to actual visible browser pixels.
                    x1=max(0,r.left);y1=max(0,r.top)
                    x2=min(win32api.GetSystemMetrics(0),r.right);y2=min(win32api.GetSystemMetrics(1),r.bottom)
                    video=out/'installed-extension-to-native-import.mp4'
                    assert x2-x1>=800 and y2-y1>=560,'Insufficient native browser recording area'
                    assert not any(w.is_visible() for w in desktop.windows(title=REVIEW))
                    with record_region(video,(x1,y1,x2-x1,y2-y1),minimum_seconds=1.5):
                        selection=select();chrome_capture(chrome,'installed-windows-chromium-toolbar','light')
                        before=marker.bounding_box()
                        assert before and before['width']>80,before
                        x=before['x']+before['width']-18;y=before['y']+before['height']/2
                        width,height=page.evaluate('() => [innerWidth,innerHeight]')
                        dx=105 if x<width/2 else -105;dy=52 if y<height/2 else -52
                        page.mouse.move(x,y);page.mouse.down()
                        page.mouse.move(x+dx,y+dy,steps=9);page.mouse.up()
                        after=marker.bounding_box()
                        assert after and abs(after['x']-before['x'])>35,(before,after)
                        assert page.evaluate('getSelection().toString()')==selection
                        assert not any(w.is_visible() for w in desktop.windows(title=REVIEW)),'Drag unexpectedly triggered import'
                        chrome_capture(chrome,'installed-windows-chromium-dragged','light')
                        report['checks']['grip-movement-without-import']='pass'
                        page.mouse.click(after['x']+16,after['y']+min(20,after['height']/2))
                        modal=wait(lambda:next((w for w in desktop.windows(title=REVIEW) if w.is_visible() and
                            psutil.Process(w.element_info.process_id).ppid()==app.pid),None),
                            'Exact native import child did not open from the browser toolbar',18)
                        pick(modal,'qa-dataset.rar',('CheckBox','Text','DataItem'),True,15)
                        pick(modal,'qa-dataset.part01.rar',('CheckBox','Text','DataItem'),True,15)
                        pick(modal,f'{COUNT} links visible',('Text','DataItem'),True,12)
                        assert len(context.pages)==1,'Handoff opened an intermediate browser tab or popup'
                        info=psutil.Process(modal.element_info.process_id)
                        assert Path(info.exe()).resolve()==exe,'Review is not a child of the pinned clean executable'
                        mr=modal.rectangle()
                        report['recording_contains_full_native_window']=x1<=mr.left and y1<=mr.top and x2>=mr.right and y2>=mr.bottom
                        modal.set_focus();time.sleep(.35)
                        img=out/'installed-windows-native-import.png'
                        modal.capture_as_image().save(img)
                        manifest.add_window(img,modal,'installed-windows-native-import','classic','en')
                        report['checks']['installed-chromium-native-handoff']='pass'
                        report['actual_visible_links']=COUNT
                        time.sleep(.65)
                        modal.close()
                    if video.is_file() and report.get('recording_contains_full_native_window'):
                        report['recordings'].append(video.name)
                    elif video.is_file():
                        video.unlink();report['limits'].append('Native review extended beyond browser recorder bounds; no clipped handoff clip retained.')
                finally:context.close()
        except Exception as error:
            report['failures']['installed-chromium-native-handoff']=f'{type(error).__name__}: {error}'
            report['isolated_native_inbox_remaining']=(config/'browser-inbox'/'review.json').is_file()
            raise
        finally:
            write_json(out/'run-notes.json',report)
            if app and app.poll() is None:
                subprocess.run(['taskkill','/pid',str(app.pid),'/t','/f'],capture_output=True,check=False)
            if orig:win32api.ChangeDisplaySettings(orig,0)
            server.shutdown()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exe',required=True,type=lambda f:Path(f).resolve(strict=True))
    parser.add_argument('--native-helper',required=True,type=lambda f:Path(f).resolve(strict=True))
    parser.add_argument('--source',required=True,type=lambda f:Path(f).resolve(strict=True))
    parser.add_argument('--out',required=True,type=lambda f:Path(f).resolve())
    args=parser.parse_args()
    run(args.exe,args.native_helper,args.source,args.out)
