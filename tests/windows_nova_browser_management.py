"""Packaged Windows setup -> real browser Extensions via user-visible copy and paste."""
import argparse
import ctypes
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import traceback
import winreg

import psutil
from pywinauto import Desktop, mouse
from pywinauto.keyboard import send_keys
import win32api
import win32clipboard
import win32con
import win32gui
from windows_design_v2_qa import click, pick, screen_mode, wait
from windows_portable_capture import NativeManifest, require_expected_receipt, write_json

BROWSERS={
    'chrome': ('chrome.exe', r'Google\Chrome', 'chrome://extensions/'),
    'edge': ('msedge.exe', r'Microsoft\Edge', 'edge://extensions/'),
    'brave': ('brave.exe', r'BraveSoftware\Brave-Browser', 'brave://extensions/'),
    'vivaldi': ('vivaldi.exe',r'Vivaldi','vivaldi://extensions/'),
    'chromium': ('chrome.exe', 'Chromium', 'chrome://extensions/'),
}
NAMES={'chrome':'Google Chrome','edge':'Microsoft Edge','brave':'Brave','vivaldi':'Vivaldi','chromium':'Chromium'}
HOST='com.you_want_download.browser'
ORIGIN='chrome-extension://bbgoclldighafaailfbnaobahnoagabm/'


def restore_registration(item):
    key,existed,value=item
    if not existed:
        try:winreg.DeleteKey(winreg.HKEY_CURRENT_USER,key)
        except FileNotFoundError:pass
    else:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key,0,winreg.KEY_SET_VALUE) as registry:
            if value is not None:winreg.SetValueEx(registry,'',0,value[1],value[0])
            else:
                try:winreg.DeleteValue(registry,'')
                except FileNotFoundError:pass


def current_registration(key):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key) as registry:
            try: return key,True,winreg.QueryValueEx(registry,'')
            except FileNotFoundError:return key,True,None
    except FileNotFoundError:return key,False,None


def clipboard_text():
    win32clipboard.OpenClipboard()
    try:
        return win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT) if win32clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT) else ''
    finally:win32clipboard.CloseClipboard()



def setup_button_now(app,name):
    return next((x for x in app.descendants(control_type='Button')
        if x.window_text()==name and x.is_enabled()),None)


def setup_button(app,name,timeout=12):
    # WebView2's accessible tree can expose an enabled real HTML button
    # outside the currently scrolled panel viewport. Visibility alone is
    # not a reliable test of whether Manual setup is already expanded.
    return wait(lambda:setup_button_now(app,name),
        'Prepared native setup control unavailable: '+name,timeout)


def reveal_setup_button_by_tab(app,name):
    # Some provider builds virtualize the offscreen accessible subtree.
    # Visible Manual setup starts a short, predictable keyboard tab order;
    # Tab, unlike Space, cannot accidentally trigger another operation.
    def start_focus():
        app.set_focus();manual=setup_button(app,'Manual setup',2);manual.set_focus()
        return ctypes.windll.user32.GetForegroundWindow()==app.handle and manual.element_info.element.CurrentHasKeyboardFocus
    wait(start_focus,'Manual setup did not retain keyboard focus',8)
    for _ in range(12):
        control=setup_button_now(app,name)
        if control:return control
        assert ctypes.windll.user32.GetForegroundWindow()==app.handle,'App lost foreground during setup keyboard navigation'
        send_keys('{TAB}',pause=.12)
    raise AssertionError('Prepared native setup control absent after keyboard navigation: '+name)


def activate_setup_button(app,name):
    # Use genuine focused keyboard activation: WebView2 may omit Invoke
    # for ARIA-expanded or offscreen buttons. Setting focus on the actual
    # target scrolls the panel into view. Never send input to the asynchronously
    # launched browser or to a different accessible element.
    def focused():
        app.set_focus()
        control=setup_button_now(app,name) or reveal_setup_button_by_tab(app,name)
        control.set_focus()
        if ctypes.windll.user32.GetForegroundWindow()!=app.handle:
            return False
        if not control.element_info.element.CurrentHasKeyboardFocus:
            return False
        return control
    control=wait(focused,'Exact setup control did not retain keyboard focus: '+name,10)
    assert control.element_info.element.CurrentHasKeyboardFocus
    assert ctypes.windll.user32.GetForegroundWindow()==app.handle
    send_keys('{SPACE}',pause=.12)
    return control


_COPY_FEEDBACK=(
    'Address copied. Paste it into the browser address bar and press Enter.',
    'Folder path copied.', 'Extensions address copied. Paste it into the browser address bar.',
    'Copying folder path…', 'Copying Extensions address…', 'Copying address and opening browser…',
    'Select and copy the folder path manually.', 'Copy the selected Extensions address manually.',
    'Open the selected browser manually, then copy and paste the Extensions address.',
)


def copy_feedback(app):
    return sorted({c.window_text() for c in app.descendants(control_type='Text')
                   if c.is_visible() and c.window_text() in _COPY_FEEDBACK})


def physical_setup_click(app,name,out,stem):
    # P8 screenshots show both failed clipboard buttons visible. The previous
    # feedback did not change, even though UIA SetFocus reported success. A
    # real pointer action proves activation independently of keyboard dispatch.
    def focused():
        app.set_focus()
        control=setup_button_now(app,name) or reveal_setup_button_by_tab(app,name)
        control.set_focus()  # scroll actual HTML button into view
        if ctypes.windll.user32.GetForegroundWindow()!=app.handle:return False
        if not control.element_info.element.CurrentHasKeyboardFocus:return False
        return True
    wait(focused,'Exact copy action did not retain keyboard focus: '+name,10)
    img=out/(stem+'-before-click.png')
    app.capture_as_image().save(img)
    ancestor=ctypes.windll.user32.GetAncestor
    ancestor.argtypes=[ctypes.c_void_p,ctypes.c_uint]
    ancestor.restype=ctypes.c_void_p
    desk=Desktop(backend='uia')
    def point():
        # Reacquire after focus-triggered scrolling and the evidence capture.
        if ctypes.windll.user32.GetForegroundWindow()!=app.handle:return False
        control=setup_button_now(app,name)
        if not control or not control.is_visible() or not control.element_info.element.CurrentHasKeyboardFocus:return False
        r=control.rectangle();x,y=(r.left+r.right)//2,(r.top+r.bottom)//2
        dialog=next((d for d in app.descendants(control_type='Window')
                     if d.window_text()=='Browser integration' and d.is_visible()),None)
        if not dialog:return False
        d=dialog.rectangle();a=app.rectangle()
        if not (r.width()>2 and r.height()>2 and d.left<=x<d.right and d.top<=y<d.bottom
                and a.left<=x<a.right and a.top<=y<a.bottom):return False
        if ancestor(win32gui.WindowFromPoint((x,y)),2)!=app.handle:return False
        target_id=tuple(control.element_info.element.GetRuntimeId())
        hit=desk.from_point(x,y)
        for _ in range(8):
            if not hit:return False
            if tuple(hit.element_info.element.GetRuntimeId())==target_id:
                return (x,y)
            hit=hit.parent()
        return False
    coords=wait(point,'Actual visible copy-button hit test failed: '+name,8)
    # Recheck exact foreground and HWND at the point immediately before click.
    assert ctypes.windll.user32.GetForegroundWindow()==app.handle
    assert ancestor(win32gui.WindowFromPoint(coords),2)==app.handle
    mouse.click(coords=coords)
    return {'method':'verified-real-pointer','before_click_screenshot':img.name,'point_px':list(coords)}


def actual_setup_copy(app,name,out,stem,result,expected_feedback,expected_value=None,clipboard_only=True):
    # Each successful receipt MUST have a newly changed clipboard sequence, a
    # success state produced by the actual handler, and the intended text.
    # A missing event can be retried once only for a clipboard-only action,
    # never for the combined browser launch or a demonstrated handler failure.
    actions=result.setdefault('clipboard_action_receipts',[])
    for attempt in range(2 if clipboard_only else 1):
        previous=copy_feedback(app)
        sequence=ctypes.windll.user32.GetClipboardSequenceNumber()
        record=physical_setup_click(app,name,out,f'{stem}-{attempt+1}')
        record.update(action=name,attempt=attempt+1,previous_feedback=previous,sequence_before=sequence)
        actions.append(record)
        try:
            wait(lambda:ctypes.windll.user32.GetClipboardSequenceNumber()!=sequence,
                 'Native clipboard sequence unchanged after actual '+name+' action',8)
        except AssertionError:
            record['sequence_after']=ctypes.windll.user32.GetClipboardSequenceNumber()
            record['feedback_after']=copy_feedback(app)
            if (not clipboard_only or attempt!=0 or record['sequence_after']!=sequence
                    or record['feedback_after']!=previous):raise
            # No handler feedback and no clipboard mutation: one deliberate
            # retry of the idempotent copy action, not an automatic launch.
            continue
        record['sequence_after']=ctypes.windll.user32.GetClipboardSequenceNumber()
        value=wait(clipboard_text,'Actual native clipboard empty after '+name,5)
        if expected_value is not None:assert value==expected_value,(name,value)
        wait(lambda:expected_feedback in copy_feedback(app), 'Actual handler did not report success: '+name,5)
        record['feedback_after']=copy_feedback(app)
        record['exact_expected_value_verified']=expected_value is not None
        return value
    raise AssertionError('No fresh native clipboard receipt: '+name)

def foreground_handle():
    return ctypes.windll.user32.GetForegroundWindow()


def native_address(wnd):
    # Read the address bar of the real browser window, not title nor process
    # arguments. No address is submitted by this capture keyboard sequence.
    def focused():
        if foreground_handle()!=wnd.handle:wnd.set_focus()
        return foreground_handle()==wnd.handle
    wait(focused,'Exact addressed browser did not regain foreground for final readback',8)
    sequence=ctypes.windll.user32.GetClipboardSequenceNumber()
    assert foreground_handle()==wnd.handle
    send_keys('^l',pause=.12)
    assert foreground_handle()==wnd.handle,'Browser lost foreground before actual address copy'
    send_keys('^c',pause=.12)
    wait(lambda:ctypes.windll.user32.GetClipboardSequenceNumber()!=sequence,
         'Browser did not supply a fresh clipboard address',3)
    address=wait(clipboard_text,'Address bar is empty',3)
    assert foreground_handle()==wnd.handle,'Browser lost foreground during final address readback'
    send_keys('{ESC}')
    return address


def current_windows(desktop,image):
    result=[]
    for wnd in desktop.windows():
        if not wnd.is_visible() or wnd.rectangle().height()<300:continue
        try:
            if psutil.Process(wnd.element_info.process_id).name().lower()==image: result.append(wnd)
        except (psutil.Error,OSError):pass
    return result


# This only dismisses visible, non-authentication browser onboarding controls
# in the disposable runner profile. No browser policy/profile files are changed.
ONBOARDING_ACTIONS = (
    'Start without your data',
    'Stay signed out', 'Continue without signing in', 'Continue without data', 'Not now',
    'Skip', 'No, thanks', 'Continue', 'Next', 'Done', 'Finish',
    'Start browsing', 'Confirm and start browsing', 'Continue without my data',
    'Continue without signing in or syncing', 'Don’t sign in', 'Do not sign in',
)


def disable_first_run_option(wnd, candidates, option):
    # Edge may expose each control as a button rather than a Toggle UIA
    # pattern. Read the actual toggle state when available; on this known
    # English Edge page the on switch is a small blue pill, not the label
    # or the separate downward-chevron button for the same option.
    for control in candidates:
        if control.window_text()!=option:
            continue
        r=control.rectangle()
        if not (28<=r.width()<=80 and 14<=r.height()<=36):
            continue
        try:
            state=control.get_toggle_state()
            if state not in (0,1):
                continue
            if state==1:
                control.click_input()
                return 'changed'
            return 'off'
        except Exception:
            pass
        viewport=wnd.rectangle()
        picture=wnd.capture_as_image().convert('RGB')
        x,y=r.mid_point().x-viewport.left,r.mid_point().y-viewport.top
        if not (16<=x<picture.width-16 and 6<=y<picture.height-6):
            continue
        swatches=[picture.getpixel((x+xx,y+yy)) for xx in range(-15,16) for yy in range(-6,7)]
        if sum(b>120 and b-r>65 and b-g>45 for r,g,b in swatches)>=24:
            control.click_input()
            return 'changed'
        # The off thumb sits at the left of the white track. Sampling
        # only the center misses the entire dark thumb in some Edge builds.
        painted_dark_left=sum(max(rgb)<150 and max(rgb)-min(rgb)<26
                              for xx in range(-15,-3) for yy in range(-5,6)
                              for rgb in [picture.getpixel((x+xx,y+yy))])
        if painted_dark_left>=22:
            return 'off'
    return 'unknown'


def edge_onboarding_active(wnd):
    # A genuine browser tab can sit behind Edge's first-run modal;
    # neither its caption nor its omnibox is actionable while obstructed.
    labels={c.window_text() for c in wnd.descendants()
            if c.is_visible() and c.element_info.control_type in ('Button','Text','Header')}
    return ('Start without your data' in labels
            or 'Make browsing feel familiar' in labels
            or any(s.startswith('Welcome to Microsoft Edge,') for s in labels)
            or any(s in labels for s in ('Stay signed out','Continue without signing in',
                   'Continue without my data','Continue without signing in or syncing')))


def choose_ready_browser(windows,known_at_launch,elapsed,foreground):
    """Choose only a genuine active browser after asynchronous launch settles."""
    if not windows:return None
    if known_at_launch is None:return windows[0]
    current=foreground()
    active=next((w for w in windows if w.handle==current),None)
    if active and (active.handle not in known_at_launch or elapsed>=2.0):
        return active if foreground()==active.handle else None
    if elapsed<2.0:return None
    # If a browser does not raise itself after launch, a user can bring it
    # forward. Request ordinary focus only on a verified browser window,
    # prefer a newly launched HWND, then require actual foreground proof.
    target=next((w for w in windows if w.handle not in known_at_launch),windows[0])
    if foreground()!=target.handle:target.set_focus()
    return target if foreground()==target.handle else None


def wait_for_omnibox(desktop, image, report, known_at_launch=None):
    seen = {}
    # Warm launches can asynchronously create a new Chrome window while the
    # already open Extensions window still exposes a perfectly valid UIA
    # omnibox. Do not select an arbitrary ready background window, then race
    # Chrome's own activation with a synchronous SetFocus assertion.
    started=time.monotonic()

    def find():
        windows = current_windows(desktop, image)
        foreground = ctypes.windll.user32.GetForegroundWindow()
        windows.sort(key=lambda w: w.handle != foreground)
        ready=[]
        for wnd in windows:
            if image=='msedge.exe' and edge_onboarding_active(wnd):
                continue
            if any(c.is_visible() and any(label in c.window_text().lower() for label in (
                    'address and search bar', 'address or search bar', 'search or enter web address'))
                    for c in wnd.descendants(control_type='Edit')):
                ready.append(wnd);continue
            # Stock Chrome sometimes omits the omnibox from the UIA Edit
            # collection. A genuine titled browser tab plus native class is
            # enough to try Ctrl+L; later checks still require an Extensions
            # title and independent clipboard readback from its actual omnibox.
            caption=wnd.window_text().replace('\u200b','').strip()
            if image=='msedge.exe' and wnd.class_name()=='Chrome_WidgetWin_1' and caption.endswith(' - Microsoft Edge'):
                # Stock Edge may aggregate multiple tab titles and append
                # its active profile. Require genuine browser tab controls,
                # not just the caption, before trying the documented paste.
                controls=wnd.descendants(control_type='Button')
                if all(any(c.is_visible() and c.window_text()==label for c in controls)
                       for label in ('New Tab','Close tab')):
                    ready.append(wnd);continue
            if wnd.class_name()=='Chrome_WidgetWin_1' and (
                caption in ('New Tab','Extensions') or
                ' - ' in caption and any(caption.endswith(' - '+name) for name in NAMES.values())
            ):
                ready.append(wnd);continue
        # If a real Edge onboarding overlay owns the foreground, complete its
        # visible supported confirmation flow rather than focusing an old tab.
        active_edge_onboarding=image=='msedge.exe' and any(
            w.handle==foreground_handle() and edge_onboarding_active(w) for w in windows)
        if ready and not active_edge_onboarding:
            return choose_ready_browser(ready,known_at_launch,time.monotonic()-started,foreground_handle)
        # The Edge wizard presents several consecutive pages with Continue and
        # no window caption. Include native headings/text as well as button
        # labels to distinguish pages; allow one retry of a delayed UI action.
        for wnd in windows:
            descendants=wnd.descendants()
            visible=[c for c in descendants
                     if c.element_info.control_type=='Button' and c.is_visible() and c.is_enabled()]
            headings=tuple(c.window_text() for c in descendants
                           if c.element_info.control_type in ('Text','Header') and c.is_visible() and c.window_text())
            if image=='msedge.exe' and 'Make browsing feel familiar' in headings:
                # On this fresh hosted runner, decline the two data options.
                # Leave Edge's unrelated launch-at-login option alone. An
                # independently verified Extensions tab + omnibox are still
                # required after leaving onboarding.
                options=('Personalize your Microsoft experiences','Bring recent data from other browsers')
                for option in options:
                    mark='Turned off: '+option
                    if mark in report:
                        continue
                    wnd.set_focus()
                    status=disable_first_run_option(wnd,visible,option)
                    if status=='changed':
                        report.append(mark)
                        time.sleep(.65)
                        return None
                    if status!='off':
                        return None
                # Edge's enabled flag can lag after the optical toggles
                # change. A normal native pointer click on Continue does
                # not activate a disabled button. Do not invoke via UIA.
                # Proceed only from the known, visible, opted-out page.
                final_buttons=[c for c in descendants
                               if c.element_info.control_type=='Button' and c.is_visible()
                               and c.window_text()=='Continue']
                key=(wnd.handle,'familiar-page-continue')
                if len(final_buttons)==1 and seen.get(key,0)<3:
                    button=final_buttons[0]
                    target=button.rectangle()
                    if target.width()>60 and target.height()>16:
                        seen[key]=seen.get(key,0)+1
                        from pywinauto import mouse
                        point=target.mid_point()
                        mouse.click(coords=(point.x,point.y))
                        report.append('Continue from optional settings page')
                        time.sleep(1.0)
                return None
            for label in ONBOARDING_ACTIONS:
                button=next((c for c in visible if c.window_text()==label),None)
                if button is None:
                    continue
                page=(wnd.handle,wnd.window_text(),label,headings,tuple(c.window_text() for c in visible))
                if seen.get(page,0)>=2 or len(report)>=14:
                    continue
                wnd.set_focus()
                button.click_input()
                seen[page]=seen.get(page,0)+1
                report.append(label)
                time.sleep(.85)
                return None
        return None

    return wait(find,'Browser onboarding did not expose a genuine browser tab',40)


def close_runner_browser(image):
    candidate=[p for p in psutil.process_iter(['name','pid']) if (p.info['name'] or '').lower()==image]
    for process in candidate:
        try:process.terminate()
        except (psutil.NoSuchProcess,psutil.AccessDenied):pass
    _,alive=psutil.wait_procs(candidate,timeout=4)
    if any(p.is_running() for p in alive):
        raise AssertionError('Cannot establish a cold browser process start on this disposable runner')
    return len(candidate)


def run(exe,out):
    if os.name!='nt' or os.getenv('RUNNER_ENVIRONMENT')!='github-hosted':
        raise RuntimeError('Disposable hosted Windows CI only')
    commit,digest=require_expected_receipt(exe,(None,None))
    out.mkdir(parents=True,exist_ok=True)
    manifest=NativeManifest(out/'CAPTURE-MANIFEST.json',exe,'native management address bar and packaged setup UI')
    manifest.flush()
    report=dict(commit=commit,portable_sha256=digest,browsers={},limitations=[
        'Default system browser profile in a disposable Windows CI account.',
        'Chromium restricts privileged startup URLs. The app copies the address and opens the detected browser; the operator pastes it.',
        'Actual management UI requires a matching Extensions title and omnibox after the paste. No inference from launch success.',
        'Alternative personal profiles and release upgrade are outside this check.'])
    mode=screen_mode()
    try:
        with tempfile.TemporaryDirectory(prefix='ywd-nova-browser-management-',ignore_cleanup_errors=True) as tmp:
            profile=Path(tmp);config=profile/'Roaming'/'YouWantDownload'
            config.mkdir(parents=True); dest=profile/'Downloads';dest.mkdir()
            (config/'interface-design').write_text('v2\n')
            (config/'startup-choice-v1').write_text('dismissed\n')
            write_json(config/'downloads.json',dict(items=[],settings=dict(concurrency=1,segments=1,
                downloadDirectory=str(dest),autoPaste=False)))
            env=dict(os.environ,APPDATA=str(config.parent),LOCALAPPDATA=str(profile/'Local'),
                     USERPROFILE=str(profile),WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'))
            with (out/'app.log').open('wb') as log:
                proc=subprocess.Popen([str(exe)],cwd=profile,env=env,stdout=log,stderr=subprocess.STDOUT)
            desk=Desktop(backend='uia')
            try:
                app=wait(lambda:next((w for w in desk.windows(title='You Want Download') if w.is_visible()
                    and w.element_info.process_id==proc.pid),None),'Native app window missing',35)
                app.set_focus()
                click(app,'Settings')
                click(app,'Set up in browser')
                def selector():
                    return pick(app,'Browser',('ComboBox','Button'))
                def show_browser_options():
                    control=selector()
                    control.click_input()
                    return control
                def visible_entries():
                    return {c.window_text() for c in app.descendants()
                            if c.is_visible() and c.element_info.control_type in ('ListItem','MenuItem','RadioButton','Button','Text')}
                def fresh_setup_dialog():
                    # Prepared-folder and open-browser actions scroll the
                    # dialog to its bottom. P7's actual Chrome screenshot
                    # has the Browser selector and Close above its viewport;
                    # do not require them to stay visible for the next target.
                    def focus_app():
                        app.set_focus()
                        return ctypes.windll.user32.GetForegroundWindow()==app.handle
                    wait(focus_app,'Exact desktop app did not regain foreground',8)
                    close_control=setup_button_now(app,'Close browser setup')
                    manual=setup_button_now(app,'Manual setup')
                    if manual and not close_control:
                        # The presence of manual action children proves the
                        # disclosure is expanded, even if its header is above
                        # the scroll position. Collapse through its real button.
                        if setup_button_now(app,'Copy address') or setup_button_now(app,'Copy folder path'):
                            activate_setup_button(app,'Manual setup')
                            close_control=setup_button(app,'Close browser setup',8)
                        else:
                            # Offscreen UIA subtree may omit Close; reverse Tab
                            # from the real Manual button moves toward the header.
                            manual.set_focus()
                            for _ in range(8):
                                close_control=setup_button_now(app,'Close browser setup')
                                if close_control:break
                                assert ctypes.windll.user32.GetForegroundWindow()==app.handle
                                send_keys('+{TAB}',pause=.12)
                            assert close_control,'Open setup dialog Close control unavailable'
                    if close_control:
                        activate_setup_button(app,'Close browser setup')
                        wait(lambda:not setup_button_now(app,'Close browser setup') and not setup_button_now(app,'Manual setup'),
                             'Browser setup dialog did not close',8)
                    # General is the only supported entry point. Opening
                    # a new actual dialog resets Manual and its scroll viewport.
                    click(app,'Set up in browser')
                    selector()
                show_browser_options()
                entries=wait(lambda:next((seen for seen in [visible_entries()] if seen.intersection(NAMES.values())),None),
                    'No detected browsers in the native setup control',10)
                detected={bid for bid,label in NAMES.items() if label in entries}
                send_keys('{ESC}')
                if not detected:raise RuntimeError('No real supported installed browser detected')
                for bid in BROWSERS:
                    image,family,expected=BROWSERS[bid]
                    result=report['browsers'][bid]={}
                    if bid not in detected:
                        result.update(status='not tested',reason='Not detected as a standard installation by packaged app')
                        continue
                    key=fr'Software\{family}\NativeMessagingHosts\{HOST}'
                    previous=current_registration(key)
                    try:
                        result['previous_browser_processes_closed']=close_runner_browser(image)
                        fresh_setup_dialog()
                        result['fresh_setup_dialog']=True
                        show_browser_options()
                        click(app,NAMES[bid],('ListItem','MenuItem','RadioButton','Button','Text'))
                        sequence=ctypes.windll.user32.GetClipboardSequenceNumber()
                        click(app,'Set up extension')
                        wait(lambda:ctypes.windll.user32.GetClipboardSequenceNumber()!=sequence,
                            'Primary setup did not copy the verified browser URL',15)
                        assert wait(clipboard_text,'Primary setup browser address missing',5)==expected
                        wait(lambda:current_windows(desk,image),
                            'Primary setup did not open the selected browser executable',20)
                        result['primary_opened_selected_browser']=True
                        app.set_focus()
                        # The compact dialog keeps fallback controls under Manual.
                        setup_button(app,'Manual setup',20)
                        # Setup can already expand Manual (as observed in both
                        # P6 screenshots). Do not collapse it merely because
                        # a child is offscreen. Wait for the prepared tree;
                        # only open the disclosure if no enabled child exists.
                        if not setup_button_now(app,'Copy folder path') and not setup_button_now(app,'Copy address'):
                            try:
                                wait(lambda:setup_button_now(app,'Copy folder path') or setup_button_now(app,'Copy address'),
                                     'Prepared Manual subtree not yet exposed',3)
                            except AssertionError:
                                activate_setup_button(app,'Manual setup')
                        # If Copy address is visible while the folder action is
                        # below the viewport, Manual is already expanded.
                        # Tab reveals the actual folder button if necessary.
                        # The exact read-only path is accessible even when
                        # visually truncated. Verify the copied receipt against
                        # its full native ValuePattern, not a prior clipboard.
                        folder_button=setup_button_now(app,'Copy folder path') or reveal_setup_button_by_tab(app,'Copy folder path')
                        folder_button.set_focus()  # reveal its full read-only companion in UIA
                        folder_edit=wait(lambda:next((c for c in app.descendants(control_type='Edit')
                            if c.window_text()=='Prepared extension folder'),None),
                            'Prepared folder field missing from native setup',12)
                        expected_folder=folder_edit.iface_value.CurrentValue
                        assert expected_folder and Path(expected_folder).is_relative_to(config)
                        folder=Path(actual_setup_copy(app,'Copy folder path',out,f'{bid}-copy-folder',result,
                            'Folder path copied.',expected_folder))
                        assert folder.is_dir() and folder.is_relative_to(config),folder
                        assert (folder/'manifest.json').is_file(),folder
                        registration=current_registration(key)[2]
                        assert registration, f'Missing native registration for {bid}'
                        packet=json.loads(Path(registration[0]).read_text(encoding='utf-8'))
                        assert packet['name']==HOST and packet['allowed_origins']==[ORIGIN]
                        helper=Path(packet['path'])
                        assert helper.is_file() and helper.is_relative_to(config)
                        result['prepared_extension_version']=json.loads((folder/'manifest.json').read_text())['version']
                        result['registered_helper_sha256']=sha256(helper.read_bytes()).hexdigest()
                        img=out/f'{bid}-native-setup.png';app.capture_as_image().save(img)
                        manifest.add_window(img,app,f'{bid} prepared browser integration','classic','en')
                        # Verify the separate fallback, then verify the combined
                        # action copies the correct address on both cold and warm starts.
                        copied=actual_setup_copy(app,'Copy address',out,f'{bid}-copy-address',result,
                            'Extensions address copied. Paste it into the browser address bar.',expected)
                        result['copy_address']=copied
                        # The optional browser reopening action lives in a separate recovery disclosure.
                        # Use keyboard-accessible native controls to reveal it (no duplicated default control).
                        # Focused keyboard activation also reveals an offscreen summary.
                        activate_setup_button(app,'Troubleshooting')
                        close_runner_browser(image)
                        assert not current_windows(desk,image)
                        for phase in ('cold','warm'):
                            known={w.handle for w in current_windows(desk,image)}
                            if phase=='warm':assert known,'Browser was not already open for the warm check'
                            app.set_focus()
                            actual_setup_copy(app,'Reopen browser',out,f'{bid}-{phase}-copy-open',result,
                                'Address copied. Paste it into the browser address bar and press Enter.',expected,clipboard_only=False)
                            onboarding=result.setdefault(f'{phase}_onboarding_actions', [])
                            navigation_receipts=result.setdefault(f'{phase}_browser_navigation',[])
                            wnd=None;addressed=None
                            def opened_extensions():
                                return next((w for w in current_windows(desk,image)
                                    if w.handle==addressed and 'extensions' in w.window_text().lower()),None)
                            def fresh_tab_and_paste():
                                # Always navigate a fresh actual browser tab, not
                                # an existing Extensions tab from a prior phase.
                                # The selected window MUST be the actual foreground
                                # window after the asynchronous browser launch.
                                assert foreground_handle()==addressed,'Selected browser lost foreground before fresh tab'
                                assert clipboard_text()==expected,'Original app-copied URL is no longer available'
                                send_keys('^t',pause=.12)
                                def active_new_tab():
                                    return (foreground_handle()==addressed and
                                            'new tab' in wnd.window_text().lower())
                                wait(active_new_tab,f'{bid} {phase}: fresh New Tab did not become active',8)
                                time.sleep(.65)
                                assert active_new_tab(),'Late browser startup tab replaced the new tab before paste'
                                assert clipboard_text()==expected
                                send_keys('^l',pause=.12)
                                assert active_new_tab(),'New Tab lost active foreground before paste'
                                send_keys('^v',pause=.12)
                                assert active_new_tab(),'New Tab lost active foreground during paste'
                                # Inspect the actual pasted omnibox text BEFORE
                                # Enter. Use its visible focused UIA Value when
                                # available, otherwise genuine select/copy readback.
                                readback=None
                                for c in wnd.descendants(control_type='Edit'):
                                    try:
                                        name=c.window_text().lower()
                                        if (c.is_visible() and c.element_info.element.CurrentHasKeyboardFocus and
                                            any(label in name for label in ('address and search bar','address or search bar','search or enter web address'))):
                                            readback=c.iface_value.CurrentValue
                                            break
                                    except Exception:continue
                                method='native omnibox UIA value'
                                if not readback:
                                    method='native focused omnibox select/copy readback'
                                    sequence=ctypes.windll.user32.GetClipboardSequenceNumber()
                                    assert active_new_tab(),'New Tab lost active foreground before readback'
                                    send_keys('^a',pause=.12)
                                    assert active_new_tab(),'New Tab lost active foreground before clipboard readback'
                                    send_keys('^c',pause=.12)
                                    wait(lambda:ctypes.windll.user32.GetClipboardSequenceNumber()!=sequence,
                                         'Pasted address did not produce fresh native readback',4)
                                    readback=wait(clipboard_text,'Pasted omnibox text unavailable',4)
                                navigation_receipts.append({'active_tab':wnd.window_text(),'readback_method':method,'address_before_enter':readback,
                                    'addressed_hwnd':addressed,'foreground_before_enter':foreground_handle()})
                                assert readback.rstrip('/')==expected.rstrip('/'),'Actual pasted omnibox text differs from app copy'
                                assert clipboard_text().rstrip('/')==expected.rstrip('/')
                                assert active_new_tab(),'Native browser tab changed before Enter'
                                send_keys('{ENTER}',pause=.12)
                            for navigation_attempt in range(2):
                                # Re-select after a real foreground transition. Never
                                # re-run setup, copy/open, register, or paste to a
                                # browser whose active native window is unverified.
                                wnd=wait_for_omnibox(desk,image,onboarding,known_at_launch=known)
                                addressed=wnd.handle
                                navigation_receipts.append({'focus_selection':wnd.window_text(),'addressed_hwnd':addressed,
                                    'foreground_hwnd':foreground_handle(),'known_before_launch':sorted(known)})
                                try:
                                    assert wait(clipboard_text,'Address missing after browser onboarding',5)==expected
                                    fresh_tab_and_paste()
                                    wnd=wait(opened_extensions,
                                        f'{bid} {phase}: browser did not reach Extensions after verified user paste',12)
                                    break
                                except AssertionError as navigation_error:
                                    caption=wnd.window_text().lower()
                                    foreground=foreground_handle()
                                    live=current_windows(desk,image)
                                    replacement=next((w for w in live if w.handle==foreground and w.handle!=addressed),None)
                                    reason=str(navigation_error)
                                    navigation_receipts.append({'observed_failed_tab':wnd.window_text(),'error':reason,
                                        'addressed_hwnd':addressed,'foreground_hwnd':foreground,
                                        'live_browser_windows':[{'hwnd':w.handle,'title':w.window_text()} for w in live]})
                                    # One deliberate replay only for observed
                                    # focus/startup transitions, with the exact
                                    # original copied URL still available. A
                                    # wrong address, a stale clipboard, or a
                                    # non-browser foreground is never accepted.
                                    focus_before_input=reason=='Selected browser lost foreground before fresh tab'
                                    late_focus=bool(replacement and ('foreground' in reason or 'tab changed before Enter' in reason))
                                    startup_tab=any(x in caption for x in ("what's new",'new tab')) and (
                                        'fresh New Tab' in reason or 'startup tab' in reason or 'foreground' in reason or
                                        'did not reach Extensions' in reason or 'tab changed before Enter' in reason)
                                    if (navigation_attempt!=0 or not (focus_before_input or late_focus or startup_tab)
                                        or clipboard_text().rstrip('/')!=expected.rstrip('/')):raise
                            assert 'extensions' in wnd.window_text().lower()
                            # A first-run overlay can arrive after navigation.
                            # Independently re-read the actual address bar after
                            # the visible onboarding is dismissed; never accept
                            # the Extensions title alone or a stale clipboard.
                            def read_address():
                                if image=='msedge.exe' and edge_onboarding_active(wnd):
                                    ready=wait_for_omnibox(desk,image,onboarding)
                                    assert ready.handle==addressed and 'extensions' in ready.window_text().lower(), (
                                        'First-run onboarding displaced the addressed Extensions tab')
                                return native_address(wnd)
                            try:
                                address=read_address()
                            except AssertionError:
                                if image!='msedge.exe' or not edge_onboarding_active(wnd):
                                    raise
                                address=read_address()
                            if image=='msedge.exe':
                                assert not edge_onboarding_active(wnd), 'First-run overlay obscures Extensions'
                            assert address.rstrip('/')==expected.rstrip('/'),(bid,phase,address)
                            assert foreground_handle()==addressed,'Genuine Extensions screenshot target lost foreground'
                            img=out/f'{bid}-{phase}-genuine-extensions.png';wnd.capture_as_image().save(img)
                            assert foreground_handle()==addressed,'Genuine Extensions screenshot target changed'
                            manifest.add_window(img,wnd,f'{bid} genuine Windows Extensions via manual paste ({phase})','browser default','en')
                            result[phase]={'address':address,'process_id':wnd.element_info.process_id,
                                           'method':'application copy/open followed by user paste in browser'}
                        result['status']='passed'
                    except Exception as e:
                        windows=current_windows(desk,image)
                        result.update(status='failed',error=f'{type(e).__name__}: {e}',traceback=traceback.format_exc(),
                                      browser_titles=[w.window_text() for w in windows],
                                      visible_onboarding_controls=[
                                          {'kind': c.element_info.control_type, 'name': c.window_text()[:100]}
                                          for w in windows for c in w.descendants()
                                          if c.element_info.control_type in ('Button','Text','Header') and c.is_visible()
                                          and c.window_text()
                                      ][:50])
                        # Capture the desktop application too, even when the
                        # failure precedes browser launch; retain original evidence.
                        try:
                            app.set_focus()
                            app.capture_as_image().save(out/f'{bid}-unexpected-app.png')
                            result['visible_app_controls']=[{'kind':c.element_info.control_type,'name':c.window_text()[:100]}
                                for c in app.descendants() if c.is_visible() and c.window_text()][:80]
                        except Exception as capture_error:
                            result['app_diagnostic_capture_error']=str(capture_error)
                        if windows:
                            windows[0].capture_as_image().save(out/f'{bid}-unexpected-browser.png')
                    finally:
                        restore_registration(previous)
                        close_runner_browser(image)
                assert all(x['status']!='failed' for x in report['browsers'].values()),report['browsers']
            finally:
                if proc.poll() is None:subprocess.run(['taskkill','/pid',str(proc.pid),'/t','/f'],capture_output=True,check=False)
    except Exception as e:
        report['error']=f'{type(e).__name__}: {e}'
        raise
    finally:
        write_json(out/'run-notes.json',report)
        if mode:win32api.ChangeDisplaySettings(mode,0)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('exe',type=lambda x:Path(x).resolve(strict=True))
    cli.add_argument('--out',required=True,type=lambda x:Path(x).resolve())
    args=cli.parse_args()
    run(args.exe,args.out)
