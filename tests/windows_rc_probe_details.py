"""Measure rendered CSS in isolated diagnostic Wails builds and Windows work area."""
import argparse,ctypes as C,json,os,subprocess,tempfile,time
from pathlib import Path
from ctypes import wintypes as W
from hashlib import sha256
import win32api,win32con
from pywinauto import Desktop
from PIL import ImageGrab
from windows_typography_review import seed,native_window,click_button
from windows_design_v2_qa import wait,pick

U=C.WinDLL('user32',use_last_error=True)
D=C.WinDLL('dwmapi',use_last_error=True)
D.DwmGetWindowAttribute.argtypes=[W.HWND,W.DWORD,C.c_void_p,W.DWORD]
U.ShowWindow.argtypes=[W.HWND,C.c_int]
U.GetDpiForWindow.argtypes=[W.HWND]
U.GetDpiForWindow.restype=W.UINT
U.IsZoomed.argtypes=[W.HWND];U.IsZoomed.restype=W.BOOL
REQUESTS=[(1024,768),(1280,800),(1440,900),(1920,1080)]

def rect(a):return [a.left,a.top,a.right,a.bottom]
def metrics(win,requested,outcome,actual):
    work,outer,client,frame=W.RECT(),W.RECT(),W.RECT(),W.RECT()
    if not U.SystemParametersInfoW(0x0030,0,C.byref(work),0):raise C.WinError()
    U.GetWindowRect(win.handle,C.byref(outer));U.GetClientRect(win.handle,C.byref(client))
    if D.DwmGetWindowAttribute(win.handle,9,C.byref(frame),C.sizeof(frame)):frame=outer
    dpi=U.GetDpiForWindow(win.handle)
    return dict(displayModeRequested=requested,displayModeActual=actual,changeDisplayStatus=outcome,
                work=rect(work),outer=rect(outer),frame=rect(frame),client=rect(client),dpi=dpi,
                scalePercent=round(100*dpi/96) if dpi else None,isMaximized=bool(U.IsZoomed(win.handle)))

def current():
    d=win32api.EnumDisplaySettings(None,win32con.ENUM_CURRENT_SETTINGS)
    return (d.PelsWidth,d.PelsHeight),d

def switch(target):
    dims,_=current()
    if dims==target:return 'already-active',dims
    i=0
    while True:
        try:d=win32api.EnumDisplaySettings(None,i)
        except Exception:return 'unavailable',current()[0]
        if (d.PelsWidth,d.PelsHeight)==target and d.BitsPerPel==32:
            code=win32api.ChangeDisplaySettings(d,0)
            time.sleep(.6)
            return code,current()[0]
        i+=1

def snapshot(out,name,win,requested,mode,result,actual,root,expected_stage):
    m=metrics(win,requested,result,actual)
    def fresh():
        try:
            source=root/'latest-webview.json'
            x=json.loads(source.read_text())
            w,h=m['client'][2],m['client'][3]
            if x['mode']==mode and x['stage']==expected_stage and abs(x['inner'][0]*x['devicePixelRatio']-w)<=2 and abs(x['inner'][1]*x['devicePixelRatio']-h)<=2:
                return x
        except (ValueError,OSError,KeyError):pass
    try:web=wait(fresh,'No matching native renderer observation for '+name,12)
    except AssertionError as e:
        try:web=json.loads((root/'latest-webview.json').read_text());web['measurementNote']=str(e)
        except (ValueError,OSError):web={'measurementNote':str(e)}
    work,frame=m['work'],m['frame']
    area=(max(work[0],frame[0]),max(work[1],frame[1]),min(work[2],frame[2]),min(work[3],frame[3]))
    assert area[0]<area[2] and area[1]<area[3]
    ImageGrab.grab(area,all_screens=True).save(out/(name+'.png'))
    (out/(name+'.json')).write_text(json.dumps({'nativeWindow':m,'webview':web},ensure_ascii=False,indent=2),encoding='utf-8')

def run(exe,out,label,mode):
    with tempfile.TemporaryDirectory(prefix='ywd-workarea-probe-',ignore_cleanup_errors=True) as tmp:
        home=Path(tmp);cfg=seed(home);data=home/'probe'
        data.mkdir()
        if mode=='v2':(cfg/'interface-design').write_text('v2\n')
        env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(home/'Local'),USERPROFILE=str(home),
                WEBVIEW2_USER_DATA_FOLDER=str(home/'WebView2'),YWD_INDEPENDENT_VISUAL_DIR=str(data))
        env.pop('YWD_QA_SCENARIO',None)
        proc=subprocess.Popen([str(exe)],cwd=home,env=env)
        _,prior_mode=current()
        try:
            win=native_window(Desktop(backend='uia'),'You Want Download',lambda:{proc.pid},50)
            options=REQUESTS if mode=='v2' else REQUESTS[:1]
            for w,h in options:
                outcome,actual=switch((w,h))
                U.ShowWindow(win.handle,9);U.ShowWindow(win.handle,3)
                time.sleep(.8)
                if outcome=='unavailable' or actual!=(w,h):
                    (out/f'{label}-{mode}-{w}x{h}-unavailable.json').write_text(json.dumps(dict(requested=[w,h],actual=actual,result=outcome),indent=2))
                    if (w,h)!=REQUESTS[0]:continue
                prefix=f'{label}-{mode}-{actual[0]}x{actual[1]}'
                click_button(win,'All downloads')
                snapshot(out,prefix+'-downloads',win,(w,h),mode,outcome,actual,data,'downloads-screen')
                if mode=='v2':
                    if (w,h) in ((1024,768),(1440,900)):
                        # Expand the exact seeded multipart package, then select an actual row.
                        click_button(win,'Workstation recovery media')
                        part=pick(win,'Select Workstation recovery media.part01.rar',('DataItem',),True,12)
                        part.click_input()
                        pick(win,'Copy link',('Button',),True,12)
                        snapshot(out,prefix+'-details',win,(w,h),mode,outcome,actual,data,'downloads-screen')
                        try:click_button(win,'Close details')
                        except AssertionError:pass
                        click_button(win,'Workstation recovery media')
                    click_button(win,'Queues')
                    snapshot(out,prefix+'-queues',win,(w,h),mode,outcome,actual,data,'queues-dialog')
                click_button(win,'Settings')
                snapshot(out,prefix+'-settings',win,(w,h),mode,outcome,actual,data,'settings-screen')
                click_button(win,'Appearance')
                time.sleep(1.7)
                snapshot(out,prefix+'-appearance',win,(w,h),mode,outcome,actual,data,'settings-screen')
        finally:
            subprocess.run(['taskkill','/pid',str(proc.pid),'/t','/f'],capture_output=True,check=False)
            try:win32api.ChangeDisplaySettings(prior_mode,0)
            except Exception:pass

def main():
    if os.name!='nt' or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted':
        raise RuntimeError('Run only on disposable hosted Windows CI')
    p=argparse.ArgumentParser()
    p.add_argument('exe',type=lambda x:Path(x).resolve(strict=True))
    p.add_argument('--label',choices=('before','after'),required=True)
    p.add_argument('--source-sha',required=True)
    p.add_argument('--out',type=Path,required=True)
    args=p.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    (args.out/(args.label+'-probe-build.json')).write_text(json.dumps(dict(
        source=args.source_sha,sha256=sha256(args.exe.read_bytes()).hexdigest(),diagnosticBridge=True,
        publishedArtifact=False,
        note='Same Wails/WebView2 rendering path and assets, temporary QA-only observer. GN physical Windows display mode requests are reported separately from client work area.'),indent=2))
    for mode in ('original','v2'):run(args.exe,args.out,args.label,mode)
    all_obs=[json.loads(x.read_text(encoding='utf-8')) for x in args.out.glob(f'{args.label}-*-downloads.json')]
    assert all(any(e.get('webview',{}).get('mode')==m and e['webview'].get('roles') for e in all_obs) for m in ['original','v2']), 'Actual WebView computed styles not observed'
if __name__=='__main__':main()
