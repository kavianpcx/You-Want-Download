"""Exact candidate browser bundle -> native import: package grouping and 200 selected links."""
import argparse
from contextlib import contextmanager
import ctypes
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import sys
import traceback
from threading import Thread
import time
import winreg
from nova_first_click_ownership import PREFIX, SIZE, SHA256, Server as OwnershipFixture, counts, lock

from playwright.sync_api import sync_playwright
from comtypes import COMError
import psutil
from PIL import Image, ImageGrab
from pywinauto import Desktop, keyboard, mouse
import win32api
import win32con
from windows_design_v2_qa import click, clipboard, pick, screen_mode, wait
from windows_portable_capture import NativeManifest, record_region, require_expected_receipt, write_json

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
        if self.path not in ('/light','/dark'):self.send_error(404);return
        dark=self.path=='/dark'
        lang, direction=('fa','rtl') if dark else ('en','ltr')
        bg,panel,text,link=('#090f1a','#141f31','#eef3ff','#82aaff') if dark else ('#edf1f8','#ffffff','#182130','#164ac5')
        heading='گروه پیوندهای نمونه' if dark else 'Archive selection fixture'
        note='دویست بخش آرشیو برای بازبینی. فایلی دانلود نمی‌شود.' if dark else 'Two hundred archive volumes for review. No transfer starts.'
        names=''.join(f'<a href="https://downloads.example.com/qa-dataset.part{i:03d}.rar">{("بخش آرشیو" if dark else "Archive volume")} {i:02d}</a>' for i in range(1,COUNT+1))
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



@contextmanager
def ownership_playwright(report, bounded):
    """Clean up the exact Playwright child without the observed Windows stop_sync deadlock.

    The alternative is needed only for the disposable stock-Chrome subprocess.
    All browser/transfer assertions, context closure, registry restoration, app
    exit and fixture cleanup must succeed independently before the worker can
    exit successfully. No process selected by name or browser-wide kill.
    """
    if not bounded:
        with sync_playwright() as pw:
            yield pw
        return
    manager=sync_playwright()
    pw=manager.start()
    # Playwright 1.51.0 is pinned in this dedicated QA workflow. Obtain its
    # actual transport subprocess PID instead of scanning for arbitrary Node
    # processes; the old name-based timer missed the hanging stop_sync path.
    pid=pw._impl_obj._connection._transport._proc.pid
    driver=psutil.Process(pid)
    assert driver.ppid()==os.getpid() and 'run-driver' in driver.cmdline(), (
        'Could not attribute Playwright transport to this QA worker')
    report['driver_pid']=pid
    try:
        yield pw
    finally:
        try:
            descendants=driver.children(recursive=True) if driver.is_running() else []
        except psutil.NoSuchProcess:
            descendants=[]
        # Browser context.close() already returned on success. Explicitly
        # terminate/wait only the exact residual descendants of the proved
        # transport, then the transport itself. psutil checks PID reuse.
        owned=descendants+[driver]
        for proc in owned:
            try:
                if proc.is_running():
                    proc.terminate()
            except psutil.NoSuchProcess:
                pass
        _, alive=psutil.wait_procs(owned,timeout=5)
        for proc in alive:
            try: proc.kill()
            except psutil.NoSuchProcess: pass
        _, alive=psutil.wait_procs(alive,timeout=5)
        if alive:
            raise RuntimeError('Scoped QA Playwright transport/descendant cleanup failed')
        report['driver_teardown']='exact owned transport process and descendants exited; Windows stop_sync not invoked'
        report['driver_cleanup_complete']=True


def capture_review(review,out):
    image=out/'ownership-real-native-review.png'
    review.capture_as_image().save(image)
    return image

def stock_chrome_load_unpacked(context,desktop,browser_exe,extension,out,manifest,report):
    page=context.pages[0]
    page.goto('chrome://extensions/',wait_until='domcontentloaded')
    page.bring_to_front()
    # Chrome's documented developer test flow, only on the newly created
    # disposable CI profile. Never set Chrome policy, write consent state,
    # turn off protections, or ask branded Chrome to load via CLI.
    def chrome_window():
        for w in desktop.windows():
            try:
                if w.is_visible() and Path(psutil.Process(w.element_info.process_id).exe()).resolve()==browser_exe:
                    if w.element_info.class_name=='Chrome_WidgetWin_1':
                        return w
            except (COMError,psutil.Error):
                continue
        return None
    wnd=wait(chrome_window,'Signed Chrome foreground window unavailable',10)
    wnd.set_focus()
    page.locator('#devMode').click(timeout=10000)
    page.locator('#loadUnpacked').click(timeout=10000)
    user32=ctypes.windll.user32
    user32.GetWindow.restype=ctypes.c_void_p
    user32.FindWindowW.restype=ctypes.c_void_p
    user32.GetForegroundWindow.restype=ctypes.c_void_p
    win32=Desktop(backend='win32')
    def owned_picker():
        hwnd=user32.FindWindowW('#32770','Select the extension directory.')
        if not hwnd or not user32.IsWindowVisible(ctypes.c_void_p(hwnd)):
            return None
        owner=user32.GetWindow(ctypes.c_void_p(hwnd),4)  # GW_OWNER
        pid=ctypes.c_ulong()
        user32.GetWindowThreadProcessId(ctypes.c_void_p(hwnd),ctypes.byref(pid))
        if owner!=wnd.handle and pid.value!=wnd.element_info.process_id and hwnd!=user32.GetForegroundWindow():
            return None
        return win32.window(handle=hwnd)
    try:
        picker=wait(owned_picker,'Win32 Chrome extension directory dialog not found',12)
    except AssertionError:
        ImageGrab.grab().save(out/'stock-chrome-picker-diagnostic.png')
        raise
    # The observed native picker contains a bottom "Folder" edit and
    # an IDOK button. Fill the actual edit directly before OK.
    try:
        box=picker.wrapper_object()
        boundary=box.rectangle()
        edits=[e for e in box.descendants(class_name='Edit') if e.is_visible()
               and e.rectangle().top>boundary.top+boundary.height()//2]
        assert edits,'Observed Chrome folder path input missing'
        path_field=max(edits,key=lambda e:e.rectangle().top)
        path_field.set_edit_text(str(extension))
        assert path_field.window_text()==str(extension),'Folder input did not retain the exact bundle path'
        okay=picker.child_window(control_id=1,class_name='Button')
        okay.click_input()
        identity=ORIGIN.split('/')[2]
        worker=next((x for x in context.service_workers if x.url.startswith(ORIGIN)),None)
        if not worker:
            worker=context.wait_for_event('serviceworker',predicate=lambda x:x.url.startswith(ORIGIN),timeout=12000)
        item=page.locator('extensions-item#'+identity).or_(page.get_by_text('You Want Download',exact=True))
        item.first.wait_for(state='visible',timeout=8000)
    except Exception:
        ImageGrab.grab().save(out/'stock-chrome-install-diagnostic.png')
        raise
    report['checks']['stock-chrome-documented-developer-install']='pass'
    return page


def ownership_check(context,page,desktop,app,extension,out,manifest,config,dst,report,browser_exe,stock_chrome):
    def desktop_jobs():
        return json.loads((config/'downloads.json').read_text(encoding='utf-8-sig'))['items'] or []

    def byte_counts():
        with lock:
            return {f'{owner} {path}': count for (owner,path),count in sorted(counts.items())}

    def download_totals():
        with lock:
            return dict(counts)

    page.goto(PREFIX+'/',wait_until='domcontentloaded')
    page.bring_to_front()
    version=context.new_cdp_session(page).send('Browser.getVersion')
    report['browser_version']=version['product']
    worker=next((sw for sw in context.service_workers if sw.url.startswith(ORIGIN)),None)
    if worker is None:
        worker=context.wait_for_event('serviceworker',predicate=lambda sw:sw.url.startswith(ORIGIN),timeout=15000)
    assert worker.url.startswith(ORIGIN),worker.url
    chrome=wait(lambda:next((w for w in desktop.windows() if w.is_visible() and
        Path(psutil.Process(w.element_info.process_id).exe()).resolve()==browser_exe and
        any(label in w.window_text() for label in ('Chromium','Chrome','downloads.ywd-fixture.example'))),None),'Headed Chromium window not available',12)
    chrome.set_focus()
    if stock_chrome:
        proc=psutil.Process(chrome.element_info.process_id)
        report['stock_browser_identity']={'pid':proc.pid,'created':proc.create_time()}
    top=chrome.rectangle().top
    action=next((it for it in chrome.descendants() if it.is_visible() and it.rectangle().top < top+105
                 and 'you want download' in it.window_text().lower()),None)
    if action:
        action.click_input()
    else:
        point=extension_icon_point(chrome,extension/'appicon-16.png')
        if point:
            mouse.click(coords=point)
        elif stock_chrome:
            click(chrome,'Extensions',('Button','MenuItem'),timeout=8)
            control=wait(lambda:next((it for win in [chrome,*desktop.windows()] if win.is_visible()
                and win.element_info.process_id==chrome.element_info.process_id for it in win.descendants()
                if it.is_visible() and it.element_info.control_type in ('Button','MenuItem')
                and it.window_text().startswith('You Want Download')),None),
                'Installed extension action not available in Chrome Extensions menu',12)
            control.click_input()
        else:
            raise AssertionError('Pinned genuine Chromium extension icon not found')
    # Observe the real installed extension; do not write storage, invoke its
    # handler, or intercept/replace native messages.
    wait(lambda:worker.evaluate("async () => { const [tab] = await chrome.tabs.query({active:true,currentWindow:true}); return Boolean(tab?.id && await chrome.action.getBadgeText({tabId:tab.id}) === 'ON'); }"),
      'Tab did not opt in through native toolbar click',12)
    page.bring_to_front()
    download_events=[]
    page.on('download',lambda event:download_events.append(event.suggested_filename))
    page.locator('#eligible').click()
    review=wait(lambda:next((w for w in desktop.windows(title=REVIEW) if w.is_visible()
      and psutil.Process(w.element_info.process_id).ppid()==app.pid),None),'Actual native single review did not open',16)
    pick(review,'eligible.zip',('CheckBox','Text','DataItem'),True,10)
    assert not desktop_jobs(), 'Download created before explicit native approval'
    assert not download_totals() and not download_events, f'Premature browser/desktop payload: {byte_counts()}'
    review.set_focus()
    manifest.add_window(capture_review(review,out),review,'ownership-real-native-review','classic','en')
    start=wait(lambda:next((c for c in review.descendants(control_type='Button')
      if c.is_visible() and c.is_enabled() and c.window_text() in ('Start download','Start selected now')),None),
      'No enabled start action in genuine native browser review',12)
    start.click_input()
    target=dst/'eligible.zip'
    wait(lambda:target.is_file() and target.stat().st_size==SIZE,'Desktop did not publish fixture payload',40)
    wait(lambda:len(desktop_jobs())==1 and desktop_jobs()[0].get('downloaded')==SIZE,
         'Exactly one completed desktop job was not persisted',15)
    assert sha256(target.read_bytes()).hexdigest()==SHA256
    assert desktop_jobs()[0]['url']==PREFIX+'/eligible.zip'
    chrome.set_focus()
    page.bring_to_front()
    with page.expect_download(timeout=12000) as downloaded:
        page.locator('#signed').click()
    signed=downloaded.value
    assert signed.suggested_filename=='browser.zip'
    assert sha256(signed.path().read_bytes()).hexdigest()==SHA256
    page.wait_for_timeout(500) # collect any buffered download event before final accounting
    totals=download_totals()
    report['ownership_observed']=dict(bytes=byte_counts(),browser_download_events=download_events,
      desktop_jobs=len(desktop_jobs()),sha256=SHA256)
    assert set(totals)=={('desktop','/eligible.zip'),('browser','/browser.zip')}, report['ownership_observed']
    assert SIZE<=totals['desktop','/eligible.zip']<=SIZE+1, report['ownership_observed']
    assert totals['browser','/browser.zip']==SIZE and download_events==['browser.zip'], report['ownership_observed']
    assert len(desktop_jobs())==1, report['ownership_observed']
    assert not (dst/'browser.zip').exists()
    report['checks']['eligible-one-click-one-native-job-and-no-browser-payload']='pass'
    report['checks']['opaque-query-stays-browser-owned-with-no-desktop-job']='pass'
    if stock_chrome:
        # Receipt creation is a separate explicit native-host-v1 probe,
        # not a side effect of a regular successfully reviewed link.
        chrome.set_focus()
        chrome_bound=chrome.rectangle().top
        toolbar=next((it for it in chrome.descendants() if it.is_visible()
            and it.rectangle().top < chrome_bound+105 and 'you want download' in it.window_text().lower()),None)
        if toolbar:
            toolbar.click_input(button='right')
        else:
            point=wait(lambda:extension_icon_point(chrome,extension/'appicon-16.png'),
                       'Chrome action unavailable for independent connection proof',8)
            mouse.click(button='right',coords=point)
        def menu_test():
            for win in [chrome,*desktop.windows()]:
                try:
                    if win.is_visible() and win.element_info.process_id==chrome.element_info.process_id:
                        for item in win.descendants(control_type='MenuItem'):
                            if item.is_visible() and item.window_text()=='Test desktop connection':
                                return item
                except (COMError,psutil.Error):
                    continue
            return None
        wait(menu_test,'Stock Chrome native test connection menu unavailable',8).click_input()
        proof_path=config/'browser-setup'/'native-connection-chrome.json'
        proof=wait(lambda:proof_path.is_file() and json.loads(proof_path.read_text('utf-8')),
                   'Missing Chrome process-attributed receipt after explicit connection test',8)
        assert proof['pid']==chrome.element_info.process_id
        report['checks']['stock-chrome-native-process-attribution']='pass'



def run(exe,helper,source,out,extension,ownership_only=False,stock_chrome=None):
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
    if ownership_only:
        report['limits']=[
            ('Google-signed installed Chrome' if stock_chrome else 'Headed Playwright Chromium')+' with untouched bundled extension and portable on hosted Windows.',
            'Closed local HTTP proxy fixture, no public-server or arbitrary already-started download takeover claims.',
            'Explicit user-style confirmation in the real native download review.',
        ]
        counts.clear()
    orig=screen_mode()
    app=None
    with tempfile.TemporaryDirectory(prefix='ywd-clean-true-handoff-',ignore_cleanup_errors=True) as tmp, ThreadingHTTPServer(('127.0.0.1',0),OwnershipFixture if ownership_only else Fixture) as server:
        Thread(target=server.serve_forever,daemon=True).start()
        profile=Path(tmp).resolve(strict=True)
        local=profile/'Local'
        local.mkdir()
        local=local.resolve(strict=True)  # Windows runner TEMP can use an 8.3 parent alias.
        config=profile/'Roaming'/'YouWantDownload'
        config.mkdir(parents=True)
        dst=profile/'Downloads';dst.mkdir()
        (config/'interface-design').write_text('v2\n')
        (config/'startup-choice-v1').write_text('dismissed\n')
        server_url=f'http://127.0.0.1:{server.server_port}'
        settings=dict(concurrency=2,segments=1,downloadDirectory=str(dst),autoPaste=False)
        if ownership_only:
            settings.update(proxyUrl=server_url, separatePrograms=False)
        write_json(config/'downloads.json',dict(items=[],settings=settings))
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
            with temporary_native_registration(native_manifest), ownership_playwright(report,bool(stock_chrome)) as pw:
                fixture_exe=Path(pw.chromium.executable_path).resolve(strict=True)
                assert fixture_exe.name.lower()=='chrome.exe',fixture_exe.name
                fixture_install=local/'Chromium'/'Application'
                shutil.copytree(fixture_exe.parent,fixture_install)
                browser_exe=stock_chrome or (fixture_install/fixture_exe.name).resolve(strict=True)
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
                    if stock_chrome:
                        # Keep Windows' actual profile roots so Chrome can validate
                        # that this dedicated absolute user data path is non-default.
                        # APPDATA continues to route our native host to its test profile.
                        stock_env=dict(os.environ,APPDATA=str(config.parent))
                        for key in ('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS','WEBVIEW2_PIPE_FOR_SCRIPT_DEBUGGER'):
                            stock_env.pop(key,None)
                        stock_data=chrome_profile.resolve(strict=True)
                        assert os.path.commonpath([stock_data,profile])==str(profile)
                        return pw.chromium.launch_persistent_context(str(stock_data),headless=False,no_viewport=True,
                          env=stock_env,executable_path=str(browser_exe),ignore_default_args=True,chromium_sandbox=True,
                          timeout=30000,args=[f'--user-data-dir={stock_data}','--remote-debugging-pipe',
                          f'--proxy-server={server_url}','--start-maximized','--no-default-browser-check','--no-first-run','about:blank'])
                    return pw.chromium.launch_persistent_context(str(chrome_profile),headless=False,no_viewport=True,env=env,
                  executable_path=str(browser_exe),ignore_default_args=['--disable-extensions'],
                  args=[*([f'--proxy-server={server_url}'] if ownership_only else []),
                    '--start-maximized','--no-default-browser-check','--no-first-run',
                    f'--load-extension={extension}',f'--disable-extensions-except={extension}'])
                context=open_existing_browser_profile()
                try:
                    page=context.pages[0]
                    if ownership_only:
                        if stock_chrome:
                            page=stock_chrome_load_unpacked(context,desktop,browser_exe,extension,out,manifest,report)
                            # Actual browser UI, native confirmation, download and
                            # fallback are recorded on the disposable hosted desktop.
                            # No generated/edited frames or simulated traffic.
                            video=out/'stock-chrome-one-click-and-fallback.mp4'
                            region=(0,0,win32api.GetSystemMetrics(0),win32api.GetSystemMetrics(1))
                            assert shutil.which('ffmpeg'), 'Native recording dependency unavailable'
                            with record_region(video,region,minimum_seconds=1.5):
                                ownership_check(context,page,desktop,app,extension,out,manifest,config,dst,report,browser_exe,True)
                            assert video.is_file() and video.stat().st_size>=4096, 'Genuine stock ownership recording absent'
                            report['recordings'].append(video.name)
                            report['stock_recording_sha256']=sha256(video.read_bytes()).hexdigest()
                        else:
                            ownership_check(context,page,desktop,app,extension,out,manifest,config,dst,report,browser_exe,False)
                        write_json(out/'run-notes.json',report)
                        return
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
                finally:
                    context.close()
                    if ownership_only and stock_chrome:
                        report['stock_context_close_returned']=True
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
                finally:
                    context.close()

        except Exception as error:
            report['failures']['installed-chromium-native-handoff']=f'{type(error).__name__}: {error}'
            report['isolated_native_inbox_remaining']=(config/'browser-inbox'/'review.json').is_file()
            raise
        finally:
            write_json(out/'run-notes.json',report)
            if app and app.poll() is None:
                subprocess.run(['taskkill','/pid',str(app.pid),'/t','/f'],capture_output=True,check=False,timeout=10)
                app.wait(timeout=10)
            if orig:win32api.ChangeDisplaySettings(orig,0)
            server.shutdown()
            if ownership_only and stock_chrome and not report['failures']:
                assert report.get('stock_context_close_returned') and report.get('driver_cleanup_complete')
                identity=report['stock_browser_identity']
                try:
                    still=psutil.Process(identity['pid'])
                    if still.create_time()==identity['created'] and still.is_running():
                        still.wait(timeout=8)  # same verified instance, no global Chrome kill
                except psutil.NoSuchProcess:
                    pass
                assert app is not None and app.poll() is not None
                report['fixture_cleanup_complete']=True
                write_json(out/'run-notes.json',report)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exe',required=True,type=lambda f:Path(f).resolve(strict=True))
    parser.add_argument('--native-helper',required=True,type=lambda f:Path(f).resolve(strict=True))
    parser.add_argument('--source',required=True,type=lambda f:Path(f).resolve(strict=True))
    parser.add_argument('--out',required=True,type=lambda f:Path(f).resolve())
    parser.add_argument('--extension',required=True,type=lambda f:Path(f).resolve(strict=True))
    parser.add_argument('--ownership-only',action='store_true')
    parser.add_argument('--stock-chrome',type=lambda f:Path(f).resolve(strict=True))
    args=parser.parse_args()
    if args.stock_chrome and not args.ownership_only:
        parser.error('--stock-chrome requires --ownership-only')
    if args.stock_chrome:
        # One-shot QA process only. Prevent the already terminated transport's
        # Windows asyncio finalizers from re-entering the known stop_sync hang.
        # This is intentionally AFTER run() returns; every context/finally and
        # fixture cleanup already ran. Exceptions produce a non-zero exit.
        try:
            run(args.exe,args.native_helper,args.source,args.out,args.extension,args.ownership_only,args.stock_chrome)
            receipt=json.loads((args.out/'run-notes.json').read_text(encoding='utf-8-sig'))
            assert receipt['fixture_cleanup_complete'] and not receipt['failures']
            print('Stock Chrome ownership assertions and scoped fixture teardown completed',flush=True)
        except BaseException:
            traceback.print_exc()
            sys.stdout.flush();sys.stderr.flush()
            os._exit(1)
        sys.stdout.flush();sys.stderr.flush()
        os._exit(0)
    run(args.exe,args.native_helper,args.source,args.out,args.extension,args.ownership_only,args.stock_chrome)
