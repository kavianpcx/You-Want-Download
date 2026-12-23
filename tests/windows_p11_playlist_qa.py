"""Non-distributable playlist fixture build; genuine packaged Wails UI and engine.
Only the resolver metadata and sentinel-host byte transport are deterministic.
No Wails bridge calls, injected browser state, fake history, or provider contact.
"""
import argparse
from contextlib import contextmanager
import ctypes
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
import win32api,win32clipboard,win32con
from pywinauto import Desktop, mouse
from pywinauto.keyboard import send_keys
from windows_design_v2_qa import clipboard,pick,click
from windows_next_wikimedia_qa import element_visible,native_control,focus_native
from native_uia_retry import read_uia
from windows_design_v2_qa import screen_mode, wait
from windows_next_wikimedia_qa import seed
from windows_next_mediajobs_qa import read_shared_json,actual_tool,run_tool
from windows_portable_capture import NativeManifest,require_expected_receipt,record_region,write_json
from windows_v061_mixed_review import native_checkbox_pixels

MP4_HASH='433e5c3f2768486a03462de7bfc5454a87725f32a13c6da2f9a296e1b3722aae'
WEBM_HASH='5f7450fa8560a249bec83307b6946808f6dc15fdb6ca41f0917e367c00166445'
HOST='https://www.youtube.com/'
def video(n):return HOST+f'watch?v=YWDQA{n:06}'
def playlist(n):return HOST+f'playlist?list=YWDQAPL{n:06}'
def watch_playlist(n=2,size=10):return video(n)+f'&list=YWDQAPL{size:06}'

class ActualPackagedApp:
    """Actual packaged native window. Only UI Automation and actual keys/pointer.
    No remote-debugging dependency; the original failure showed this endpoint
    unavailable despite a healthy main window. No bridge or DOM state mutation."""
    def __init__(self, exe,profile,cfg,db,download,log):
        self.exe,self.profile,self.cfg,self.db,self.download,self.log=exe,profile,cfg,db,download,log
        self.proc=None
        self.trace=[]
        self.retry_gate_enabled=False
        self.retry_gate=(profile/'retry-release').resolve()
    def connect(self):
        env=dict(os.environ,APPDATA=str(self.cfg.parent),LOCALAPPDATA=str(self.profile/'Local'),USERPROFILE=str(self.profile),WEBVIEW2_USER_DATA_FOLDER=str(self.profile/'WebView2'),YWD_PLAYLIST_QA='deterministic-v1',YWD_PLAYLIST_QA_LOG=str(self.log))
        env.pop('YWD_PLAYLIST_QA_RETRY_GATE',None)
        if self.retry_gate_enabled:env['YWD_PLAYLIST_QA_RETRY_GATE']=str(self.retry_gate)
        for key in ('HTTP_PROXY','HTTPS_PROXY','ALL_PROXY','http_proxy','https_proxy','all_proxy'):env.pop(key,None)
        self.proc=subprocess.Popen([str(self.exe)],cwd=self.profile,env=env,creationflags=subprocess.CREATE_NO_WINDOW,stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
        self.w=wait(lambda:next((w for w in Desktop(backend='uia').windows(title='You Want Download') if w.is_visible() and w.element_info.process_id==self.proc.pid),None),'Native fixture package window absent',35)
        pick(self.w,'All downloads',('Button',),True,25)
        user32=ctypes.windll.user32
        if user32.GetSystemMetrics(0)>=1440 and user32.GetSystemMetrics(1)>=900:
            assert user32.SetWindowPos(ctypes.c_void_p(self.w.handle),0,4,4,1440,900,0x04)
        self.w.set_focus()
        return self.w
    def close(self):
        if self.proc is not None and self.proc.poll() is None:self.proc.terminate();self.proc.wait(timeout=15)
    def payloads(self):
        return [r for r in self.log.read_text().splitlines() if r.startswith(('HEAD\t','GET\t','GET-probe\t'))] if self.log.exists() else []
    def no_jobs(self):
        assert read_shared_json(self.db)['items']==[]
        assert not list(self.download.iterdir())
        assert not self.payloads(),self.payloads()
    def shot(self,name,evidence,manifest,shell,keep_pointer=False):
        r=self.w.rectangle()
        if not keep_pointer:mouse.move(coords=(max(0,r.left-3),max(0,r.top-3)))
        time.sleep(.12)
        p=evidence/(name+'.png');im=self.w.capture_as_image().convert('RGB');assert im.getbbox() and not all(a==b for a,b in im.getextrema()),'Blank native capture'
        im.save(p);manifest.add_window(p,self.w,shell+' controlled fixture '+name,'classic',getattr(self,'language','en'));return p

TEXT=('Text','DataItem','Heading','Group','StatusBar','ListItem','Custom')
BUTTON=('Button','Group','Custom','TreeItem','Text')
def exists(w,label,kinds=TEXT,fragment=False):
    return element_visible(w,label,kinds,fragment)
def visible(w,label,kinds=TEXT,fragment=False,timeout=20):
    return wait(lambda:exists(w,label,kinds,fragment),'Native text/control missing: '+label,timeout)
def activate(w,label,kinds=('Button',)):
    target=focus_native(w,label,kinds,15);send_keys('{ENTER}',pause=.12);return target
def activate_summary(w,label):
    # WebView2 summary exposes native UIA Group/TreeItem in some builds.
    target=native_control(w,label,BUTTON,15);target.click_input();time.sleep(.12)
def scan(w,predicate):
    return read_uia(lambda:next((c for c in w.descendants() if c.is_visible() and predicate(c)),None))
def value(w,label):
    c=exists(w,label,('Edit',))
    return c.iface_value.CurrentValue.replace('\r\n','\n').replace('\r','\n') if c is not None else None
def edit(w,label,new):
    before=value(w,label);assert before is not None,'Missing native Edit '+label
    if before==new:return
    copy=new.replace('\n','\r\n')
    for attempt in range(2):
        assert value(w,label)==before,'Edit changed without verified input; refusing retry'
        clipboard(w,copy)
        def clipboard_exact():
            win32clipboard.OpenClipboard(w.handle)
            try:return win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)==copy
            finally:win32clipboard.CloseClipboard()
        assert wait(clipboard_exact,'Clipboard readback differs',5)
        field=focus_native(w,label,('Edit',))
        assert field.iface_value.CurrentValue.replace('\r\n','\n').replace('\r','\n')==before
        send_keys('^a^v',pause=.12)
        deadline=time.monotonic()+4
        got=value(w,label)
        while got!=new and time.monotonic()<deadline:time.sleep(.2);got=value(w,label)
        if got==new:return
        assert got==before,'Ambiguous input readback, refusing retry: '+repr(got)
    raise AssertionError('Could not enter verified native Edit: '+label)
def open_links(w,raw,app):
    activate(w,'Add URL');visible(w,'Links',('Edit',))
    assert value(w,'Links')==''
    edit(w,'Links',raw);app.no_jobs()
    action='Review selected media' if '\n' in raw else 'Configure selected media'
    activate(w,action)
def summary(w,part):
    return visible(w,part,TEXT,True,30).window_text()
def checkbox(w,n,enabled=None,checked=None,timeout=25):
    name=f'Select QA track {n:04}'
    def match():
        c=read_uia(lambda:next((x for x in w.descendants(control_type='CheckBox') if x.window_text()==name),None))
        if c is None:return None
        if enabled is not None and c.is_enabled()!=enabled:return None
        if checked is not None and c.get_toggle_state()!=int(checked):return None
        return c
    return wait(match,'Checkbox '+name+' not in expected state',timeout)
def native_selection_count(w):
    # WebView2 can expose only a partial AX tree during a legitimate
    # retry/validation rebuild. Wait for the selection summary to exist;
    # never infer the count from the focused inspector or accept two counts.
    labels=[]
    def count():
        nonlocal labels
        labels=read_uia(lambda:[x.window_text() for x in w.descendants() if x.is_visible() and x.element_info.control_type in TEXT])
        counts={int(m.group(1).replace(',','')) for text in labels if (m:=re.search(r'(?<![\d,])([\d,]+) selected(?:\s*·|$)',text))}
        assert len(counts)<=1,('Native selection count ambiguous',counts,labels[:70])
        return (counts.pop(),) if counts else None
    return wait(count,'Native selection summary did not settle',15)[0]
def checkbox_states(w):
    return read_uia(lambda:{c.window_text():c.get_toggle_state() for c in w.descendants(control_type='CheckBox') if c.window_text().startswith('Select QA track ')})
def exact_pointer(w,name,kind,timeout=12,alternate_hit=None):
    desk=Desktop(backend='uia')
    deadline=time.monotonic()+timeout
    diagnostics=[]
    while time.monotonic()<deadline:
        # Locate, scroll and reacquire. WebView recreates native AX wrappers
        # while validating a selection, so never click the pre-scroll object.
        try:
            target=native_control(w,name,(kind,),3)
            target=exists(w,name,(kind,))
            if target is None:continue
            w.set_focus()
            assert ctypes.windll.user32.GetForegroundWindow()==w.handle
            r=target.rectangle();frame=w.rectangle()
            if not (frame.left<=r.left<r.right<=frame.right and frame.top<=r.top<r.bottom<=frame.bottom):continue
            point=((r.left+r.right)//2,(r.top+r.bottom)//2)
            hit=desk.from_point(*point)
            hit_name=hit.window_text();hit_type=hit.element_info.control_type
            diagnostics.append({'name':name,'rectangle':[r.left,r.top,r.right,r.bottom],'point':point,'hit_name':hit_name,'hit_type':hit_type})
            if (hit_name,hit_type)==(name,kind) or alternate_hit and (hit_name,hit_type)==alternate_hit:return point,diagnostics[-1]
        except AssertionError:pass
        except Exception as exc:diagnostics.append({'name':name,'error':str(exc)})
        time.sleep(.16)
    raise AssertionError('Could not establish exact native pointer target: '+name+' '+repr(diagnostics[-5:]))
def toggle(w,n,on=True,trace=None):
    name=f'Select QA track {n:04}'
    box=checkbox(w,n,True);initial=box.get_toggle_state()
    if initial==int(on):return box
    before_count=native_selection_count(w);before=checkbox_states(w)
    expected=before_count+(1 if on else -1)
    for attempt in range(2):
        assert checkbox(w,n,True).get_toggle_state()==initial
        assert native_selection_count(w)==before_count
        point,proof=exact_pointer(w,name,'CheckBox')
        proof.update({'attempt':attempt+1,'before_count':before_count,'before_toggle':initial,'expected_count':expected})
        # Hit-test verification happens before a single actual mouse click.
        # Pointer state is checked afterward independently from UIA focus.
        mouse.click(coords=point)
        deadline=time.monotonic()+4
        after_count=before_count
        after_state=initial
        while time.monotonic()<deadline:
            try:
                after_state=checkbox(w,n,True,timeout=1).get_toggle_state()
                after_count=native_selection_count(w)
            except AssertionError:time.sleep(.15);continue
            if after_state==int(on) and after_count==expected:break
            time.sleep(.15)
        after=checkbox_states(w)
        wrong={k:(v,after[k]) for k,v in before.items() if k!=name and k in after and after[k]!=v}
        proof.update({'after_count':after_count,'after_toggle':after_state,'other_observed_changes':wrong})
        if trace is not None:trace.append({'selection_pointer':proof})
        assert not wrong,('Another row changed unexpectedly',wrong)
        if after_state==int(on) and after_count==expected:return checkbox(w,n,True,on)
        # One retry is permitted ONLY if the intended row, total count and
        # every other observable checkbox are demonstrably unchanged.
        assert after_state==initial and after_count==before_count and before==after,('Ambiguous selection; refusing repeat',proof,before,after)
    raise AssertionError('Two exact verified pointer attempts failed without changing selection: '+name)
def clear(w):
    if exists(w,'More selection actions',('Button',)):activate(w,'More selection actions')
    control=native_control(w,'Clear all selections',('Button',))
    if control.is_enabled():control.click_input()
    return summary(w,'0 selected')
def focus_row(w,n,enumeration=False):
    if enumeration:
        prefix=f'{n}. QA track {n:04}'
        c=wait(lambda:scan(w,lambda x:x.window_text().startswith(prefix) and x.element_info.control_type=='Button'),'Collection identity button absent',12)
        c=focus_native(w,c.window_text(),('Button',),15)
        assert c.element_info.element.CurrentHasKeyboardFocus
        return c
    # Click the actual named title, NOT stale checkbox-relative coordinates.
    # Filtering to the chosen item makes the inspector target unambiguous.
    name=f'Select QA track {n:04}'
    prior=checkbox(w,n).get_toggle_state();before=native_selection_count(w)
    title=f'{n}. QA track {n:04}'
    point,proof=exact_pointer(w,title,'Text',alternate_hit=(f'QA track {n:04}','Group'))
    mouse.click(coords=point)
    assert checkbox(w,n).get_toggle_state()==prior
    assert native_selection_count(w)==before
    return proof
def focus_matches(w,part):
    return wait(lambda:scan(w,lambda c:part in c.window_text() and c.element_info.element.CurrentHasKeyboardFocus),'Keyboard focus did not reach '+part,15)
def close_review(w,app):
    send_keys('{ESC}',pause=.12)
    def closed():
        return all(not exists(w,l,k) for l,k in [('Links',('Edit',)),('Edit link',('Button',)),('Back to links',('Button',)),('Back to collection',('Button',)),('Review selected items',('Button',))])
    wait(closed,'Native review did not dismiss',10)
    app.no_jobs()
def wait_batch(w,n,app):
    checkbox(w,1,True,timeout=30)
    summary(w,f'{n-1 if n==10 else n} selected')
    if n==10:checkbox(w,3,False,False,30)
    app.no_jobs()

def common_routes(w,app,shot):
    uri='https://ywd-playlist-fixture.invalid/ordinary.zip'
    activate(w,'Add URL')
    assert value(w,'Links')==''
    # P8 intentionally transitions a single direct file to a compact review,
    # including Edit link. Confirm exact input and positive direct-only
    # controls; Edit link is not evidence that media resolution occurred.
    for attempt in range(2):
        assert value(w,'Links')=='','Direct paste retry requires proven empty input'
        clipboard(w,uri)
        def copied_exact():
            win32clipboard.OpenClipboard(w.handle)
            try:return win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)==uri
            finally:win32clipboard.CloseClipboard()
        assert wait(copied_exact,'Direct clipboard URL mismatch',5)
        field=focus_native(w,'Links',('Edit',))
        assert field.iface_value.CurrentValue==''
        send_keys('^v',pause=.12)
        deadline=time.monotonic()+5
        while time.monotonic()<deadline:
            entered=value(w,'Links')
            if entered==uri or exists(w,'Edit link',('Button',)):break
            time.sleep(.2)
        app.no_jobs()
        if entered==uri or exists(w,'Edit link',('Button',)):break
        assert entered=='','Direct entry readback ambiguous; never repeat an unknown paste'
    else:raise AssertionError('Direct native entry was never captured')
    # Filename stem and extension are deliberately split into the separate
    # UIA Text children. The ListItem accessible name combines them correctly.
    original=wait(lambda:scan(w,lambda c:c.element_info.control_type=='ListItem' and 'ordinary.zip' in c.window_text() and 'ywd-playlist-fixture.invalid' in c.window_text()),'Direct recognized ListItem missing original filename and exact host',20)
    assert exists(w,'Edit link',('Button',)) and native_control(w,'Download now',('Button',)).is_enabled()
    visible(w,'Filename, schedule and verification',BUTTON)
    visible(w,'Save to',('Edit',))
    assert not exists(w,'Back to links',('Button',))
    assert not exists(w,'Playlist',('RadioButton','Button')) and not exists(w,'Video + Audio',('RadioButton','Button','Text'))
    assert not exists(w,'Audio only',('RadioButton','Button','Text'))
    app.no_jobs()
    assert not app.log.exists() or not app.log.read_text().strip(),'Ordinary direct link unexpectedly reached fixture media resolution'
    direct_name=original.window_text()
    shot('00-ordinary-direct-no-media-options')
    activate(w,'Edit link')
    assert wait(lambda:value(w,'Links')==uri,'Direct Edit link did not preserve the exact URI',10)
    app.trace.append({'direct_target':uri,'direct_list_item':direct_name,'exact_uri_after_edit':True,'media_resolutions':0,'admissions':0})
    app.no_jobs()
    close_review(w,app)
    open_links(w,video(1),app)
    visible(w,'QA track 0001',TEXT,True)
    assert native_control(w,'Download now',('Button',)).is_enabled()
    assert not exists(w,'Playlist',('RadioButton','Button'))
    shot('01-single-video');close_review(w,app)
    open_links(w,video(1)+'\n'+video(2),app)
    checkbox(w,1,True,True);checkbox(w,2,True,True);summary(w,'2 selected')
    shot('02-two-independent');close_review(w,app)
    open_links(w,watch_playlist(),app)
    this_video=visible(w,'This video',('RadioButton','Button'),False)
    assert this_video.element_info.control_type=='RadioButton','Ambiguous media must expose a genuine radio choice'
    def is_selected(c):
        try:return bool(c.iface_selection_item.CurrentIsSelected)
        except Exception:return c.iface_toggle.CurrentToggleState==1
    assert is_selected(this_video),'The individual video is not the selected default'
    playlist_choice=wait(lambda:scan(w,lambda c:c.element_info.control_type=='RadioButton' and c.window_text().startswith('Playlist')),'Playlist radio not exposed',12)
    assert not is_selected(playlist_choice)
    assert native_control(w,'Download now',('Button',)).is_enabled()
    assert not exists(w,'Back to links',('Button',))
    shot('03-watch-ambiguous-single-default');app.no_jobs()
    focus_native(w,playlist_choice.window_text(),('RadioButton',));send_keys('{SPACE}',pause=.12);wait_batch(w,10,app)
    shot('04-explicit-playlist-review');close_review(w,app)

def reveal_collection_control(w,label,kinds,up,fragment=False):
    # After End the real selection list is scrolled inside the dialog body.
    # Do NOT press Home or activate a row: either could alter logical focus
    # or the mounted page. Wheel inside the actual modal center preserves
    # selection and source page while exposing offscreen summary/controls.
    frame=w.rectangle()
    coords=(frame.left+frame.width()//2,frame.top+frame.height()//2)
    for i in range(10):
        control=exists(w,label,kinds,fragment)
        if control is not None:return control
        mouse.scroll(coords=coords,wheel_dist=12 if up else -12)
        time.sleep(.25)
    raise AssertionError('Could not scroll native collection body to '+label)


def box(c):
    r=c.rectangle();return (r.left,r.top,r.right,r.bottom)

def area(r):
    return max(0,r[2]-r[0])*max(0,r[3]-r[1])

def intersect(a,b):
    return (max(a[0],b[0]),max(a[1],b[1]),min(a[2],b[2]),min(a[3],b[3]))

def contains(outer,inner,inset=0):
    return outer[0]+inset<=inner[0]<inner[2]<=outer[2]-inset and outer[1]+inset<=inner[1]<inner[3]<=outer[3]-inset

def find_named_geometry(w,labels,types):
    # No scrolling/activation here. Bounds must represent the currently
    # exposed controls, not controls made visible by the test.
    return scan(w,lambda c:c.window_text() in labels and c.element_info.control_type in types and area(box(c))>0)

def hit_ancestry(x,y):
    # UIA hit-test actual screen pixels, independent of enumerated row bounds.
    cur=Desktop(backend='uia').from_point(x,y)
    chain=[]
    for _ in range(10):
        if cur is None:break
        try:
            chain.append({'name':cur.window_text(),'type':cur.element_info.control_type,'bounds':box(cur)})
            cur=cur.parent()
        except Exception:break
    return chain

def assert_collection_geometry(w,app,label,n,page_count,focused=None,language='en'):
    L=('Collection items','موارد مجموعه')
    P=('Collection pages','صفحه‌های مجموعه','صفحات مجموعه')
    F=('Review selected items','بازبینی موارد انتخابی')
    visible_list=wait(lambda:find_named_geometry(w,L,('List','Group','Pane','Custom')),'No exposed collection list viewport; cannot verify row geometry',12)
    visible_pager=wait(lambda:find_named_geometry(w,P,('Group','Pane','Custom','ToolBar')),'No exposed collection pager; cannot verify overlap',12)
    footer=wait(lambda:find_named_geometry(w,F,('Button',)),'No review action visible; cannot verify footer boundary',12)
    # Both the named list and pager expose independently obtained native
    # rectangle coordinates: don't derive a fictitious viewport from pager y.
    frame=box(w);lb=box(visible_list);pb=box(visible_pager);fb=box(footer)
    assert contains(frame,lb) and contains(frame,pb) and contains(frame,fb),(label,frame,lb,pb,fb)
    # WebView2 native AX uses integer physical rectangles for adjacent CSS
    # boxes; rounding a shared boundary may report one inclusive pixel for
    # both groups. Accept ONLY the observed one-pixel seam, after directly
    # hit-testing each visible control center and five span points there.
    # This never permits a row control or pager action on the seam.
    raw_list=lb
    seam=intersect(lb,pb)
    seam_hits=[]
    if area(seam)>0:
        assert seam[3]-seam[1]==1 and seam[1]==pb[1] and lb[3]==seam[3],(label,'More than shared 1px separator',lb,pb)
        candidates={seam[0]+1,seam[0]+(seam[2]-seam[0])//4,(seam[0]+seam[2])//2,seam[2]-(seam[2]-seam[0])//4,seam[2]-2}
        for c in read_uia(lambda:w.descendants()):
            try:
                if c.is_visible() and c.element_info.control_type in ('Button','CheckBox','Edit','RadioButton','Hyperlink','ListItem'):
                    r=box(c)
                    if area(intersect(r,seam))>0:
                        candidates.add(max(seam[0],min(seam[2]-1,(r[0]+r[2])//2)))
            except Exception:continue
        for x in sorted(candidates):
            chain=hit_ancestry(x,seam[1])
            assert chain,(label,'No actual accessibility hit for shared edge',x,seam)
            interactive=[a for a in chain if a['type'] in ('Button','CheckBox','Edit','RadioButton','Hyperlink','ListItem') or 'QA track ' in a['name']]
            def at_point(a):return a['bounds'][0]<=x<a['bounds'][2] and a['bounds'][1]<=seam[1]<a['bounds'][3]
            assert not [a for a in interactive if at_point(a)],(label,'Shared pixel hits actual interactive row/pager target',x,seam,chain)
            if interactive:
                assert all(area(intersect(tuple(a['bounds']),raw_list))==0 for a in interactive),(label,'Ambiguous stale hit overlaps visible list',chain)
                def freeze():
                    return read_uia(lambda:({
                        'checks':sorted((c.window_text(),c.get_toggle_state()) for c in w.descendants(control_type='CheckBox') if 'QA track ' in c.window_text()),
                        'page':sorted(set(c.window_text() for c in w.descendants() if re.search(r'Page [0-9]+ of [0-9]+|صفحه +[۰-۹0-9,٬]+ +از +[۰-۹0-9,٬]+',c.window_text()))),
                        'focus':sorted(set((c.element_info.control_type,c.window_text()) for c in w.descendants() if c.is_visible() and c.element_info.control_type in ('Button','CheckBox','Edit','RadioButton') and c.element_info.element.CurrentHasKeyboardFocus))}))
                before=freeze();assert before['checks'] and before['page']
                mouse.click(coords=(x,seam[1]));time.sleep(.12)
                after=freeze()
                assert after['checks']==before['checks'] and after['page']==before['page'] and set(after['focus'])<=set(before['focus']),(label,'Seam click changed an interactive state',before,after)
                assert box(find_named_geometry(w,L,('List','Group','Pane','Custom')))==raw_list and box(find_named_geometry(w,P,('Group','Pane','Custom','ToolBar')))==pb
                app.no_jobs()
                seam_hits.append({'point':[x,seam[1]],'ancestry':chain,'actual_inert_click':True,'independent_offscreen_bounds':True})
            else:seam_hits.append({'point':[x,seam[1]],'ancestry':chain})
        lb=(lb[0],lb[1],lb[2],pb[1])
    assert area(intersect(lb,pb))==0 and area(intersect(lb,fb))==0,(label,lb,pb,fb)
    pager_controls=[]
    for c in read_uia(lambda:w.descendants()):
        try:
            if not c.is_visible():continue
            name=c.window_text()
            if name in ('Previous page','Next page','صفحه قبل','صفحه بعد') or re.search(r'Page [0-9]+ of [0-9]+|صفحه +[۰-۹0-9,٬]+ +از +[۰-۹0-9,٬]+',name):
                if area(box(c))>0:pager_controls.append({'name':name,'type':c.element_info.control_type,'bounds':box(c)})
        except Exception:continue
    for ctrl in pager_controls:
        # Some accessible labels are descendants inside the pager, so check
        # only their exposed rectangles; more than one text node can duplicate.
        assert contains(pb,ctrl['bounds']),(label,pb,ctrl)
    assert pager_controls,'No accessible page controls/readback'
    rows=[]
    for c in read_uia(lambda:w.descendants(control_type='Button')):
        try:
            name=c.window_text();m=re.search(r'(?:^|[^0-9])QA track ([0-9]{4})(?:[^0-9]|$)',name)
            if not m or not c.is_visible():continue
            r=box(c);inter=intersect(r,lb)
            if area(inter)==0:continue
            # The native title button is independent from its own checkbox,
            # safe to hit-test without toggling or admitting anything.
            ordinal=int(m.group(1))
            rows.append({'ordinal':ordinal,'name':name,'bounds':r,'intersection':inter,'fully_visible':contains(lb,r),
                         'focused':bool(c.element_info.element.CurrentHasKeyboardFocus)})
            assert n-24<=ordinal<=n,(label,n,ordinal)
            assert area(intersect(inter,pb))==0 and area(intersect(inter,fb))==0,(label,ordinal,inter,pb,fb)
        except AssertionError:raise
        except Exception:continue
    # Independently validate the whole accessible row and its interactive
    # checkbox/title/menu descendants, not just the title target. UIA can
    # expose a partly clipped ListItem: record its viewport intersection.
    row_planes=[]
    for c in read_uia(lambda:w.descendants(control_type='ListItem')):
        try:
            name=c.window_text()
            m=re.search(r'QA track ([0-9]{4})(?:[^0-9]|$)',name)
            if not m or not c.is_visible():continue
            r=box(c);inter=intersect(r,lb)
            if area(inter)==0:continue
            ordinal=int(m.group(1))
            assert n-24<=ordinal<=n,(label,n,ordinal)
            assert area(intersect(inter,pb))==0 and area(intersect(inter,fb))==0,(label,ordinal,'row intersects fixed control',inter,pb,fb)
            targets=[]
            for child in c.descendants():
                if child.element_info.control_type not in ('Button','CheckBox','Edit','RadioButton','Hyperlink') or not child.is_visible():continue
                cr=box(child);ci=intersect(cr,lb)
                if area(ci)==0:continue
                assert area(intersect(ci,pb))==0 and area(intersect(ci,fb))==0,(label,ordinal,child.window_text(),ci,pb,fb)
                targets.append({'name':child.window_text(),'type':child.element_info.control_type,'bounds':cr,'viewport_intersection':ci})
            row_planes.append({'ordinal':ordinal,'name':name,'bounds':r,'viewport_intersection':inter,'interactive_targets':targets})
        except AssertionError:raise
        except Exception:continue
    assert row_planes and any(r['interactive_targets'] for r in row_planes),(label,'No independently exposed row plane/child controls',lb)
    assert rows,(label,'No visible row identity buttons',lb)
    rows.sort(key=lambda i:i['bounds'][1])
    complete_planes={r['ordinal'] for r in row_planes if contains(lb,r['bounds'])}
    fully=[i for i in rows if i['fully_visible'] and i['ordinal'] in complete_planes]
    assert fully,(label,'No fully visible target',rows)
    if focused is not None:
        row=next((i for i in rows if i['ordinal']==focused and i['focused']),None)
        assert row and contains(lb,row['bounds'],2),(label,'Focused item/ring clearance not inside list viewport',row,lb)
    last=fully[-1];hits=[]
    target_label=last['name']
    def snapshot():
        return read_uia(lambda:({
            'checks':sorted((c.window_text(),c.get_toggle_state()) for c in w.descendants(control_type='CheckBox') if 'QA track ' in c.window_text()),
            'pages':sorted(set(c.window_text() for c in w.descendants() if re.search(r'Page [0-9]+ of [0-9]+|صفحه +[۰-۹0-9,٬]+ +از +[۰-۹0-9,٬]+',c.window_text()))),
            'summary':sorted(set(c.window_text() for c in w.descendants() if (' selected ·' in c.window_text() or 'انتخاب‌شده' in c.window_text()) and (' of ' in c.window_text() or ' از ' in c.window_text())))}))
    def target():
        return wait(lambda:scan(w,lambda c:c.element_info.control_type=='Button' and c.window_text()==target_label and contains(lb,box(c))),'Fresh physically visible title target not exposed',6)
    for position in ('top','center','bottom'):
        actual=target();l,t,r,b=box(actual);x=(l+r)//2
        y=t+2 if position=='top' else (t+b)//2 if position=='center' else b-3
        chain=hit_ancestry(x,y)
        matches=[h for h in chain if re.search(r'QA track '+str(last['ordinal']).zfill(4)+r'(?:[^0-9]|$)',h['name']) and h['bounds'][0]<=x<h['bounds'][2] and h['bounds'][1]<=y<h['bounds'][3]]
        if matches:
            hits.append({'point':[x,y],'ancestry':chain,'method':'exact native AX ancestry'});continue
        # An off-point AX result is not proof of an obstruction or success.
        assert any(h['name'] in L and tuple(h['bounds'])==tuple(raw_list) for h in chain)
        wrong=[h for h in chain if h['type'] in ('Button','CheckBox','Edit','RadioButton','Hyperlink','ListItem') or 'QA track ' in h['name']]
        assert all(area(intersect(tuple(h['bounds']),lb))==0 for h in wrong),(label,'Unexpected interactive obstruction',chain)
        before=snapshot();assert before['checks'] and before['pages']
        if actual.element_info.element.CurrentHasKeyboardFocus:
            # No SetFocus helper here: it can scroll the item, invalidating
            # passive wheel evidence. Physically click another visible title,
            # or the visible search field when the viewport fits just one item.
            alternatives=[row for row in fully if row['name']!=target_label and contains(lb,row['bounds'],2)]
            sentinel=next((row for row in alternatives if row['ordinal']!=last['ordinal']),None)
            if sentinel:
                sl,st,sr,sb=sentinel['bounds'];sp=((sl+sr)//2,(st+sb)//2)
                schain=hit_ancestry(*sp)
                foreign=[h for h in schain if h['type'] in ('Button','CheckBox','Edit','RadioButton','Hyperlink','ListItem') and not re.search(r'QA track '+str(sentinel['ordinal']).zfill(4)+r'(?:[^0-9]|$)',h['name'])]
                assert all(area(intersect(tuple(h['bounds']),lb))==0 for h in foreign),(label,'Alternative visible row obstructed',schain)
                mouse.click(coords=sp)
                wait(lambda:scan(w,lambda c:c.element_info.control_type=='Button' and c.window_text()==sentinel['name'] and c.element_info.element.CurrentHasKeyboardFocus),'Physical alternate row focus missing',6)
                app.trace.append({'alternate_pointer':sp,'target':sentinel['name'],'hit':schain})
            else:
                search=find_named_geometry(w,('Search collection','جستجوی مجموعه'),('Edit',))
                assert search and contains(frame,box(search))
                sl,st,sr,sb=box(search);sp=((sl+sr)//2,(st+sb)//2)
                assert any(h['name']==search.window_text() and h['type']=='Edit' for h in hit_ancestry(*sp))
                mouse.click(coords=sp)
                wait(lambda:scan(w,lambda c:c.element_info.control_type=='Edit' and c.window_text()==search.window_text() and c.element_info.element.CurrentHasKeyboardFocus),'Physical search focus missing',5)
            assert box(find_named_geometry(w,L,('List','Group','Pane','Custom')))==raw_list and box(find_named_geometry(w,P,('Group','Pane','Custom','ToolBar')))==pb
            assert snapshot()==before
        actual=target();l,t,r,b=box(actual);x=(l+r)//2;y=t+2 if position=='top' else (t+b)//2 if position=='center' else b-3
        assert not actual.element_info.element.CurrentHasKeyboardFocus
        chain=hit_ancestry(x,y);assert any(h['name'] in L and tuple(h['bounds'])==tuple(raw_list) for h in chain)
        wrong=[h for h in chain if (h['type'] in ('Button','CheckBox','Edit','RadioButton','Hyperlink','ListItem') or 'QA track ' in h['name']) and target_label!=h['name'] and not re.search(r'QA track '+str(last['ordinal']).zfill(4)+r'(?:[^0-9]|$)',h['name'])]
        assert all(area(intersect(tuple(h['bounds']),lb))==0 for h in wrong),(label,'Wrong target after fresh geometry',chain)
        assert snapshot()==before
        mouse.click(coords=(x,y))
        focused_actual=wait(lambda:scan(w,lambda c:c.element_info.control_type=='Button' and c.window_text()==target_label and c.element_info.element.CurrentHasKeyboardFocus),'Physical click did not focus exact target',8)
        assert contains(lb,box(focused_actual)),(label,'Clicked row no longer entirely visible',box(focused_actual),lb)
        assert snapshot()==before,(label,'Physical row click changed page/selection',before,snapshot())
        app.no_jobs()
        hits.append({'point':[x,y],'ancestry':chain,'method':'physical pointer focus confirmed','target':target_label,'selection_and_page_unchanged':True})
    app.trace.append({'collection_geometry':{'state':label,'language':language,'window':frame,'raw_list_viewport':raw_list,'list_viewport':lb,'pager':pb,'native_shared_boundary_overlap':seam,'verified_noninteractive_seam_hits':seam_hits,
         'footer_review_button':fb,'page_controls':pager_controls,'expected_page_count':page_count,'visible_row_title_targets':rows,'visible_row_planes':row_planes,
         'last_fully_visible_row':last['ordinal'],'three_real_screen_hit_tests':hits,'focused_ordinal':focused,
         'note':'Native UIA boxes/hit-test are physical window coordinates; source-renderer checks complete row-plane and computed focus outlines independently.'}})
    return lb

def scroll_inside_list(w,app,label,n,page_count,direction,language='en',shot=None,shot_name=None):
    def view():
        c=find_named_geometry(w,('Collection items','موارد مجموعه'),('List','Group','Pane','Custom'))
        if c is None:return None
        r=box(c)
        rows=read_uia(lambda:sorted((b.window_text(),box(b)) for b in w.descendants(control_type='Button') if b.is_visible() and 'QA track ' in b.window_text() and area(intersect(box(b),r))>0))
        return {'viewport':r,'visible_titles':rows} if rows else None
    before=wait(view,'Wheel baseline geometry missing',8);r=before['viewport']
    coords=((r[0]+r[2])//2,(r[1]+r[3])//2);mouse.move(coords=coords);mouse.scroll(coords=coords,wheel_dist=direction)
    settled=[None,0]
    def changed():
        v=view()
        if v is None or v==before:return None
        if v==settled[0]:settled[1]+=1
        else:settled[:]=[v,1]
        return v if settled[1]>=2 else None
    after=wait(changed,'Actual visible row geometry did not change/stabilize after wheel',8)
    assert after['viewport']==r,(label,before,after)
    screenshot=str(shot(shot_name,keep_pointer=True).name) if shot and shot_name else None
    app.trace.append({'native_wheel':{'state':label,'direction':direction,'before':before,'after':after,'screenshot_before_probe':screenshot}})
    return assert_collection_geometry(w,app,label,n,page_count,language=language)

def resize_settled_window(w,width,height):
    u=ctypes.windll.user32
    assert u.SetWindowPos(ctypes.c_void_p(w.handle),0,4,4,width,height,0x04)
    wait(lambda:abs(w.rectangle().width()-width)<=2 and abs(w.rectangle().height()-height)<=2,'Actual native resize did not reach requested size',10)
    time.sleep(.4)

def large_routes(w,app,shot,counts=(100,1000)):
    for count in counts:
        open_links(w,playlist(count),app)
        # Enumeration total is displayed once; all inspected rows no longer
        # repeat the same number in the status. Page/count checks below prove the actual size.
        visible(w,f'QA playlist {count}',TEXT);summary(w,'2 unavailable')
        checkbox(w,4,False,False)
        def master_pixels(state,name):
            master=reveal_collection_control(w,'Select this page',('CheckBox',),True)
            assert master.get_toggle_state()==state,(name,master.get_toggle_state())
            image=shot(f'05-{count}-master-{name}')
            receipt=native_checkbox_pixels(image,w.rectangle(),master.rectangle(),state)
            receipt.update(control='Select this page',semantic=name,collection=count)
            app.trace.append({'native_playlist_master_pixels':receipt})
        master_pixels(0,'unchecked')
        first=focus_row(w,1,True)
        first_label=first.window_text()
        assert first.element_info.element.CurrentHasKeyboardFocus and ctypes.windll.user32.GetForegroundWindow()==w.handle
        before=checkbox_states(w)
        assert before.get('Select QA track 0001')==0 and native_selection_count(w)==0
        assert exists(w,f'Page 1 of {count//25}',TEXT)
        send_keys('{SPACE}',pause=.12)
        def first_space_selected():
            return native_selection_count(w)==1 and checkbox(w,1,True,True,timeout=2)
        try:
            wait(first_space_selected,'Initial physical Space did not select exact first row',5)
        except AssertionError as initial_error:
            # 13e0533 original/100 left the actual Page 1 summary and all
            # checkboxes at zero. Native SetFocus can report a leaf without
            # delivering the subsequent keyboard event to WebView. Never
            # retry an ambiguous/partial change or toggle a checked item.
            assert exists(w,f'Page 1 of {count//25}',TEXT),str(initial_error)
            assert native_selection_count(w)==0 and checkbox(w,1,True,False,timeout=2)
            assert checkbox_states(w)==before,('Unexpected other row change',before,checkbox_states(w))
            point,proof=exact_pointer(w,first_label,'Button',alternate_hit=('1. QA track 0001','Text'))
            mouse.click(coords=point)
            first=focus_matches(w,'1. QA track 0001')
            assert first.window_text()==first_label and first.element_info.control_type=='Button'
            assert first.element_info.element.CurrentHasKeyboardFocus and ctypes.windll.user32.GetForegroundWindow()==w.handle
            assert exists(w,f'Page 1 of {count//25}',TEXT)
            assert native_selection_count(w)==0 and checkbox(w,1,True,False,timeout=2)
            assert checkbox_states(w)==before,('Physical focus changed selection',before,checkbox_states(w))
            app.trace.append({'first_space_attempt':str(initial_error),'page_unchanged':True,'exact_selection_unchanged':True,'physical_focus_retry':proof})
            send_keys('{SPACE}',pause=.12)
            wait(first_space_selected,'Second physical Space did not select exact first row',8)
        assert native_selection_count(w)==1 and checkbox(w,1,True,True)
        assert all(state==int(name=='Select QA track 0001') for name,state in checkbox_states(w).items())
        master_pixels(2,'mixed')
        first=focus_row(w,1,True)
        first_label=first.window_text()
        assert first.element_info.element.CurrentHasKeyboardFocus and ctypes.windll.user32.GetForegroundWindow()==w.handle
        send_keys('{END}',pause=.12)
        try:
            focused=focus_matches(w,f'{count}. QA track {count:04}')
        except AssertionError as initial_error:
            # One runner reported Page 1 after End; only retry if page and
            # selection are demonstrably unchanged. Focus the actual first
            # identity via a physical pointer, not a stale ScrollItem.
            assert exists(w,f'Page 1 of {count//25}',TEXT),str(initial_error)
            assert native_selection_count(w)==1 and checkbox(w,1,True,True)
            point,proof=exact_pointer(w,first_label,'Button',alternate_hit=('1. QA track 0001','Text'))
            mouse.click(coords=point);focus_matches(w,'1. QA track 0001')
            assert ctypes.windll.user32.GetForegroundWindow()==w.handle
            app.trace.append({'first_end_attempt':str(initial_error),'page_unchanged':True,'selection_unchanged':True,'physical_focus_retry':proof})
            send_keys('{END}',pause=.12)
            focused=focus_matches(w,f'{count}. QA track {count:04}')
        # One page is bounded to at most 25 native accessible checkboxes;
        # source renderer separately checks exactly the mounted DOM count.
        native_rows=read_uia(lambda:[c.window_text() for c in w.descendants(control_type='CheckBox') if c.window_text().startswith('Select QA track ')])
        assert 0<len(native_rows)<=25,native_rows
        end_focus=focused.window_text()
        send_keys('+{SPACE}',pause=.12)
        # Exact P9 failure showed every last-page available row visibly
        # checked, duplicate 99 clear and row 100 focused; the header count
        # was outside the viewport. Prove last row and unavailable duplicate
        # before scrolling, then retrieve the EXACT full range count.
        checkbox(w,count,True,True)
        checkbox(w,count-1,False,False)
        focus_matches(w,f'{count}. QA track {count:04}')
        shot(f'05-{count}-keyboard-end-range-bottom')
        app.no_jobs()
        wanted=f'{count-2:,} selected'
        visible_summary=reveal_collection_control(w,wanted,TEXT,True,True)
        count_text=visible_summary.window_text()
        assert wanted in count_text and f'of {count:,}' in count_text,count_text
        # No page navigation: the count must refer to the same last page.
        assert f'{count-24:,}–{count:,}' in count_text,count_text
        app.no_jobs()
        app.trace.append({'collection':count,'end_focus':end_focus,'native_accessible_rows':len(native_rows),'range_count':count-2,'range_summary':count_text,'duplicate_unselected':True,'last_checked':True,'wheel_readback_same_page':True})
        image=shot(f'05-{count}-keyboard-end-range-summary')
        # P11 actual native glyph defect: CSS mask intersected the custom tick.
        # Prove visible, centered multi-pixel geometry in actual native screenshot.
        proofs=[]
        for c,label,state in ((checkbox(w,count,True,True),'last-checked',1),(checkbox(w,count-1,False,False),'duplicate-unchecked',0)):
            r=c.rectangle();frame=w.rectangle()
            receipt=native_checkbox_pixels(image,frame,r,state)
            receipt.update(control=label,semantic=state)
            proofs.append(receipt)
        app.trace.append({'native_playlist_checkbox_pixels':proofs,'collection':count})
        master_pixels(1,'checked')
        focus_matches(w,f'{count}. QA track {count:04}')
        page_count=count//25
        summary(w,f'Page {page_count} of {page_count}')
        assert_collection_geometry(w,app,f'after-range-summary-{count}',count,page_count,focused=count)
        # Reproduce the formerly covered row plane from both wheel directions.
        scroll_inside_list(w,app,f'after-reverse-wheel-{count}',count,page_count,9,shot=shot,shot_name=f'05-{count}-wheel-up-geometry')
        scroll_inside_list(w,app,f'after-forward-wheel-{count}',count,page_count,-9,shot=shot,shot_name=f'05-{count}-wheel-down-geometry')
        for width,height in ((1010,660),(800,560)):
            resize_settled_window(w,width,height)
            assert_collection_geometry(w,app,f'resize-{count}-{width}x{height}',count,page_count)
            shot(f'05-{count}-range-{width}x{height}')
            if width==800:
                # Restore last-page End anchor by actual key, then measure
                # passive reverse/forward wheel with pointer over the list.
                keyboard_target=scan(w,lambda c:c.element_info.control_type=='Button' and 'QA track ' in c.window_text() and c.element_info.element.CurrentHasKeyboardFocus)
                if keyboard_target is None:
                    # Geometry proof already established a physical visible row. 
                    # Click its identity, not an offscreen SetFocus helper.
                    g=next(t['collection_geometry'] for t in reversed(app.trace) if 'collection_geometry' in t)
                    last=next(i for i in g['visible_row_title_targets'] if i['ordinal']==g['last_fully_visible_row'])
                    l,t,r,b=last['bounds'];mouse.click(coords=((l+r)//2,(t+b)//2))
                    focus_matches(w,f"QA track {last['ordinal']:04}")
                send_keys('{END}',pause=.12);focus_matches(w,f'QA track {count:04}')
                assert_collection_geometry(w,app,f'compact-end-{count}',count,page_count,focused=count)
                scroll_inside_list(w,app,f'compact-reverse-wheel-{count}',count,page_count,9,shot=shot,shot_name=f'05-{count}-compact-wheel-up')
                scroll_inside_list(w,app,f'compact-forward-wheel-{count}',count,page_count,-9,shot=shot,shot_name=f'05-{count}-compact-wheel-down')
                summary(w,wanted)
        resize_settled_window(w,1440,900)

        # Geometry-only gate ends after range, wheel and compact checks. Close
        # through actual user input; never submit a transfer.
        close_review(w,app)


def switch_persian(w,design):
    # This exact path was proven in the P10 packaged locale recheck.
    click(w,'Settings',('Button',),True,8)
    if design=='v2':
        click(w,'General',('TabItem','Button'),True,8)
        click(w,'App language',('ComboBox',),True,12);click(w,'فارسی',('ListItem','Text'),True,12)
    else:
        click(w,'Appearance',('TabItem','Button'),True,8);native_control(w,'فارسی',('RadioButton',),15).click_input()
    pick(w,'همهٔ دانلودها',('Button',),True,15)
    if design=='original':
        save=pick(w,'ذخیرهٔ تنظیمات',('Button',),False,12)
        assert save.is_enabled();save.click_input()
    wait(lambda:element_visible(w,'تنظیمات ذخیره شد.',('Text','Group')) or element_visible(w,'Settings saved.',('Text','Group')),'Locale save result missing',12)
    click(w,'همهٔ دانلودها',('Button',),True,8)
    assert element_visible(w,'ذخیره و خروج',('Button',)) is None,'Locale remained an unsaved draft'
    wait(lambda:element_visible(w,'افزودن لینک',('Button',)),'Persian native Add links action not exposed',12)

def fa_range(w,app,shot):
    app.language='fa'
    activate(w,'افزودن لینک');visible(w,'پیوندها',('Edit',))
    edit(w,'پیوندها',playlist(1000));app.no_jobs()
    activate(w,'تنظیم رسانهٔ انتخاب‌شده')
    list_control=visible(w,'موارد مجموعه',('List','Group','Pane','Custom'),timeout=30)
    assert list_control is not None
    n1=wait(lambda:scan(w,lambda c:c.element_info.control_type=='Button' and 'QA track 0001' in c.window_text()),'Persian first item not exposed',15)
    focus_native(w,n1.window_text(),('Button',));send_keys('{SPACE}',pause=.12);summary(w,'۱ انتخاب‌شده')
    send_keys('{END}',pause=.12);focus_matches(w,'QA track 1000')
    send_keys('+{SPACE}',pause=.12)
    # Persian dynamic summary uses Intl digits/wording, not a literal English
    # concatenation. Duplicate final-but-one and last selected are independent.
    summary(w,'۹۹۸ انتخاب‌شده')
    summary(w,'صفحه ۴۰ از ۴۰')
    def item_checked(suffix,desired,enabled):
        return wait(lambda:scan(w,lambda c:c.element_info.control_type=='CheckBox' and c.window_text().endswith(suffix) and c.is_enabled()==enabled and c.get_toggle_state()==int(desired)),'Persian expected exact item state missing '+suffix,20)
    item_checked('QA track 1000',True,True)
    # This row may not be fully visible until a wheel step on compact widths,
    # verify it at the initial full-width page where last rows are mounted.
    item_checked('QA track 0999',False,False)
    assert_collection_geometry(w,app,'fa-range-summary-1000',1000,40,focused=1000,language='fa')
    shot('fa-1000-range-1440x900')
    scroll_inside_list(w,app,'fa-reverse-wheel-1000',1000,40,9,language='fa')
    shot('fa-1000-wheel-up')
    scroll_inside_list(w,app,'fa-forward-wheel-1000',1000,40,-9,language='fa')
    for width,height in ((1010,660),(800,560)):
        resize_settled_window(w,width,height)
        assert_collection_geometry(w,app,f'fa-resize-{width}x{height}',1000,40,language='fa');shot(f'fa-1000-range-{width}x{height}')
    send_keys('{ESC}',pause=.12)
    wait(lambda:element_visible(w,'موارد مجموعه',('List','Group','Pane','Custom')) is None,'Persian collection Escape did not dismiss',10)
    app.no_jobs()
    app.trace.append({'persian_range':{'selected':998,'duplicate_0999_unselected':True,'last_1000_selected':True,'actual_cancel_zero_jobs':True}})

def two_selected(w,app,shot,cancel):
    app.retry_gate.unlink(missing_ok=True)
    open_links(w,playlist(10),app);wait_batch(w,10,app)
    clear(w);toggle(w,2,True,app.trace);summary(w,'1 selected')
    SEARCH='Filter media batch results'
    def search_focus():
        c=exists(w,SEARCH,('Edit',))
        return c if c is not None and c.element_info.element.CurrentHasKeyboardFocus else None
    def write_filter(query,focus=True):
        if focus:focus_native(w,SEARCH,('Edit',))
        assert search_focus(),'Filter has lost keyboard focus before typing'
        send_keys('^a{BACKSPACE}',pause=.025)
        if query:send_keys(query,with_spaces=True,pause=.018)
        wait(lambda:search_focus() and value(w,SEARCH)==query,'Filter value or actual keyboard focus did not survive typing',6)
    def rows_and_inspectors():
        return read_uia(lambda:({'rows':sorted(set(c.window_text() for c in w.descendants(control_type='CheckBox') if c.is_visible() and c.window_text().startswith('Select QA track '))), 'inspector':sorted(set(c.window_text() for c in w.descendants(control_type='Group') if c.is_visible() and c.window_text().startswith('Available outputs for QA track ')))}))
    def scope(n):
        expected={'rows':[] if n is None else [f'Select QA track {n:04}'], 'inspector':[] if n is None else [f'Available outputs for QA track {n:04}']}
        def observed_scope():
            v=rows_and_inspectors()
            return v if v==expected else None
        observed=wait(observed_scope,'Visible row and inspector subject mismatch: '+str(expected),7)
        assert observed==expected and search_focus()
        app.trace.append({'filter_scope':value(w,SEARCH),'native_ids':observed,'focus_preserved':True})
    def inspect_output(n,extension,choose=None):
        proof=focus_row(w,n)
        visible(w,f'Available outputs for QA track {n:04}',('Group',))
        if choose:activate(w,choose)
        expected=f'QA track {n:04}.{extension}'
        exact=visible(w,expected,('Text',),False,12)
        assert exact.window_text()==expected
        assert rows_and_inspectors()['inspector']==[f'Available outputs for QA track {n:04}']
        checkbox(w,n,True,True)
        app.trace.append({'explicit_item_id':n,'pointer':proof,'exact_output_filename':expected,'inspector':rows_and_inspectors()['inspector']})
    write_filter('QA track 0002');scope(2);inspect_output(2,'mp4','MP4 90p')
    write_filter('QA track 0007');scope(7);visible(w,'Show 1 hidden',('Button',));toggle(w,7,True,app.trace)
    inspect_output(7,'webm','WEBM 90p');summary(w,'2 selected');visible(w,'Show 1 hidden',('Button',))
    shot('07-hidden-selection-'+('cancel' if cancel else 'confirm'))
    write_filter('QA track 0003')
    assert rows_and_inspectors()['rows']==['Select QA track 0003']
    proof=focus_row(w,3);assert checkbox(w,3,False,False).get_toggle_state()==0
    offset=len(app.log.read_text().splitlines())
    def event(kind):
        return any(s.startswith(kind+'\t'+video(3)+'\t2') for s in app.log.read_text().splitlines()[offset:])
    activate(w,'Retry');wait(lambda:event('retry-begin'),'Fixture retry gate never entered',8)
    write_filter('QA track 0002');scope(2)
    assert not event('retry-end'),'Retry finished before actual filter-to-2 proof'
    app.no_jobs();shot('08a-filter-2-retry-pending-'+('cancel' if cancel else 'confirm'))
    app.retry_gate.write_text('release after actual native filter proof')
    wait(lambda:event('retry-end'),'Fixture retry response never released',12)
    scope(2);assert value(w,SEARCH)=='QA track 0002';summary(w,'2 selected')
    visible(w,'Show 1 hidden',('Button',));inspect_output(2,'mp4')
    shot('08b-filter-2-retry-settled-'+('cancel' if cancel else 'confirm'))
    write_filter('QA track 0003');scope(3);checkbox(w,3,True,False,30);summary(w,'2 selected')
    write_filter('QA track 0010',focus=False);scope(10);checkbox(w,10,True,False)
    write_filter('QA track 000',focus=False)
    # Native WebView2 AX clips individual row subtrees at viewport edges.
    # Require multiple distinct matching visible rows, no hidden target,
    # exact active input/focus, and the actual cleared-inspector message.
    # Source geometry and exact selected receipt independently cover all IDs.
    expected_multi={f'Select QA track {n:04}' for n in range(1,10)}
    def multiple_scope():
        actual=rows_and_inspectors()
        valid=set(actual['rows']).issubset(expected_multi) and len(actual['rows'])>=2 and not actual['inspector']
        message=exists(w,'Select a visible row to inspect it.',('Text',))
        return actual if valid and message is not None and value(w,SEARCH)=='QA track 000' and search_focus() else None
    observed_multi=wait(multiple_scope,'Multiple visible results did not clear the hidden inspector',8)
    app.trace.append({'multi_filter_native_visible_subset':observed_multi,'expected_matching_ids':sorted(expected_multi),'cleared_inspector_message':True,'focus_preserved':True})
    shot('08c-multiple-filter-clears-hidden-inspector-'+('cancel' if cancel else 'confirm'))
    write_filter('QA track 0007',focus=False);write_filter('QA track 0002',focus=False);write_filter('QA track 9999',focus=False)
    scope(None);visible(w,'No matching results.',('Text',));visible(w,'Clear filter',('Button',));summary(w,'2 selected')
    shot('08c-empty-filter-'+('cancel' if cancel else 'confirm'))
    send_keys('{ESC}',pause=.12);wait(lambda:search_focus() and value(w,SEARCH)=='','Escape did not clear only the query',6)
    checkbox(w,2,True,True);checkbox(w,7,True,True);checkbox(w,3,True,False);summary(w,'2 selected')
    write_filter('QA track 0007',focus=False);scope(7);inspect_output(7,'webm')
    write_filter('');checkbox(w,2,True,True);checkbox(w,7,True,True);checkbox(w,3,True,False);summary(w,'2 selected')
    expected_checks={f'Select QA track {n:04}':int(n in (2,7)) for n in range(1,11)}
    actual_checks=checkbox_states(w)
    assert actual_checks and all(name in expected_checks and state==expected_checks[name] for name,state in actual_checks.items())
    checkbox(w,2,True,True);checkbox(w,7,True,True)
    assert native_selection_count(w)==2
    app.trace.append({'native_final_visible_membership':actual_checks,'exact_total':2,'selected_ids':[2,7]})
    app.no_jobs();shot('08-retry-preserved-overrides-'+('cancel' if cancel else 'confirm'))
    confirm=native_control(w,'Download 2 now',('Button',));assert confirm.is_enabled()
    # P11 has no timing arrow when neither held nor queue timing can be used.
    assert not exists(w,'Choose download timing',BUTTON) and not exists(w,'Download timing',BUTTON),'Impossible timing menu should not be exposed for this media-only selection'
    if cancel:
        close_review(w,app);return
    app.no_jobs()
    point,proof=exact_pointer(w,'Download 2 now','Button',alternate_hit=('Download 2 now','Text'))
    app.trace.append({'confirmation_pointer':proof,'method':'single exact pointer click; no repeated admission'})
    mouse.click(coords=point)
    summary(w,'2 downloads accepted')
    # Read the actual native acceptance list in traversal order; source order
    # is also independently checked by the durable group indices and hashes.
    receipts=read_uia(lambda:[c.window_text() for c in w.descendants() if c.is_visible() and c.element_info.control_type in ('Text','DataItem') and c.window_text().startswith('QA track ') and 'Added as ' in c.window_text()])
    assert len(receipts)==2 and 'QA track 0002' in receipts[0] and 'QA track 0007' in receipts[1],receipts
    shot('09-real-acceptance')
    return receipts

def verify_outputs(app,ffprobe):
    def completed():
        data=read_shared_json(app.db)['items']
        assert len(data)<=2,data
        if any(j['status']=='failed' for j in data):raise AssertionError(str(data))
        return data if len(data)==2 and all(j['status']=='completed' for j in data) else None
    data=wait(completed,'Actual packaged fixture output did not complete',40)
    expected={2:('QA track 0002.mp4',MP4_HASH,['h264','aac']),7:('QA track 0007.webm',WEBM_HASH,['vp9','opus'])}
    result=[]
    assert sorted(j['mediaGroupIndex'] for j in data)==[2,7]
    assert len({j['mediaGroupId'] for j in data})==1
    for j in sorted(data,key=lambda j:j['mediaGroupIndex']):
        index=j['mediaGroupIndex'];name,digest,codecs=expected[index]
        p=Path(j['target']);assert p.parent.resolve()==app.download.resolve() and p.name==name and p.is_file()
        assert sha256(p.read_bytes()).hexdigest()==digest and j.get('publicMedia') and j['mediaGroupTotal']==2
        assert j['url']==f'https://ywd-playlist-fixture.invalid/track/{index:06}.'+p.suffix.lstrip('.')
        probe=json.loads(run_tool(ffprobe,'-v','error','-show_entries','stream=codec_name,codec_type:format=duration','-of','json','-i',str(p)))
        assert [x['codec_name'] for x in probe['streams']]==codecs and float(probe['format']['duration'])>0,probe
        result.append(dict(job_id=j['id'],source_position=index,target=name,bytes=p.stat().st_size,sha256=digest,probe=probe))
    assert {p.name for p in app.download.iterdir() if p.is_file()}=={v[0] for v in expected.values()}
    payloads=app.payloads()
    assert payloads and {s.split('\t')[1] for s in payloads}=={f'https://ywd-playlist-fixture.invalid/track/000002.mp4',f'https://ywd-playlist-fixture.invalid/track/000007.webm'}
    rows=[(method,url,int(n)) for line in payloads for method,url,n in [line.split('\t')]]
    probes=[r for r in rows if r[0] in ('HEAD','GET-probe')]
    full=[r for r in rows if r[0]=='GET']
    assert all(r[2]==(0 if r[0]=='HEAD' else 1) for r in probes)
    expected_urls={f'https://ywd-playlist-fixture.invalid/track/{j["source_position"]:06}.'+Path(j['target']).suffix.lstrip('.') : j['bytes'] for j in result}
    assert set(url for _,url,_ in full)==set(expected_urls)
    assert {url:sum(n for _,u,n in full if url==u) for url in expected_urls}==expected_urls
    app.trace.append({'payload_accounting':{'probes':probes,'full':full,'unique_final_bytes':expected_urls}})
    return result

def run(exe,out,shells=('original','v2'),ten_item_only=False,geometry_and_ten_only=False,geometry_only=0):
    if os.name!='nt' or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted':raise RuntimeError('Disposable hosted Windows required')
    commit,sha=require_expected_receipt(exe,(None,None));out.mkdir(parents=True,exist_ok=True)
    build_info=subprocess.check_output(['go','version','-m',str(exe)],text=True)
    assert 'ywd_playlist_qa' in build_info,'Ordinary package cannot run a deterministic provider fixture test'
    (out/'fixture-build-info.txt').write_text(build_info)
    report={'source_commit':commit,'fixture_portable_sha256':sha,'build_tag':'ywd_playlist_qa','fixture_only':True,'live_youtube_verified':False,'method':'Actual native Wails UI Automation pointer/keyboard and Go engine with deterministic metadata and exact-host in-memory synthetic HTTP payloads; not a public binary or live provider claim.', 'requested_shells':list(shells),'scope':'geometry-only-'+str(geometry_only) if geometry_only else 'ten-item-cancel-confirm-restart-only' if ten_item_only else 'native-range-geometry-and-ten-item-admission' if geometry_and_ten_only else 'full-native-routes-and-ten-item-admission','cases':{}}
    user32=ctypes.windll.user32;prior=screen_mode(prefer_large=True)
    taskbar=user32.FindWindowW('Shell_TrayWnd',None);hide=bool(taskbar and user32.IsWindowVisible(taskbar))
    if hide:user32.ShowWindow(taskbar,0)
    ffprobe,_=actual_tool('ffprobe')
    try:
        with tempfile.TemporaryDirectory(prefix='ywd-p8-playlist-',ignore_cleanup_errors=True) as outer:
            for shell in shells:
                evidence=out/shell;evidence.mkdir();manifest=NativeManifest(evidence/'CAPTURE-MANIFEST.json',exe,'Non-distributable playlist-fixture TAGGED build; actual native window and admission, no live YouTube.')
                profile=Path(outer)/shell;profile.mkdir();cfg,db,download=seed(profile,shell)
                log=evidence/'provider-events.tsv';app=ActualPackagedApp(exe,profile,cfg,db,download,log.resolve())
                app.retry_gate_enabled=ten_item_only
                case=report['cases'].setdefault(shell,{'status':'started'})
                try:
                    w=app.connect()
                    shot=lambda name,keep_pointer=False:app.shot(name,evidence,manifest,shell,keep_pointer=keep_pointer)
                    if geometry_only:
                        r=app.w.rectangle();movie=evidence/f'actual-{geometry_only}-range-wheel-resize.mp4'
                        with record_region(movie,(r.left,r.top,r.width(),r.height())):
                            large_routes(w,app,shot,(geometry_only,))
                        assert movie.exists() and movie.stat().st_size>=4096
                        case.update(status='pass',native_ui_trace=app.trace,routes=['native range geometry '+str(geometry_only)],zero_preconfirmation_payloads=True,recording=movie.name)
                        write_json(out/'run-notes.json',report)
                        continue
                    if not ten_item_only:
                        if not geometry_and_ten_only:common_routes(w,app,shot)
                        large_routes(w,app,shot)
                    r=app.w.rectangle();movie=evidence/'actual-10-item-cancel-and-confirm.mp4'
                    with record_region(movie,(r.left,r.top,r.width(),r.height())):
                        two_selected(w,app,shot,True)
                        admission_order=two_selected(w,app,shot,False)
                        receipt=verify_outputs(app,ffprobe)
                    assert movie.exists() and movie.stat().st_size>=4096
                    app.close()
                    w=app.connect()
                    actual=verify_outputs(app,ffprobe)
                    assert actual==receipt,'Restart altered IDs, positions or final files'
                    shot('10-restart-completed')
                    case.update(english_native_admission='pass',selected_source_order=[2,7],acceptance_receipt_order=admission_order,outputs=receipt,exact_job_count=2,zero_preconfirmation_payloads=True,retry_without_reselection=True,restart_preserved=True)
                    write_json(out/'run-notes.json',report)
                    if not ten_item_only:
                        # The exact fixture outputs and restoration above remain
                        # independently verified. Persian range exercise uses
                        # a fresh empty library with legitimate preference UI.
                        app.close()
                        pp=Path(outer)/(shell+'-fa');pp.mkdir();fcfg,fdb,fdl=seed(pp,shell)
                        persian=ActualPackagedApp(exe,pp,fcfg,fdb,fdl,(evidence/'provider-events-fa.tsv').resolve())
                        try:
                            fw=persian.connect();switch_persian(fw,shell)
                            fa_range(fw,persian,lambda n:persian.shot(n,evidence,manifest,shell))
                            case['persian_native_range']='pass'
                        except Exception:
                            case['persian_native_range']='failed'
                            try:persian.shot('fa-failure-visible-state',evidence,manifest,shell)
                            except Exception:pass
                            raise
                        finally:
                            app.trace.extend(persian.trace);persian.close()

                    case.update(status='pass',native_ui_trace=app.trace,routes=['playlist only 10: cancel, retry, confirm, restart'] if ten_item_only else ['playlist only 10/100/1000'] if geometry_and_ten_only else ['single video','two independent','watch plus explicit playlist','playlist only 10/100/1000'],selected_source_order=[2,7],acceptance_receipt_order=admission_order,outputs=receipt,exact_job_count=2,zero_preconfirmation_payloads=True,retry_without_reselection=True,restart_preserved=True)
                except Exception as exc:
                    case.update(status='failed',error=str(exc),native_ui_trace=app.trace)
                    try:case['uia']=[(c.element_info.control_type,c.window_text()) for c in app.w.descendants() if c.is_visible() and c.window_text()][:180]
                    except Exception:pass
                    try:app.shot('failure-visible-state',evidence,manifest,shell)
                    except Exception:pass
                    raise
                finally:
                    app.close();manifest.flush();write_json(out/'run-notes.json',report)
    finally:
        if hide:user32.ShowWindow(taskbar,5)
        if prior:win32api.ChangeDisplaySettings(prior,0)
        write_json(out/'run-notes.json',report)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('exe',type=Path);p.add_argument('--out',required=True,type=Path);p.add_argument('--shell',choices=('original','v2'));p.add_argument('--ten-item-only',action='store_true',help='Focused fresh-profile native ten-item cancellation/admission/restart; do not repeat already verified routing and 100/1000 enumeration');p.add_argument('--geometry-and-ten-only',action='store_true',help='Focused fresh native range geometry and fixture admission, skip already proved common routes');p.add_argument('--geometry-only',type=int,choices=(100,1000),default=0);a=p.parse_args()
    if a.ten_item_only and a.geometry_and_ten_only:p.error('Choose one focused test scope')
    if a.ten_item_only and not a.shell:p.error('--ten-item-only requires --shell')
    run(a.exe.resolve(strict=True),a.out.resolve(),(a.shell,) if a.shell else ('original','v2'),a.ten_item_only,a.geometry_and_ten_only,a.geometry_only)
