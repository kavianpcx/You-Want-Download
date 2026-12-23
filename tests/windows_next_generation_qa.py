"""Exact clean Windows candidate: real native UIA next-generation intake and settings.

Uses isolated held download records, a direct public example URI classified without
network I/O, and Spotify recognition without metadata credentials or any stream. It
never asserts real remote service extraction support or genuine media payload integrity.
"""
import argparse
import ctypes
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
from pywinauto import Desktop,mouse
from pywinauto.uia_defines import NoPatternInterfaceError
from pywinauto.keyboard import send_keys
import win32api,win32clipboard,win32con
from windows_design_v2_qa import click, clipboard, pick, screen_mode, wait
from windows_portable_capture import NativeManifest,require_expected_receipt,write_json
from windows_premium_compact_queue import install_fixture
from native_uia_retry import descendants,read_uia
from windows_timed_traffic_controls import find_timed_traffic_field


def run(exe,out):
    if os.name!='nt' or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted':
        raise RuntimeError('Exact-package UIA QA requires disposable hosted Windows')
    commit,sha=require_expected_receipt(exe,(None,None))
    out.mkdir(parents=True,exist_ok=True)
    report={'source_commit':commit,'portable_sha256':sha,'cases':{},'limitations':['Only actual Win32/UIA/Png captures and measured display DPI. No remote media download attempted or claimed.','Spotify scenario is recognized metadata-only without credentials; no protected audio.']}
    user32=ctypes.windll.user32;desk=Desktop(backend='uia');prior=screen_mode(prefer_large=True)
    taskbar=user32.FindWindowW('Shell_TrayWnd',None);hide=bool(taskbar and user32.IsWindowVisible(taskbar))
    if hide:user32.ShowWindow(taskbar,0)
    try:
        for interface in ('original','v2'):
            evidence=out/interface;evidence.mkdir(exist_ok=True)
            manifest=NativeManifest(evidence/'CAPTURE-MANIFEST.json',exe,'Exact uninstrumented V0.6.0 Windows portable: real native UIA; isolated fixture')
            with tempfile.TemporaryDirectory(prefix='ywd-next-native-',ignore_cleanup_errors=True) as scratch:
                profile=Path(scratch);cfg,created_names=install_fixture(profile)
                fixture_names=tuple(created_names)
                (cfg/'interface-design').write_text(interface+'\n',encoding='ascii')
                db=cfg/'downloads.json';initial=json.loads(db.read_text())
                assert fixture_names==tuple(item['fileName'] for item in initial['items'])
                initial['settings']['speedLimitKiB']=512
                db.write_text(json.dumps(initial),encoding='utf-8')
                # Genuine sidecar fixture, same production schema. Only references to held
                # jobs; no remote transfer, no fabricated completed timestamps or files.
                org=cfg/'collections.json';org.write_text(json.dumps({'version':1,'collections':[],
                    'tags':[{'name':'Fixture tag','jobIds':['compact-proof-1']}],
                    'categories':[{'name':'Fixture category','jobIds':['compact-proof-2']}]}),encoding='utf-8')
                env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(profile/'Local'),USERPROFILE=str(profile),WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'))
                proc=None
                def launch():
                    nonlocal proc
                    proc=subprocess.Popen([str(exe)],cwd=profile,env=env,creationflags=subprocess.CREATE_NO_WINDOW,stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
                    return wait(lambda:next((candidate for candidate in desk.windows(title='You Want Download') if candidate.is_visible() and candidate.element_info.process_id==proc.pid),None),'Native app window absent',35)
                def stop():
                    nonlocal proc
                    if proc is not None and proc.poll() is None:
                        proc.terminate();proc.wait(timeout=10)
                try:
                    w=launch()
                    pick(w,'All downloads',('Button',),True,25)
                    def nav(label): click(w,label,('Button',),True,8)
                    def shot(name):
                        w.set_focus();r=w.rectangle();mouse.move(coords=(max(0,r.left-3),max(0,r.top-3)));time.sleep(.20)
                        path=evidence/(name+'.png');im=w.capture_as_image().convert('RGB')
                        assert im.getbbox() and not all(a==b for a,b in im.getextrema()),'Blank capture'
                        im.save(path);manifest.add_window(path,w,interface+' '+name,'classic','en');manifest.flush()
                    def resize(width,height):
                        if width>user32.GetSystemMetrics(0) or height>user32.GetSystemMetrics(1):
                            raise AssertionError('Native desktop does not contain requested frame')
                        assert user32.SetWindowPos(ctypes.c_void_p(w.handle),0,4,4,width,height,0x04)
                        time.sleep(.25)
                    def control(label,kinds=('Button',),scope=None,prefix=False,timed_field=None):
                        # Accessible controls below a scroll viewport legitimately report
                        # IsOffscreen. Find the real UIA node first, scroll its own container,
                        # then require visibility before acting. Never use DOM injection.
                        surface=scope or w
                        def find_any():
                            if timed_field:
                                return read_uia(lambda:find_timed_traffic_field(surface,timed_field))
                            def scan():
                                matches=[c for c in surface.descendants() if c.element_info.control_type in kinds and
                                        (c.window_text()==label or prefix and c.window_text().startswith(label))]
                                return next((c for c in matches if c.is_visible()),None) or next(iter(matches),None)
                            return read_uia(scan)
                        target=find_any()
                        if target is None:
                            # Offscreen AX descendants are not guaranteed to be enumerated
                            # by every WebView2 version. Scroll the visible content only.
                            frame=w.rectangle()
                            for _ in range(6):
                                mouse.scroll(coords=(frame.left+frame.width()*3//4,frame.top+frame.height()*2//3),wheel_dist=-3);time.sleep(.18)
                                target=find_any()
                                if target is not None:break
                        if target is None:target=wait(find_any,'Native accessible control not exposed: '+label,6)
                        try:target.iface_scroll_item.ScrollIntoView()
                        except Exception:pass
                        rect=target.rectangle();frame=w.rectangle()
                        if not target.is_visible() or rect.top<frame.top or rect.bottom>frame.bottom:
                            try:target.set_focus();time.sleep(.15)
                            except Exception:pass
                        # Some WebView2 text/buttons do not implement ScrollItem. Bring the
                        # actual focused control into view with ordinary wheel input, bounded.
                        for _ in range(5):
                            target=find_any() or target;rect=target.rectangle();frame=w.rectangle()
                            if target.is_visible() and rect.top>=frame.top and rect.bottom<=frame.bottom:break
                            if rect.top<frame.top:direction=3
                            else:direction=-3
                            mouse.scroll(coords=(frame.left+frame.width()*3//4,frame.top+frame.height()*2//3),wheel_dist=direction);time.sleep(.2)
                        if timed_field:
                            # Generic pick() matches only wrapper window_text;
                            # WebView2 clock edits expose their current value
                            # there. Reacquire the exact semantic control.
                            final=wait(lambda:(candidate if (candidate:=find_any()) is not None
                                                and candidate.is_visible() and candidate.is_enabled() else None),
                                       'Exact timed field not visible: '+label,6)
                            rect=final.rectangle();frame=w.rectangle()
                            assert rect.width()>10 and rect.height()>10 and frame.top<=rect.top<rect.bottom<=frame.bottom
                            return final
                        return pick(surface,label,kinds,prefix,5)
                    def act(label,kinds=('Button',),scope=None,prefix=False):
                        target=control(label,kinds,scope,prefix);target.click_input();return target
                    def enter(label,value,kinds=('Edit',),scope=None,timed_field=None):
                        # P8 failed in the Windows clipboard helper, before the
                        # application received "128". Use genuine native
                        # keyboard entry for ordinary fixture text and numbers;
                        # retain clipboard for complex/Unicode input.
                        w.set_focus()
                        target=control(label,kinds,scope,timed_field=timed_field)
                        if timed_field:
                            # Use pointer input on the resolved, visible field;
                            # native keyboard focus must then be observed below.
                            target.click_input()
                        else:target.set_focus()
                        def focused_edit():
                            # HTML numeric inputs and editable comboboxes may
                            # expose a Spinner/ComboBox parent and an Edit child.
                            # Only accept focus inside this exact named control,
                            # never an arbitrary focused edit elsewhere.
                            candidates=[target]+descendants(target,control_type='Edit')
                            return next((c for c in candidates if c.is_enabled() and c.element_info.element.CurrentHasKeyboardFocus
                                         and user32.GetForegroundWindow()==w.handle),None)
                        receiver=wait(focused_edit,'Exact editable control did not receive native keyboard focus: '+label,6)
                        # Avoid interpreting pywinauto special-key grammar as
                        # literal text. Unicode/complex punctuation retains
                        # the original clipboard path. Numeric text uses
                        # ordinary digit key codes, not a ValuePattern setter.
                        simple_ascii=value.isascii() and all(32<=ord(ch)<=126 and ch not in '+^%~{}[]()' for ch in value)
                        if simple_ascii:
                            send_keys('^a{BACKSPACE}',pause=.08)
                            send_keys(value,with_spaces=True,pause=.025,vk_packet=not value.isdecimal())
                        else:
                            clipboard(w,value);send_keys('^a^v',pause=.08)
                        # Prove the field actually received the requested
                        # value before continuing to Apply or other actions.
                        # Read the focused element's real UIA ValuePattern,
                        # or its exact named Spinner's numeric RangeValue.
                        def entered_value():
                            for candidate in (receiver,target):
                                try:
                                    if str(candidate.iface_value.CurrentValue)==value:return True
                                except NoPatternInterfaceError:
                                    pass
                                if value.isdecimal():
                                    try:
                                        if candidate.iface_range_value.CurrentValue==int(value):return True
                                    except NoPatternInterfaceError:
                                        pass
                            return False
                        wait(entered_value,'Exact native field value did not match entered fixture: '+label,6)
                    def text_found(label,prefix=False,scope=None):return control(label,('Text','Heading','Header','HeaderItem','DataItem','Group'),scope,prefix)
                    def container(title,action,kind=('Text','Heading','Header','DataItem')):
                        # Unique scoped action under the exact card/fieldset title.
                        node=control(title,kind);parent=node.parent()
                        for _ in range(6):
                            matches=[c for c in descendants(parent,control_type='Button') if c.is_visible() and c.window_text()==action]
                            if len(matches)==1:return parent
                            parent=parent.parent()
                        raise AssertionError('Unique scoped '+action+' absent for '+title)
                    def verify_held():
                        snapshot=json.loads(db.read_text());assert {i['id'] for i in snapshot['items']}=={i['id'] for i in initial['items']}
                        assert all(i['queueHeld'] for i in snapshot['items']),'Review action released a held file'
                    disclosure=('Button','Group','Text','Hyperlink','Custom','TreeItem')
                    case=report['cases'].setdefault(interface,{})
                    resize(1440,900)
                    assert not any(c.window_text()=='Media' and c.is_visible() and c.element_info.control_type=='Button' for c in descendants(w)), 'Unexpected permanent Media destination'
                    act('Add URL');pick(w,'Links',('Edit',),False,8);shot('media-empty-1440x900')
                    # Classification-only direct link on reserved domain; no admission.
                    enter('Links','https://files.example/ordinary.zip');pick(w,'Download now',('Button',),False,12)
                    # Normal typed multiline entry, not paste-triggered collapse.
                    # Ctrl+Enter moves to review, never admits an ordinary download.
                    typed=control('Links',('Edit',));typed.set_focus()
                    wait(lambda:typed.element_info.element.CurrentHasKeyboardFocus,
                         'Exact Links textbox not focused before Ctrl+Enter',6)
                    send_keys('^{ENTER}',pause=.12)
                    pick(w,'Edit link',('Button',),False,8)
                    pick(w,'Download now',('Button',),False,8)
                    verify_held();assert not list((profile/'Downloads').iterdir())
                    shot('direct-link-preserves-add-url');case['direct_classification']='pass';case['direct_ctrl_enter_no_admission']=True
                    send_keys('{ESC}',pause=.12);act('Add URL')
                    # Metadata-only Spotify branch, explicit inspection; never open source or download protected material.
                    enter('Links','https://open.spotify.com/track/fixture');act('Configure selected media')
                    pick(w,'Open in Spotify',('Button',),False,12)
                    assert not any(c.window_text()=='Download now' and c.is_visible() and c.is_enabled() for c in descendants(w)),'Spotify incorrectly offers protected media download'
                    shot('spotify-metadata-only');case['spotify_no_download']='pass'
                    send_keys('{ESC}',pause=.12)
                    nav('Settings')
                    # Original also exposes a Downloads menubar Button; choose
                    # the actual settings TabItem, as the independent theme
                    # gallery did successfully on this exact P2 build.
                    act('Downloads',('TabItem',))
                    try:
                        control('Default download action',('ComboBox',))
                        # No remote source extraction or tool download/install.
                        act('Optional media components',disclosure);text_found('yt-dlp')
                        control('Review install',('Button',));shot('optional-media-component-status-no-install');text_found('FFmpeg')
                    except Exception:
                        shot('optional-component-control-not-found-diagnostic')
                        case['optional_component_failure_uia']=[(c.element_info.control_type,c.window_text(),c.is_visible()) for c in descendants(w) if c.window_text()][:180]
                        raise
                    act('Optional media components',disclosure)
                    # Exact component availability / launch route only. Opening a review
                    # may contact publisher metadata, so do not click Review install here.
                    act('Media presets',disclosure);act('New preset');enter('Name','Fixture audio preference')
                    shot('media-preset-draft');act('Save preset')
                    preset_path=cfg/'media-presets.json'
                    wait(lambda:preset_path.is_file() and any(p['name']=='Fixture audio preference' for p in json.loads(preset_path.read_text())['presets']),'Media preset not persisted',10)
                    presets=container('Fixture audio preference','Edit');act('Edit',scope=presets);enter('Name','Fixture audio edited');act('Save preset')
                    wait(lambda:any(p['name']=='Fixture audio edited' for p in json.loads(preset_path.read_text())['presets']),'Edited media preset not persisted',10)
                    presets=container('Fixture audio edited','Use preset');act('Use preset',scope=presets)
                    text_found('Preset selected; unavailable choices must be reviewed.');shot('media-preset-applied-no-transfer')
                    verify_held();case['media_presets_create_edit_apply']='pass'
                    act('Media presets',disclosure);case['optional_component_status']='pass-no-install'
                    # Native collection create, persist, delete only metadata.
                    nav('Collections');click(w,'New collection',('Button',),False,8)
                    enter('Name','Fixture documents');click(w,'Save collection',('Button',),False,8)
                    pick(w,'View downloads: Fixture documents',('Button',),False,8);shot('created-collection');case['collection_create']='pass'
                    for title,filename,case_id in [('Fixture tag',fixture_names[0],'tag_view'),('Fixture category',fixture_names[1],'category_view')]:
                        entry=control('View downloads: '+title,('Button',));scope=entry.parent();assert not any(c.window_text().startswith('Manage collection: ') and c.is_visible() for c in descendants(scope)),'Built-in named view offers collection management'
                        act('View downloads: '+title);text_found(title);text_found('Collection: '+title,prefix=True)
                        # WebView2 can flatten table-cell static text into the
                        # accessibility row. Every real row exposes an exact
                        # accessible selection checkbox (shared by both layouts).
                        # Require the expected actual row, and no unrelated
                        # fixture rows, rather than only the collection title.
                        try:
                            control('Select '+filename,('CheckBox',))
                            for other in fixture_names:
                                if other!=filename:
                                    assert not any(c.window_text()=='Select '+other and c.is_visible()
                                                   for c in descendants(w,control_type='CheckBox')), 'Unexpected file in filtered collection: '+other
                        except Exception:
                            shot(case_id+'-row-control-diagnostic')
                            case[case_id+'_failure_uia']=[(c.element_info.control_type,c.window_text(),c.is_visible()) for c in descendants(w) if c.window_text()][:180]
                            raise
                        shot(case_id+'-filtered')
                        verify_held();case[case_id]='pass';act('Show all downloads');nav('Collections')
                    built=control('View downloads: Large files',('Button',)).parent();assert not any(c.window_text().startswith('Manage collection: ') and c.is_visible() for c in descendants(built)),'Virtual view offers management'
                    act('View downloads: Large files');text_found('Large files');text_found('Collection: Large files · 0 files')
                    # The prior P14 job did not capture the failed empty state.
                    # Always preserve the native pixels before its AX assertion,
                    # and an exact role/name dump if the assertion fails.
                    shot('virtual-large-files-empty')
                    try:
                        control('No downloads match this collection',('Heading','Text'))
                        for name in fixture_names:
                            assert not any(c.window_text()=='Select '+name and c.is_visible()
                                           for c in descendants(w,control_type='CheckBox')), 'Unexpected file in empty virtual collection: '+name
                    except Exception:
                        shot('virtual-large-files-empty-diagnostic')
                        case['virtual_view_failure_uia']=[(c.element_info.control_type,c.window_text(),c.is_visible())
                            for c in descendants(w) if c.window_text()][:180]
                        raise
                    verify_held();case['virtual_view']='pass';act('Show all downloads');nav('Collections')
                    # Rules are real persisted settings; preview deliberately never creates a job.
                    act('Smart rules');act('New rule');enter('Name','Fixture ZIP rule');enter('File extensions (comma separated)','zip');act('Add action',('ComboBox',));send_keys('t{ENTER}',pause=.12);enter('Tags','Fixture reviewed')
                    shot('smart-rule-draft');act('Save rule')
                    wait(lambda:any(r['name']=='Fixture ZIP rule' for r in json.loads(org.read_text()).get('smartRules',[])),'Smart rule not saved',10)
                    act('Test rules');enter('URL','https://files.example/fixture.zip')
                    assert not any(c.window_text()=='Filename' and c.is_visible() for c in descendants(w,control_type='Edit')), 'Optional sample fields visible initially'
                    act('Add sample details',('Button','Group','Text','Custom'));enter('Filename','fixture.zip')
                    sample_destination=profile/'Downloads'/'preview-do-not-create'
                    enter('Explicit destination (optional)',str(sample_destination))
                    before_rule_preview=org.read_bytes()
                    act('Preview');text_found('Fixture ZIP rule');text_found('Tags: Fixture reviewed',prefix=True);text_found('Destination: '+str(sample_destination))
                    shot('smart-rule-preview-no-job');verify_held();assert not sample_destination.exists() and not list((profile/'Downloads').iterdir()) and org.read_bytes()==before_rule_preview
                    case['smart_rule_create_preview']='pass';case['smart_rule_preview_no_file_side_effect']=True;act('Close')
                    # Network traffic profiles use real persisted engine settings; no transfer changes.
                    nav('Settings');act('Network' if interface=='v2' else 'Connection',('TabItem','Button'))
                    text_found('Bandwidth and traffic modes');custom=control('Custom limits',('Group','Text','Heading','Header'))
                    custom_group=custom if custom.element_info.control_type=='Group' else custom.parent()
                    for _ in range(4):
                        if len([c for c in descendants(custom_group) if c.window_text()=='Per-file ceiling (KiB/s; 0 = unlimited)' and c.element_info.control_type in ('Edit','Spinner')])==1:break
                        custom_group=custom_group.parent()
                    enter('Per-file ceiling (KiB/s; 0 = unlimited)','128',('Edit','Spinner'),scope=custom_group)
                    text_found('Current traffic mode: Balanced')
                    act('Save custom limits');wait(lambda:json.loads(db.read_text()).get('trafficProfiles',{}).get('custom',{}).get('speedLimitKiB')==128,'Custom traffic profile not saved',10)
                    assert json.loads(db.read_text()).get('trafficMode','balanced') in ('','balanced')
                    text_found('Current traffic mode: Balanced')
                    text_found('Effective ceiling at last check (future transfers):')
                    text_found('512 KiB/s')
                    # WebView2 may expose one paragraph text node or separate
                    # children; both must still identify the actual cap source.
                    reason=text_found('Limited by:',prefix=True)
                    reason_scope=reason.parent()
                    reason_text=' '.join(c.window_text() for c in [reason,reason_scope]+descendants(reason_scope))
                    assert 'Configured limit' in reason_text,reason_text
                    shot('network-traffic-profiles');verify_held();case['traffic_profiles']='pass'
                    # Real timed-ceiling control persists the selected local-clock
                    # interval; held transfers must stay held. Pacing is separately
                    # measured by the actual HTTP engine regression.
                    text_found('Timed per-file ceiling')
                    act('Enable weekly ceiling',('CheckBox',))
                    act('Apply timed ceiling')
                    def timed_saved():
                        value=json.loads(db.read_text()).get('trafficSchedule',{})
                        return value.get('enabled') and value.get('startMinute')==1320 and value.get('endMinute')==360 and value.get('speedLimitKiB')==512 and value.get('weekdays')==list(range(7))
                    wait(timed_saved,'Timed ceiling configuration was not saved',10)
                    shot('network-timed-ceiling');verify_held();case['timed_ceiling_persistence']='pass'
                    # Exercise an overlapping timed cap using the real local clock,
                    # not a mocked engine status and not a midnight-only schedule.
                    minute=time.localtime().tm_hour*60+time.localtime().tm_min
                    def clock(value):return f'{(value%1440)//60:02d}:{value%60:02d}'
                    try:
                        enter('Start time',clock(minute-30),timed_field='start')
                        enter('End time',clock(minute+30),timed_field='end')
                        enter('Per-file ceiling (KiB/s)','64',('Edit','Spinner'),timed_field='limit')
                        act('Apply timed ceiling')
                        def overlap_saved():
                            schedule=json.loads(db.read_text()).get('trafficSchedule',{})
                            return (schedule.get('enabled') and schedule.get('startMinute')==(minute-30)%1440
                                    and schedule.get('endMinute')==(minute+30)%1440
                                    and schedule.get('speedLimitKiB')==64 and schedule.get('weekdays')==list(range(7)))
                        wait(overlap_saved,'Exact overlapping timed ceiling not saved',10)
                    except Exception:
                        shot('network-timed-ceiling-diagnostic')
                        case['timed_field_failure_uia']=[(c.element_info.control_type,c.window_text(),
                            c.element_info.name,getattr(c.element_info,'automation_id',''),c.is_visible(),str(c.rectangle()))
                            for c in descendants(w) if c.element_info.control_type in ('Edit','Spinner','Text')]
                        raise
                    text_found('64 KiB/s')
                    reason=text_found('Limited by:',prefix=True);reason_scope=reason.parent()
                    reason_text=' '.join(c.window_text() for c in [reason,reason_scope]+descendants(reason_scope))
                    assert 'Timed ceiling' in reason_text,reason_text
                    shot('network-balanced-timed-effective')
                    verify_held();case['effective_timed_cap_reason']='pass';nav('Collections')
                    # Change traffic mode through the actual status selector and verify its persisted state later.
                    traffic=pick(w,'Traffic mode',('ComboBox','Button'),False,8);traffic.click_input();send_keys('{HOME}{DOWN}{DOWN}{ENTER}',pause=.12) # Balanced → Maximum → Background
                    wait(lambda:json.loads(db.read_text()).get('trafficMode')=='background','Traffic mode was not persisted',8)
                    case['traffic_mode_persistence']='pass';shot('background-mode-collections')
                    resize(800,560);shot('collections-compact-800x560');nav('All downloads');act('Add URL')
                    # No wheel/focus recovery here: a newly selected workspace must
                    # reveal its primary input immediately. Capture actual native
                    # pixels/UIA if it does not, rather than losing the failed state.
                    try:
                        pick(w,'Links',('Edit',),False,8)
                        shot('media-compact-800x560')
                    except Exception:
                        shot('media-compact-800x560-diagnostic')
                        case['compact_media_failure_uia']=[(c.element_info.control_type,c.window_text(),c.is_visible(),str(c.rectangle())) for c in descendants(w) if c.window_text()][:180]
                        raise
                    send_keys('{ESC}',pause=.12)
                    case['compact']='pass'
                    if interface=='original':
                        resize(1440,900);nav('All downloads');act('Customize table columns')
                        text_found('Table columns');act('Priority',('CheckBox',));shot('original-custom-columns-dialog');act('Done')
                        control('Sort by Priority',('Button','HeaderItem','Header'));shot('original-custom-columns-table');case['original_columns']='pass'
                        act('View',disclosure);act('Customize toolbar…');text_found('Customize Original toolbar');shot('original-toolbar-options');act('Cancel');verify_held();case['original_toolbar']='pass'
                    else:
                        resize(800,560);nav('All downloads');shot('premium-compact-all-downloads-before-inspector')
                        # WebView2 exposes the file cell as a DataItem beginning
                        # with the exact selection checkbox's accessible name.
                        # The visible text alone is not a separate accessible
                        # control at compact widths. Activate the actual file
                        # cell, not its checkbox; verify the exact inspector
                        # subject, never an arbitrary visible Close button.
                        sample=next(i for i in initial['items'] if i['id']=='compact-proof-1')
                        assert sample['fileName']==fixture_names[0]
                        selected_name='Select '+sample['fileName']
                        expected_subject='Download details '+sample['fileName']
                        def inspector_region():
                            def scan():
                                for candidate in descendants(w):
                                    if candidate.element_info.control_type not in ('Group','Pane','Document') or not candidate.is_visible():continue
                                    if candidate.window_text()!=expected_subject:continue
                                    if any(child.is_visible() and child.window_text()=='Close details' for child in descendants(candidate,control_type='Button')):
                                        return candidate
                                return None
                            return read_uia(scan)
                        try:
                            checkbox=pick(w,selected_name,('CheckBox',),False,8)
                            checkrect=checkbox.rectangle()
                            def exact_cell():
                                # The failed P9 artifact exposes both an
                                # outer DataItem row and inner file cell with
                                # the exact checkbox name prefix. Pick the
                                # smallest unique real cell containing this
                                # checkbox, never another download's row.
                                candidates=[]
                                for node in descendants(w,control_type='DataItem'):
                                    if not node.is_visible() or not node.window_text().startswith(selected_name+' '):continue
                                    r=node.rectangle()
                                    if r.left<=checkrect.left<checkrect.right<=r.right and r.top<=checkrect.top<checkrect.bottom<=r.bottom:
                                        # Geometry ties the exact accessible
                                        # checkbox to the named cell even on
                                        # WebView versions that flatten the
                                        # checkbox's nested parent wrapper.
                                        candidates.append((r.width()*r.height(),node))
                                candidates.sort(key=lambda item:item[0])
                                if not candidates or len(candidates)>1 and candidates[0][0]==candidates[1][0]:return None
                                return candidates[0][1]
                            row=wait(lambda:read_uia(exact_cell),'Exact native file cell missing: '+selected_name,8)
                            rect=row.rectangle()
                            assert rect.width()>120 and rect.left<=checkrect.left<checkrect.right<=rect.right, 'Exact file cell does not contain expected checkbox'
                            click_x=110
                            assert rect.left+click_x>checkrect.right and rect.left+click_x<rect.right, 'File activation point overlaps selection checkbox'
                            # Real pointer click using the same proven native cell
                            # targeting as the continuous resize video fixture.
                            row.click_input(coords=(click_x,max(4,rect.height()//2)))
                            details=wait(inspector_region,'Exact compact inspector did not open: '+expected_subject,12)
                            shot('premium-compact-details-inspector')
                            copies={'Copy filename':sample['fileName'],'Copy folder path':sample['directory'],'Copy source URL':sample.get('mirrorUrl') or sample['url']}
                            for label,value in copies.items():
                                # Set a different sentinel first, then click the exact named action
                                # in the inspector and verify actual Unicode clipboard readback.
                                clipboard(w,'QA sentinel that differs from every copied target')
                                act(label,scope=details)
                                def copied_value():
                                    try:
                                        win32clipboard.OpenClipboard(w.handle)
                                        try:return win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)==value
                                        finally:win32clipboard.CloseClipboard()
                                    except Exception:return False
                                wait(copied_value,'Native inspector copy target did not match '+label,6)
                            case['compact_inspector_target_id']=sample['id']
                            case['compact_inspector_target_file']=sample['fileName']
                            case['compact_inspector_exact_clipboard_targets']=list(copies)
                            close=pick(details,'Close details',('Button',),False,5);close.click_input()
                            wait(lambda:not inspector_region(),'Exact compact inspector did not dismiss',8)
                            verify_held();case['compact_inspector']='pass'
                        except Exception:
                            try:shot('compact-inspector-diagnostic')
                            except Exception:pass
                            lines=[]
                            for c in descendants(w):
                                try:
                                    if c.is_visible():lines.append(f'{c.element_info.control_type} {c.window_text()!r} rect={c.rectangle()}')
                                except Exception:pass
                            (evidence/'compact-inspector-diagnostic.txt').write_text('\n'.join(lines),encoding='utf-8')
                            raise
                    # Genuine native mini window: global command, real HWND,
                    # measured DPI, topmost extended style, and restoration.
                    resize(1440,900);normal=w.rectangle();normal_size=(normal.width(),normal.height())
                    send_keys('^k',pause=.15)
                    # ARIA comboboxes use aria-activedescendant: WebView2 can expose
                    # accessibility focus on the active option instead of the edit.
                    # Click the actual input, use keys and verify its ValuePattern
                    # plus the exact filtered option; do not rely on raw UIA
                    # CurrentHasKeyboardFocus of the combobox.
                    command_label='Search commands or paste link' if interface=='original' else 'Search or paste a link'
                    def command_diagnostic():
                        try:shot('command-focus-diagnostic')
                        except Exception:pass
                        lines=[]
                        for c in descendants(w):
                            try:
                                if c.is_visible():
                                    lines.append(f'{c.element_info.control_type} {c.window_text()!r} focused={c.element_info.element.CurrentHasKeyboardFocus} rect={c.rectangle()}')
                            except Exception:pass
                        (evidence/'command-focus-diagnostic.txt').write_text('\n'.join(lines),encoding='utf-8')
                    try:
                        # WebView2 presents the V2 modal as an exact named Window.
                        # P12 proved typing was successful, but the ComboBox's
                        # UIA Name changed from its label to the actual query
                        # 'Mini Mode', and virtual focus moved to Mini Mode Tools.
                        # Keep the Original's already-proven input path and
                        # inspect the V2 input strictly inside the real modal.
                        def command_scope():
                            return w if interface=='original' else pick(w,'Commands',('Window',),False,4)
                        def command_field(typed=False):
                            scope=command_scope()
                            if interface=='original' or not typed:
                                return pick(scope,command_label,('Edit','ComboBox'),False,8)
                            fields=[c for c in descendants(scope) if c.is_visible()
                                and c.element_info.control_type in ('Edit','ComboBox')
                                and c.window_text() in (command_label,'Mini Mode')]
                            return next((c for c in fields if c.element_info.control_type=='ComboBox'),None) or next(iter(fields),None)
                        def selected_v2_option():
                            option=pick(command_scope(),'Mini Mode Tools',('ListItem','DataItem','Text'),False,3)
                            if not option.is_visible():return None
                            try:
                                if option.iface_selection_item.CurrentIsSelected:return option
                            except NoPatternInterfaceError:pass
                            return option if option.element_info.element.CurrentHasKeyboardFocus else None
                        field=command_field();field.click_input()
                        assert user32.GetForegroundWindow()==w.handle,'Command palette not foreground'
                        send_keys('^a{BACKSPACE}',pause=.08)
                        send_keys('Mini Mode',with_spaces=True,pause=.035,vk_packet=True)
                        def command_entered():
                            fresh=command_field(typed=True)
                            if fresh is None:return False
                            for c in [fresh]+descendants(fresh,control_type='Edit'):
                                try:
                                    if str(c.iface_value.CurrentValue)=='Mini Mode':
                                        case['mini_command_readback']='native exact value pattern'
                                        return True
                                except NoPatternInterfaceError:pass
                            # Some WebView2 versions expose the literal input
                            # value as the ComboBox Name rather than ValuePattern.
                            # Only accept that actual typed name in the exact
                            # Commands modal together with the actual selected
                            # matching command, not the titlebar or random text.
                            if interface=='v2' and fresh.element_info.control_type=='ComboBox' and fresh.window_text()=='Mini Mode' and selected_v2_option():
                                case['mini_command_readback']='native typed ComboBox name and selected exact option'
                                return True
                            return False
                        wait(command_entered,'Command field did not receive exact typed text',6)
                        if interface=='v2':
                            wait(selected_v2_option,'Exact Mini Mode Tools command is not selected',6)
                        else:
                            command_option=pick(w,'Mini Mode',('ListItem','DataItem','Text'),True,8)
                            assert command_option.is_visible()
                        shot('mini-command-filtered')
                        field=command_field(typed=True);assert field is not None
                        field.click_input()
                        if interface=='v2':wait(selected_v2_option,'Exact Mini Mode Tools lost selection before Enter',5)
                        assert user32.GetForegroundWindow()==w.handle,'Command palette lost foreground before Enter'
                        send_keys('{ENTER}',pause=.1)
                    except Exception:
                        command_diagnostic()
                        raise
                    pick(w,'Restore main window',('Button',),False,12)
                    def mini_size():
                        rr=w.rectangle();dpi=user32.GetDpiForWindow(w.handle)
                        logical=(rr.width()*96/dpi,rr.height()*96/dpi) if dpi else (rr.width(),rr.height())
                        idle=any(c.window_text()=='No active downloads · 0 B/s' and c.is_visible() for c in descendants(w))
                        expected=(104,138) if idle else (190,300)
                        return (rr,dpi,logical) if 300<=logical[0]<=430 and expected[0]<=logical[1]<=expected[1] else None
                    rr,dpi,logical=wait(mini_size,'Mini Mode did not shrink the real native HWND',8)
                    case['mini_window']={'dpi':dpi,'logical_size':logical,'native_size':(rr.width(),rr.height())}
                    click(w,'Always on top',('Button',),False,8)
                    wait(lambda:bool(user32.GetWindowLongW(w.handle,-20)&8),'Always-on-top Win32 flag not set',6)
                    shot('mini-window-pinned');click(w,'Restore main window',('Button',),False,8)
                    wait(lambda:abs(w.rectangle().width()-normal_size[0])<=4 and abs(w.rectangle().height()-normal_size[1])<=4,'Native main geometry not restored',8)
                    assert not (user32.GetWindowLongW(w.handle,-20)&8),'Main window remained always on top'
                    case['mini_restore']='pass'
                    # Restart the exact package and check the *last* committed
                    # traffic schedule. The later 64 KiB/s overlapping window
                    # intentionally replaced the initial 22:00–06:00,512 fixture.
                    # Never require a stale earlier schedule or accept an
                    # arbitrary nonempty replacement.
                    assert overlap_saved(), 'Exact overlapping schedule changed before restart'
                    case['timed_ceiling_before_restart']=json.loads(db.read_text())['trafficSchedule']
                    stop();w=launch();nav('Collections');pick(w,'View downloads: Fixture documents',('Button',),False,12)
                    wait(lambda:json.loads(db.read_text()).get('trafficMode')=='background','Traffic mode reset on app restart',8)
                    try:
                        wait(overlap_saved,'Last committed overlapping timed ceiling reset on application restart',8)
                        after=json.loads(db.read_text()).get('trafficSchedule',{})
                        assert after==case['timed_ceiling_before_restart'],(after,case['timed_ceiling_before_restart'])
                        case['timed_ceiling_after_restart']=after
                        case['timed_ceiling_restart']='pass'
                    except Exception:
                        case['timed_ceiling_after_restart']=json.loads(db.read_text()).get('trafficSchedule',{})
                        shot('timed-ceiling-restart-diagnostic')
                        raise
                    # Only the exact created manual card has this title; locate its action,
                    # not a generic Delete control that could target another collection.
                    title=pick(w,'View downloads: Fixture documents',('Button',),False,8);card=title.parent()
                    for _ in range(4):
                        managers=[c for c in descendants(card) if c.is_visible() and c.window_text()=='Manage collection: Fixture documents']
                        if len(managers)==1:break
                        card=card.parent()
                    assert len(managers)==1,'Created collection management action not uniquely scoped'
                    # The anchored overlay lives outside the card's clipping viewport. Exact
                    # accessible action names bind this menu to its owning collection.
                    manager=managers[0];manager.click_input()
                    try:
                        delete=pick(w,'Delete collection: Fixture documents',('Button',),False,8)
                        assert delete.is_visible()
                        shot('collection-menu-after-restart')
                        # Verify keyboard Escape cancels the real popup, then keyboard
                        # Space opens the same accessible trigger again.
                        send_keys('{ESC}',pause=.12)
                        wait(lambda:not any(c.window_text()=='Delete collection: Fixture documents' and c.is_visible() for c in descendants(w)),'Collection menu did not close on Escape',6)
                        manager=pick(w,'Manage collection: Fixture documents',('Button',),False,8);manager.set_focus();send_keys('{SPACE}',pause=.12)
                        delete=pick(w,'Delete collection: Fixture documents',('Button',),False,8)
                        delete.click_input();click(w,'Delete collection',('Button',),False,8)
                    except Exception:
                        shot('collection-menu-failed')
                        write_json(evidence/'collection-menu-uia.json',[{'name':c.window_text(),'type':c.element_info.control_type,'visible':c.is_visible(),'rect':str(c.rectangle())} for c in descendants(w)])
                        raise
                    wait(lambda:not any(c.window_text()=='View downloads: Fixture documents' and c.is_visible() for c in descendants(w)),'Deleted collection still present',8)
                    after=json.loads(db.read_text());assert {i['id'] for i in after['items']}=={i['id'] for i in initial['items']}
                    assert all(i['queueHeld'] for i in after['items']),'Mode or collection action unintentionally released held downloads'
                    case['restart_nondestructive_delete']='pass';shot('deleted-collection')
                finally:stop();manifest.flush();write_json(out/'run-notes.json',report)
    finally:
        if hide:user32.ShowWindow(taskbar,5)
        if prior:win32api.ChangeDisplaySettings(prior,0)
        write_json(out/'run-notes.json',report)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('exe',type=Path);parser.add_argument('--out',required=True,type=Path);args=parser.parse_args();run(args.exe.resolve(strict=True),args.out.resolve())
