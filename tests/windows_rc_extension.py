"""Packaged Windows/browser compatibility. Execute only on a disposable GitHub runner.

Usage: python tests/windows_rc_extension.py INSTALLED_EXE [--portable-exe PORTABLE_EXE]
        [--baseline-manifest MANIFEST_PATH] [--out qa-rc-browser]

The exact installed application prepares its bundled extension and registers
its embedded helper. No runner-generated helper, registry substitution, altered
browser policies, command-line extension installation, or review submission.
"""
from argparse import ArgumentParser
from contextlib import contextmanager
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path, PureWindowsPath
import subprocess
import tempfile
from threading import Thread
import time
import traceback


BASE = Path(__file__).resolve().parents[1]
APP_TITLE = 'You Want Download'
REVIEW_TITLE = 'You Want Download - Review browser downloads'
HOST_NAME = 'com.you_want_download.browser'
EXT_ID = 'bbgoclldighafaailfbnaobahnoagabm'
ORIGIN = f'chrome-extension://{EXT_ID}/'
BROWSERS = {
    'chrome': ('Google Chrome', r'Google\Chrome', 'chrome.exe', 'chrome://extensions/'),
    'edge': ('Microsoft Edge', r'Microsoft\Edge', 'msedge.exe', 'edge://extensions/'),
}
INSTALL_KEY = r'Software\Microsoft\Windows\CurrentVersion\Uninstall\YouWantDownload'
ACTUAL_PERMISSIONS = ['contextMenus', 'storage', 'nativeMessaging', 'activeTab', 'scripting']


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def json_in(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


class Fixture(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        if self.path not in ('/archive', '/batch', '/batch-edge'):
            self.send_error(404)
            return
        large = self.path in ('/batch','/batch-edge')
        limit=200 if self.path=='/batch-edge' else 180
        links = [f'rc-browser-batch-{i:03}.zip' for i in range(1,limit+1)] if large else [
            f'rc-browser-archive.part{i:02}.rar' for i in range(1,14)]
        rows = ''.join(f'<a href="https://downloads.example.com/{name}">{name}</a>' for name in links)
        rows += f'<a href="https://downloads.example.com/{links[0]}#same-file">Same file again</a>'
        rows += '<a href="https://downloads.example.com/article">Ordinary page link</a>'
        body = f"""<!doctype html><meta charset="utf-8"><title>Release candidate browser QA</title>
          <style>body{{margin:40px;font:18px/1.5 Segoe UI,sans-serif;background:#f1f3f6;color:#17233a}}
          main{{max-width:800px;padding:24px;background:white;border-radius:12px}} a{{display:block;padding:4px}}</style>
          <main><h1>Review-only browser fixture</h1>{rows}</main>""".encode()
        self.send_response(200)
        self.send_header('Content-Type','text/html; charset=utf-8')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def locate_browser(browser):
    _, family, name, _ = BROWSERS[browser]
    for base in ('ProgramW6432','ProgramFiles','ProgramFiles(x86)','LOCALAPPDATA'):
        root = Path(os.environ.get(base,''))
        if root.is_absolute():
            exe = root/family/'Application'/name
            if exe.is_file():
                return exe
    raise AssertionError(f"{BROWSERS[browser][0]} not present in the application's supported standard Windows location")


def check_manifest(prepared, baseline):
    actual = json_in(prepared/'manifest.json')
    reference = json_in(BASE/'browser-extension'/'manifest.json')
    assert actual == reference, 'Packaged app prepared a different extension manifest than the checkout'
    assert actual['permissions'] == ACTUAL_PERMISSIONS, 'Extension permissions changed'
    for key in ('optional_permissions','host_permissions','optional_host_permissions','externally_connectable'):
        assert key not in actual, f'Extension unexpectedly declares {key}'
    if baseline:
        old = json_in(baseline)
        for key in ('name','key','version','permissions','host_permissions','optional_host_permissions','optional_permissions','externally_connectable'):
            assert actual.get(key)==old.get(key), f'Frozen RC manifest field changed: {key}'
    calculated = digest_manifest_key(actual['key'])
    assert calculated==EXT_ID, 'Extension origin changed'
    for name in ('manifest.json','appicon.png','links.js','review.css','review.html','review.js','selection-button.js','worker.js'):
        assert digest(prepared/name)==digest(BASE/'browser-extension'/name), f'Wrong bundled bytes: {name}'
    return {'extension_id': calculated, 'extension_version': actual['version'], 'permissions': actual['permissions']}


def digest_manifest_key(key):
    import base64
    return ''.join(chr(ord('a')+int(c,16)) for c in sha256(base64.b64decode(key)).hexdigest()[:32])


def current_install_path():
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,INSTALL_KEY) as state:
        return Path(winreg.QueryValueEx(state,'InstallLocation')[0]).resolve()


@contextmanager
def default_profile_sentinels():
    """Let stable DevTools verify the custom profile is not the default.

    Chromium/Windows compares physical directory identity and refuses
    debugging if either directory cannot be opened, which includes a fresh
    hosted account without a default browser profile directory. Do not start
    the browser in that directory, read/write a default profile, or change
    browser security policy. Remove only empty directories we create.
    """
    import ctypes
    buffer=ctypes.create_unicode_buffer(32768)
    assert ctypes.windll.shell32.SHGetFolderPathW(None,0x1c,None,0,buffer)==0
    known_local=Path(buffer.value).resolve(strict=True)
    created=[]
    try:
        defaults={}
        for browser,(_,family,_,_) in BROWSERS.items():
            current=known_local
            for part in PureWindowsPath(family).parts+('User Data',):
                current=current/part
                try:
                    current.mkdir()
                    created.append(current)
                except FileExistsError:
                    assert current.is_dir(),f'{browser} path is not a directory'
            defaults[browser]=current.resolve(strict=True)
        yield defaults
    finally:
        for folder in reversed(created):
            try:folder.rmdir()
            except OSError:pass # Never remove any files or a nonempty directory.


def key_for(browser):
    return 'Software\\'+BROWSERS[browser][1]+'\\NativeMessagingHosts\\'+HOST_NAME


@contextmanager
def restore_native_registry():
    import winreg
    previous={}
    for browser in BROWSERS:
        k=key_for(browser)
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,k) as state:
                try:value=winreg.QueryValueEx(state,'')
                except FileNotFoundError:value=None
            previous[k]=(True,value)
        except FileNotFoundError:
            previous[k]=(False,None)
    try:
        yield
    finally:
        for key,(existed,value) in previous.items():
            if not existed:
                try:winreg.DeleteKey(winreg.HKEY_CURRENT_USER,key)
                except FileNotFoundError:pass
                continue
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key,0,winreg.KEY_SET_VALUE) as state:
                if value:
                    winreg.SetValueEx(state,'',0,value[1],value[0])
                else:
                    try:winreg.DeleteValue(state,'')
                    except FileNotFoundError:pass


def native_helper_for(browser, prepared):
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key_for(browser)) as state:
        registered, kind = winreg.QueryValueEx(state,'')
    expected=prepared.parent/(HOST_NAME+'.json')
    assert kind==winreg.REG_SZ and isinstance(registered,str) and Path(registered).is_absolute(), (
        'Packaged app did not set an absolute REG_SZ native-registration path')
    actual=Path(registered)
    assert expected.is_file() and actual.is_file(), (
        f'Isolated manifest missing: browser={browser}, expected={expected!s}, actual={actual!s}')
    # A runner can expose its TEMP directory through a short-name or a
    # junction. Compare actual file identity, not one resolved and one
    # unresolved lexical path. Never fall back to a different profile.
    assert expected.samefile(actual), (
        f'Native registration points outside the isolated manifest: browser={browser}, '
        f'expected={expected.resolve(strict=True)!s}, actual={actual.resolve(strict=True)!s}')
    manifest=expected.resolve(strict=True)
    scope=prepared.parent.resolve(strict=True)
    assert manifest.parent==scope and actual.resolve(strict=True).parent==scope, (
        'Manifest registration escaped the canonical isolated browser-setup directory')
    details=json_in(manifest)
    assert details['name']==HOST_NAME and details['type']=='stdio' and details['allowed_origins']==[ORIGIN]
    helper_path=Path(details['path'])
    assert helper_path.is_absolute() and helper_path.is_file(), 'Embedded helper missing'
    helper=helper_path.resolve(strict=True)
    checksum=digest(helper)
    assert helper.parent==manifest.parent and helper.name==f'ywd-browser-host-{checksum[:24]}.exe'
    assert helper.read_bytes()[:2]==b'MZ', 'Extracted helper is not a Windows executable'
    return checksum


def main():
    if os.name!='nt' or os.environ.get('GITHUB_ACTIONS')!='true':
        raise RuntimeError('This test requires a disposable Windows GitHub runner with a GUI session.')
    from pywinauto import Desktop
    from pywinauto.keyboard import send_keys
    from playwright.sync_api import sync_playwright
    from windows_design_v2_qa import wait, pick, click, clipboard
    from browser_toolbar_installed_qa import HOST, diagnostics, hit
    import faulthandler
    import sys
    faulthandler.enable()
    faulthandler.dump_traceback_later(90,repeat=True)
    sys.stdout.reconfigure(encoding='utf-8',errors='backslashreplace')

    cli=ArgumentParser(description=__doc__)
    cli.add_argument('installed_exe',type=Path)
    cli.add_argument('--portable-exe',type=Path)
    cli.add_argument('--baseline-manifest',type=Path)
    cli.add_argument('--out',type=Path,default=Path('qa-rc-browser'))
    args=cli.parse_args()
    exe=args.installed_exe.resolve(strict=True)
    assert exe.parent==current_install_path() and (exe.parent/'Uninstall.exe').is_file(), 'Use the actual NSIS-installed app before uninstalling it'
    out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
    report={'installed_sha256': digest(exe),'portable_byte_parity':None,'browsers':{},
            'limitations':['Browser unpacked installation via browser UI; app does not silently install it.',
              'Runner browsers and validated RC only. No Web Store/Edge Add-ons distribution or managed browser policy testing.',
              'Review captures synthetic file URLs; no remote file downloads are requested or approved.',
              'Desktop restart stops only the test process tree and reopens the same isolated profile.']}
    if args.portable_exe:
        report['portable_byte_parity']=digest(args.portable_exe.resolve(strict=True))==report['installed_sha256']
        assert report['portable_byte_parity'],'Portable and NSIS-installed core binaries differ'

    desktop=Desktop(backend='uia')
    app=None

    def save():
        (out/'windows-rc-extension.json').write_text(json.dumps(report,indent=2),encoding='utf-8')

    def visible(title, pid=None):
        return next((w for w in desktop.windows(title=title) if w.is_visible()
                     and (pid is None or w.element_info.process_id==pid)),None)

    def launch(env):
        nonlocal app
        app=subprocess.Popen([str(exe)],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
        return wait(lambda:visible(APP_TITLE,app.pid),'Packaged app did not open',35)

    def stop():
        nonlocal app
        if app and app.poll() is None:
            subprocess.run(['taskkill','/PID',str(app.pid),'/T','/F'], capture_output=True,timeout=15,check=False)
            app.wait(timeout=10)
        app=None

    def setup(main_window,browser,prepared):
        selected,_,_,_=BROWSERS[browser]
        main_window.set_focus()
        w=main_window
        def enabled(name,kinds=('Button',)):
            item=pick(w,name,kinds,False,4)
            return item if item.is_enabled() else None
        wait(lambda: enabled('Settings'),'The shipped application does not expose Settings',20).click_input()
        click(w,'Set up in browser')
        wait(lambda: enabled('Browser',('ComboBox','Button')),'Browser chooser was not enabled',15).click_input()
        click(w,selected,('ListItem','Text','Button'),False,10)
        click(w,'Prepare extension folder')
        pick(w,'Extension package',('Text','Group'),True,15)
        assert prepared.is_dir()
        click(w,'Close browser setup')
        return native_helper_for(browser,prepared)

    def browser_context(pw,exe_path,profile,env,default):
        profile.mkdir(exist_ok=True)
        profile=profile.resolve(strict=True)
        assert not profile.samefile(default), 'Custom QA profile unexpectedly aliases the default browser profile'
        # Use the runner's ordinary browser setup environment; the only
        # override is APPDATA, inherited by the shipped native inbox helper.
        browser_env=dict(os.environ,APPDATA=env['APPDATA'])
        return pw.chromium.launch_persistent_context(str(profile),executable_path=str(exe_path),headless=False,
           no_viewport=True,env=browser_env,ignore_default_args=['--disable-extensions'],timeout=25000,
           args=['--no-first-run','--no-default-browser-check','--start-maximized'])

    def progress(browser, stage):
        print(f'{browser}: {stage}',flush=True)

    def describe_browser_failure(page,browser,stage):
        prefix=out/f'{browser}-{stage}'
        try:page.screenshot(path=str(prefix)+'.png',timeout=4000)
        except Exception as error:progress(browser,f'diagnostic browser screenshot unavailable: {error}')
        try:snapshot=page.locator('body').aria_snapshot(timeout=4000)
        except Exception as error:snapshot=f'Browser accessibility snapshot failed: {error}'
        (Path(str(prefix)+'-details.json')).write_text(json.dumps({
            'url':page.url,'accessibility':snapshot[:12000],
            'top_level_windows': [{'title':w.window_text(),'class':w.class_name()}
                for w in Desktop(backend='win32').windows(visible_only=True)][:40],
        },indent=2),encoding='utf-8')

    def install_extension(context,page,extensions_url,prepared,browser):
        progress(browser,'open browser extensions page')
        page.goto(extensions_url,timeout=15000)
        page.bring_to_front()
        # Prefer the actual accessible Developer mode switch. A locator union
        # can put Chrome's earlier non-interactive text label ahead of it.
        def first_visible(*choices):
            for choice in choices:
                shown=choice.filter(visible=True).first
                if shown.is_visible():return shown
            return None

        def dev_control():
            return first_visible(page.get_by_role('switch',name='Developer mode'),
                                 page.get_by_role('checkbox',name='Developer mode'),
                                 page.locator('#devMode, #developer-mode, #developerMode'))

        button=page.get_by_role('button',name='Load unpacked',exact=True).or_(
            page.locator('#loadUnpacked, #load-unpacked, [title="Load unpacked" i], [aria-label="Load unpacked" i]')).or_(
            page.get_by_text('Load unpacked',exact=True)).filter(visible=True).first
        pending_dialog=lambda:None
        try:
            if browser=='edge' and not dev_control() and not button.is_visible():
                progress(browser,'open collapsed Edge Extensions navigation')
                menu=first_visible(page.get_by_role('button',name='Open menu',exact=True),
                                   page.get_by_role('button',name='Open navigation menu',exact=True),
                                   page.get_by_role('button',name='Menu',exact=True),
                                   page.locator('#menuButton, #menu-button'))
                if menu:
                    menu.click(timeout=6500)
                else:
                    # At the hosted narrow viewport the visible unlabeled
                    # hamburger is immediately left of the Extensions heading.
                    heading=page.get_by_role('heading',name='Extensions',exact=True).first
                    box=heading.bounding_box(timeout=5000)
                    assert box and 30<=box['x']<=90 and box['y']<80, 'Cannot locate the visible collapsed Extensions navigation'
                    page.mouse.click(box['x']-16,box['y']+box['height']/2)
            if not button.is_visible():
                progress(browser,'enable the actual developer-mode switch')
                dev=dev_control()
                if not dev and browser=='edge':
                    # Recent Edge exposes the Developer mode label but not its
                    # visible switch in the accessibility tree. Click the real
                    # toggle in the open native browser's sidebar, not a pref
                    # or policy. Verify that Load unpacked becomes available.
                    label=page.get_by_text('Developer mode',exact=True).filter(visible=True).first
                    previous=None
                    def settled_label():
                        nonlocal previous
                        rect=label.bounding_box(timeout=1500)
                        stable=previous and rect and all(abs(previous[k]-rect[k])<1 for k in ('x','y','width','height'))
                        previous=rect
                        if stable and 12<=rect['x']<=54 and rect['y']>=120:return rect
                    # Playwright considers the label visible during Edge's
                    # slide-in, before its bounding box reaches the viewport.
                    box=wait(settled_label,'Edge Developer mode drawer did not settle on the visible sidebar',8)
                    sidebar=None
                    dialogs=page.get_by_role('dialog').filter(visible=True)
                    for i in range(min(dialogs.count(),12)):
                        frame=dialogs.nth(i).bounding_box(timeout=1500)
                        if (frame and 0<=frame['x']<=22 and 260<=frame['width']<=400
                              and frame['y']<=box['y']<frame['y']+frame['height']):
                            sidebar=frame
                            break
                    if sidebar:
                        right=sidebar['x']+sidebar['width']
                    else:
                        # The observed compact Edge drawer is 320 CSS pixels
                        # and labels start in the first 54 pixels.
                        viewport=page.evaluate('({width:innerWidth,height:innerHeight})')
                        assert 850<=viewport['width']<=1140 and box['y']>=viewport['height']-145, (
                            'Edge drawer geometry differs; leave browser settings untouched')
                        right=320
                    page.mouse.click(right-43,box['y']+box['height']/2)
                    developer=page.get_by_text('Developer options',exact=True).filter(visible=True).first
                    developer.wait_for(state='visible',timeout=8000)
                    # In the narrow Edge layout the just-used sidebar is
                    # modal, and the background options are icon-only. Close
                    # it and widen only this disposable QA browser viewport.
                    page.keyboard.press('Escape')
                    page.set_viewport_size({'width':1460,'height':840})
                    wait(button.is_visible,'Edge did not expose labeled Load unpacked after enabling developer options',8)
                else:
                    if not dev:dev=wait(dev_control,'Browser developer-mode switch not visible',10)
                    assert dev.is_enabled(),'The browser disabled developer mode; leave its policies untouched'
                    if dev.get_attribute('aria-checked')!='true':
                        dev.click(timeout=8000)
                    wait(lambda:button.is_visible() or dev.get_attribute('aria-checked')=='true',
                         'Developer mode switch did not enter enabled state',8)
            progress(browser,'find native Load unpacked picker control')
            button.wait_for(state='visible',timeout=8000)
            native=Desktop(backend='win32')
            existing={w.handle for w in native.windows(visible_only=True)}
            def pending_dialog():
                for child in native.windows(visible_only=True):
                    if child.handle in existing:continue
                    title=child.window_text().lower()
                    wc=child.class_name()
                    if wc=='#32770' or (wc in ('CabinetWClass','ExplorerWClass','Chrome_WidgetWin_1') and
                                         ('extension directory' in title or 'select folder' in title or 'choose a folder' in title)):
                        return child
                return None
            progress(browser,'activate Load unpacked through the real browser')
            # The prior deadlock was pre-UI DevTools profile validation.
            # A bounded browser click guarantees that the button sees input
            # even if Windows did not foreground the new test browser.
            try:button.click(timeout=6500,no_wait_after=True)
            except Exception:
                if not pending_dialog():raise
            picker=wait(pending_dialog,'Browser did not open a native Load unpacked picker',15)
            progress(browser,'native picker opened')
            picker.set_focus()
            clipboard(picker,str(prepared))
            send_keys('%d^v{ENTER}',pause=.08)
            picker_uia=desktop.window(handle=picker.handle).wrapper_object()
            confirm=pick(picker_uia,'Select Folder',('Button',),False,12)
            confirm.click_input()
            wait(lambda:pending_dialog() is None,'Folder picker did not finish',12)
            progress(browser,'verify installed extension card')
            assert_extension_card(page,browser)
            page.screenshot(path=str(out/f'{browser}-extension-installed.png'),timeout=8000)
        except Exception:
            describe_browser_failure(page,browser,'browser-install-failure')
            raise
        finally:
            # Dismiss only the newly opened chooser before browser teardown.
            if stuck:=pending_dialog():
                progress(browser,'dismiss unclosed browser folder chooser')
                stuck.set_focus();send_keys('{ESC}',pause=.05)

    def assert_extension_card(page,browser):
        if browser=='edge':
            # Real Edge shows the ID as visible text in its custom list item,
            # unlike Chrome's extensions-item host id.
            card=page.get_by_role('listitem').filter(has_text='Send to You Want Download').filter(has_text=f'ID: {EXT_ID}')
        else:
            card=page.locator(f'extensions-item[id="{EXT_ID}"]')
        card.wait_for(state='visible',timeout=20000)
        assert card.count()==1,'Browser did not retain the app-owned extension ID'

    def handoff(context,page,url,count,browser,signal):
        progress(browser,f'check native handoff: {signal}')
        before=len(context.pages)
        page.goto(url,timeout=15000);page.bring_to_front()
        page.locator('[data-ywd-browser-review-bbgoclldighafaailfbnaobahnoagabm-controller="on"]').wait_for(state='attached',timeout=10000)
        page.keyboard.press('Control+a')
        page.locator(HOST).wait_for(state='visible',timeout=10000)
        session=context.new_cdp_session(page)
        state=diagnostics(session)
        assert state['state']=='ready' and state['count']==str(count),f'Browser selected the wrong files: {state}'
        assert not visible(REVIEW_TITLE),'Native review appeared before user action'
        page.screenshot(path=str(out/f'{browser}-{signal}-toolbar.png'))
        started=time.monotonic()
        hit(page,session,'.brand')
        if signal=='with-app-closed':
            packet=wait(lambda:json_in(inbox) if inbox.exists() else None,'Embedded helper did not write the offline request',12)
            assert len(packet['links'])==count,'Offline packet count mismatch'
            assert packet['links'][0].endswith('rc-browser-archive.part01.rar')
            assert not visible(REVIEW_TITLE),'Unexpected application window before restart'
            launch(env)
        progress(browser,f'await independent native Import: {signal}')
        imported=wait(lambda:visible(REVIEW_TITLE),'Packaged app did not open independent native Import from browser',25)
        pick(imported,f'{count} links visible',('Text','DataItem','Group'),True,15)
        if count==13:
            pick(imported,'rc-browser-archive.part01.rar',('CheckBox','Text','DataItem'),True,12)
        else:
            pick(imported,'rc-browser-batch-001.zip',('CheckBox','Text','DataItem'),True,12)
        assert len(context.pages)==before,'Handoff opened an intermediate browser tab'
        elapsed=round((time.monotonic()-started)*1000)
        imported.capture_as_image().save(out/f'{browser}-{signal}-native-import.png')
        imported.close()
        wait(lambda:not visible(REVIEW_TITLE),'Native window did not close')
        return {'links':count,'click_to_verified_import_ms':elapsed,
                'after_test_process_restart':signal=='with-app-closed'}

    save()
    with tempfile.TemporaryDirectory(prefix='ywd-rc-browser-',ignore_cleanup_errors=True) as temp,         ThreadingHTTPServer(('127.0.0.1',0),Fixture) as server, restore_native_registry(), default_profile_sentinels() as defaults, sync_playwright() as pw:
        Thread(target=server.serve_forever,daemon=True).start()
        host=f'http://127.0.0.1:{server.server_port}'
        profile=Path(temp)
        roaming=profile/'Roaming'
        local=profile/'Local'
        local.mkdir()
        (profile/'Downloads').mkdir()
        settings=roaming/'YouWantDownload'
        settings.mkdir(parents=True)
        (settings/'startup-choice-v1').write_text('dismissed\n')
        prepared=settings/'browser-setup'/'browser-extension'
        inbox=settings/'browser-inbox'/'review.json'
        env=dict(os.environ,APPDATA=str(roaming),LOCALAPPDATA=str(local),USERPROFILE=str(profile))
        # A browser installed per user is still a standard discovery path;
        # preserve LOCALAPPDATA when the app needs to find that browser.
        for _,family,name,_ in BROWSERS.values():
            if (Path(os.environ['LOCALAPPDATA'])/family/'Application'/name).is_file():
                env['LOCALAPPDATA']=os.environ['LOCALAPPDATA']
        try:
            w=launch(env)
            for browser,(_,_,_,extensions_url) in BROWSERS.items():
                entry=report['browsers'][browser]={}
                try:
                    path=locate_browser(browser)
                    progress(browser,'prepare bundled extension from installed app')
                    entry['embedded_helper_sha256']=setup(w,browser,prepared)
                    progress(browser,'native registry and bundled helper verified')
                    entry.update(check_manifest(prepared,args.baseline_manifest))
                    browser_profile=profile/('profile-'+browser)
                    progress(browser,'launch actual browser with disposable profile')
                    with browser_context(pw,path,browser_profile,env,defaults[browser]) as context:
                        context.set_default_timeout(12000)
                        page=context.pages[0]
                        install_extension(context,page,extensions_url,prepared,browser)
                        entry['browser_build']=context.new_cdp_session(page).send('Browser.getVersion')
                        entry['initial']=handoff(context,page,host+'/archive',13,browser,'running-app')
                    progress(browser,'restart browser with the same profile')
                    with browser_context(pw,path,browser_profile,env,defaults[browser]) as context:
                        context.set_default_timeout(12000)
                        page=context.pages[0];page.goto(extensions_url,timeout=15000);assert_extension_card(page,browser)
                        batch_path,batch_count=('/batch-edge',200) if browser=='edge' else ('/batch',180)
                        entry['after_browser_restart']=handoff(context,page,host+batch_path,batch_count,browser,'browser-restart')
                        stop()
                        entry['after_app_restart']=handoff(context,page,host+'/archive',13,browser,'with-app-closed')
                    w=wait(lambda:visible(APP_TITLE,app.pid),'Packaged app did not reopen')
                    if (settings/'downloads.json').exists():
                        assert not json_in(settings/'downloads.json').get('items',[]),'Review-only test unexpectedly started a download'
                    entry['result']='pass'
                except Exception as error:
                    entry['result']='fail';entry['error']=str(error)
                    traceback.print_exc()
                    if app is None or app.poll() is not None:
                        w=launch(env)
                finally:
                    save()
        finally:
            stop()
            server.shutdown()
    faulthandler.cancel_dump_traceback_later()
    assert all(report['browsers'][b]['result']=='pass' for b in BROWSERS), 'One or more actual browser checks failed; see report'
    print('PASS: Chrome and Edge from the NSIS-installed application, exact bundled bytes, native review, browser/app restart')


if __name__=='__main__':
    main()
