"""Packaged Windows title-bar pixels and review branding, independent of browser mockups."""
from datetime import datetime,timezone
from hashlib import file_digest
import argparse,ctypes as C,json,os,subprocess,tempfile,time
from pathlib import Path
from ctypes import wintypes as W
from PIL import ImageGrab
from pywinauto import Desktop
import psutil
from windows_typography_review import seed,native_window,click_button
from windows_design_v2_qa import pick,wait

U=C.WinDLL('user32',use_last_error=True)
U.GetDpiForWindow.argtypes=[W.HWND]; U.GetDpiForWindow.restype=W.UINT
U.GetClientRect.argtypes=[W.HWND,C.POINTER(W.RECT)]
U.ClientToScreen.argtypes=[W.HWND,C.POINTER(W.POINT)]
U.GetForegroundWindow.restype=W.HWND
U.SystemParametersInfoW.argtypes=[W.UINT,W.UINT,C.c_void_p,W.UINT]
U.ShowWindow.argtypes=[W.HWND,C.c_int]
U.SetWindowPos.argtypes=[W.HWND,W.HWND,C.c_int,C.c_int,C.c_int,C.c_int,W.UINT]
U.SetProcessDpiAwarenessContext(C.c_void_p(-4))

def work():
 r=W.RECT()
 if not U.SystemParametersInfoW(48,0,C.byref(r),0): raise C.WinError()
 return r.left,r.top,r.right,r.bottom

def client(w):
 r=W.RECT(); U.GetClientRect(w.handle,C.byref(r))
 p=W.POINT(); U.ClientToScreen(w.handle,C.byref(p))
 return p.x,p.y,p.x+r.right,p.y+r.bottom

def capture(win,out,stem):
 w=work(); inner=client(win)
 bounds=[max(w[0],inner[0]),max(w[1],inner[1]),min(w[2],inner[2]),min(w[3],inner[3])]
 shot=ImageGrab.grab(tuple(bounds),all_screens=True)
 shot.save(out/(stem+'.png'))
 return {'dpi':U.GetDpiForWindow(win.handle),'client':inner,'capture':bounds,'workArea':w,'size':shot.size}

def fit(win,width,height):
 x,y,r,b=work()
 U.ShowWindow(win.handle,9)
 U.SetWindowPos(win.handle,0,x+6,y+6,min(width,r-x-12),min(height,b-y-12),0x0044)
 time.sleep(.8)

def run(exe,out):
 records={}
 for mode in ('original','v2'):
  with tempfile.TemporaryDirectory(prefix='ywd-brand-',ignore_cleanup_errors=True) as tmp:
   home=Path(tmp); cfg=seed(home)
   if mode=='v2': (cfg/'interface-design').write_text('v2\n')
   env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(home/'Local'),
     USERPROFILE=str(home),WEBVIEW2_USER_DATA_FOLDER=str(home/'WebView2'))
   env.pop('YWD_QA_SCENARIO',None)
   proc=subprocess.Popen([str(exe)],cwd=home,env=env)
   try:
    desktop=Desktop(backend='uia')
    win=native_window(desktop,'You Want Download',lambda:{proc.pid},50)
    # Assert launch has reached a functional native UI, not a blank shell.
    pick(win,'Add URL',('Button',),True,20)
    fit(win,810,570)
    win.set_focus()
    assert U.GetForegroundWindow()==win.handle
    records[mode+'-small']=capture(win,out,mode+'-small')
    click_button(win,'Settings')
    click_button(win,'Appearance')
    if mode=='original':
     pick(win,'Version 2',('Button','RadioButton'),True,15)
     records['original-selector-small']=capture(win,out,'original-selector-small')
     click_button(win,'Version 2')
     pick(win,'Apply and restart',('Button',),True,15)
     records['original-selector-confirmation-small']=capture(win,out,'original-selector-confirmation-small')
     click_button(win,'Cancel')
    else:
     pick(win,'Back to Original design',('Button',),True,15)
     records['v2-selector-small']=capture(win,out,'v2-selector-small')
    click_button(win,'All downloads')
    pick(win,'Add URL',('Button',),True,15)
    U.ShowWindow(win.handle,3); time.sleep(.8)
    records[mode+'-maximized']=capture(win,out,mode+'-maximized')
    if mode=='v2':
     inbox=cfg/'browser-inbox'; inbox.mkdir(exist_ok=True)
     payload={'links':['https://downloads.example.com/office.part01.rar',
        'https://downloads.example.com/office.part02.rar','https://downloads.example.com/file.pdf'],
        'created':datetime.now(timezone.utc).isoformat()}
     draft=inbox/'.write'; draft.write_text(json.dumps(payload),encoding='utf-8'); draft.replace(inbox/'review.json')
     def pids():
      return {proc.pid,*[p.pid for p in psutil.Process(proc.pid).children(recursive=True)]}
     review=native_window(desktop,'You Want Download - Review browser downloads',pids,25)
     pick(review,'Cancel',('Button',),True,12)
     review.set_focus();time.sleep(.4)
     assert U.GetForegroundWindow()==review.handle
     records['v2-native-browser-import']=capture(review,out,'v2-native-browser-import')
     # Native pointer activation rather than nonphysical UIA Invoke.
     pick(review,'Cancel',('Button',),True,12).click_input()
     wait(lambda:not any(w.is_visible() for w in desktop.windows(title='You Want Download - Review browser downloads')),
       'Native Review Cancel did not exit',10)
   finally:
    subprocess.run(['taskkill','/pid',str(proc.pid),'/t','/f'],capture_output=True,check=False)
 return records

if __name__=='__main__':
 assert os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
 p=argparse.ArgumentParser()
 p.add_argument('exe',type=lambda x:Path(x).resolve(strict=True))
 p.add_argument('out',type=Path)
 p.add_argument('--commit',required=True)
 a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
 with a.exe.open('rb') as f: sha=file_digest(f,'sha256').hexdigest()
 results=run(a.exe,a.out)
 (a.out/'native-brand-proof.json').write_text(json.dumps({'source':a.commit,'portable_sha256':sha,'native':results,'scope':'Live Win32 Wails at actual runner DPI, no simulated display scaling'},indent=2),encoding='utf-8')
