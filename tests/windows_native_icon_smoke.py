"""Hosted Windows QA: independently registered resource icons and live reassociation."""
import argparse,ctypes as C,os,json,subprocess,tempfile,time,winreg
from contextlib import contextmanager
from datetime import datetime,timezone
from pathlib import Path
from PIL import Image,ImageDraw,ImageGrab
import win32api,win32clipboard,psutil
from pywinauto import Desktop
from pywinauto.keyboard import send_keys
from windows_design_v2_qa import wait,pick
from windows_typography_review import native_window,click_button,PACKAGE
from windows_rc_probe_details import U,metrics,current,switch
from windows_rc_live_fixture import prepare,local_fixture

CLASSES='Software\\Classes'
def notify():
    C.WinDLL('shell32').SHChangeNotify(0x08000000,0x1000,None,None) # SHCNF_FLUSH
def os_default_icon(ext):
    from ctypes import wintypes as W
    get=C.WinDLL('shlwapi').AssocQueryStringW
    get.argtypes=[W.DWORD,W.DWORD,W.LPCWSTR,W.LPCWSTR,W.LPWSTR,C.POINTER(W.DWORD)]
    get.restype=C.c_long
    value=C.create_unicode_buffer(1024)
    count=W.DWORD(len(value))
    hr=get(0x400,15,'.'+ext,None,value,C.byref(count))
    return value.value if hr==0 else f'HRESULT {hr}'
def set_default(path,value):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER,path) as k:winreg.SetValueEx(k,'',0,winreg.REG_SZ,value)
def read_default(path):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,path) as k:return winreg.QueryValueEx(k,'')
    except FileNotFoundError:return None
def ico(path,color,glyph):
    im=Image.new('RGBA',(64,64))
    d=ImageDraw.Draw(im);d.rounded_rectangle((4,4,59,59),radius=11,fill=color,outline='#fff',width=3)
    d.text((19,22),glyph,fill='#ffffff',font_size=14)
    im.save(path,sizes=[(16,16),(32,32),(64,64)])
@contextmanager
def associated_fixture():
    # Hosted throwaway runner: not a real user's default-app preferences.
    # Fixture assets are under the same known fixed local install root as real apps.
    with tempfile.TemporaryDirectory(prefix='ywd-static-icon-qa-',dir=os.environ['ProgramFiles']) as root:
        base=Path(root)
        assets={'rar':base/'RAR.ico','zip':base/'ZIP.ico','changed':base/'RAR-new.ico'}
        ico(assets['rar'],'#bb3a56','RAR');ico(assets['zip'],'#2d6d3b','ZIP');ico(assets['changed'],'#386fd3','NEW')
        tag='YouWantDownload.QA.'+base.name
        saved={}; created=[]
        def register(ext,key):
            suffix=CLASSES+'\\.'+ext
            if suffix not in saved:saved[suffix]=read_default(suffix)
            name=tag+'.'+ext+'.'+key
            created.append(CLASSES+'\\'+name)
            set_default(CLASSES+'\\'+name+'\\DefaultIcon',str(assets[key])+',0')
            set_default(suffix,name)
            notify()
            os_value=wait(lambda:os_default_icon(ext) if assets[key].name.casefold() in os_default_icon(ext).casefold() else None,'Windows association query did not report '+key,12)
            print('Windows actual default resource location for '+ext+': '+os_value,flush=True)
            return os_value
        try:
            register('rar','rar');register('zip','zip')
            yield register
        finally:
            for path,val in saved.items():
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER,path,0,winreg.KEY_SET_VALUE) as k:
                    if val:winreg.SetValueEx(k,'',0,val[1],val[0])
                    else:
                        try:winreg.DeleteValue(k,'')
                        except FileNotFoundError:pass
            for key in created:
                try:winreg.DeleteKey(winreg.HKEY_CURRENT_USER,key+'\\DefaultIcon');winreg.DeleteKey(winreg.HKEY_CURRENT_USER,key)
                except FileNotFoundError:pass
            notify()

def observation(data,which):
    try:return json.loads((data/(which+'.json')).read_text(encoding='utf-8'))
    except (OSError,ValueError):return {}
def icon(data,surface,ext,which='main',target_hash=None):
    def find():
        return next((e for e in observation(data,which).get('images',[]) if e['surface']==surface and e['ext']==ext and (target_hash is None or e['hash']==target_hash)),None)
    return wait(find,'No actual installed-association bitmap: '+surface+' '+ext,22)
def screen(w,out,name):
    w.set_focus();time.sleep(.32)
    rect=w.rectangle()
    if name.startswith('main'):
        display=current()[0];m=metrics(w,display,0,display);work,frame=m['work'],m['frame']
        bounds=(max(work[0],frame[0]),max(work[1],frame[1]),min(work[2],frame[2]),min(work[3],frame[3]))
    else:bounds=(rect.left,rect.top,rect.right,rect.bottom)
    ImageGrab.grab(bounds,all_screens=True).save(out/(name+'.png'))
def paste(text):
    win32clipboard.OpenClipboard()
    try:win32clipboard.EmptyClipboard();win32clipboard.SetClipboardText(text,win32clipboard.CF_UNICODETEXT)
    finally:win32clipboard.CloseClipboard()
    send_keys('^v')
def main(exe,out,source):
    if os.name!='nt' or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted':raise RuntimeError('Only disposable Windows runner')
    with associated_fixture() as register,tempfile.TemporaryDirectory(prefix='ywd-icon-proof-',ignore_cleanup_errors=True) as tmp,local_fixture() as (host,flow):
      home=Path(tmp);cfg=prepare(home,host);data=home/'probe';data.mkdir()
      seed_file=cfg/'downloads.json';state=json.loads(seed_file.read_text(encoding='utf-8'))
      state['items'].insert(0,dict(id='icon-unknown',fileName='Unregistered.uwdkind',url=host+'/unregistered.uwdkind',directory=str(home/'Downloads'),target=str(home/'Downloads'/'Unregistered.uwdkind'),status='paused',total=1000,downloaded=0,createdAt='2026-01-03T10:00:00Z'))
      seed_file.write_text(json.dumps(state),encoding='utf-8')
      env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(home/'Local'),USERPROFILE=str(home),WEBVIEW2_USER_DATA_FOLDER=str(home/'WebView2'),YWD_NATIVE_ICON_QA_DIR=str(data))
      env.pop('YWD_QA_SCENARIO',None)
      proc=subprocess.Popen([str(exe)],cwd=home,env=env)
      _,prior=current(); proof={}
      try:
        switch((1440,900));desktop=Desktop(backend='uia')
        w=native_window(desktop,'You Want Download',lambda:{proc.pid},50)
        U.ShowWindow(w.handle,3); time.sleep(.8)
        click_button(w,PACKAGE)
        before=icon(data,'Downloads','rar');proof['downloads']=before
        hi=wait(lambda:observation(data,'main').get('hi')==64,'64px native raster unavailable',10)
        proof['native64PNG']=hi;proof['displayDPR']=observation(data,'main').get('dpr')
        item=pick(w,'Select '+PACKAGE+'.part01.rar',('DataItem',),True,12)
        item.click_input(coords=(110,max(4,item.rectangle().height()//2)))
        proof['details']=icon(data,'Details','rar',target_hash=before['hash'])
        screen(w,out,'main-Downloads-active-archive-and-Details')
        click_button(w,'Properties')
        properties=native_window(desktop,'You Want Download - Download properties',lambda:{proc.pid,*[p.pid for p in psutil.Process(proc.pid).children(recursive=True)]},30)
        proof['nativeProperties']=icon(data,'Properties','rar','companion',before['hash'])
        screen(properties,out,'native-Download-Properties-associated-icon')
        pick(properties,'Close download properties',('Button',),True,8).click_input()
        wait(lambda:not any(x.is_visible() for x in desktop.windows(title='You Want Download - Download properties')),'native Properties did not dismiss',10)
        w.set_focus()
        click_button(w,'Close details')
        click_button(w,'Queues');click_button(w,'Workstation setup')
        zip_icon=icon(data,'Queues','zip');proof['queues']=zip_icon
        screen(w,out,'main-Queue-file-icons')
        click_button(w,'All downloads');send_keys('^n')
        pick(w,'Paste links',('Edit',),True,12).click_input()
        paste(host+'/QA-download.rar\n'+host+'/QA-download.zip')
        proof['addRar']=icon(data,'Add','rar',target_hash=before['hash'])
        proof['addZip']=icon(data,'Add','zip',target_hash=zip_icon['hash'])
        screen(w,out,'main-Add-URLs-associated-icons')
        send_keys('{ESC}')
        click_button(w,'All downloads')
        time.sleep(3.6)
        proof['newWindowsDefaultIcon']=register('rar','changed') # New registered ProgID in the same running app session.
        box=cfg/'browser-inbox';box.mkdir(exist_ok=True)
        links=[host+'/fixture-archives.part01.rar',host+'/fixture-archives.part02.rar',host+'/fixture-archive.zip',host+'/unregistered.uwdkind']
        draft=box/'.write';draft.write_text(json.dumps({'links':links,'created':datetime.now(timezone.utc).isoformat()}),encoding='utf-8');draft.replace(box/'review.json')
        child=native_window(desktop,'You Want Download - Review browser downloads',lambda:{proc.pid,*[p.pid for p in psutil.Process(proc.pid).children(recursive=True)]},30)
        changed=icon(data,'Native Import','rar','review');proof['nativeImportChangedRar']=changed
        assert changed['hash']!=before['hash'],'New actual association did not change companion bitmap'
        proof['nativeImportZip']=icon(data,'Native Import','zip','review',zip_icon['hash'])
        screen(child,out,'native-Import-after-changing-RAR-association')
        pick(child,'Cancel',('Button',),True,10).click_input()
        wait(lambda:not any(x.is_visible() for x in desktop.windows(title='You Want Download - Review browser downloads')),'native review did not dismiss',10)
        w.set_focus()
        proof['mainAfterRefocus']=icon(data,'Downloads','rar',target_hash=changed['hash'])
        screen(w,out,'main-Downloads-new-icon-on-refocus')
      finally:
        proof['source']=source;proof['HTTPFixture']=flow();(out/'native-icon-evidence.json').write_text(json.dumps(proof,indent=2),encoding='utf-8')
        subprocess.run(['taskkill','/pid',str(proc.pid),'/t','/f'],capture_output=True,check=False);win32api.ChangeDisplaySettings(prior,0)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('exe',type=lambda x:Path(x).resolve(strict=True));p.add_argument('--out',type=Path,required=True);p.add_argument('--source',required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);main(a.exe,a.out,a.source)
