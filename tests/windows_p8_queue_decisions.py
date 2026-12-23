"""Packaged Windows C3/C4 gate. Real UIA/pointer and persisted config checks.
No download engine changes or remote traffic. Fixture contains held records
and one truly completed file with known bytes, so removal is non-destructive.
"""
import argparse
import ctypes
from datetime import datetime,timedelta
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

from pywinauto import Desktop, mouse
from pywinauto.keyboard import send_keys
from windows_design_v2_qa import pick, wait
from windows_nova_timeline_pointer import tab_state
from windows_premium_compact_queue import install_fixture, QID, QUEUE
from windows_queue_clock_controls import find_clock,clock_value
from windows_portable_capture import record_region, NativeManifest

def verify(exe,out,mode,manifest):
    with tempfile.TemporaryDirectory(prefix='ywd-p8-queue-',ignore_cleanup_errors=True) as scratch:
        root=Path(scratch);cfg,names=install_fixture(root)
        state=cfg/'downloads.json';original=json.loads(state.read_text())
        member=original['items'][0];removed=member['id'];target=Path(member['target'])
        data=b'P8 completed queue member: actual bytes'
        target.write_bytes(data);expected_hash=sha256(data).hexdigest()
        member.update(status='completed',queueHeld=False,total=len(data),downloaded=len(data))
        original['queues'].append({'id':'second-queue','name':'Second queue','concurrency':1})
        original['items'][0]=member
        state.write_text(json.dumps(original),encoding='utf-8')
        (cfg/'interface-design').write_text(mode+'\n',encoding='utf-8')
        env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(root/'Local'),USERPROFILE=str(root),WEBVIEW2_USER_DATA_FOLDER=str(root/'WebView2'))
        for key in ('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS','WEBVIEW2_PIPE_FOR_SCRIPT_DEBUGGER'):env.pop(key,None)
        proc=None;w=None;records=[]
        def start_app():
            nonlocal proc,w
            proc=subprocess.Popen([str(exe)],cwd=root,env=env)
            desk=Desktop(backend='uia')
            w=wait(lambda:next((x for x in desk.windows(title='You Want Download') if x.is_visible() and x.element_info.process_id==proc.pid),None),'Native app window absent',35)
            outer=w.rectangle();user32=ctypes.windll.user32
            assert user32.SetWindowPos(ctypes.c_void_p(w.handle),0,outer.left,outer.top,1000,660,0x14),'Native resize failed'
            wait(lambda:abs(w.rectangle().width()-1000)<=2 and abs(w.rectangle().height()-660)<=2,'Native compact width unavailable',8)
            w.set_focus();pick(w,'Queues',timeout=25).click_input()
            pick(w,'Open queue: '+QUEUE,timeout=12).click_input()
            # Initial keyboard tab order and visual order both start with Files.
            files=pick(w,'Files in the queue',('TabItem','Button'),False,10)
            schedule=pick(w,'Schedule',('TabItem','Button'),False,10)
            wait(lambda:tab_state(files)[0] is True and tab_state(schedule)[0] is False,'Files not initial tab',8)
            assert files.rectangle().left<schedule.rectangle().left,(files.rectangle(),schedule.rectangle())
        def stop_app():
            nonlocal proc
            if proc:
                subprocess.run(['taskkill','/pid',str(proc.pid),'/t','/f'],capture_output=True,check=False)
                try:proc.wait(timeout=12)
                except subprocess.TimeoutExpired:pass
                proc=None
        def get_state():return json.loads(state.read_text(encoding='utf-8'))
        def queue():return next(q for q in get_state()['queues'] if q['id']==QID)
        def safety(held=True):
            current=get_state()
            assert len(current['items'])==len(original['items'])
            assert sha256(target.read_bytes()).hexdigest()==expected_hash
            saved=next(i for i in current['items'] if i['id']==removed)
            assert saved['status']=='completed' and not saved.get('queueId'),saved
            assert all(i['queueId']==QID and (i.get('queueHeld',False)==held) for i in current['items'] if i['id']!=removed)
            return True
        def snap(name):
            path=out/(mode+'-'+name+'.png');w.capture_as_image().save(path)
            manifest.add_window(path,w,mode+' queue '+name,'classic','en')
        def toggle(kind):
            name={'start':'Start downloads at','stop':'Stop downloads at'}[kind]
            return pick(w,name,('CheckBox',),False,8)
        def clock(kind):
            field=find_clock(w,kind)
            return clock_value(field) if field else None
        def click(control):
            # Real pointer, not DOM/script. Scroll if accessible pattern is
            # available; otherwise keep the keyboard-focused field in view.
            try:control.iface_scroll_item.ScrollIntoView()
            except Exception:pass
            control.click_input()
        def enable(kind,on):
            before=clock(kind)
            if bool(before)!=on:click(toggle(kind))
            wait(lambda:bool(clock(kind))==on,'Clock enable state differs: '+kind,10)
        def edit(kind,value):
            control=wait(lambda:find_clock(w,kind),'Missing enabled clock '+kind,10)
            click(control);send_keys('^a'+value,with_spaces=True,pause=.08)
            wait(lambda:clock(kind)==value,'Native draft differs: '+kind,8)
        def save_weekly(start,stop,name):
            save=pick(w,'Save schedule',('Button',),False,8)
            wait(save.is_enabled,'Expected Save enabled',8);click(save)
            def committed():
                weekly=queue().get('weeklySchedule') or {}
                return weekly.get('localTime','')==start and weekly.get('endLocalTime','')==stop and bool(weekly.get('weekdays'))
            wait(committed,'Persisted weekly fields differ '+name,12)
            safety();records.append({'state':name,'start':start,'stop':stop,'weekly':queue()['weeklySchedule']})
            snap(name)
        try:
            start_app();snap('files-first')
            if mode=='v2':click(pick(w,'Queue file actions: '+names[0],('Button',),False,10))
            remove=pick(w,'Remove '+names[0]+' from queue',('Button',),False,10)
            # Keyboard action must be usable and still reflect exactly one
            # completed membership operation. Pointer focus first to avoid
            # off-window UIA SetFocus on old WebView builds.
            click(remove)
            wait(lambda:any(i['id']==removed and not i.get('queueId') for i in get_state()['items']),'Member still assigned',10)
            safety();snap('removed-file-still-on-disk')
            click(pick(w,'Schedule',('TabItem','Button'),False,10))
            wait(lambda:clock('start')=='08:30' and clock('stop')=='14:00','Saved clock pair absent',10)
            outer=w.rectangle();clip=out/(mode+'-schedule-decisions.mp4')
            with record_region(clip,(outer.left+5,outer.top+5,outer.width()-10,outer.height()-10)):
                edit('start','22:00');edit('stop','06:00')
                pick(w,'Start now',('Button',),False,8)
                # Enter in the precise clock field must neither save nor
                # release members. Check real persisted state, not just UI.
                send_keys('{ENTER}',pause=.12);time.sleep(.4)
                assert queue()['weeklySchedule']['localTime']=='08:30'
                safety();snap('overnight-draft')
                # The companion native pointer test checks fully revealed handle geometry and dragging.
                edit('stop','22:00')
                save=pick(w,'Save schedule',('Button',),True,8)
                wait(lambda:not save.is_enabled(),'Equal times must block Save',8);snap('equal-times-blocked')
                edit('stop','06:00')
                enable('start',False);save_weekly('','06:00','stop-only')
                enable('start',True);enable('stop',False);edit('start','22:07')
                save_weekly('22:07','','start-only')
                enable('stop',True);edit('stop','06:04');save_weekly('22:07','06:04','both')
            assert clip.is_file() and clip.stat().st_size>4096,'Continuous native recording missing'
            stop_app();start_app()
            click(pick(w,'Schedule',('TabItem','Button'),False,10))
            wait(lambda:clock('start')=='22:07' and clock('stop')=='06:04','Both clocks not restored after restart',14)
            safety();snap('after-restart-exact-minutes')
            # Clear using independent toggles, not a destructive action.
            enable('start',False);enable('stop',False);click(pick(w,'Save schedule',('Button',),False,8))
            wait(lambda:not any(queue().get(k) for k in ('weeklySchedule','scheduledAt','stopAt')),'Manual schedule not persisted',12)
            safety();snap('manual-no-download-deletion')
            records.append({'state':'neither','manual':True,'retained_items':len(get_state()['items'])})
            # Actual manual Start consumes the saved one-time occurrence,
            # never saves the unsaved edited minute. These existing held
            # fixtures point only to localhost port 1; release cannot reach
            # an external service. No network performance claim.
            future=datetime.now()+timedelta(hours=2)
            saved_clock=future.strftime('%H:%M');draft_clock=(future+timedelta(minutes=17)).strftime('%H:%M')
            outer=w.rectangle();manual_clip=out/(mode+'-manual-start-with-draft.mp4')
            with record_region(manual_clip,(outer.left+5,outer.top+5,outer.width()-10,outer.height()-10)):
                click(pick(w,'Once',('RadioButton',),False,8))
                enable('start',True);edit('start',saved_clock)
                click(pick(w,'Save schedule',('Button',),False,8))
                wait(lambda:bool(queue().get('scheduledAt')),'One-time start was not persisted',12)
                committed=queue()['scheduledAt'];edit('start',draft_clock)
                click(pick(w,'Start now',('Button',),False,8))
                wait(lambda:not queue().get('scheduledAt') and all(not i.get('queueHeld') for i in get_state()['items'] if i['id']!=removed),'Manual start did not release held records',12)
                wait(lambda:clock('start')==draft_clock,'Manual start consumed the editor draft',10)
                assert not queue().get('weeklySchedule') and not queue().get('stopAt')
                safety(held=False);snap('start-now-draft-preserved')
                records.append({'state':'manual-start','previous_saved_occurrence':committed,'draft_minute':draft_clock,'saved_schedule':'Manual','draft_not_saved':True})
            assert manual_clip.is_file() and manual_clip.stat().st_size>4096,'Manual start recording missing'
            return dict(interface=mode,dpi=ctypes.windll.user32.GetDpiForWindow(w.handle),cases=records,
                        removed_id=removed,retained_file_sha256=expected_hash,recording=clip.name,
                        recording_sha256=sha256(clip.read_bytes()).hexdigest(),manual_recording=manual_clip.name,manual_recording_sha256=sha256(manual_clip.read_bytes()).hexdigest(),
                        persisted_restart={'start':'22:07','end':'06:04'},enter_no_start_or_save=True)
        except Exception:
            if w:
                try:
                    snap('failure')
                    (out/(mode+'-failure-uia.json')).write_text(json.dumps([dict(name=c.window_text(),uia_name=c.element_info.name,type=c.element_info.control_type,visible=c.is_visible(),enabled=c.is_enabled(),rectangle=str(c.rectangle())) for c in w.descendants()],indent=2),encoding='utf-8')
                except Exception:pass
            raise
        finally:stop_app()

if __name__=='__main__':
    if os.name!='nt' or os.getenv('RUNNER_ENVIRONMENT')!='github-hosted':raise RuntimeError('Run only on disposable hosted Windows CI')
    p=argparse.ArgumentParser();p.add_argument('exe',type=lambda s:Path(s).resolve(strict=True));p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    digest=sha256(a.exe.read_bytes()).hexdigest();identity=a.exe.with_name('COMMIT.txt').read_text().strip()
    assert identity==os.getenv('GITHUB_SHA') and digest==a.exe.with_name('SHA256SUMS.txt').read_text().split()[0].lower()
    a.out.mkdir(parents=True,exist_ok=True)
    report=dict(commit=identity,exe_sha256=digest,run=os.getenv('GITHUB_RUN_ID'),cases=[])
    manifest=NativeManifest(a.out/'CAPTURE-MANIFEST.json',a.exe)
    try:
        for mode in ('original','v2'):report['cases'].append(verify(a.exe,a.out,mode,manifest))
    finally:(a.out/'queue-decisions-receipt.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
