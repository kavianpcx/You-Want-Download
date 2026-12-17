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
def os_assoc_string(ext, kind=15):
    from ctypes import wintypes as W
    get=C.WinDLL('shlwapi').AssocQueryStringW
    get.argtypes=[W.DWORD,W.DWORD,W.LPCWSTR,W.LPCWSTR,W.LPWSTR,C.POINTER(W.DWORD)]
    get.restype=C.c_long
    value=C.create_unicode_buffer(1024)
    count=W.DWORD(len(value))
    hr=get(0x400,kind,'.'+ext,None,value,C.byref(count))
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
    # Windows 11 may lock the user's default application via UserChoice. We never
    # touch UserChoice. Use the existing selected ProgID and change only its icon
    # resource registration on this disposable machine, with guaranteed restoration.
    with tempfile.TemporaryDirectory(prefix='ywd-static-icon-qa-',dir=os.environ['ProgramFiles']) as root:
        base=Path(root)
        assets={'rar':base/'RAR.ico','changed':base/'RAR-new.ico'}
        ico(assets['rar'],'#bb3a56','RAR');ico(assets['changed'],'#386fd3','NEW')
        prog=os_assoc_string('rar',20)
        print('Existing OS RAR ProgID:',prog,'current icon:',os_assoc_string('rar'),flush=True)
        suffixes=[CLASSES+'\\.rar\\DefaultIcon']
        if prog and not prog.startswith('HRESULT') and not any(ch in prog for ch in '\\/:'):
            suffixes.insert(0,CLASSES+'\\'+prog+'\\DefaultIcon')
        saved=[]
        active=None
        def put(hive,path,value):
            with winreg.CreateKeyEx(hive,path,0,winreg.KEY_ALL_ACCESS|winreg.KEY_WOW64_64KEY) as k:
                if not any(x[0]==hive and x[1]==path for x in saved):
                    try:old=winreg.QueryValueEx(k,'')
                    except FileNotFoundError:old=None
                    saved.append((hive,path,old))
                winreg.SetValueEx(k,'',0,winreg.REG_SZ,value)
            notify()
        def restore(hive,path,old):
            with winreg.OpenKey(hive,path,0,winreg.KEY_SET_VALUE|winreg.KEY_WOW64_64KEY) as k:
                if old:winreg.SetValueEx(k,'',0,old[1],old[0])
                else:
                    try:winreg.DeleteValue(k,'')
                    except FileNotFoundError:pass
        def register(ext,key):
            nonlocal active
            if ext!='rar':return os_assoc_string(ext)
            if key is None:
                while saved:restore(*saved.pop())
                active=None
                notify()
                return os_assoc_string(ext)
            expected=assets[key].name.casefold()
            targets=[active] if active else [(hive,path) for path in suffixes for hive in (winreg.HKEY_CURRENT_USER,winreg.HKEY_LOCAL_MACHINE)]
            for hive,path in targets:
                try:
                    put(hive,path,str(assets[key])+',0')
                    result=os_assoc_string('rar')
                    print('Temporary QA DefaultIcon',hive,path,'-> OS returned',result,flush=True)
                    if expected in result.casefold():
                       active=(hive,path)
                       return result
                except OSError as e:print('Registry path unavailable:',e,flush=True)
                if saved and saved[-1][:2]==(hive,path):
                    saved_item=saved.pop();restore(*saved_item);notify()
            raise AssertionError('No verified path for temporary active OS icon registration: '+os_assoc_string('rar'))
        try:
            register('rar','rar')
            yield register
        finally:
            for entry in reversed(saved):restore(*entry)
            notify()

def observation(data,which):
    try:return json.loads((data/(which+'.json')).read_text(encoding='utf-8'))
    except (OSError,ValueError):return {}
def icon(data,surface,ext,which='main',target_hash=None):
    def find():
        return next((e for e in observation(data,which).get('images',[]) if e['surface']==surface and e['ext']==ext and (target_hash is None or e['hash']==target_hash)),None)
    return wait(find,'No actual installed-association bitmap: '+surface+' '+ext,22)
def members(data,target_hash):
    # Record every mounted package member, including visible rows and list overscan.
    def find():
        rows=[e for e in observation(data,'main').get('images',[]) if e['surface']=='Downloads' and e['ext']=='rar' and e.get('member')]
        return rows if len({r['member'] for r in rows})>=6 and all(r['hash']==target_hash for r in rows) else None
    return wait(find,'At least six visible archive members must all have the expected registered icon '+target_hash,25)
def screen(w,out,name):
    w.set_focus();win32api.SetCursorPos((1425,875));time.sleep(.45)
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
        before=icon(data,'Downloads','rar');proof['downloads']=before;proof['membersBefore']=members(data,before['hash'])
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
        proof['nativeImportZip']=icon(data,'Native Import','zip','review')
        screen(child,out,'native-Import-after-changing-RAR-association')
        pick(child,'Cancel',('Button',),True,10).click_input()
        wait(lambda:not any(x.is_visible() for x in desktop.windows(title='You Want Download - Review browser downloads')),'native review did not dismiss',10)
        w.set_focus()
        proof['mainAfterRefocus']=icon(data,'Downloads','rar',target_hash=changed['hash'])
        proof['membersAfterRefocus']=members(data,changed['hash'])
        screen(w,out,'main-Downloads-new-icon-on-refocus')
        # A separate native review with local inert link names. Do not select Download.
        proof['restoredWindowsDefaultIcon']=register('rar',None)
        assert not any(name in proof['restoredWindowsDefaultIcon'].lower() for name in ('rar-new.ico','ywd-static-icon-qa-')),'QA icon was not restored'
        menu=['Manual.pdf','Toolkit.7z','Driver.exe','Training.mp4','Notes.docx','Archive.zip','Sample.rar','Worksheet.xlsx','Startup.msi']
        more=[host+'/'+name for name in menu]
        draft=box/'.write';draft.write_text(json.dumps({'links':more,'created':datetime.now(timezone.utc).isoformat()}),encoding='utf-8');draft.replace(box/'review.json')
        mixed=native_window(desktop,'You Want Download - Review browser downloads',lambda:{proc.pid,*[p.pid for p in psutil.Process(proc.pid).children(recursive=True)]},30)
        def samples():
            rows={e['name']:e for e in observation(data,'review').get('sampleRows',[])}
            return rows if set(menu).issubset(rows) else None
        wait(samples,'Mixed file sample did not populate in real native Review',18)
        time.sleep(2.0) # allow asynchronous icon lookups to settle in this QA capture
        proof['mixedNativeImportFiles']=samples()
        assert all(e['raster'] or e['glyph'] for e in proof['mixedNativeImportFiles'].values()),'A native review row does not have a type icon or fallback'
        screen(mixed,out,'native-Import-real-mixed-file-types')
        pick(mixed,'Cancel',('Button',),True,10).click_input()
        wait(lambda:not any(x.is_visible() for x in desktop.windows(title='You Want Download - Review browser downloads')),'mixed type native review did not dismiss',10)
      finally:
        proof['source']=source;proof['HTTPFixture']=flow();(out/'native-icon-evidence.json').write_text(json.dumps(proof,indent=2),encoding='utf-8')
        subprocess.run(['taskkill','/pid',str(proc.pid),'/t','/f'],capture_output=True,check=False);win32api.ChangeDisplaySettings(prior,0)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('exe',type=lambda x:Path(x).resolve(strict=True));p.add_argument('--out',type=Path,required=True);p.add_argument('--source',required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);main(a.exe,a.out,a.source)
