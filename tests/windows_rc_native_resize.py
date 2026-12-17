"""Restored HWND resize evidence; physical geometry and real live HTTP, not viewport simulation."""
import argparse,ctypes as C,os,json,subprocess,tempfile,time,shutil
from pathlib import Path
from ctypes import wintypes as W
from contextlib import contextmanager
import win32api,win32con
from pywinauto import Desktop,mouse
from pywinauto.keyboard import send_keys
from PIL import ImageGrab
from windows_design_v2_qa import wait,pick
from windows_typography_review import native_window,click_button,PACKAGE
from windows_rc_probe_details import U,metrics,current,switch
from windows_rc_live_fixture import prepare,local_fixture,ensure_live,render_observation,LIVE

TARGETS=((800,560),(1024,690),(1280,720),(1280,800),(1366,768),(1440,900),(1920,1080),(2560,1440))
U.GetClientRect.argtypes=[W.HWND,C.POINTER(W.RECT)]
U.GetWindowRect.argtypes=[W.HWND,C.POINTER(W.RECT)]
U.ClientToScreen.argtypes=[W.HWND,C.POINTER(W.POINT)]
U.SetWindowPos.argtypes=[W.HWND,W.HWND,C.c_int,C.c_int,C.c_int,C.c_int,W.UINT]
U.PostMessageW.argtypes=[W.HWND,W.UINT,W.WPARAM,W.LPARAM]
U.GetForegroundWindow.restype=W.HWND
U.SetProcessDpiAwarenessContext.argtypes=[C.c_void_p]

def bounds(w):
    c,o,p=W.RECT(),W.RECT(),W.POINT(0,0)
    assert U.GetClientRect(w.handle,C.byref(c)) and U.GetWindowRect(w.handle,C.byref(o)) and U.ClientToScreen(w.handle,C.byref(p))
    return (p.x,p.y,p.x+c.right,p.y+c.bottom),(o.left,o.top,o.right,o.bottom)
def sz(box):return box[2]-box[0],box[3]-box[1]
def same_geometry(actual,reference):return bool(len(actual)==2 and len(reference)==2 and actual[0]==reference[0] and abs(actual[1]-reference[1])<=1)

def fit(win,target,step=False):
    if U.IsZoomed(win.handle):
        U.ShowWindow(win.handle,9);time.sleep(.35)
    r=current()[0];work=metrics(win,r,0,r)['work']
    for i in range(5):
        c,b=bounds(win)
        if same_geometry(sz(c),target) and c[0]>=work[0] and c[1]>=work[1] and c[2]<=work[2] and c[3]<=work[3]:return sz(c)
        raww=sz(b)[0]+target[0]-sz(c)[0]; rawh=sz(b)[1]+target[1]-sz(c)[1]
        # Center requested client; frameless DWM border may extend a few pixels beyond it.
        x=max(work[0],work[0]+((work[2]-work[0])-raww)//2)
        y=max(work[1],work[1]+((work[3]-work[1])-rawh)//2)
        if not U.SetWindowPos(win.handle,0,x,y,raww,rawh,0x04|0x10):raise C.WinError()
        if step:return sz(bounds(win)[0])
        time.sleep(.12)
    return sz(bounds(win)[0])

def choice_display(modes):
    for d in modes:
        result,actual=switch(d)
        if actual==d:return actual
    return current()[0]

def hide_host_console():
    # The disposable interactive runner opens its verbose HostAgent terminal at login.
    # Do not record runner orchestration lines in user-facing recordings.
    for win in Desktop(backend='win32').windows(visible_only=True):
        name=win.class_name().casefold(); title=win.window_text().casefold()
        if 'github\\host' in title or 'hostagent' in title or 'hosted-compute-agent' in title or name=='cascadia_hosting_window_class' or name=='consolewindowclass':
            print('Minimizing QA host console class',name,flush=True)
            U.ShowWindow(win.handle,6)

def dismiss_test_runner_pagefile_warning():
    # A disposable GitHub runner can display this native login warning behind the app.
    # Dismiss only the exact warning via its own OK button, never change system settings.
    for win in Desktop(backend='uia').windows(visible_only=True):
        if win.window_text().strip().casefold()!='system properties':continue
        txt=' '.join(e.window_text() for e in win.descendants(control_type='Text')).casefold()
        if 'windows created a temporary paging file' not in txt:continue
        print('Dismissing exact temporary paging-file warning on disposable runner',flush=True)
        try:click_button(win,'OK')
        except Exception:U.ShowWindow(win.handle,6)

def pick_real(btn):
    btn.click_input()
def proof_ready(data,hwnd,target=None):
    raw=render_observation(data)
    if not raw:return None
    dpr=raw.get('devicePixelRatio',1)
    size=sz(bounds(hwnd)[0])
    if target is not None and not same_geometry(size,target):return None
    return raw if same_geometry(tuple(round(t*dpr) for t in raw.get('inner',[])),size) else None

@contextmanager
def record(out,name,enabled):
    if not enabled:
        yield None;return
    ff=shutil.which("ffmpeg")
    if not ff:raise RuntimeError('FFmpeg unavailable after provision')
    w,h=current()[0]
    target=out/(name+'.mp4')
    log=out/(name+'-ffmpeg.log')
    with log.open('wb') as l:
        proc=subprocess.Popen([ff,'-hide_banner','-y','-loglevel','warning','-f','gdigrab','-framerate','30','-draw_mouse','1','-video_size',f'{w}x{h}','-i','desktop','-vf','scale=1920:-2:force_original_aspect_ratio=decrease','-c:v','libx264','-preset','ultrafast','-crf','20','-pix_fmt','yuv420p','-movflags','+faststart',str(target)],stdin=subprocess.PIPE,stdout=l,stderr=l)
        try:
            time.sleep(.8)
            if proc.poll() is not None:raise RuntimeError('Screen recorder exited during startup')
            yield target
        finally:
            if proc.poll() is None:
                try:proc.communicate(b'q\n',timeout=15)
                except subprocess.TimeoutExpired:proc.terminate();proc.communicate()
    if not target.is_file() or target.stat().st_size<25000:raise RuntimeError('No valid resize recording')
    probe=shutil.which('ffprobe')
    if probe:
        raw=subprocess.check_output([probe,'-v','error','-select_streams','v:0','-show_entries','stream=avg_frame_rate,r_frame_rate,nb_frames,width,height,duration','-of','json',str(target)],text=True)
        (out/(name+'-video.json')).write_text(raw,encoding='utf-8')

def snap(w,out,label,data,flow,events,failures,expected=None,stage=None,inspector=None):
    display=current()[0]; native=metrics(w,display,0,display); client,_=bounds(w);size=sz(client)
    if expected is not None and not same_geometry(size,expected):failures.append(label+': nonmatching native client '+str(size))
    if isinstance(stage,str):stage=(stage,)
    def settled():
        o=proof_ready(data,w,expected)
        if not o:return None
        if stage and o.get('stage') not in stage:return None
        if inspector is not None and bool(o.get('resizeInspectorVisible'))!=inspector:return None
        return o
    try:obs=wait(settled,f'Native renderer did not settle to requested size/view: {label}',8)
    except AssertionError:
        obs=render_observation(data)
        failures.append(label+': WebView size/view did not settle; observed '+str((obs.get('inner'),obs.get('stage'),obs.get('resizeInspectorVisible'))))
    if U.GetForegroundWindow()!=w.handle:failures.append(label+': app lost foreground before snapshot')
    root_extent=obs.get('scroll',[])
    web_client=obs.get('client',[])
    if root_extent and web_client and root_extent[0]>web_client[0]+1:
        failures.append(label+': WebView horizontal overflow '+str(root_extent[0]-web_client[0]))
    if inspector:
        want_overlay=bool(expected and (expected[0]<1280 or expected[1]<740))
        got_overlay=obs.get('resizeInspectorPosition') in ('absolute','fixed')
        if want_overlay!=got_overlay:failures.append(label+': expected inspector overlay='+str(want_overlay))
        identity=next((x.get('text','') for x in obs.get('roles',[]) if x.get('role')=='inspector'),'')
        if PACKAGE not in identity:failures.append(label+': inspector selection identity not preserved '+repr(identity))
    work=native['work']
    if not(client[0]>=work[0] and client[1]>=work[1] and client[2]<=work[2] and client[3]<=work[3]):
        failures.append(label+': native client clipped by work area')
    # Exact visible client image, including a real title bar, not a rescaled desktop.
    area=tuple(max(a,b) if i<2 else min(a,b) for i,(a,b) in enumerate(zip(client,work)))
    shot=ImageGrab.grab(area,all_screens=True)
    shot.save(out/(label+'.png'))
    result={'label':label,'native':native,'clientScreenBounds':client,'imageSize':shot.size,'expectedClient':expected,'webview':obs,'http':flow()}
    (out/(label+'.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    events.append({'name':label,'window':size,'image':shot.size,'stage':obs.get('stage'),'inspector':obs.get('resizeInspectorPosition'),'events':obs.get('resizeEvents'),'httpBytes':{k:v['bytes'] for k,v in flow().items()}})
    print(label,size,obs.get('resizeInspectorPosition'),obs.get('resizeEvents'),flush=True)
    return result

def transit(w,target,mode,events):
    start=sz(bounds(w)[0]);series=[start];method='Win32 SetWindowPos series'
    if mode=='pointer':
        c,b=bounds(w)
        # Native sizing loop, then actual mouse input. Never declare a pointer pass if the
        # window ignores this or if it falls short of materially changing client size.
        x,y=b[2]-2,b[3]-2
        p=win32api.MAKELONG(x,y)
        mouse.move(coords=(x,y))
        try:
            mouse.press(button='left',coords=(x,y))
            for i in range(1,29):
                t=i/28;mouse.move(coords=(round(x+(target[0]-start[0])*t),round(y+(target[1]-start[1])*t)))
                time.sleep(.055);series.append(sz(bounds(w)[0]))
        finally:mouse.release(button='left')
        if len(set(series))>=6 and abs(series[-1][0]-start[0])>=100:method='Actual pointer drag on native window corner'
    if method.startswith('Win32'):
        start=sz(bounds(w)[0])
        for i in range(1,22):
            t=i/21; fit(w,(round(start[0]+(target[0]-start[0])*t),round(start[1]+(target[1]-start[1])*t)),True)
            series.append(sz(bounds(w)[0]));time.sleep(.045)
    actual=fit(w,target)
    events.append({'transitionTo':target,'actual':actual,'method':method,'observedDistinctNativeSizes':len(set(series)),
                   'samples':series})
    print('Resize sequence',method,actual,len(set(series)),flush=True)

def test_import(w,proc,cfg,host,out,events):
    from datetime import datetime,timezone
    import psutil
    display=choice_display([(1024,768),(1280,800)])
    U.ShowWindow(w.handle,3); time.sleep(.6)
    box=cfg/'browser-inbox';box.mkdir(exist_ok=True)
    links=[host+f'/deployment-resource.part{i:02d}.rar' for i in range(1,14)]+[host+'/Artifact-review.pdf']
    draft=box/'.write';draft.write_text(json.dumps({'links':links,'created':datetime.now(timezone.utc).isoformat()}),encoding='utf-8')
    draft.replace(box/'review.json')
    desktop=Desktop(backend='uia')
    review=native_window(desktop,'You Want Download - Review browser downloads',lambda:{proc.pid,*[p.pid for p in psutil.Process(proc.pid).children(recursive=True)]},30)
    native=metrics(review,display,0,display); client,_=bounds(review); work=native['work']
    clip=(max(client[0],work[0]),max(client[1],work[1]),min(client[2],work[2]),min(client[3],work[3]))
    review.set_focus();time.sleep(.4)
    whole=ImageGrab.grab(client,all_screens=True)
    whole.save(out/'native-Import-physical-small-desktop-contiguous.png')
    if clip!=client:ImageGrab.grab(clip,all_screens=True).save(out/'native-Import-visible-workarea.png')
    details={'native':native,'clientScreenBounds':client,'visibleWorkareaBounds':clip,'workAreaClipsPx':[max(0,work[0]-client[0]),max(0,work[1]-client[1]),max(0,client[2]-work[2]),max(0,client[3]-work[3])],
             'labels':{key:[q.rectangle().left,q.rectangle().top,q.rectangle().right,q.rectangle().bottom] for q in review.descendants(control_type='Button') if (key:=q.window_text()) in ('Cancel','Download now','Add to queue')}}
    print('Native Import on small physical display:',details,flush=True)
    try:
        # Pointer, not UIA Invoke, in order to test the reachable real footer.
        pick(review,'Cancel',('Button',),True,5).click_input()
        wait(lambda:not any(x.is_visible() for x in desktop.windows(title='You Want Download - Review browser downloads')),'Native Import did not close from real pointer Cancel',5)
        details['cancelFromPointer']=True
    except Exception as e:
        details['cancelFromPointer']=False;details['cancelError']=str(e)
        try:review.close()
        except Exception:pass
    (out/'native-import-workarea.json').write_text(json.dumps(details,indent=2),encoding='utf-8')
    events.append({'name':'Native Import at actual small-display work area',**details})

def loop(exe,out,source,with_video):
    assert os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
    with tempfile.TemporaryDirectory(prefix='ywd-resize-',ignore_cleanup_errors=True) as tmp, local_fixture() as (host,flow):
      home=Path(tmp);cfg=prepare(home,host);data=home/'probe';data.mkdir()
      env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(home/'Local'),USERPROFILE=str(home),
               WEBVIEW2_USER_DATA_FOLDER=str(home/'WebView2'),YWD_INDEPENDENT_VISUAL_DIR=str(data))
      env.pop('YWD_QA_SCENARIO',None)
      _,prior=current(); events=[]; failures=[]; unavailable=[]
      proc=subprocess.Popen([str(exe)],cwd=home,env=env)
      try:
        display=choice_display([(1920,1080),(1440,900),(1280,800)])
        hide_host_console()
        dismiss_test_runner_pagefile_warning()
        w=native_window(Desktop(backend='uia'),'You Want Download',lambda:{proc.pid},50)
        w.set_focus();U.ShowWindow(w.handle,3); time.sleep(.6)
        ensure_live(data,flow)
        # Isolate route behavior independently of previous sizing-loop/manual drag input.
        U.ShowWindow(w.handle,9);fit(w,(800,560));time.sleep(.4)
        control=('Button','TabItem','MenuItem')
        for label,use_pointer in [('Settings',True),('Queues',False),('Media production',False)]:
            try:btn=pick(w,label,control,True,4)
            except AssertionError as e:
                events.append({'name':'fresh-small route '+label,'notExposed':True,'error':str(e)})
                continue
            before=sz(bounds(w)[0]); at=btn.rectangle(); fg_before=U.GetForegroundWindow()
            if use_pointer:btn.click_input()
            else:click_button(w,label)
            time.sleep(.45)
            events.append({'name':'fresh-small route '+label,'nativeBefore':before,'nativeAfter':sz(bounds(w)[0]),
                           'targetScreenBounds':[at.left,at.top,at.right,at.bottom],
                           'appHWND':w.handle,'foregroundBefore':fg_before,'foregroundAfter':U.GetForegroundWindow(),
                           'trigger':'pointer' if use_pointer else 'UIA'})
        click_button(w,'All downloads');U.ShowWindow(w.handle,3);time.sleep(.8)
        with record(out,'01-downloads-live-resize',with_video):
            snap(w,out,'start-maximized-downloads',data,flow,events,failures)
            U.ShowWindow(w.handle,9); fit(w,(1440,900));time.sleep(.5)
            click_button(w,PACKAGE)
            item=pick(w,'Select '+PACKAGE+'.part01.rar',('DataItem',),True,12)
            item.click_input(coords=(110,max(4,item.rectangle().height()//2)))
            try:pick(w,'Copy link',('Button',),True,12)
            except AssertionError:failures.append('No Details link after selection')
            snap(w,out,'1440x900-restored-archive-and-Details',data,flow,events,failures,(1440,900),inspector=True)
            transit(w,(800,560),'win32',events)
            snap(w,out,'800x560-restored-archive-and-Details',data,flow,events,failures,(800,560),inspector=True)
            try:
                click_button(w,'Close details')
            except AssertionError as e:
                failures.append(str(e));send_keys('{ESC}')
            snap(w,out,'800x560-restored-downloads',data,flow,events,failures,(800,560),inspector=False)
            try:
                send_keys('^n')
                wait(lambda:render_observation(data).get('resizeOpenDialogs'),'Add URL not visible at 800×560',8)
                snap(w,out,'800x560-restored-Add-URL',data,flow,events,failures,(800,560))
                transit(w,(1024,690),'win32',events)
                wait(lambda:render_observation(data).get('resizeOpenDialogs'),'Add URL closed unexpectedly during native resize',8)
                snap(w,out,'1024x690-resized-with-Add-URL-open',data,flow,events,failures,(1024,690))
                send_keys('{ESC}')
                wait(lambda:not render_observation(data).get('resizeOpenDialogs'),'Add URL did not dismiss',5)
            except AssertionError as e:failures.append(str(e));send_keys('{ESC}')
            transit(w,(1440,900),'win32',events)
            U.ShowWindow(w.handle,3)
            snap(w,out,'return-maximized-downloads',data,flow,events,failures)
        with record(out,'02-settings-and-queues-live-resize',with_video):
            fit(w,(1440,900));click_button(w,'Queues');click_button(w,'Media production')
            snap(w,out,'1440x900-restored-Queues',data,flow,events,failures,(1440,900),('queues-dialog','queues-screen'))
            transit(w,(800,560),'win32',events)
            snap(w,out,'800x560-restored-Queues',data,flow,events,failures,(800,560),('queues-dialog','queues-screen'))
            dismiss_test_runner_pagefile_warning();w.set_focus();click_button(w,'Settings')
            snap(w,out,'800x560-restored-Settings',data,flow,events,failures,(800,560),'settings-screen')
            q=pick(w,'Queues',('Button',),True,8)
            prev=sz(bounds(w)[0]);click_button(w,'Queues');time.sleep(1.7)
            got=sz(bounds(w)[0])
            events.append({'name':'UIA Settings→Queues at minimum','before':prev,'after':got,
                           'stage':render_observation(data).get('stage'),'pointer':False})
            if not same_geometry(prev,got):
                failures.append('Settings→Queues resized the HWND '+str(prev)+' to '+str(got))
                fit(w,(800,560))
            snap(w,out,'800x560-Queues-after-navigating-from-Settings',data,flow,events,failures,(800,560),('queues-dialog','queues-screen'))
            transit(w,(1440,900),'win32',events)
            dismiss_test_runner_pagefile_warning();w.set_focus();click_button(w,'Settings')
            snap(w,out,'1440x900-restored-Settings',data,flow,events,failures,(1440,900),'settings-screen')
            U.ShowWindow(w.handle,3);time.sleep(.6);click_button(w,'All downloads')
            snap(w,out,'final-maximized-downloads',data,flow,events,failures)
        # Resize the actual window with a context menu open. App deliberately
        # dismisses a free context menu on resize; it must remain reopenable.
        fit(w,(1440,900));dismiss_test_runner_pagefile_warning();w.set_focus()
        first=pick(w,'Select '+PACKAGE+'.part01.rar',('DataItem',),True,12)
        first.click_input(button='right',coords=(62,max(4,first.rectangle().height()//2)))
        pick(w,'Download properties…',('Button','MenuItem'),True,8)
        snap(w,out,'1440x900-native-transfer-context',data,flow,events,failures,(1440,900),'downloads-screen')
        transit(w,(1000,680),'win32',events)
        wait(lambda:not any(x.is_visible() and x.window_text()=='Download properties…' for x in w.descendants()),
             'Context menu should dismiss when native window moves/resizes',10)
        first=pick(w,'Select '+PACKAGE+'.part01.rar',('DataItem',),True,12)
        first.click_input(button='right',coords=(62,max(4,first.rectangle().height()//2)))
        pick(w,'Download properties…',('Button','MenuItem'),True,8)
        snap(w,out,'1000x680-native-transfer-context-reopened',data,flow,events,failures,(1000,680),'downloads-screen')
        send_keys('{ESC}')
        # Optional actual-pointer proof, isolated from the primary recordings and their UIA actions.
        # Apply the desktop preference only to this disposable session (no profile persistence).
        before_drag=W.BOOL()
        have_drag=bool(U.SystemParametersInfoW(0x0026,0,C.byref(before_drag),0))
        changed=False
        if have_drag and not before_drag.value:
            changed=bool(U.SystemParametersInfoW(0x0025,1,None,0))
        actual_drag=W.BOOL()
        have_actual=bool(U.SystemParametersInfoW(0x0026,0,C.byref(actual_drag),0))
        events.append({'name':'hosted runner full-window drag preference','original':bool(before_drag.value) if have_drag else None,'temporary':bool(actual_drag.value) if have_actual else None})
        try:
            if have_actual and actual_drag.value and with_video:
                fit(w,(1440,900));dismiss_test_runner_pagefile_warning();w.set_focus()
                with record(out,'03-optional-native-corner-pointer',True):
                    transit(w,(1000,680),'pointer',events)
                    snap(w,out,'1000x680-pointer-end-downloads',data,flow,events,failures,(1000,680),'downloads-screen')
        finally:
            if changed:
                did_restore=bool(U.SystemParametersInfoW(0x0025,int(bool(before_drag.value)),None,0))
                events.append({'name':'hosted runner drag preference restored','restored':did_restore})
        # Higher modes are optional; record exact client dimensions only where whole client fits visible work.
        choice_display([(3840,2160),(2560,1440),(1920,1080),(1440,900)])
        U.ShowWindow(w.handle,9)
        for target in TARGETS:
            disp=current()[0];work=metrics(w,disp,0,disp)['work']
            if target[0]>work[2]-work[0] or target[1]>work[3]-work[1]:
                unavailable.append({'target':target,'display':disp,'work':work,'reason':'exact restored client does not fit physical work area'});continue
            fit(w,target)
            snap(w,out,f'{target[0]}x{target[1]}-restored-exact',data,flow,events,failures,target)
        try:test_import(w,proc,cfg,host,out,events)
        except Exception as e:
            failures.append('Native Import at small physical display: '+str(e))
            print(failures[-1],flush=True)
        if events:
            snapshots=[e for e in events if 'httpBytes' in e]
            assert snapshots and all(snapshots[-1]['httpBytes'].get(k,0)>snapshots[0]['httpBytes'].get(k,0) for k in LIVE),'No continued fixture streaming observed'
      finally:
        (out/'native-resize-report.json').write_text(json.dumps(dict(source=source,events=events,failures=failures,unavailable=unavailable,fixture=flow(),
                      note='Actual Windows HWND client dims; WebView effective size is measured separately; observed 1px frameless bottom discrepancy is retained. No viewport emulation. Recording cadence is not a measured UI FPS. Native Snap Layout, multi-monitor, and physical 125/150/200 DPI not asserted.'),ensure_ascii=False,indent=2),encoding='utf-8')
        subprocess.run(['taskkill','/pid',str(proc.pid),'/t','/f'],capture_output=True,check=False)
        win32api.ChangeDisplaySettings(prior,0)
      if failures:raise AssertionError('\n'.join(failures))

if __name__=='__main__':
    U.SetProcessDpiAwarenessContext(C.c_void_p(-4))
    p=argparse.ArgumentParser()
    p.add_argument('exe',type=lambda x:Path(x).resolve(strict=True))
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--source',required=True)
    p.add_argument('--record',action='store_true')
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    loop(a.exe,a.out,a.source,a.record)

# QA pin: repeat native resize checks with the final shared icon refresh fanout.
