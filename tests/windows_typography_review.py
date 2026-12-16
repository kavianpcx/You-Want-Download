"""QA-only screenshots of an exact versioned Windows portable artifact.

Run on a disposable Windows Actions runner:
  python tests/windows_rc_doc_screens.py PATH/You-Want-Download-X.Y.Z-Portable.exe --out qa-rc-docs
Needs pywinauto, Pillow, and psutil. No QA bindings, JS injection, update fixture,
external downloads, OS display mode changes, or publication. The output is review
evidence; do not use it as update-install or installed-extension proof.
"""
import argparse
import ctypes
from datetime import datetime, timezone
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

import psutil
from pywinauto import Desktop, mouse
from windows_design_v2_qa import pick, wait


APP_TITLE = 'You Want Download'
REVIEW_TITLE = 'You Want Download - Review browser downloads'
PACKAGE = 'Workstation recovery media'
QUEUE = 'Workstation setup'


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def seed(profile):
    cfg = profile/'Roaming'/'YouWantDownload'
    cfg.mkdir(parents=True)
    (cfg/'startup-choice-v1').write_text('dismissed\n', encoding='utf-8')
    sink = profile/'Downloads'
    sink.mkdir()
    entries = []

    def item(name, status, size, **extra):
        dst = sink/name
        if status == 'completed':
            with dst.open('wb') as stream:
                stream.truncate(size)
        entries.append(dict(id=f'doc-{len(entries):02}', fileName=name,
                            url=f'https://downloads.example.com/{name.replace(" ", "%20")}',
                            directory=str(sink), target=str(dst), status=status, total=size,
                            downloaded=size if status == 'completed' else 0,
                            createdAt='2026-01-01T10:00:00Z', **extra))

    for i in range(1,14):
        item(f'{PACKAGE}.part{i:02}.rar', 'completed' if i < 10 else 'paused', (17+i)*2**20)
    item('Workshop notes.pdf', 'completed', 200*1024)
    item('Product training.mp4', 'paused', 24*2**20)
    item('Reference guide.pdf', 'error', 480*1024, error='HTTP 404')
    for i, (name, qid) in enumerate((('Workstation toolkit.zip','setup'),
                                     ('Training resources.zip','training'),
                                     ('Media assets.zip','media'))):
        item(name, 'held', (9+i)*2**20, queueId=qid, queuePosition=1, queueHeld=True)
    state = dict(items=entries, queues=[
        dict(id='setup', name=QUEUE, concurrency=2),
        dict(id='training', name='Training resources', concurrency=2),
        dict(id='media', name='Media production', concurrency=2)],
        settings=dict(concurrency=3,segments=1,downloadDirectory=str(sink), networkMode='system',
                      interfaces=[],retries=2,autoPaste=False))
    (cfg/'downloads.json').write_text(json.dumps(state),encoding='utf-8')
    return cfg


def native_window(desktop, title, permitted_pids, seconds=30):
    def locate():
        pids = permitted_pids()
        return next((w for w in desktop.windows(title=title)
                     if w.is_visible() and w.element_info.process_id in pids), None)
    return wait(locate, f'No exact-artifact window: {title}', seconds)


def click_button(window, name):
    kinds=('Button','TabItem','MenuItem')
    button = pick(window, name, kinds, True, 12)
    try:
        # UI Automation invocation is independent of pointer activation.
        invoke = button.iface_invoke
    except Exception:
        button.click_input()
    else:
        invoke.Invoke()


def resize(window, requested_width, requested_height):
    user32 = ctypes.windll.user32
    # Keep the entire client on the disposable runner's primary screen.
    available_width, available_height = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    w, h = min(requested_width,available_width), min(requested_height,available_height)
    x, y = (available_width-w)//2, (available_height-h)//2
    if not user32.SetWindowPos(ctypes.c_void_p(window.handle),0,x,y,w,h,0x04):
        raise ctypes.WinError()
    wait(lambda: window.rectangle().width() >= w-2 and window.rectangle().height() >= h-2,
         'window did not reach requested/fitted size', 5)
    return [w,h]


def capture(window, out, stem, summary, why, requested=None):
    if not window.is_visible():
        raise AssertionError(f'not visible: {stem}')
    window.set_focus()
    user32=ctypes.windll.user32
    user32.GetForegroundWindow.restype=ctypes.c_void_p
    wait(lambda:user32.GetForegroundWindow()==window.handle, 'capture target not foreground',5)
    rect=window.rectangle()
    mouse.move(coords=(max(0,rect.right-2),max(0,rect.bottom-2)))
    time.sleep(.45)
    shot=window.capture_as_image()
    if not shot or shot.width < 300 or shot.height < 220 or len(shot.getcolors(maxcolors=64) or ()) == 1:
        raise AssertionError(f'empty or implausibly small screenshot: {stem}')
    path=out/(stem+'.png')
    shot.save(path)
    hash_pixels=sha256(shot.tobytes()).hexdigest()
    if any(v['pixel_sha256']==hash_pixels for v in summary['captures'].values()):
        path.unlink()
        raise AssertionError(f'identical capture of a different view: {stem}')
    rects=[]
    for e in window.descendants():
        try:
            label=e.window_text()
            if not label or not e.is_visible(): continue
            b=e.rectangle()
            if b.width()<=0 or b.height()<=0: continue
            rects.append({'name':label,'role':e.element_info.control_type,
                          'bounds':[b.left-rect.left,b.top-rect.top,b.right-rect.left,b.bottom-rect.top]})
        except Exception:
            continue
    (out/(stem+'.uia.json')).write_text(json.dumps(rects,indent=2,ensure_ascii=False),encoding='utf-8')
    summary['captures'][stem]=dict(file=path.name, size=[shot.width,shot.height],
                                  fitted_window_size=requested, sha256=digest(path),
                                  pixel_sha256=hash_pixels, verified_view=why)
    print(f'CAPTURE {stem}: {shot.width}×{shot.height}',flush=True)


def run(exe, out, summary):
    desktop = Desktop(backend='uia')
    with tempfile.TemporaryDirectory(prefix='ywd-doc-proof-',ignore_cleanup_errors=True) as temp:
        profile=Path(temp)
        cfg=seed(profile)
        local=profile/'Local'
        local.mkdir()
        env=dict(os.environ, APPDATA=str(cfg.parent), LOCALAPPDATA=str(local), USERPROFILE=str(profile),
                 WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'))
        for key in list(env):
            if key.startswith(('YWD_QA_','YWD_RC_UPDATER_')):
                env.pop(key)
        processes=[]
        def launch():
            item=subprocess.Popen([str(exe)],cwd=profile,env=env)
            processes.append(item)
            return item.pid
        def exact_processes():
            found=set()
            for item in psutil.process_iter(['pid','exe']):
                path=item.info['exe']
                if path and os.path.normcase(path)==os.path.normcase(str(exe)):
                    found.add(item.pid)
            return found
        if exact_processes():
            raise AssertionError('Refusing to use/close a preexisting process from this artifact')
        try:
            old=launch()
            window=native_window(desktop,APP_TITLE,lambda:{old},45)
            fitted=resize(window,1440,900)
            pick(window,'Tasks',('MenuItem','Button','Text','Group'),True,20)
            pick(window,'Add URL',('Button',),True,20)
            capture(window,out,'01-original',summary,'Original Tasks menu and Add URL in a fresh profile',fitted)
            click_button(window,'Settings')
            click_button(window,'Appearance')
            pick(window,'Version 2',('Button','RadioButton'),True,15)
            capture(window,out,'02-original-appearance',summary,'Original Appearance before preview; Original is the default',fitted)
            click_button(window,'Version 2')
            pick(window,'Apply and restart',('Button',),True,15)
            capture(window,out,'03-original-restart',summary,'Explicit selection followed by apply/restart confirmation',fitted)
            click_button(window,'Apply and restart')
            window=native_window(desktop,APP_TITLE,lambda:exact_processes()-{old},45)
            wait(lambda:(cfg/'interface-design').read_text(encoding='utf-8').strip()=='v2',
                 'V2 preference not persisted by actual restart workflow',12)
            fitted=resize(window,1440,900)
            pick(window,'Search or paste a link',('Button','Edit','Text','Group'),True,20)
            pick(window,PACKAGE,('DataItem','Text','Button','CheckBox'),True,20)
            capture(window,out,'04-v2-downloads',summary,'V2 title search, loaded archive group, and persisted restart preference',fitted)
            click_button(window,'Settings')
            click_button(window,'Appearance')
            pick(window,'Back to Original design',('Button',),True,15)
            capture(window,out,'05-v2-appearance',summary,'Appearance with Back to Original design',fitted)
            for slug, label, expected in (
                ('general','General','Start with Windows'),
                ('downloads','Downloads','Simultaneous downloads'),
                ('files','Files','Default download folder'),
                ('network','Network','HTTP / HTTPS / SOCKS5 proxy'),
            ):
                click_button(window,label)
                pick(window,expected,('Text','Group','CheckBox','Button'),False,15)
                capture(window,out,'settings-'+slug,summary,'Native V2 Settings: '+label,fitted)
            click_button(window,'Queues')
            pick(window,'New queue',('Button',),True,15)
            pick(window,QUEUE,('Text','Group','Button','TabItem'),True,15)
            capture(window,out,'06-v2-queues',summary,'Queue workspace with seeded held-file queue',fitted)
            click_button(window,'Updates')
            pick(window,'Check for updates',('Button',),True,20)
            capture(window,out,'07-v2-updates',summary,'Real Updates interface; no update action or response injection',fitted)
            inbox=cfg/'browser-inbox'
            inbox.mkdir(exist_ok=True)
            data={'links':[f'https://downloads.example.com/course-assets.part{i:02}.rar' for i in range(1,14)],
                  'created':datetime.now(timezone.utc).isoformat()}
            pending=inbox/'.write'
            pending.write_text(json.dumps(data),encoding='utf-8')
            pending.replace(inbox/'review.json')
            review=native_window(desktop,REVIEW_TITLE,exact_processes,30)
            pick(review,'course-assets.part01.rar',('CheckBox','Button','Text','DataItem'),True,20)
            member=pick(review,'course-assets.part01.rar',('CheckBox',),True,10)
            member.click_input()
            group=pick(review,'course-assets.rar',('CheckBox',),True,10)
            wait(lambda:group.get_toggle_state()==2,'native multipart group did not reach partial selection',8)
            capture(review,out,'08-native-import',summary,'Independent native Import window, 13 linked parts and indeterminate group; submitted via isolated inbox, not extension')
            click_button(review,'Cancel')
        finally:
            # Close only exact artifact processes created by this isolated test.
            for pid in exact_processes():
                try: psutil.Process(pid).kill()
                except psutil.NoSuchProcess: pass
            for process in processes:
                try: process.wait(timeout=8)
                except subprocess.TimeoutExpired: pass


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('exe',type=Path)
    parser.add_argument('--out',type=Path,default=Path('qa-rc-docs'))
    args=parser.parse_args()
    if os.name!='nt' or os.environ.get('GITHUB_ACTIONS')!='true':
        parser.error('requires disposable Windows GitHub Actions runner')
    exe=args.exe.resolve(strict=True)
    m=re.fullmatch(r'You-Want-Download-(\d+\.\d+\.\d+)-Portable\.exe',exe.name,re.I)
    if not m: parser.error('pass the exact versioned portable exe, not an instrumented QA build')
    out=args.out.resolve()
    out.mkdir(parents=True,exist_ok=True)
    if (out/'run-notes.json').exists() or any(out.glob('*.png')):
        parser.error('use an empty evidence directory to avoid mixing captures')
    summary=dict(package=exe.name, version_from_filename=m[1], executable_sha256=digest(exe),
                 requested_main_size=[1440,900],captures={},scope=[
                 'Exact portable application; no script or native QA injected into executable',
                 'Controlled isolated seeded history; reserved example.com URLs not downloaded by test',
                 'Native inbox handoff only; separate installed-browser acceptance proves extension',
                 'No updater fixture, update install claim, screen recording or publication'])
    try:
        run(exe,out,summary)
    except Exception as exc:
        summary['failure']=str(exc)
        raise
    finally:
        (out/'run-notes.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')


if __name__=='__main__':
    main()
