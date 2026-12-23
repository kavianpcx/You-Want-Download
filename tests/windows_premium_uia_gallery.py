"""Fresh uninstrumented V2 stills via Windows UIA. No CDP or app fixture hooks."""
import argparse
import ctypes
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import tempfile
from threading import Thread
import time

from pywinauto import Desktop, mouse
from pywinauto.keyboard import send_keys
import win32api
from windows_design_v2_qa import ARCHIVE, FIXTURE, Handler, click, clipboard, pick, requests, screen_mode, wait
from windows_portable_capture import NativeManifest, record_region, write_json
from windows_premium_compact_queue import install_fixture


def run(exe, out):
    out.mkdir(parents=True, exist_ok=True)
    manifest = NativeManifest(out/'CAPTURE-MANIFEST.json', exe, source='Native Windows UIA; verified clean executable')
    report = {'checks': {}, 'failures': {}, 'limitations': {
        'method': 'Direct Window UI Automation and real application screenshots. Win32 reports the client size and DPI; CSS metrics and untested states are not inferred.',
        'fixture': 'Disposable V2 profile with persisted download history and genuine loopback traffic. English is the clean profile default. Selected themes are verified via the real Appearance preview radio; locale screenshots require the actual translated navigation label.'
    }}
    original_mode = screen_mode(prefer_large=True)
    user32 = ctypes.windll.user32
    taskbar = user32.FindWindowW('Shell_TrayWnd', None)
    hide = bool(taskbar and user32.IsWindowVisible(taskbar))
    if hide:
        user32.ShowWindow(taskbar, 0)
    try:
        with tempfile.TemporaryDirectory(prefix='ywd-uia-gallery-', ignore_cleanup_errors=True) as temp, ThreadingHTTPServer(('127.0.0.1',0), Handler) as server:
            serving = Thread(target=server.serve_forever, daemon=True)
            serving.start()
            profile = Path(temp)
            cfg, _ = install_fixture(profile)
            prefs = cfg/'downloads.json'
            state = json.loads(prefs.read_text())
            state['queues'].extend([
                {'id':'import-reading','name':'Reading list','concurrency':2},
                {'id':'import-desktop','name':'Desktop imports','concurrency':2},
            ])
            target = profile/'Downloads'
            origin = f'http://127.0.0.1:{server.server_port}'

            def item(key, name, status, route, created, size=1024, got=0, error=''):
                return dict(id=key,fileName=name,url=origin+route,directory=str(target),target=str(target/name),
                    status=status,total=size,downloaded=got,error=error,createdAt=created)
            additions = [
                item('gallery-iso', 'Windows Workstation Recovery.iso', 'paused', '/premium-live/workstation', '2026-12-03T11:00:00Z', len(FIXTURE)),
                item('gallery-rar', 'Studio Render Sources.rar', 'paused', '/premium-live/render', '2026-12-03T12:00:00Z', len(FIXTURE)),
                item('gallery-pdf', 'Archived project notes.pdf', 'completed', '/finished', '2026-12-02T11:00:00Z', got=1024),
                item('gallery-error','Missing report.pdf','error','/missing','2026-12-02T10:00:00Z',error='HTTP 404'),
            ]
            (target/'Archived project notes.pdf').write_bytes(bytes(1024))
            for i in range(1,14):
                name = f'{ARCHIVE}.part{i:02d}.rar'
                complete = i <= 5
                sz = (20 + i) * 1024**2
                if complete:
                    with (target/name).open('wb') as f:
                        f.truncate(sz)
                additions.append(item(f'gallery-part-{i:02d}',name,'completed' if complete else 'paused',
                    f'/part{i}','2026-12-03T10:00:00Z',size=sz,got=sz if complete else 0))
            state['items'].extend(additions)
            prefs.write_text(json.dumps(state), encoding='utf-8')
            env = dict(os.environ, APPDATA=str(cfg.parent), LOCALAPPDATA=str(profile/'Local'),
                USERPROFILE=str(profile), WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'))
            proc = subprocess.Popen([str(exe)],cwd=profile,env=env,creationflags=subprocess.CREATE_NO_WINDOW,
                stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
            desk = Desktop(backend='uia')
            try:
                w = wait(lambda: next((x for x in desk.windows(title='You Want Download')
                    if x.is_visible() and x.element_info.process_id==proc.pid),None),'Native app window absent',35)
                pick(w,'Search or paste a link',('Button',),True,25)
                size = (user32.GetSystemMetrics(0), user32.GetSystemMetrics(1))
                report['desktop_px'] = list(size)
                theme, language = 'classic', 'en'

                def attempt(key, func):
                    try:
                        func()
                        report['checks'][key] = 'pass'
                        print(f'PASS {key}', flush=True)
                    except Exception as error:
                        report['checks'][key] = 'fail'
                        report['failures'][key] = str(error)
                        print(f'FAIL {key}: {error}', flush=True)
                    finally:
                        write_json(out/'run-notes.json',report)

                def resize(width,height):
                    if width > size[0] or height > size[1]:
                        raise ValueError(f'Native desktop {size} cannot contain {(width,height)}')
                    x,y = (0 if width+12>size[0] else 8),(0 if height+12>size[1] else 8)
                    if not user32.SetWindowPos(ctypes.c_void_p(w.handle),0,x,y,width,height,0x04):
                        raise ctypes.WinError()
                    time.sleep(.28)
                    r=w.rectangle()
                    if abs(r.width()-width)>2 or abs(r.height()-height)>2:
                        raise AssertionError(f'Native outer rect mismatch: {r}')
                    w.set_focus()

                def shot(key, park=True, window=None):
                    view=window or w
                    view.set_focus()
                    r = view.rectangle()
                    if park:
                        mouse.move(coords=(max(0,r.left-3),max(0,r.top-3)))
                    time.sleep(.20)
                    im = view.capture_as_image()
                    if not im or not im.getbbox():
                        raise AssertionError('Blank screenshot')
                    path = out/(key+'.png')
                    im.save(path)
                    manifest.add_window(path,view,key,theme,language)

                def nav(name, kinds=('Button',)):
                    click(w,name,kinds,prefix=True,timeout=6)

                def tab(name):
                    nav(name, ('TabItem','Button'))

                def choose_settings(name):
                    nav('Settings')
                    tab(name)

                sections=('General','Appearance','Downloads','Files','Network')
                requested=((800,560),(1024,690),(1280,720),(1280,800),(1366,768),(1440,900),(1920,1080),(2560,1440))
                anchors={(800,560),(1024,690),(1440,900)}
                for width,height in requested:
                    tag=f'{width}x{height}'
                    if width>size[0] or height>size[1]:
                        report['limitations'][tag]='Native desktop cannot contain requested frame'
                        continue
                    resize(width,height)
                    def downloads_shot():
                        nav('All downloads')
                        pick(w,'Search downloads',('Edit','Button'),False,5)
                        shot(('responsive-downloads-' if (width,height) in anchors else 'viewport-')+tag)
                    attempt('viewport-'+tag, downloads_shot)
                    if (width,height) not in anchors:
                        continue
                    for section in sections:
                        key=f'responsive-settings-{section.lower()}-{tag}'
                        attempt(key,lambda section=section,key=key:(choose_settings(section),shot(key)))
                    for dest in ('Queues','Updates'):
                        key=f'responsive-{dest.lower()}-{tag}'
                        attempt(key,lambda dest=dest,key=key:(nav(dest),shot(key)))
                    def add_dialog():
                        nav('All downloads'); nav('Add URL')
                        try:
                            pick(w,'Close Add links',('Button',),True,8)
                            shot(f'responsive-add-{tag}')
                            if (width,height)==(1440,900):shot('03-add-url')
                        finally:
                            try:click(w,'Close Add links',('Button',),True,3)
                            except AssertionError:send_keys('{ESC}')
                    attempt('add-'+tag,add_dialog)

                width,height = min(1440,size[0]-12),min(900,size[1]-12)
                resize(width,height)
                def download_destination(dest,key):
                    nav(dest)
                    if dest == 'Completed':
                        # The fixture contains 13 archive parts, only five completed.
                        # Read the actual native accessibility tree before its capture.
                        def package_truth():
                            texts = ' '.join(c.window_text() for c in w.descendants() if c.is_visible())
                            return ('5 of 13 parts shown' in texts and '5 completed overall' in texts)
                        wait(package_truth, 'Filtered archive must disclose visible subset and overall completion', 8)
                    shot(key)
                for dest,key in (('Completed','01-completed-transfers'),('Failed','01-failed-transfer'),
                                 ('All downloads','01-downloads-classic'),('Updates','06-updates'),('Queues','05-queues')):
                    attempt(key, lambda dest=dest,key=key:download_destination(dest,key))

                def active():
                    nav('All downloads')
                    entry=pick(w,'Search downloads',('Edit',),True,6)
                    for name in ('Windows Workstation Recovery.iso','Studio Render Sources.rar'):
                        entry.click_input();send_keys('^a')
                        clipboard(w,name);send_keys('^v')
                        click(w,'Resume '+name,('Button',),False,12)
                    entry.click_input();send_keys('^a{BACKSPACE}')
                    wait(lambda:all(any(n==f'/premium-live/{p}' and write for n,_,_,write in requests)
                          for p in ('workstation','render')),'Both transfers must reach real loopback socket',15)
                    time.sleep(2.5)
                    shot('01-live-transfer')
                attempt('active-fixture',active)

                def group():
                    nav('All downloads')
                    find=pick(w,'Search downloads',('Edit',),True,5)
                    find.click_input();send_keys('^a')
                    clipboard(w,ARCHIVE);send_keys('^v')
                    try:
                        member=pick(w,'Select '+ARCHIVE+'.part01.rar',('DataItem',),True,2)
                    except AssertionError:
                        nav(ARCHIVE)
                        member=pick(w,'Select '+ARCHIVE+'.part01.rar',('DataItem',),True,8)
                    member.click_input(coords=(110,max(4,member.rectangle().height()//2)))
                    pick(w,'Close details',('Button',),True,6)
                    try:
                        shot('02-expanded-package-and-details')
                        for label in ('Details','Advanced','Parts'):
                            nav(label)
                            shot('02-details-'+label.lower())
                    finally:
                        nav('Close details')
                        find.click_input();send_keys('^a{BACKSPACE}')
                def record(name, scene):
                    r=w.rectangle()
                    with record_region(out/(name+'.mp4'),(r.left,r.top,r.width(),r.height())):
                        scene()
                attempt('expanded-archive', lambda:record('motion-expand-and-details',group))

                def browser_import(mode):
                    inbox=cfg/'browser-inbox'
                    inbox.mkdir(exist_ok=True)
                    simple=[origin+'/sample.zip',origin+'/logo.png',origin+'/notes.pdf']
                    archive=[origin+'/course-assets.part%02d.rar'%i for i in range(1,14)]
                    chosen={'single':simple,'multipart':archive,'mixed-partial':simple+archive,
                            'compact-dropdown':simple+archive,
                            '200':archive+[origin+'/sample-%03d.zip'%i for i in range(1,188)]}[mode]
                    scratch=inbox/'.write'
                    scratch.write_text(json.dumps({'links':chosen,'created':datetime.now(timezone.utc).isoformat()}),encoding='utf-8')
                    scratch.replace(inbox/'review.json')
                    native='You Want Download - Review browser downloads'
                    view=wait(lambda:next((x for x in desk.windows(title=native) if x.is_visible()),None),
                              'Independent native import did not open',20)
                    try:
                        if mode=='compact-dropdown':
                            rect=w.rectangle()
                            if not user32.SetWindowPos(ctypes.c_void_p(view.handle),0,rect.left+20,rect.top+16,580,450,0x04):
                                raise ctypes.WinError()
                            time.sleep(.45)
                            click(view,'Select all visible',('CheckBox',),True,8)
                            pick(view,f'Start {len(chosen)} downloads',('Button',),True,8)
                            shot('04-native-browser-import-compact',window=view)
                            click(view,'Import settings',('Button',),False,8)
                            click(view,'Add to queue',('CheckBox',),True,8)
                            picker=pick(view,'Queue',('ComboBox',),True,8)
                            picker.click_input()
                            pick(view,'Desktop imports',('ListItem','Text','MenuItem','DataItem','TreeItem','Button'),True,8)
                            shot('04-native-browser-import-compact-dropdown',park=False,window=view)
                            send_keys('{ESC}')
                            return
                        if mode=='200':
                            click(view,'Select all visible',('CheckBox',),True,10)
                            wait(lambda:any('200 selected' in x.window_text() for x in view.descendants(control_type='Text')),
                                 '200 distinct links did not become selected',12)
                        elif mode=='mixed-partial':
                            click(view,'course-assets.part01.rar',('CheckBox',),True,10)
                            assert pick(view,'course-assets.rar',('CheckBox',),True,10).get_toggle_state()==2
                        else:
                            pick(view,'sample.zip' if mode=='single' else 'course-assets.rar',('CheckBox','Text','DataItem'),True,10)
                        shot('04-native-browser-import'+('' if mode=='single' else '-'+mode),window=view)
                    finally:
                        view.close()
                        wait(lambda:not any(x.is_visible() for x in desk.windows(title=native)),'Native import did not close',8)
                for mode in ('single','multipart','mixed-partial','200','compact-dropdown'):
                    attempt('browser-import-'+mode,lambda mode=mode:browser_import(mode))

                def file_dropdown():
                    resize(800,560)
                    nav('All downloads')
                    nav('Filter and sort')
                    try:
                        # All three groups are directly actionable in one panel.
                        bounds=w.rectangle()
                        for label in ('All types','Documents','Default','Name'):
                            control=pick(w,label,('Button',),True,6)
                            box=control.rectangle()
                            assert bounds.left<=box.left<box.right<=bounds.right, (label,box)
                            assert bounds.top<=box.top<box.bottom<=bounds.bottom, (label,box)
                        shot('premium-file-type-dropdown-800x560',park=False)
                        click(w,'Documents',('Button',),True,6)
                        # Applying a type does not close the panel or open a nested menu.
                        click(w,'All types',('Button',),True,6)
                    finally:
                        send_keys('{ESC}')
                attempt('long-filename-file-type-dropdown-800x560',lambda:record('motion-open-dropdown',file_dropdown))


                for section in sections:
                    def end_settings(section=section):
                        resize(800,560)
                        choose_settings(section)
                        r=w.rectangle()
                        for _ in range(2):
                            mouse.scroll(coords=(r.right-72,r.bottom-156),wheel_dist=-10)
                            time.sleep(.2)
                        shot(f'premium-settings-{section.lower()}-at-end-800x560')
                    attempt(f'compact-settings-bottom-{section.lower()}',end_settings)
                resize(width,height)
                for label,key in (('Cinema','cinema'),('Matrix','matrix'),('Light','light'),('Pink','pink'),
                                  ('Pure Black','pure-black'),('Classic','classic')):
                    def palette(label=label,key=key):
                        nonlocal theme
                        choose_settings('Appearance')
                        choice=pick(w,label,('RadioButton',),True,8)
                        choice.click_input()
                        # A checked real preview radio verifies which theme is
                        # currently painted; this does not assert persistence.
                        def selected():
                            try:
                                return choice.iface_selection_item.CurrentIsSelected
                            except Exception:
                                return choice.iface_toggle.CurrentToggleState == 1
                        wait(selected,'Theme preview was not selected',4)
                        theme=key
                        shot('theme-'+key)
                    attempt('theme-'+key, lambda palette=palette,key=key:
                            record('motion-settings-theme',palette) if key=='light' else palette())

                def locale():
                    nonlocal language
                    choose_settings('General')
                    click(w,'App language',('ComboBox',),True,6)
                    click(w,'العربية',('ListItem','Text'),True,6)
                    pick(w,'كل التنزيلات',('Button',),True,12)
                    click(w,'كل التنزيلات',('Button',),True,8)
                    language='ar'
                    shot('rtl-arabic')
                    click(w,'الإعدادات',('Button',),True,8)
                    click(w,'عام',('TabItem','Button'),True,6)
                    click(w,'لغة التطبيق',('ComboBox',),True,6)
                    click(w,'فارسی',('ListItem','Text'),True,6)
                    pick(w,'همهٔ دانلودها',('Button',),True,12)
                    click(w,'همهٔ دانلودها',('Button',),True,8)
                    language='fa'
                    shot('rtl-persian')
                attempt('rtl',locale)
            finally:
                subprocess.run(['taskkill','/PID',str(proc.pid),'/T','/F'], capture_output=True, check=False)
                server.shutdown()
                serving.join(timeout=5)
    finally:
        if hide:
            user32.ShowWindow(taskbar,5)
        if original_mode:
            win32api.ChangeDisplaySettings(original_mode,0)
        manifest.flush()
        report['images'] = [x['file'] for x in manifest.entries.values()]
        report['recordings'] = [x.name for x in sorted(out.glob('*.mp4'))]
        report['dpi'] = next((x.get('window_dpi') for x in manifest.entries.values()),None)
        write_json(out/'run-notes.json',report)
    if not manifest.entries:
        raise AssertionError('No verified Windows images captured')


if __name__ == '__main__':
    if os.name=='nt' and os.environ.get('GITHUB_ACTIONS')=='true':
        parser=argparse.ArgumentParser(description=__doc__)
        parser.add_argument('exe',type=lambda x:Path(x).resolve(strict=True))
        parser.add_argument('--out',required=True,type=lambda x:Path(x).resolve())
        args=parser.parse_args()
        run(args.exe,args.out)
    else:
        raise RuntimeError('Use only a disposable Windows GitHub runner')
