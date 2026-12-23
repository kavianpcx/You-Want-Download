"""Packaged Windows UIA, real pointer/keyboard, saved disk evidence and video.

Focused on the new Save/Discard/Cancel guard; the separate native timeline and
scheduled-transfer checks continue to cover independent pointer and actual
transfer start/stop behavior. Run only on a disposable hosted CI runner.
"""
import argparse
import ctypes
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
from pywinauto import Desktop
from pywinauto.keyboard import send_keys
from windows_design_v2_qa import pick, wait
from windows_premium_compact_queue import install_fixture, QID, QUEUE
from windows_queue_clock_controls import find_clock,clock_value
from windows_nova_timeline_pointer import tab_state
from windows_portable_capture import record_region

def verify(exe,out,mode):
    with tempfile.TemporaryDirectory(prefix='ywd-queue-switch-',ignore_cleanup_errors=True) as scratch:
        root=Path(scratch);cfg,_=install_fixture(root)
        state=cfg/'downloads.json';original=json.loads(state.read_text())
        original['queues'].append({'id':'second-queue','name':'Second queue','concurrency':1})
        state.write_text(json.dumps(original),encoding='utf-8')
        (cfg/'interface-design').write_text(mode+'\n',encoding='utf-8')
        env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(root/'Local'),USERPROFILE=str(root),WEBVIEW2_USER_DATA_FOLDER=str(root/'WebView2'))
        for key in ('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS','WEBVIEW2_PIPE_FOR_SCRIPT_DEBUGGER'):env.pop(key,None)
        proc=subprocess.Popen([str(exe)],cwd=root,env=env)
        try:
            desk=Desktop(backend='uia')
            w=wait(lambda:next((x for x in desk.windows(title='You Want Download') if x.is_visible() and x.element_info.process_id==proc.pid),None),'Native app window absent',35)
            def record_state():
                data=json.loads(state.read_text(encoding='utf-8'))
                first=next(q for q in data['queues'] if q['id']==QID)
                second=next(q for q in data['queues'] if q['id']=='second-queue')
                assert not second.get('weeklySchedule') and not second.get('scheduledAt') and not second.get('stopAt')
                assert all(i['queueId']==QID and i['queueHeld'] for i in data['items'])
                return first['weeklySchedule']['localTime']
            def clock():
                c=find_clock(w,'start')
                return clock_value(c) if c else None
            def editing(value):
                field=wait(lambda:find_clock(w,'start'),'Start Edit is not visible',8)
                field.click_input();send_keys('^a'+value,with_spaces=True,pause=.08)
                wait(lambda:clock()==value,'Native Edit did not update draft to '+value,8)
            def switch(second=True):
                if mode=='v2':
                    caption='Second queue' if second else QUEUE
                    tab=pick(w,caption,('TabItem','Button'),False,10);tab.click_input()
                else:
                    # Use actual native dropdown, not an arbitrary DOM command.
                    c=pick(w,'Select queue',('ComboBox','Button'),False,10)
                    c.click_input();send_keys('{HOME}'+('{END}' if second else '')+'{ENTER}',pause=.12)
            def prompt_choice(action):
                # HTML dialog may appear as a Pane or Window in WebView2 UIA,
                # but the exact heading and action remain exposed.
                pick(w,'Unsaved schedule changes',('Text','Group','Pane','Window'),False,8)
                # The modal heading is required; choose only an in-window,
                # enabled button. Save appears both in the base and the modal;
                # identify the focused modal actions by their ancestor.
                if action=='Save schedule':
                    # Focus starts on Cancel, then Discard, then Save.
                    send_keys('{TAB}{TAB}{ENTER}',pause=.16)
                else:
                    pick(w,action,('Button',),False,8).click_input()
            user32=ctypes.windll.user32;outer=w.rectangle()
            if not user32.SetWindowPos(ctypes.c_void_p(w.handle),0,outer.left,outer.top,1000,660,0x14):raise ctypes.WinError()
            wait(lambda:abs(w.rectangle().width()-1000)<=2 and abs(w.rectangle().height()-660)<=2,'Native compact width unavailable',8)
            w.set_focus();pick(w,'Queues',timeout=25).click_input()
            pick(w,'Open queue: '+QUEUE,timeout=12).click_input()
            pick(w,'Schedule',('TabItem','Button'),False,10).click_input()
            wait(lambda:clock()=='08:30','Original saved clock did not hydrate',12)
            assert record_state()=='08:30'
            outer=w.rectangle();clip=out/(mode+'-queue-dirty-switch.mp4')
            with record_region(clip,(outer.left+5,outer.top+5,outer.width()-10,outer.height()-10)):
                editing('23:15');switch()
                pick(w,'Unsaved schedule changes',('Text','Group','Pane','Window'),False,8)
                w.capture_as_image().save(out/(mode+'-dirty-switch-prompt.png'))
                prompt_choice('Cancel')
                wait(lambda:clock()=='23:15','Cancel lost the actual draft',10)
                assert record_state()=='08:30'
                switch();prompt_choice('Discard')
                # Second queue has no schedule and must not inherit the first
                # queue's draft. Inspect actual accessible identity first.
                if mode=='v2':
                    tab=pick(w,'Second queue',('TabItem','Button'),False,10)
                    wait(lambda:tab_state(tab)[0] is True,'Second queue tab not selected',8)
                else:
                    # The exact native selected value is exposed via Value.
                    c=pick(w,'Select queue',('ComboBox','Button'),False,10)
                    def selector_value():
                        values=[str(c.window_text())]
                        try:values.append(str(c.iface_value.CurrentValue))
                        except Exception:pass
                        try:values.append(str(c.iface_legacy_iaccessible.CurrentValue))
                        except Exception:pass
                        return any('Second queue' in v for v in values)
                    wait(selector_value,'Second queue selector not active',8)
                assert record_state()=='08:30'
                switch(False);pick(w,'Schedule',('TabItem','Button'),False,10).click_input()
                wait(lambda:clock()=='08:30','Discard did not restore actual saved draft',10)
                editing('10:15');switch();prompt_choice('Save schedule')
                wait(lambda:record_state()=='10:15','Actual Save did not persist to first queue',12)
                w.capture_as_image().save(out/(mode+'-dirty-switch-saved.png'))
                time.sleep(.5)
            assert clip.is_file() and clip.stat().st_size>4096,'Continuous native recording absent'
            return dict(interface=mode,original='08:30',cancel_preserved_draft='23:15',discard_restored='08:30',saved='10:15',membership_unchanged=True,recording=clip.name,recording_sha256=sha256(clip.read_bytes()).hexdigest())
        except Exception:
            if 'w' in locals():
                try:
                    w.capture_as_image().save(out/(mode+'-dirty-switch-failed.png'))
                    (out/(mode+'-dirty-switch-failed-uia.json')).write_text(json.dumps([dict(name=c.window_text(),uia_name=c.element_info.name,type=c.element_info.control_type,visible=c.is_visible(),enabled=c.is_enabled(),rectangle=str(c.rectangle())) for c in w.descendants()],indent=2),encoding='utf-8')
                except Exception:pass
            raise
        finally:
            subprocess.run(['taskkill','/pid',str(proc.pid),'/t','/f'],capture_output=True,check=False)
            try:proc.wait(timeout=12)
            except subprocess.TimeoutExpired:pass

if __name__=='__main__':
    if os.name!='nt' or os.getenv('RUNNER_ENVIRONMENT')!='github-hosted':raise RuntimeError('Run only on disposable hosted Windows CI')
    p=argparse.ArgumentParser();p.add_argument('exe',type=lambda s:Path(s).resolve(strict=True));p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    digest=sha256(a.exe.read_bytes()).hexdigest();identity=a.exe.with_name('COMMIT.txt').read_text().strip()
    assert identity==os.getenv('GITHUB_SHA') and digest==a.exe.with_name('SHA256SUMS.txt').read_text().split()[0].lower()
    a.out.mkdir(parents=True,exist_ok=True)
    report=dict(commit=identity,exe_sha256=digest,run=os.getenv('GITHUB_RUN_ID'),cases=[])
    try:
        for mode in ('original','v2'):report['cases'].append(verify(a.exe,a.out,mode))
    finally:(a.out/'queue-switch-receipt.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
