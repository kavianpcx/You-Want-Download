"""QA only: inspect both compact Queue tabs with the exact native Owner portable."""
import argparse
import ctypes
from contextlib import nullcontext
from ctypes import wintypes
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

from pywinauto import Desktop
import win32api
import win32con
from windows_design_v2_qa import pick, wait, screen_mode
from windows_portable_capture import NativeManifest, record_region

QUEUE='Weekly archive'
QID='compact-files-proof'
FILES=[
    ('Distribution build.zip', 24), ('Media resources.7z', 11),
    ('Reference notes.pdf', 4), ('Daily exports.zip', 8),
    ('Test renders.mov', 48), ('Update checklist.txt', 1),
]
SIZES=[(800,560),(1024,690)]
user32=ctypes.windll.user32


def rect_box(box):
    return [box.left,box.top,box.right,box.bottom]


def install_fixture(profile):
    downloads=profile/'Downloads';downloads.mkdir()
    cfg=profile/'Roaming'/'YouWantDownload';cfg.mkdir(parents=True)
    (cfg/'interface-design').write_text('v2\n')
    (cfg/'startup-choice-v1').write_text('dismissed\n')
    now=datetime.now(timezone.utc)
    next_at=(now+timedelta(days=2)).replace(hour=8,minute=30,second=0,microsecond=0)
    names=[name for name,_ in FILES]
    # Held real persisted records: no transfer is started, no remote server needed.
    state=dict(items=[
        dict(id=f'compact-proof-{i}',fileName=name,url=f'http://127.0.0.1:1/qa-held-{i}',directory=str(downloads),
             target=str(downloads/name),status='paused',queueHeld=True,queueId=QID,queuePosition=i,
             total=mib*(2**20),downloaded=0,createdAt=now.isoformat()) for i,(name,mib) in enumerate(FILES,1)
    ], settings=dict(concurrency=2,segments=1,downloadDirectory=str(downloads),autoPaste=False),
    queues=[dict(id=QID,name=QUEUE,concurrency=2,weeklySchedule=dict(
        localTime='08:30',endLocalTime='14:00',weekdays=[int(next_at.strftime('%w'))],timeZone='UTC',nextAt=next_at.isoformat()
    ))])
    (cfg/'downloads.json').write_text(json.dumps(state),encoding='utf-8')
    return cfg,names


def verify(exe,out,commit):
    out.mkdir(parents=True,exist_ok=True)
    manifest=NativeManifest(out/'CAPTURE-MANIFEST.json',exe) if exe.with_name('COMMIT.txt').exists() else None
    original_mode=screen_mode()
    report={'candidate':commit,'exe_sha256':sha256(exe.read_bytes()).hexdigest(),
      'method':'Exact clean Owner portable; Win32 native window bounds, UI Automation and actual window captures',
      'limits':['No download started; records were held in disposable state','DPI measured, not varied',
        'Outer screenshot dimensions and measured Win32 client dimensions are both reported'],
      'scenes':[],'failures':{}}
    with tempfile.TemporaryDirectory(prefix='ywd-compact-queue-',ignore_cleanup_errors=True) as scratch:
        profile=Path(scratch)
        cfg,names=install_fixture(profile)
        env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(profile/'Local'),
                 USERPROFILE=str(profile),WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'))
        proc=subprocess.Popen([str(exe)],cwd=profile,env=env,creationflags=subprocess.CREATE_NO_WINDOW,
                              stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
        try:
            desk=Desktop(backend='uia')
            w=wait(lambda:next((x for x in desk.windows(title='You Want Download') if x.is_visible() and
                          x.element_info.process_id==proc.pid),None),'Native app window absent',35)
            pick(w,'Search or paste a link',('Button',),True,25)
            work=wintypes.RECT()
            if not user32.SystemParametersInfoW(0x0030,0,ctypes.byref(work),0):
                raise ctypes.WinError()
            report['host_work_area_px']=rect_box(work)
            report['host_screen_px']=[win32api.GetSystemMetrics(0),win32api.GetSystemMetrics(1)]
            hwnd=ctypes.c_void_p(w.handle)
            report['host_window_dpi']=user32.GetDpiForWindow(hwnd)
            for width,height in SIZES:
                size=f'{width}x{height}'
                if width>work.right-work.left or height>work.bottom-work.top:
                    report['limits'].append(f'{size}: not executed because hosted work area is smaller')
                    continue
                try:
                    if not user32.SetWindowPos(hwnd,0,work.left,work.top,width,height,0x04):
                        raise ctypes.WinError()
                    time.sleep(.5)
                    outer=w.rectangle();client=wintypes.RECT()
                    if not user32.GetClientRect(hwnd,ctypes.byref(client)):
                        raise ctypes.WinError()
                    assert abs(outer.width()-width)<=2 and abs(outer.height()-height)<=2, rect_box(outer)
                    w.set_focus()
                    pick(w,'Queues',('Button',),False,12).click_input()
                    pick(w,'Open queue: '+QUEUE,('Button',),True,8).click_input()
                    pick(w,'Select queue',('ComboBox','Button'),False,8)
                    def tab(name,mode):
                        pick(w,name,('TabItem','Button'),False,8).click_input()
                        # Wait for the accessibility tree, then save actual native window pixels.
                        info={'tab':mode,'requested_px':[width,height],
                              'outer_px':[outer.width(),outer.height()],'client_px':[client.right,client.bottom]}
                        if mode=='files':
                            table=pick(w,'Downloads in selected queue',('DataGrid','Table'),False,8)
                            visible=[]
                            bounds=table.rectangle()
                            # UIA may retain off-screen content. Require each counted row
                            # to fit in the scroll region and above the app status bar.
                            region=pick(w,'Queue file list',('Group','Pane','Custom'),False,8)
                            clip=region.rectangle()
                            assert clip.height()>=100, rect_box(clip)
                            for filename in names:
                                entries=[x for x in table.descendants() if x.element_info.control_type=='DataItem' and x.window_text().startswith(filename+' ') and x.is_visible()]
                                for entry in entries:
                                    cell=entry.rectangle()
                                    if (cell.width()>0 and cell.height()>0 and cell.top>=max(clip.top,bounds.top,outer.top)
                                            and cell.bottom<=min(clip.bottom,outer.bottom-24)):
                                        visible.append(dict(name=filename,screen_rect=rect_box(cell)))
                                        break
                            assert len(visible)>=4, ('Fewer than four fully visible queue rows',visual_dump(w),visible)
                            info['unscrolled_visible_rows']=visible
                            info['scroll_clip_px']=rect_box(clip)
                        else:
                            pick(w,'Repeat on selected days',('RadioButton',),True,8)
                            pick(w,'Start downloads at',('CheckBox','Button'),True,8)
                            pick(w,'Stop downloads at',('CheckBox','Button'),True,8)
                        path=out/f'queue-{mode}-{size}.png'
                        w.capture_as_image().save(path)
                        if manifest:manifest.add_window(path,w,'scheduled queue '+mode,'classic','en')
                        report['scenes'].append(info)
                    movie=out/'motion-queue-schedules.mp4'
                    compact=(width,height)==SIZES[0]
                    region=(outer.left,outer.top,outer.width(),outer.height())
                    with (record_region(movie,region) if compact else nullcontext()):
                        tab('Files in the queue','files')
                        if compact: time.sleep(.8)
                        tab('Schedule','schedule')
                        if compact:
                            time.sleep(1.15)
                            pick(w,'Files in the queue',('TabItem','Button'),False,8).click_input()
                            pick(w,'Downloads in selected queue',('DataGrid','Table'),False,8)
                            time.sleep(.75)
                    if compact:
                        if movie.is_file():
                            report['recording']=dict(file=movie.name,sha256=sha256(movie.read_bytes()).hexdigest(),
                                client_px=[client.right,client.bottom],window_dpi=report['host_window_dpi'],
                                actions=['Files in the queue','Open enabled weekly Schedule','Return to Files in the queue'])
                        else:
                            report['limits'].append('Native FFmpeg recording unavailable or failed; still captures are independent')

                except Exception as error:
                    report['failures'][size]={'error':str(error),'controls':visual_dump(w)}
                    w.capture_as_image().save(out/f'failure-{size}.png')
        finally:
            subprocess.run(['taskkill','/pid',str(proc.pid),'/t','/f'],capture_output=True,check=False)
            if original_mode:win32api.ChangeDisplaySettings(original_mode,0)
            (out/'compact-queue.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
    assert not report['failures'] and len(report['scenes'])==4, report


def visual_dump(w):
    return [(x.element_info.control_type,x.window_text()) for x in w.descendants() if x.is_visible()][:140]


if __name__=='__main__':
    if os.name!='nt' or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted':
        raise RuntimeError('Run only on disposable hosted Windows CI')
    parser=argparse.ArgumentParser()
    parser.add_argument('exe',type=lambda x:Path(x).resolve(strict=True))
    parser.add_argument('--out',required=True,type=lambda x:Path(x).resolve())
    parser.add_argument('--commit',required=True,help='Exact product commit from portable COMMIT.txt')
    parser.add_argument('--sha256',required=True,help='Exact portable SHA-256 from the pinned artifact')
    args=parser.parse_args()
    if sha256(args.exe.read_bytes()).hexdigest()!=args.sha256.lower():
        raise RuntimeError('Unexpected portable SHA-256')
    verify(args.exe,args.out,args.commit)
