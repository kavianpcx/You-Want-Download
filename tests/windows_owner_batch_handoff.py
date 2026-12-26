"""Exact candidate browser bundle -> native import: package grouping and 200 selected links."""
import argparse
from contextlib import contextmanager
import ctypes
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import re
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
from threading import Thread
import time
import winreg

from playwright.sync_api import sync_playwright
from comtypes import COMError
import psutil
from PIL import Image, ImageGrab
from pywinauto import Desktop, mouse
import win32api
import win32con
from windows_design_v2_qa import click, pick, screen_mode, wait
from windows_portable_capture import NativeManifest, record_region, require_expected_receipt, write_json
from windows_next_mediajobs_qa import read_shared_json
from windows_next_wikimedia_qa import element_visible, focus_native, native_control
from native_uia_retry import read_uia
from pywinauto.keyboard import send_keys
from next_browser_capture_fixture import CAPTURE_HOST, CAPTURE_ORIGIN, start_fixture, exercise_capture

LEGACY_PIN=('01fadbc7255514f2aad809b5f0268269c77c8b85',
            'c1ed73f5b21ffb68f015ec48417dd5cfc0b615956fe9940f39dd3af234806e72')
ORIGIN='chrome-extension://bbgoclldighafaailfbnaobahnoagabm/'
ATTR='data-ywd-browser-review-bbgoclldighafaailfbnaobahnoagabm'
TITLE='You Want Download'
REVIEW=TITLE+' - Review browser downloads'
NATIVE_KEY='com.you_want_download.browser'
COUNT=200


class Fixture(BaseHTTPRequestHandler):
    def log_message(self,*_):pass

    def do_GET(self):
        if self.path not in ('/light','/dark','/mixed'):self.send_error(404);return
        dark=self.path=='/dark'
        lang, direction=('fa','rtl') if dark else ('en','ltr')
        bg,panel,text,link=('#090f1a','#141f31','#eef3ff','#82aaff') if dark else ('#edf1f8','#ffffff','#182130','#164ac5')
        heading='گروه پیوندهای نمونه' if dark else 'Archive selection fixture'
        note='دویست بخش آرشیو برای بازبینی. فایلی دانلود نمی‌شود.' if dark else 'Two hundred archive volumes for review. No transfer starts.'
        names=''.join(f'<a href="https://downloads.example.com/qa-dataset.part{i:03d}.rar">{("بخش آرشیو" if dark else "Archive volume")} {i:02d}</a>' for i in range(1,COUNT+1))
        if self.path=='/mixed':
            names='<a href="https://downloads.example.com/mixed-review.zip">Direct ZIP fixture</a><a href="https://commons.wikimedia.org/wiki/File:Big_buck_bunny_ecu.ogv">Licensed Wikimedia video</a>'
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


def extension_icon_point(wnd, path):
    """Locate the installed pinned action by matching its actual icon pixels."""
    r=wnd.rectangle()
    left=max(0,r.left,r.right-440);top=max(0,r.top)
    right=min(win32api.GetSystemMetrics(0),r.right)
    bottom=min(win32api.GetSystemMetrics(1),r.bottom,top+105)
    if right-left<80 or bottom-top<50:
        return None
    screen=ImageGrab.grab(bbox=(left,top,right,bottom)).convert('RGB')
    px=screen.load()
    def blue(red,green,blue_channel):
        return blue_channel-red>35 and green-red>4 and blue_channel>120
    source=Image.open(path).convert('RGBA')
    best=(0,None)
    for size in (16,20,24,32):
        icon=source.resize((size,size),Image.Resampling.LANCZOS)
        ink=[(x,y) for y in range(size) for x in range(size)
             if (rgb:=icon.getpixel((x,y)))[3]>155 and blue(*rgb[:3])]
        if len(ink)<10:
            continue
        sx,sy=ink[len(ink)//2]
        for y in range(sy,min(screen.height-size+sy,90)):
            for x in range(sx,screen.width-size+sx):
                if not blue(*px[x,y]):
                    continue
                x0,y0=x-sx,y-sy
                hits=sum(blue(*px[x0+dx,y0+dy]) for dx,dy in ink)
                coverage=hits/len(ink)
                if coverage<.70:
                    continue
                outside=sum(blue(*px[x0+dx,y0+dy]) for dy in range(size) for dx in range(size))
                score=2*hits/(len(ink)+outside)
                if score>best[0]:
                    best=(score,(left+x0+size//2,top+y0+size//2))
    return best[1] if best[0]>=.68 else None


def run(exe,helper,source,out,extension):
    if os.name!='nt' or os.getenv('RUNNER_ENVIRONMENT')!='github-hosted':
        raise RuntimeError('Disposable hosted Windows CI only')
    commit, digest=require_expected_receipt(exe,LEGACY_PIN)
    if subprocess.check_output(['git','-C',str(source),'rev-parse','HEAD'],text=True).strip()!=commit:
        raise ValueError('Extension source checkout must match the portable source SHA')
    subprocess.run(['git','-C',str(source),'diff','--quiet','HEAD','--','browser-extension','cmd/ywd-browser-host','internal/browserinbox','go.mod','go.sum'],check=True)
    tracked=source/'browser-extension'
    tracked_names={p.name for p in tracked.iterdir() if p.is_file()}
    actual_names={p.name for p in extension.iterdir() if p.is_file()}
    assert tracked_names==actual_names,(tracked_names,actual_names)
    for name in sorted(tracked_names):
        assert (tracked/name).read_bytes()==(extension/name).read_bytes(),name
    out.mkdir(parents=True,exist_ok=False)
    manifest=NativeManifest(out/'CAPTURE-MANIFEST.json',exe,'Windows UI Automation + installed Chromium MV3 extension')
    manifest.flush()
    desktop=Desktop(backend='uia')
    if any(x.is_visible() for x in desktop.windows(title=TITLE)):
        raise RuntimeError('An unrelated downloader window is already open; no overwrite')
    report=dict(commit=commit,exe_sha256=digest,native_helper_sha256=sha256(helper.read_bytes()).hexdigest(),
        extension_source_commit=commit,checks={},failures={},recordings=[],limits=[
        'Isolated headed Playwright Chromium and this exact portable only. Edge and physical DPI changes not claimed.',
        'Controlled selected URLs on loopback. Native import authentic; nothing submitted for download.',
        'The isolated QA browser plus exact package helper are staged in a recognized Chromium layout to exercise OS attribution; shipping setup never copies or installs Chromium.',
        'The verification is for one live Chromium process, not a claim about all profiles, stock Chrome channels, or Firefox.'])
    orig=screen_mode()
    app=None
    with tempfile.TemporaryDirectory(prefix='ywd-clean-true-handoff-',ignore_cleanup_errors=True) as tmp, ThreadingHTTPServer(('127.0.0.1',0),Fixture) as server, start_fixture() as capture_server:
        Thread(target=server.serve_forever,daemon=True).start()
        profile=Path(tmp)
        local=profile/'Local'
        local.mkdir()
        local=local.resolve(strict=True)  # Windows runner TEMP can use an 8.3 parent alias.
        config=profile/'Roaming'/'YouWantDownload'
        config.mkdir(parents=True)
        dst=profile/'Downloads';dst.mkdir()
        (config/'interface-design').write_text('v2\n')
        (config/'startup-choice-v1').write_text('dismissed\n')
        # Deliberately retain a legacy minimal settings snapshot with no
        # networkMode. The positive capture must prove safe default migration
        # when this actual package persists its original download admission.
        write_json(config/'downloads.json',dict(items=[],settings=dict(concurrency=2,segments=1,downloadDirectory=str(dst),autoPaste=False)))
        # Every participant gets identical APPDATA/USERPROFILE. No startup or
        # empty-profile switching, no diagnostic browser args in WebView2.
        env=dict(os.environ,APPDATA=str(config.parent),LOCALAPPDATA=str(local),USERPROFILE=str(profile),
                 WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'))
        for key in ('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS','WEBVIEW2_PIPE_FOR_SCRIPT_DEBUGGER'):
            env.pop(key,None)
        server_url=f'http://127.0.0.1:{server.server_port}'
        native_home=config/'browser-setup'
        native_home.mkdir()
        owned_helper=native_home/('ywd-browser-host-'+report['native_helper_sha256'][:24]+'.exe')
        shutil.copyfile(helper,owned_helper)
        assert sha256(owned_helper.read_bytes()).hexdigest()==report['native_helper_sha256']
        shutil.copytree(extension,native_home/'browser-extension')
        native_manifest=native_home/(NATIVE_KEY+'.json')
        connection_file=native_home/'native-connection-chromium.json'
        try:
            subprocess.run([str(owned_helper),'--manifest',str(native_manifest)],env=env,check=True)
            generated=json.loads(native_manifest.read_text())
            assert generated['name']==NATIVE_KEY and generated['allowed_origins']==[ORIGIN]
            assert Path(generated['path']).resolve()==owned_helper.resolve() and generated['type']=='stdio'
            # Pin the already-consented unpacked fixture extension on this
            # disposable browser profile. This is equivalent to using Chrome's
            # pin control; the bundle/manifest/permissions remain byte-identical.
            chrome_profile=profile/'Chromium'
            (chrome_profile/'Default').mkdir(parents=True)
            write_json(chrome_profile/'Default'/'Preferences', {
                'extensions': {'pinned_extensions':[ORIGIN.split('/')[2]]},
            })
            def connection_dialog(expected):
                ctypes.windll.user32.ShowWindowAsync(ctypes.c_void_p(main.handle),win32con.SW_RESTORE)
                wait(lambda:not ctypes.windll.user32.IsIconic(ctypes.c_void_p(main.handle)),
                     'Native app failed to restore for connection verification',8)
                main.set_focus()
                click(main,'Settings')
                click(main,'Set up in browser')
                click(main,'Browser',('ComboBox','Button'))
                try:
                    click(main,'Chromium',('ListItem','MenuItem','RadioButton','Button','Text'))
                except AssertionError:
                    report['detected_dropdown_controls']=[
                        (c.element_info.control_type,c.window_text()) for c in main.descendants()
                        if c.is_visible() and c.window_text()
                    ][-80:]
                    raise
                # Fresh dialog opening and browser selection both read current
                # native state. Done is possible only on a verified connection.
                pick(main,expected,('Button',),False,15)
            def close_connection_dialog():
                click(main,'Close browser setup')
                click(main,'All downloads')
            with temporary_native_registration(native_manifest), sync_playwright() as pw:
                fixture_exe=Path(pw.chromium.executable_path).resolve(strict=True)
                assert fixture_exe.name.lower()=='chrome.exe',fixture_exe.name
                fixture_install=local/'Chromium'/'Application'
                shutil.copytree(fixture_exe.parent,fixture_install)
                browser_exe=(fixture_install/fixture_exe.name).resolve(strict=True)
                # Discovery starts with the application; prepare the isolated runner installation first.
                app=subprocess.Popen([str(exe)],cwd=profile,env=env,
                    stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
                main=wait(lambda:next((w for w in desktop.windows(title=TITLE) if w.is_visible() and w.element_info.process_id==app.pid),None),
                        'Exact app did not open',35)
                pick(main,'Search or paste a link',('Button',),True,25)
                report['checks']['exact-v2-isolated-profile']='pass'

                # The normal helper protocol can echo a connection probe, but
                # a process with no native browser ancestry must never cause
                # the exact desktop application's Connected state.
                packet=json.dumps({'check':'native-host-v1'}).encode('utf-8')
                echo=subprocess.run([str(owned_helper),ORIGIN],input=struct.pack('<I',len(packet))+packet,
                    capture_output=True,env=env,check=True,timeout=10).stdout
                assert echo[:4] and json.loads(echo[4:])=={'ok':True,'check':'native-host-v1'}
                assert not connection_file.exists(),'Non-browser protocol echo wrote a connection receipt'
                connection_dialog('Check connection')
                close_connection_dialog()
                report['checks']['registered-unverified-standalone-host-echo']='pass'

                def open_existing_browser_profile():
                    return pw.chromium.launch_persistent_context(str(chrome_profile),headless=False,no_viewport=True,env=env,
                  executable_path=str(browser_exe),ignore_default_args=['--disable-extensions'],
                  args=['--start-maximized','--no-default-browser-check','--no-first-run',
                    f'--load-extension={extension}',f'--disable-extensions-except={extension}',f'--host-resolver-rules=MAP {CAPTURE_HOST} 127.0.0.1:{capture_server.server_port}'])
                context=open_existing_browser_profile()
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
                    worker=context.service_workers[0] if context.service_workers else context.wait_for_event('serviceworker',timeout=15000)
                    assert worker.url.startswith(ORIGIN),worker.url
                    try:
                        chrome=display('light')
                        def extension_action():
                            # Chromium exposes this action as Button, ToolBar
                            # item, or a differently named UIA control depending
                            # on the Chrome version. The toolbar icon fallback
                            # still clicks the genuine app action, not the page.
                            top=chrome.rectangle().top
                            return next((control for control in chrome.descendants()
                                if 'you want download' in control.window_text().lower()
                                and control.is_visible() and control.rectangle().top<top+105),None)
                        chrome.set_focus()
                        action=extension_action()
                        if action:
                            action.click_input(button='right')
                            report['handshake_locator']='native toolbar accessibility'
                        else:
                            point=wait(lambda:extension_icon_point(chrome,extension/'appicon-16.png'),
                                'Pinned native Chrome extension icon not located in the toolbar',10)
                            mouse.click(button='right', coords=point)
                            report['handshake_locator']='native toolbar icon match'
                        def test_connection_item():
                            for root in [chrome,*desktop.windows()]:
                                try:
                                    if not root.is_visible() or root.element_info.process_id!=chrome.element_info.process_id:
                                        continue
                                    for item in [root,*root.descendants(control_type='MenuItem')]:
                                        if item.is_visible() and item.window_text()=='Test desktop connection':
                                            return item
                                except (COMError,KeyError):
                                    continue
                            return None
                        wait(test_connection_item,'Native extension context menu did not offer the handshake',12).click_input()
                        def native_host_responded():
                            # Read the installed extension's live title to
                            # observe the actual native-menu result. This does
                            # not trigger an action or send a host message.
                            title=worker.evaluate("""async () => {
                                const [tab] = await chrome.tabs.query({active:true,currentWindow:true});
                                return chrome.action.getTitle(tab && tab.id ? {tabId:tab.id} : {});
                            }""")
                            return title if 'native host responded' in title.lower() else None
                        receipt=wait(native_host_responded,'Installed extension did not report a positive real host response',18)
                        assert not (config/'browser-inbox'/'review.json').exists()
                        report['checks']['installed-extension-real-native-handshake']='pass'
                        report['native_handshake_status']=receipt
                        chrome_capture(chrome,'installed-windows-chromium-native-handshake','light')
                        proof=wait(lambda:connection_file.is_file() and json.loads(connection_file.read_text('utf-8')),
                            'Exact native helper did not record browser-attributed connection',6)
                        assert set(proof)=={'pid','processStarted','observed'},proof
                        assert proof['pid']==chrome.element_info.process_id,proof
                        assert Path(psutil.Process(proof['pid']).exe()).resolve()==browser_exe
                        assert proof['processStarted']>0 and 0<=time.time()-proof['observed']/1000<=30,proof
                        assert not (native_home/'native-connection-chrome.json').exists(),'A different browser acquired the proof'
                        connection_dialog('Done')
                        pick(main,'Browser connection verified.',('Text','DataItem'),False,8)
                        screenshot=out/'packaged-app-chromium-connection-verified.png'
                        main.capture_as_image().save(screenshot)
                        manifest.add_window(screenshot,main,'packaged-app-chromium-connection-verified','classic','en')
                        close_connection_dialog()
                        report['checks']['packaged-app-verifies-matching-live-browser']='pass'
                    except (AssertionError,COMError,RuntimeError) as error:
                        # Keep the independent native handoff evidence even
                        # when a browser-chrome accessibility locator fails.
                        report['failures']['installed-extension-real-native-handshake']=f'{type(error).__name__}: {error}'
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
                        # OS minimizes the exact main HWND asynchronously.
                        # Wait for the actual window state rather than the UIA
                        # wrapper return; browser focus must not restore it.
                        hwnd=ctypes.c_void_p(main.handle)
                        assert ctypes.windll.user32.ShowWindowAsync(hwnd, win32con.SW_MINIMIZE), 'Could not request native minimize'
                        wait(lambda:ctypes.windll.user32.IsIconic(hwnd),'Source app not actually minimized',6)
                        page.bring_to_front(); chrome.set_focus()
                        assert ctypes.windll.user32.IsIconic(hwnd), 'Browser focus restored the source app before import'
                        page.mouse.click(after['x']+16,after['y']+min(20,after['height']/2))
                        modal=wait(lambda:next((w for w in desktop.windows(title=REVIEW) if w.is_visible() and
                            psutil.Process(w.element_info.process_id).ppid()==app.pid),None),
                            'Exact native import child did not open from the browser toolbar',18)
                        pick(modal,'qa-dataset.rar',('CheckBox','Text','DataItem'),True,15)
                        pick(modal,'qa-dataset.part001.rar',('CheckBox','Text','DataItem'),True,15)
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
                        report['checks']['installed-chromium-native-handoff-while-minimized']='pass'
                        report['actual_visible_links']=COUNT
                        time.sleep(.65)
                        modal.close()
                    if video.is_file() and report.get('recording_contains_full_native_window'):
                        report['recordings'].append(video.name)
                    elif video.is_file():
                        video.unlink();report['limits'].append('Native review extended beyond browser recorder bounds; no clipped handoff clip retained.')

                    # This lane tests only the requested 200-link manual browser handoff.
                    wait(lambda:not any(w.is_visible() for w in desktop.windows(title=REVIEW)), 'Batch Import did not close',10)
                    assert not read_shared_json(config/'downloads.json')['items'], 'Cancelled review created a download job'
                    assert report['checks'].get('packaged-app-verifies-matching-live-browser')=='pass', report['failures']
                    report['checks']['manual-batch-cancel-preserves-empty-history']='pass'
                    return

                    # Real installed extension selection -> same native Add URL,
                    # canceled before admission. Preserve established history.
                    def mixed_native_cancel(interface):
                        before_ids=[r['id'] for r in read_shared_json(config/'downloads.json')['items']]
                        wait(lambda:not any(w.is_visible() for w in desktop.windows(title=REVIEW)),'Prior native review did not dismiss',10)
                        accessibility=context.new_cdp_session(page)
                        chrome=display('mixed');local_marker=page.locator(f'[{ATTR}="selection"]');page.keyboard.press('Control+a');local_marker.wait_for(state='visible',timeout=8000)
                        observed_mixed_downloads=[]
                        page.on('download',lambda dl:observed_mixed_downloads.append(dl.url))
                        def toolbar_labels():
                            return [node.get('name',{}).get('value','') for node in accessibility.send('Accessibility.getFullAXTree')['nodes']
                                if node.get('role',{}).get('value')=='button' and not node.get('ignored')]
                        try:
                            wait(lambda:'Review 2 selected download links in You Want Download' in toolbar_labels(),
                                'Mixed selection does not report two eligible links',8)
                        except AssertionError:
                            report.setdefault('mixed_browser_diagnostics',{})[interface]={'toolbar_review_labels':[x for x in toolbar_labels() if 'download' in x.lower()],'selected_fixture_text':page.evaluate('getSelection().toString()')}
                            chrome_capture(chrome,f'browser-mixed-selection-failure-{interface}','light')
                            raise
                        chrome_capture(chrome,f'browser-mixed-two-link-selection-{interface}','light')
                        manifest.flush()
                        mixed_box=local_marker.bounding_box();assert mixed_box
                        page.mouse.click(mixed_box['x']+16,mixed_box['y']+min(20,mixed_box['height']/2))
                        wait(lambda:not ctypes.windll.user32.IsIconic(ctypes.c_void_p(main.handle)), 'Mixed browser handoff did not restore the main native review',10)
                        # Browser imports intentionally start unchecked. Wait for actual
                        # classification to finish and focus/scroll the real native controls.
                        main.set_focus()
                        def enabled_visible(label, kinds=('CheckBox',)):
                            c=element_visible(main,label,kinds)
                            return c if c is not None and c.is_enabled() else None
                        wait(lambda:enabled_visible('Select link 1') and enabled_visible('Select link 2'),
                            'The two mixed browser draft rows did not become selectable',20)
                        row_labels=('Select link 1','Select link 2')
                        assert all(element_visible(main,label,('CheckBox',)).get_toggle_state()==0 for label in row_labels),'Browser review did not begin with both rows unchecked'
                        selector=focus_native(main,'Select all visible',('CheckBox',),20)
                        assert selector.get_toggle_state()==0
                        send_keys('{SPACE}',pause=.12)
                        def rows_checked():
                            return all((c:=element_visible(main,label,('CheckBox',))) is not None and c.get_toggle_state()==1 for label in row_labels)
                        wait(rows_checked,'Mixed browser draft did not select both visible links',8)
                        wait(lambda:enabled_visible('Review files and media',('Button',)),'Mixed native draft not actionable',20)
                        assert not any(w.is_visible() for w in desktop.windows(title=REVIEW)),'Mixed review opened a separate child workflow'
                        assert [r['id'] for r in read_shared_json(config/'downloads.json')['items']]==before_ids,'Browser mixed link review created a transfer without confirmation'
                        # Use actual focused keyboard activation; clicking a stale UIA rectangle
                        # after scroll/re-layout can hit the wrong button on WebView2.
                        focus_native(main,'Review files and media',('Button',),20);send_keys('{ENTER}',pause=.12)
                        native_control(main,'Back to links',('Button',),20)
                        # P6 replaced separate Files/Media groups with a continuous list.
                        # Require both actual accessible item checkboxes and the exact
                        # two-item heading, not merely a generic review container.
                        native_control(main,'Review 2 items',('Text','Group','Heading'),20)
                        native_control(main,'Select all available',('CheckBox',),20)
                        def review_summary():
                            def scan():
                                controls=[c for c in main.descendants() if c.is_visible()]
                                labels={c.window_text():c for c in controls if c.element_info.control_type=='CheckBox'}
                                direct=labels.get('Select mixed-review.zip')
                                media=next((c for label,c in labels.items() if label.startswith('Select ') and
                                            'bigbuckbunny' in re.sub(r'[^a-z0-9]','',label.lower())),None)
                                if direct is None or media is None or not direct.is_enabled() or direct.get_toggle_state()!=1:
                                    return None
                                # Inspection may fail externally, but the unavailable row remains
                                # visible, unselected, and disabled. A ready row must be selected.
                                expected='2 selected' if media.is_enabled() else '1 selected · 1 unavailable'
                                if media.get_toggle_state()!=int(media.is_enabled()):
                                    return None
                                return next((c.window_text() for c in controls if c.window_text()==expected),None)
                            return read_uia(scan)
                        summary=wait(review_summary,'Mixed continuous review did not settle with both exact source identities and terminal selection state',60)
                        report.setdefault('mixed_group_review',{})[interface]=summary
                        assert [r['id'] for r in read_shared_json(config/'downloads.json')['items']]==before_ids,'Mixed preview started a transfer'
                        focus_native(main,'Back to links',('Button',),20)
                        image=out/f'native-mixed-handoff-review-{interface}.png';main.capture_as_image().save(image)
                        manifest.add_window(image,main,f'native-mixed-handoff-review-{interface}','classic','en');manifest.flush()
                        focus_native(main,'Back to links',('Button',),20);send_keys('{ENTER}',pause=.12)
                        wait(rows_checked,'Returning to links did not preserve the two browser selections',10)
                        native_control(main,'Review browser downloads',('Heading','Text','Group'),15)
                        # paste.js names the header close action by intake type. A browser
                        # batch retains its browser-review identity after Back to links.
                        close_label='Close browser download review'
                        focus_native(main,close_label,('Button',),15)
                        image=out/f'native-mixed-handoff-restored-draft-{interface}.png';main.capture_as_image().save(image)
                        manifest.add_window(image,main,f'native-mixed-handoff-restored-draft-{interface}','classic','en');manifest.flush()
                        send_keys('{ENTER}',pause=.12)
                        def browser_review_dismissed():
                            return (not element_visible(main,close_label,('Button',)) and
                                not element_visible(main,'Review browser downloads',('Heading','Text','Group')) and
                                not element_visible(main,'Review files and media',('Button',)) and
                                all(not element_visible(main,label,('CheckBox',)) for label in row_labels))
                        wait(browser_review_dismissed,'Cancelled mixed browser review did not dismiss',10)
                        assert [r['id'] for r in read_shared_json(config/'downloads.json')['items']]==before_ids,'Cancelled mixed browser review admitted a transfer'
                        image=out/f'native-mixed-handoff-cancelled-{interface}.png';main.capture_as_image().save(image)
                        manifest.add_window(image,main,f'native-mixed-handoff-cancelled-{interface}','classic','en');manifest.flush()
                        assert len(context.pages)==1,'Browser mixed review opened an intermediate tab'
                        assert not observed_mixed_downloads,'Unconfirmed mixed review produced a browser-owned download'
                        report['checks']['installed-extension-mixed-native-review-cancel-'+interface]='pass'

                    mixed_native_cancel('v2')

                    # Exercise Chrome's native menu (not a synthetic extension
                    # event) for the separate single-link direct command.
                    def native_single_link(label):
                        chrome=display('light')
                        first=page.locator('main a').first
                        first.click(button='right')
                        expanded=set()
                        def native_direct_command():
                            candidates=[]
                            for root in [chrome,*desktop.windows()]:
                                try:
                                    if root.element_info.process_id!=chrome.element_info.process_id or not root.is_visible():
                                        continue
                                    for item in [root,*root.descendants(control_type='MenuItem')]:
                                        if item.element_info.control_type=='MenuItem' and item.is_visible() and item.is_enabled():
                                            candidates.append((item,item.window_text()))
                                except (COMError,KeyError):continue
                            direct=next((it for it,label in candidates if label.startswith('Download with You Want Download')),None)
                            if direct:return direct
                            parent=next((it for it,label in candidates if label=='You Want Download'),None)
                            if parent:
                                key=tuple(parent.element_info.runtime_id or [parent.handle])
                                if key not in expanded:
                                    try:parent.click_input();expanded.add(key)
                                    except (COMError,KeyError):pass
                            return None
                        command=wait(native_direct_command,'Native Chromium right-click direct link command missing',12)
                        command.click_input()
                        direct_modal=wait(lambda:next((w for w in desktop.windows(title=REVIEW) if w.is_visible() and
                              psutil.Process(w.element_info.process_id).ppid()==app.pid),None),
                              'Native right-click import did not arrive',15)
                        pick(direct_modal,'qa-dataset.part001.rar',('CheckBox','Text','DataItem'),True,10)
                        assert len(context.pages)==1
                        direct_modal.set_focus()
                        image=out/(label+'.png')
                        direct_modal.capture_as_image().save(image)
                        manifest.add_window(image,direct_modal,label,'classic','en')
                        direct_modal.close()
                    native_single_link('native-right-click-single-link')
                    report['checks']['native-right-click-single-link']='pass'
                    assert not report['failures'], report['failures']
                finally:context.close()
                wait(lambda:not psutil.pid_exists(proof['pid']),'Verified test browser did not exit',10)
                # The recent receipt still exists, but an exited process must
                # not be presented as Connected.
                assert connection_file.is_file()
                connection_dialog('Check connection')
                report['checks']['app-invalidates-proof-when-browser-exits']='pass'
                close_connection_dialog()
                # Restart the exact packaged desktop and headed Chromium using
                # their existing disposable profiles and unchanged extension.
                # No reload, reinstall, test-connection request or injected
                # message is allowed before this first real browser command.
                app.terminate()
                app.wait(timeout=10)
                app=subprocess.Popen([str(exe)],cwd=profile,env=env,
                    stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
                main=wait(lambda:next((w for w in desktop.windows(title=TITLE) if w.is_visible()
                    and w.element_info.process_id==app.pid),None),'Exact app did not restart',35)
                pick(main,'Search or paste a link',('Button',),True,25)
                context=open_existing_browser_profile()
                try:
                    page=context.pages[0]
                    native_single_link('first-native-import-after-browser-and-desktop-restart')
                    report['checks']['first-browser-import-after-browser-and-desktop-restart-without-reload']='pass'
                    # No public test-origin DNS override; only this explicit disposable fixture in Chromium.
                    def restart_original():
                        nonlocal app,main
                        app.terminate();app.wait(timeout=10)
                        # Only the disposable QA profile, while the app is closed.
                        # Preserve completed history and existing browser profile.
                        (config/'interface-design').write_text('original\n',encoding='utf-8')
                        app=subprocess.Popen([str(exe)],cwd=profile,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
                        main=wait(lambda:next((w for w in desktop.windows(title=TITLE) if w.is_visible() and w.element_info.process_id==app.pid),None),'Exact Original app did not restart',35)
                        pick(main,'Tasks',('Button','MenuItem','Group','Text'),True,25)
                        return app,main
                    exercise_capture(context=context,page=page,desktop=desktop,app=app,main=main,profile=profile,config=config,source=source,commit=commit,out=out,manifest=manifest,extension=extension,server=capture_server,report=report,wait=wait,pick=pick,mouse=mouse,COMError=COMError,psutil=psutil,extension_icon_point=extension_icon_point,restart_original=restart_original)
                    # exercise_capture ends in Original after the automatic path.
                    assert (config/'interface-design').read_text().strip()=='original'
                    mixed_native_cancel('original')
                finally:
                    context.close()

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
    parser.add_argument('--extension',required=True,type=lambda f:Path(f).resolve(strict=True))
    args=parser.parse_args()
    run(args.exe,args.native_helper,args.source,args.out,args.extension)
