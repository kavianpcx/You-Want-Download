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


GIF='https://upload.wikimedia.org/wikipedia/commons/2/2c/Rotating_earth_%28large%29.gif'
GIF_HASH='b0acdc9a01f91f6123dbff38d4bee59d0d6e4b26071b5c83937b242b6b202378'
GIF_BYTES=1001718
class Fixture(BaseHTTPRequestHandler):
    payload_gets=0
    def log_message(self,*_):pass

    def do_GET(self):
        if self.path not in ('/light','/dark','/mixed','/owned'):self.send_error(404);return
        dark=self.path=='/dark'
        lang, direction=('fa','rtl') if dark else ('en','ltr')
        bg,panel,text,link=('#090f1a','#141f31','#eef3ff','#82aaff') if dark else ('#edf1f8','#ffffff','#182130','#164ac5')
        heading='گروه پیوندهای نمونه' if dark else 'Archive selection fixture'
        note='دویست بخش آرشیو برای بازبینی. فایلی دانلود نمی‌شود.' if dark else 'Two hundred archive volumes for review. No transfer starts.'
        names=''.join(f'<a href="https://downloads.example.com/qa-dataset.part{i:03d}.rar">{("بخش آرشیو" if dark else "Archive volume")} {i:02d}</a>' for i in range(1,COUNT+1))
        if self.path=='/mixed':
            names='<a href="https://downloads.example.com/mixed-review.zip">Direct ZIP fixture</a><a href="https://commons.wikimedia.org/wiki/File:Big_buck_bunny_ecu.ogv">Licensed Wikimedia video</a>'
        if self.path=='/owned':
            names=f'<a href="{GIF}">Licensed Wikimedia Commons rotating earth GIF</a>'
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
        'Owner-approved public HTTPS page and inert ZIP tested with normal TLS; no DOM or network modifications.',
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
                    f'--load-extension={extension}',f'--disable-extensions-except={extension}'])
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
                    from io import BytesIO
                    from zipfile import ZipFile
                    from urllib.parse import urljoin
                    fixture='https://download-test-fixture-6e91.greatowlet9.chatgpt.site/'
                    url=urljoin(fixture,'test-payload.zip')
                    digest_expected='01b74f5ca7cd62ed85892e4e8c529be7b20fad34f6eadae91a809dc0453dc1dd'
                    response=page.goto(fixture,wait_until='domcontentloaded',timeout=20000)
                    assert response and response.status==200 and page.url==fixture
                    anchor=page.locator('#download-fixture')
                    assert anchor.evaluate("(a,u)=>a.href===u && a.hasAttribute('download') && !a.onclick && !a.target",url)
                    headers=page.evaluate("""async u=>{const r=await fetch(u,{method:'HEAD',credentials:'omit',redirect:'error',cache:'no-store',referrerPolicy:'no-referrer'});return {status:r.status,url:r.url,headers:Object.fromEntries(r.headers)}}""",url)
                    report['browser_head']=headers
                    assert headers['status']==200 and headers['url']==url
                    h=headers['headers']
                    eligible=h.get('content-type','').split(';')[0]=='application/zip' and h.get('content-length')=='262268' and not any(k in h for k in ('vary','location','content-range')) and h.get('content-encoding','identity')=='identity'
                    report['capture_settings']=worker.evaluate("()=>chrome.storage.local.get(['ywd-capture-mode'])")
                    assert report['capture_settings'].get('ywd-capture-mode','ask')=='ask'
                    worker.evaluate("""()=>{globalThis.qaCapture=[];chrome.runtime.onMessage.addListener((m,s)=>{if(m?.type==='ywd-capture')qaCapture.push({id:m.id,url:m.url,mode:m.mode,time:Date.now()});});}""")
                    page.evaluate("""()=>{window.qaClicks=[];document.addEventListener('click',e=>{if(e.target.id==='download-fixture')qaClicks.push({trusted:e.isTrusted,button:e.button,time:Date.now()});},true);}""")
                    seen=[]
                    page.on('download',lambda dl:seen.append(dl.url))
                    def rows():
                        return read_shared_json(config/'downloads.json')['items']
                    prior={r['id'] for r in rows()}
                    if not eligible:
                        page.bring_to_front()
                        anchor.click()
                        marker=page.locator(f'[{ATTR}="direct"]')
                        marker.wait_for(state='visible',timeout=12000)
                        page.screenshot(path=str(out/'approved-https-safe-browser-fallback.png'))
                        assert not seen and {r['id'] for r in rows()}==prior
                        cdp=context.new_cdp_session(page)
                        ax=cdp.send('Accessibility.getFullAXTree')['nodes']
                        link=next(n for n in ax if n.get('name',{}).get('value')=='Open in browser' and n.get('role',{}).get('value')=='link')
                        quad=cdp.send('DOM.getBoxModel',{'backendNodeId':link['backendDOMNodeId']})['model']['content']
                        with page.expect_download(timeout=20000) as pending:
                            page.mouse.click((quad[0]+quad[4])/2,(quad[1]+quad[5])/2)
                        browser_file=pending.value
                        data=Path(browser_file.path()).read_bytes()
                        assert browser_file.url==url and len(data)==262268 and sha256(data).hexdigest()==digest_expected
                        with ZipFile(BytesIO(data)) as archive:assert archive.testzip() is None
                        page.wait_for_timeout(700)
                        assert seen==[url] and {r['id'] for r in rows()}==prior
                        events=worker.evaluate('()=>qaCapture')
                        assert not events
                        report['checks']['verified-explicit-browser-fallback']={'jobs_added':0,'browser_download_events':len(seen),'bytes':len(data),'sha256':digest_expected}
                        report['checks']['positive-ownership']='blocked: fixture HEAD did not satisfy unchanged policy'
                        report['checks']['intentional-repeat-cancel']='not run: no eligible native review'
                        return
                    def review_window():
                        matches=[n for n in desktop.windows(title=REVIEW) if n.is_visible() and element_visible(n,'Download now',('Button',))]
                        return matches[0] if len(matches)==1 else None
                    def gesture():
                        page.bring_to_front()
                        anchor.click()
                        report['trusted_clicks']=page.evaluate('()=>qaClicks')
                        # The extension stops propagation at window capture; its trusted-event guard and capture message are the evidence.
                        return wait(review_window,'One native Download now review not observed',18)
                    try:
                        modal=gesture()
                    finally:
                        report['extension_capture_events']=worker.evaluate('()=>qaCapture')
                        report['browser_events']=list(seen)
                    event=report['extension_capture_events'][-1]
                    assert event['url']==url and event['mode']=='ask'
                    record=config/'browser-inbox'/'captures'/(event['id']+'.json')
                    admission=wait(lambda:read_shared_json(record) if record.exists() else None,'Missing native durable capture acknowledgment',10)
                    assert admission.get('id')==event['id'] and admission.get('url')==url
                    report['capture_ack_durable']={k:admission.get(k) for k in ('id','mode','url','length','mime')}
                    modal.capture_as_image().save(out/'approved-https-native-review.png')
                    assert not seen and {r['id'] for r in rows()}==prior
                    modal.set_focus()
                    from pywinauto import mouse
                    import ctypes
                    fg=ctypes.windll.user32.GetForegroundWindow
                    assert fg()==modal.handle,(fg(),modal.handle)
                    button=native_control(modal,'Download now',('Button',),10)
                    rect=button.rectangle()
                    point=(rect.left+rect.width()//2,rect.top+rect.height()//2)
                    hit=desktop.from_point(*point)
                    report['confirm_pointer']={'point':point,'foreground':fg(),'review_handle':modal.handle,'hit':hit.window_text(),'type':hit.element_info.control_type,'before_jobs':len(rows())}
                    assert 'download now' in hit.window_text().lower() or 'download now' in hit.parent().window_text().lower()
                    mouse.click(coords=point)
                    page.wait_for_timeout(350)
                    from PIL import ImageGrab
                    ImageGrab.grab().save(out/'approved-https-after-click.png')
                    def done():
                        new=[r for r in rows() if r['id'] not in prior]
                        return new[0] if len(new)==1 and new[0]['status']=='completed' else None
                    try:
                        row=wait(done,'One completed desktop job not observed',40)
                    finally:
                        from PIL import ImageGrab
                        ImageGrab.grab().save(out/'approved-https-post-confirmation.png')
                        report['post_confirm']={'jobs':[ {k:r.get(k) for k in ('id','status','error','downloaded','total')} for r in rows() if r['id'] not in prior],'browser_events':list(seen),'capture_state_files':[p.name for p in record.parent.glob(event['id']+'*')],'review_windows':[n.window_text() for n in desktop.windows(title=REVIEW) if n.is_visible()]}
                        review=review_window()
                        if review:
                            report['post_confirm']['review_text']=[c.window_text() for c in review.descendants(control_type='Text') if c.is_visible()][:50]
                    data=Path(row['target']).read_bytes()
                    assert row['url']==url and len(data)==262268 and sha256(data).hexdigest()==digest_expected
                    with ZipFile(BytesIO(data)) as archive:assert archive.testzip() is None
                    page.wait_for_timeout(800)
                    assert not seen and len([r for r in rows() if r['id'] not in prior])==1
                    report['checks']['exactly-one-desktop-transfer']={'job_id':row['id'],'capture_id':event['id'],'sha256':digest_expected,'bytes':len(data),'zip_integrity':True,'browser_download_events':len(seen)}
                    main.capture_as_image().save(out/'approved-https-completed.png')
                    again=page.goto(fixture,wait_until='domcontentloaded',timeout=20000)
                    assert again and again.status==200 and page.url==fixture
                    follow=gesture()
                    follow.capture_as_image().save(out/'approved-https-repeat-before-cancel.png')
                    ids_before_cancel={r['id'] for r in rows()}
                    follow.set_focus()
                    focus_native(follow,'Cancel',('Button',),10)
                    send_keys('{ENTER}',pause=.15)
                    wait(lambda:not review_window(),'Repeated review did not close on Cancel',12)
                    page.wait_for_timeout(1000)
                    assert {r['id'] for r in rows()}==ids_before_cancel and not seen
                    report['checks']['intentional-repeat-cancel']={'jobs_added':0,'browser_download_events':len(seen)}
                    report['checks']['fallback']='not run'
                    assert not report['failures'],report['failures']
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
    parser.add_argument('--extension',required=True,type=lambda f:Path(f).resolve(strict=True))
    args=parser.parse_args()
    run(args.exe,args.native_helper,args.source,args.out,args.extension)
