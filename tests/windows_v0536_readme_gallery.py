"""Capture the unmodified versioned production portable from GitHub Actions."""
import hashlib, json, os, subprocess, tempfile, time
from datetime import datetime, timezone
from pathlib import Path
import psutil, win32api, win32gui
from PIL import ImageGrab
from pywinauto import Desktop
from windows_design_v2_qa import wait,pick
from windows_typography_review import native_window,click_button,PACKAGE
from windows_rc_probe_details import U,metrics,current,switch
from windows_rc_live_fixture import prepare,local_fixture

def screen(w,out,name,main=True):
    w.set_focus();win32api.SetCursorPos((1425,875));time.sleep(.58)
    if main:
        mode=current()[0];observed=metrics(w,mode,0,mode);work,frame=observed['work'],observed['frame']
        bounds=(max(work[0],frame[0]),max(work[1],frame[1]),min(work[2],frame[2]),min(work[3],frame[3]))
    else:
        rect=w.rectangle();bounds=(rect.left,rect.top,rect.right,rect.bottom)
    ImageGrab.grab(bounds,all_screens=True).save(out/(name+'.png'))
    print(name,bounds,flush=True)

def native_resize(w,out):
    U.ShowWindow(w.handle,9)
    results=[]
    for width,height in [(800,560),(1024,690),(1280,760)]:
        for i in range(5):
            client=win32gui.GetClientRect(w.handle)
            outer=win32gui.GetWindowRect(w.handle)
            extra=(outer[2]-outer[0]-client[2],outer[3]-outer[1]-client[3])
            win32gui.SetWindowPos(w.handle,0,45,38,width+extra[0],height+extra[1],0x0014)
            time.sleep(.28)
            client=win32gui.GetClientRect(w.handle)
            if tuple(client[2:])==(width,height):
                break
        assert client[2]==width and abs(client[3]-height)<=1,(width,height,client)
        click_button(w,'All downloads')
        pick(w,'Add URL',('Button',),True,10)
        before=win32gui.GetClientRect(w.handle)[2:]
        screen(w,out,'resize-%dx%d-downloads'%(width,height))
        click_button(w,'Settings')
        click_button(w,'Appearance')
        pick(w,'Interface design',('Text','Group','Header'),False,10)
        after=win32gui.GetClientRect(w.handle)[2:]
        assert before==after,('navigation changed native client dimensions',before,after)
        screen(w,out,'resize-%dx%d-settings'%(width,height))
        results.append({'requested':[width,height],'actualClient':list(after),'hwnd':w.handle,'downloadsAndSettingsReachable':True})
    U.ShowWindow(w.handle,3);time.sleep(.8)
    click_button(w,'All downloads')
    pick(w,'Add URL',('Button',),True,10)
    screen(w,out,'resize-final-maximized')
    (out/'native-resize-receipt.json').write_text(json.dumps(results,indent=2),encoding='utf-8')

def capture(exe,out,host,design):
    with tempfile.TemporaryDirectory(prefix='ywd-readme-v0536-',ignore_cleanup_errors=True) as tmp:
        home=Path(tmp);cfg=prepare(home,host,design)
        env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(home/'Local'),USERPROFILE=str(home),WEBVIEW2_USER_DATA_FOLDER=str(home/'WebView2'))
        env.pop('YWD_QA_SCENARIO',None)
        proc=subprocess.Popen([str(exe)],cwd=home,env=env)
        process_ids=lambda:{proc.pid,*[p.pid for p in psutil.Process(proc.pid).children(recursive=True)]}
        desktop=Desktop(backend='uia')
        try:
            w=native_window(desktop,'You Want Download',lambda:{proc.pid},50)
            U.ShowWindow(w.handle,3);time.sleep(2)
            if design=='original':
                screen(w,out,'01-original')
                click_button(w,'Settings');click_button(w,'Appearance')
                screen(w,out,'00-original-selector')
                return
            time.sleep(6)
            pick(w,'v0.5.36',('Text',),False,10)
            click_button(w,PACKAGE)
            row=pick(w,'Select '+PACKAGE+'.part01.rar',('DataItem',),True,12)
            row.click_input(coords=(110,max(4,row.rectangle().height()//2)))
            pick(w,'Copy link',('Button',),True,12)
            screen(w,out,'02-v2-downloads')
            click_button(w,'Properties')
            props=native_window(desktop,'You Want Download - Download properties',process_ids,30)
            screen(props,out,'08-download-properties',False)
            pick(props,'Close download properties',('Button',),True,8).click_input()
            wait(lambda:not any(x.is_visible() for x in desktop.windows(title='You Want Download - Download properties')),'Properties did not dismiss',10)
            w.set_focus()
            click_button(w,'Close details')
            click_button(w,'Queues');click_button(w,'Media production')
            screen(w,out,'04-queues')
            click_button(w,'Settings');click_button(w,'Appearance')
            screen(w,out,'03-settings-appearance')
            click_button(w,'Updates');time.sleep(1.7)
            screen(w,out,'05-updates')
            box=cfg/'browser-inbox';box.mkdir(exist_ok=True)
            names=['Manual.pdf','Toolkit.7z','Driver.exe','Training.mp4','Notes.docx','Archive.zip','Sample.rar','Worksheet.xlsx','Startup.msi']
            draft=box/'.write';draft.write_text(json.dumps({'links':[host+'/'+name for name in names],'created':datetime.now(timezone.utc).isoformat()}),encoding='utf-8');draft.replace(box/'review.json')
            review=native_window(desktop,'You Want Download - Review browser downloads',process_ids,30)
            pick(review,'Manual.pdf',('Text',),True,12)
            time.sleep(2.2);screen(review,out,'06-native-import',False)
            pick(review,'Cancel',('Button',),True,10).click_input()
            wait(lambda:not any(x.is_visible() for x in desktop.windows(title='You Want Download - Review browser downloads')),'Import did not dismiss',10)
            w.set_focus()
            native_resize(w,out)
        finally:
            subprocess.run(['taskkill','/pid',str(proc.pid),'/t','/f'],capture_output=True,check=False)

out=Path('evidence');out.mkdir(exist_ok=True)
exe=Path(os.environ['YWD_PACKAGE']).resolve(strict=True)
_,prior=current()
receipt={'source':'3c4ee324f5b5db98003f4bfa978818fbe6e7c760','productionRun':49956819096,'file':exe.name,'sha256':hashlib.sha256(exe.read_bytes()).hexdigest(),'capture':'Actual portable unmodified binary; native Windows, localized controlled data, no artifact rebuild or UI instrumentation. The browser toolbar capture is not part of this native desktop suite.'}
try:
    switch((1440,900))
    with local_fixture() as (host,flow):
        for design in ('original','v2'):
            capture(exe,out,host,design)
        receipt['fixtureHTTP']=flow()
    receipt['complete']=True
finally:
    win32api.ChangeDisplaySettings(prior,0)
    (out/'gallery-receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
