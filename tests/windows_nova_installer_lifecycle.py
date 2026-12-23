"""Fresh, manual upgrade, failed replacement/rollback and uninstall of real Nova Setup."""
import argparse
from contextlib import contextmanager
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import struct
import tempfile
import time
import uuid
import winreg

from pywinauto import Desktop
import pywintypes
import win32api
import win32clipboard
import win32gui
import win32con
import win32file
import win32com.client
import psutil

from windows_nova_installer_upgrade import (
    BASELINE_EXE_SHA, BASELINE_SETUP_BYTES, BASELINE_SETUP_SHA, BASELINE_VERSION,
    EXE, UNINSTALL, VERSION, digest, installed, readreg, run_setup, uninstall, shutdown, window_for,
)
from windows_portable_capture import record_region, write_json
from installer_icon_frames import (check_icon_identity, save_icon_sheet, validate_caption_frames,
    caption_pixel_receipt, failure_card_disclosure_pixels)
from installer_link_info import parse_shell_link

USER32 = ctypes.WinDLL("user32", use_last_error=True)
USER32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
USER32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
USER32.GetDpiForWindow.argtypes = [wintypes.HWND]



def inspect_pe_icon_groups(path):
    """Read PE icon directory resources without executing the binary."""
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    pointer=ctypes.c_void_p
    kernel.LoadLibraryExW.argtypes=[wintypes.LPCWSTR,pointer,wintypes.DWORD]
    kernel.LoadLibraryExW.restype=pointer
    kernel.FreeLibrary.argtypes=[pointer]
    kernel.FindResourceW.argtypes=[pointer,pointer,pointer]
    kernel.FindResourceW.restype=pointer
    kernel.SizeofResource.argtypes=[pointer,pointer]
    kernel.SizeofResource.restype=wintypes.DWORD
    kernel.LoadResource.argtypes=[pointer,pointer]
    kernel.LoadResource.restype=pointer
    kernel.LockResource.argtypes=[pointer]
    kernel.LockResource.restype=pointer
    callback_type=ctypes.WINFUNCTYPE(wintypes.BOOL,pointer,pointer,pointer,ctypes.c_ssize_t)
    kernel.EnumResourceNamesW.argtypes=[pointer,pointer,callback_type,ctypes.c_ssize_t]
    module=kernel.LoadLibraryExW(str(path),None,2) # LOAD_LIBRARY_AS_DATAFILE
    assert module, (path,ctypes.get_last_error())
    groups=[]
    failures=[]
    @callback_type
    def read_group(_module,_kind,name,_param):
        try:
            resource=kernel.FindResourceW(module,name,14)
            length=kernel.SizeofResource(module,resource)
            address=kernel.LockResource(kernel.LoadResource(module,resource))
            raw=ctypes.string_at(address,length) if address and length else b''
            _reserved,kind,count=struct.unpack_from('<HHH',raw)
            assert kind==1 and len(raw)>=6+14*count
            group=[]
            for i in range(count):
                width,height,_,_,planes,bits,length,ident=struct.unpack_from('<BBBBHHIH',raw,6+14*i)
                group.append(dict(width=width or 256,height=height or 256,bits=bits,bytes=length,resource=ident))
            groups.append(group)
        except Exception as exc:
            failures.append(str(exc))
        return 1
    try:
        kernel.EnumResourceNamesW(module,14,read_group,0)
        assert groups and not failures,(path,failures)
        expected={16,20,24,32,48,256}
        assert any(expected.issubset({frame['width'] for frame in group if frame['width']==frame['height']}) for group in groups),(path,groups)
        return groups
    finally:
        kernel.FreeLibrary(module)

def until(predicate, description, seconds=30, interval=0.10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        value = predicate()
        if value:
            return value
        time.sleep(interval)
    raise AssertionError(description)


def nsis(setup, target, env=None):
    suffix = f" /D={target}" if target is not None else ""
    return subprocess.Popen(f'"{setup}"{suffix}', executable=str(setup), env=env)


def button(window, caption):
    control = window.child_window(title_re="^" + "".join("&?" + re.escape(c) for c in caption) + "$", class_name="Button")
    control.wait("visible enabled", timeout=30)
    return control


def assert_diagnostic_copy(window, diagnostic):
    expected = diagnostic.window_text().replace("\r\n", "\n")
    button(window, "Copy diagnostic details").click_input()

    def copied():
        try:
            win32clipboard.OpenClipboard()
            try:
                return win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT).replace("\r\n", "\n") == expected
            finally:
                win32clipboard.CloseClipboard()
        except (pywintypes.error, TypeError):
            return False

    until(copied, "Explicit Copy diagnostic details did not copy complete actual diagnostics", seconds=5)


def measure_path_copy_baseline(window, edit):
    """Measure rendered ink, not merely equal HWND top edges. Both controls
    use the same Segoe UI font; path text was 10 px above the button in P7.
    """
    frame=window.capture_as_image().convert('RGB')
    outer=window.rectangle()
    copy=button(window,"Copy path").wrapper_object()
    dpi=USER32.GetDpiForWindow(window.handle)
    def bottom_ink(control):
        r=control.rectangle()
        # Exclude the border and focus outline. Normal Nova dark foreground
        # has all three RGB channels over 140; inner surfaces are below that.
        edge=max(2,round(3*dpi/96))
        left,top,right,bottom=(r.left-outer.left+edge,r.top-outer.top+edge,
                               r.right-outer.left-edge,r.bottom-outer.top-edge)
        assert 0<=left<right<=frame.width and 0<=top<bottom<=frame.height
        rows=[y for y in range(top,bottom) if sum(min(frame.getpixel((x,y)))>140 for x in range(left,right))>=2]
        assert rows, "No rendered path/button ink found"
        return rows[-1]
    path_bottom,copy_bottom=bottom_ink(edit),bottom_ink(copy)
    difference=round((copy_bottom-path_bottom)*96/dpi,2)
    assert abs(difference)<=4, (difference,path_bottom,copy_bottom)
    return {"path_ink_bottom_px":path_bottom,"copy_ink_bottom_px":copy_bottom,
            "logical_baseline_delta":difference,"dpi":dpi}

def exact_running_pids(exe):
    found=set()
    for process in psutil.process_iter(["exe"]):
        try:
            candidate=process.info.get("exe")
            if candidate and Path(candidate).resolve()==exe.resolve():
                found.add(process.pid)
        except (psutil.NoSuchProcess,psutil.AccessDenied,OSError):pass
    return found

def shortcut_paths():
    shell=win32com.client.Dispatch("WScript.Shell")
    desktop=Path(shell.SpecialFolders("Desktop"))/"You Want Download.lnk"
    group=Path(shell.SpecialFolders("Programs"))/"You Want Download"
    return shell,{"desktop":desktop,"start":group/"You Want Download.lnk","uninstall":group/"Uninstall.lnk"}

def exact_link_target(path, expected):
    # resolve(strict=True) normalizes 8.3 path aliases to the real Unicode path.
    if not isinstance(path,str) or not path:
        return False
    try:
        actual=Path(path).resolve(strict=True)
        return actual==expected.resolve(strict=True) and actual.samefile(expected)
    except (OSError,ValueError):
        return False


def wide_link_pidl_path(pidl):
    # pywin32's generic SHGetPathFromIDList returned ANSI bytes on hosted
    # Windows. Never decode that lossy result into a supposedly valid target.
    # This validated raw serialized absolute PIDL is the actual link's data;
    # call the documented W API directly and copy out its UTF-16 path.
    if not pidl:
        return ""
    module=ctypes.WinDLL("shell32",use_last_error=True)
    getpath=module.SHGetPathFromIDListW
    getpath.argtypes=[ctypes.c_void_p,wintypes.LPWSTR]
    getpath.restype=wintypes.BOOL
    source=ctypes.create_string_buffer(pidl)
    path=ctypes.create_unicode_buffer(260)  # API requires MAX_PATH capacity
    return path.value if getpath(ctypes.cast(source,ctypes.c_void_p),path) else ""


def unicode_diagnostic(entry,key,value):
    # Persist byte-valued automation diagnostics as hex only; never let a
    # JSON serialization failure erase evidence, or treat ANSI as Unicode.
    if isinstance(value,bytes):
        entry[key+"_ansi_bytes_hex"]=value.hex()
        return ""
    entry[key]=value if isinstance(value,str) else repr(value)
    return value if isinstance(value,str) else ""


def verify_shortcut_targets(target, out, report):
    import pythoncom
    from win32com.shell import shell
    # Guard the actual COM interface GUID. IShellLinkA (000214EE...) cannot
    # represent Persian paths on an English ANSI code page. The old WScript
    # automation TargetPath may also be lossy. Use the genuine Unicode API.
    iid=str(shell.IID_IShellLink).lower()
    assert iid=="{000214f9-0000-0000-c000-000000000046}", f"Expected IShellLinkW, got {iid}"
    wscript,paths=shortcut_paths();receipt={}
    report["checks"]["shortcut_targets"]=receipt
    assert readreg(UNINSTALL,"DesktopShortcut")==1, "Checked desktop shortcut not recorded as installer-owned"
    for label,link in paths.items():
        assert link.is_file(), f"Actual {label} shortcut not created: {link}"
        expected=target/("Uninstall.exe" if label=="uninstall" else EXE)
        # Capture original native link bytes before any shell resolution/launch.
        # .lnk.bin prevents accidental shell activation from evidence archives.
        raw=out/("installed-shortcut-"+label+".lnk.bin")
        shutil.copyfile(link,raw)
        entry={"link":str(link),"expected_target":str(expected.resolve(strict=True)),
               "raw_evidence":raw.name,"bytes":raw.stat().st_size,"sha256":digest(raw),
               "native_interface":iid,
               "raw_contains_unicode_install_directory_component":target.name.encode("utf-16le") in raw.read_bytes()}
        receipt[label]=entry
        native=pythoncom.CoCreateInstance(shell.CLSID_ShellLink,None,pythoncom.CLSCTX_INPROC_SERVER,shell.IID_IShellLink)
        persisted=native.QueryInterface(pythoncom.IID_IPersistFile)
        persisted.Load(str(link),0)  # load only; never Save or modify the original link
        native_path=""
        try:
            native_path,_=native.GetPath(0)
        except pywintypes.com_error as error:
            entry["native_getpath_error"]=str(error)
        native_path=unicode_diagnostic(entry,"native_target",native_path)
        # Inspect the actual .lnk header/LinkInfo, never a reconstructed
        # path from installer settings or an ANSI fallback. The P9 raw link
        # contains both ANSI "???" and exact Unicode data.
        parsed,pidl=parse_shell_link(raw.read_bytes())
        entry["binary_link_info"]=parsed
        native_pidl=wide_link_pidl_path(pidl)
        entry["native_pidl_target"]=native_pidl
        entry["native_pid_api"]="SHGetPathFromIDListW"
        entry["native_path_matches"]=exact_link_target(native_path,expected)
        entry["native_pidl_matches"]=exact_link_target(native_pidl,expected)
        entry["unicode_link_info_matches"]=exact_link_target(parsed.get("unicode_target"),expected)
        assert entry["native_path_matches"] or entry["native_pidl_matches"] or entry["unicode_link_info_matches"], (label,native_path,native_pidl,parsed,expected)
        # For this genuine local long Unicode-path fixture verify the stored
        # LinkInfo itself too, when provided; a valid PIDL may legitimately
        # work without LinkInfo. Both user app shortcuts must subsequently
        # actually activate the same exact executable through ShellExecute.
        if parsed.get("unicode_target"):
            assert entry["unicode_link_info_matches"], (label,parsed,expected)
        icon,index=native.GetIconLocation()
        icon=unicode_diagnostic(entry,"native_icon_path",icon)
        entry["native_icon_index"]=index
        if entry.get("native_icon_path_ansi_bytes_hex"):
            # Never mistake nonempty ANSI bytes for a default icon. If the
            # wrapper is lossy, require an explicit exact Unicode icon path.
            assert exact_link_target(parsed.get("icon_location_unicode"),expected), (label,parsed,expected)
        assert index==0 and (not icon or exact_link_target(icon,expected)), (label,icon,index,expected)
        # Keep the older automation reading as a diagnostic, not as the
        # authoritative Unicode reader; don't hide any disagreement.
        try:
            legacy=wscript.CreateShortcut(str(link))
            legacy_target=unicode_diagnostic(entry,"wscript_target",legacy.TargetPath)
            entry["wscript_matches"]=exact_link_target(legacy_target,expected)
            unicode_diagnostic(entry,"wscript_icon",legacy.IconLocation)
        except pywintypes.com_error as error:
            entry["wscript_error"]=str(error)
        assert digest(link)==entry["sha256"], "Read-only shortcut inspection changed the link"
    return receipt


def verify_shortcut_launches(target,out,report):
    # This is actual .lnk activation through Windows ShellExecute, NOT a direct
    # subprocess of the expected exe. Verify that exact Unicode installed
    # application starts from each native user shortcut independently.
    config=Path(os.environ["APPDATA"])/"YouWantDownload"
    assert not config.exists(), f"Refusing to overwrite preexisting configuration: {config}"
    config.mkdir(parents=False,exist_ok=False)
    results={}
    report["checks"]["actual_shortcut_launches"]=results
    exe=target/EXE
    try:
        (config/"startup-choice-v1").write_text("dismissed\n",encoding="ascii")
        _,paths=shortcut_paths()
        desktop=Desktop(backend="uia")
        for label in ("desktop","start"):
            link=paths[label]
            assert not exact_running_pids(exe),"Expected installed application to be stopped before shortcut activation"
            os.startfile(str(link), "open")
            app=window_for(desktop,exe)
            pid=app.element_info.process_id
            actual=Path(psutil.Process(pid).exe())
            assert actual.samefile(exe) and actual.resolve(strict=True)==exe.resolve(strict=True), (label,actual,exe)
            observed=set()
            until(lambda:exact_running_pids(exe)=={pid},"Expected one exact installed application PID after shortcut activation",5)
            stop=time.monotonic()+1.0
            while time.monotonic()<stop:
                observed.update(exact_running_pids(exe))
                time.sleep(.05)
            assert observed=={pid}, (label,observed,pid)
            image=out/("actual-"+label+"-shortcut-launch.png")
            app.capture_as_image().save(image)
            results[label]={"link":str(link),"activated_by":"Windows ShellExecute of .lnk",
                            "launched_path":str(actual.resolve(strict=True)),"observed_exact_pids":sorted(observed),
                            "sha256":digest(actual),"screenshot":image.name}
            shutdown(exe)
            assert not exact_running_pids(exe)
    finally:
        shutdown(exe)
        assert not exact_running_pids(exe)
        shutil.rmtree(config)


def assert_completion_path_copy(window, edit, expected):
    value=edit.window_text()
    style=USER32.GetWindowLongW(edit.handle,-16)
    assert style & 0x800, "Location must remain native/read-only"
    assert not style & (0x4 | 0x100000 | 0x200000), "Location must not have multiline/horizontal/vertical scrollbars"
    if "…" in value:
        head,tail=value.split("…",1)
        assert head and tail and str(expected).casefold().startswith(head.casefold()) and str(expected).casefold().endswith(tail.casefold()), value
    else:
        assert Path(value).resolve()==expected.resolve(), value
    sequence=USER32.GetClipboardSequenceNumber()
    button(window,"Copy path").click_input()
    def copied():
        try:
            if USER32.GetClipboardSequenceNumber()==sequence:return False
            win32clipboard.OpenClipboard()
            try:return Path(win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)).resolve()==expected.resolve()
            finally:win32clipboard.CloseClipboard()
        except (OSError,pywintypes.error,TypeError):
            return False
    until(copied,"Explicit Copy path did not copy the full exact installation path",seconds=5)
    return "…" in value

def label(window, caption):
    window.child_window(title=caption, class_name="Static").wait("visible", timeout=45)


def rendered_label(window, caption, *, regex=False):
    """Check pixels of the actual label, not just its accessible HWND."""
    from collections import Counter
    criteria = {"title_re": caption} if regex else {"title": caption}
    control = window.child_window(class_name="Static", **criteria)
    control.wait("visible", timeout=10)
    r = control.rectangle()
    outer = window.rectangle()
    # GDI may paint one frame after the HWND is exposed. Retry a bounded
    # period, never accept an accessibility-only label without visible ink.
    def ink():
        frame = window.capture_as_image().convert("RGB")
        area = (r.left-outer.left, r.top-outer.top, r.right-outer.left, r.bottom-outer.top)
        if not (0 <= area[0] < area[2] <= frame.width and 0 <= area[1] < area[3] <= frame.height):
            return False
        pixels = Counter(frame.crop(area).getdata())
        if not pixels:
            return False
        background = pixels.most_common(1)[0][0]
        contrast = sum(n for rgb, n in pixels.items()
                       if abs(sum(rgb)-sum(background)) >= 225)
        return contrast >= 12
    until(ink, "Native label has no rendered text: "+caption, 3)


def geometry(window):
    client = wintypes.RECT()
    assert USER32.GetClientRect(window.handle, ctypes.byref(client))
    dpi = USER32.GetDpiForWindow(window.handle)
    assert dpi, "DPI unavailable"
    style = USER32.GetWindowLongW(window.handle, -16)
    assert not style & (0x00040000 | 0x00010000), f"Window can resize or maximize: {style:#x}"
    logical = [round(client.right * 96 / dpi), round(client.bottom * 96 / dpi)]
    desktop = [USER32.GetSystemMetrics(0), USER32.GetSystemMetrics(1)]
    if desktop[0] * 96 / dpi >= 840 and desktop[1] * 96 / dpi >= 640:
        assert all(abs(n - expected) <= 5 for n, expected in zip(logical, [760, 520])), logical
    work = win32api.GetMonitorInfo(win32api.MonitorFromWindow(window.handle, 2))["Work"]
    outer = window.rectangle()
    assert (work[0]-8 <= outer.left < outer.right <= work[2]+8 and
            work[1]-8 <= outer.top < outer.bottom <= work[3]+8), (str(outer), work)
    return dict(monitor_work_area_px=work, client_px=[client.right, client.bottom], logical_px=logical, dpi=dpi,
                desktop_px=desktop, resizable=False, maximizable=False)


@contextmanager
def network_denied_for_installer(setup):
    """Temporary rule for this exact disposable EXE only; never alters firewall policy."""
    command = str(Path(os.environ["SystemRoot"]) / "System32" / "netsh.exe")
    name = f"YWD-Nova-hosted-QA-{uuid.uuid4()}"
    notification = subprocess.run(
        [command, "advfirewall", "firewall", "add", "rule", "name=" + name,
         "dir=out", "action=block", "program=" + str(setup), "enable=yes", "profile=any"],
        capture_output=True, timeout=15,
    )
    if notification.returncode:
        # The test still runs, but cannot claim network isolation.
        yield {"application_egress_denied": False, "reason": "Could not add bounded test firewall rule"}
        return
    try:
        # A rule is meaningful only on a host with Windows Firewall enabled.
        probe = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command",
             "$p=@(Get-NetFirewallProfile -PolicyStore ActiveStore); if ($p.Count -gt 0 -and "
             "@($p | Where-Object { $_.Enabled -ne 'True' }).Count -eq 0) { exit 0 }; exit 3"],
            capture_output=True, timeout=20,
        )
        yield {"application_egress_denied": probe.returncode == 0,
               "scope": "exact Setup executable only; not a host-wide offline test"}
    finally:
        removed = subprocess.run(
            [command, "advfirewall", "firewall", "delete", "rule", "name=" + name,
             "program=" + str(setup)], capture_output=True, timeout=15,
        )
        assert removed.returncode == 0, "Could not remove temporary installer firewall rule"


@contextmanager
def held_without_delete(path):
    handle = win32file.CreateFile(str(path), win32con.GENERIC_READ,
        win32con.FILE_SHARE_READ | win32con.FILE_SHARE_WRITE, None,
        win32con.OPEN_EXISTING, win32con.FILE_ATTRIBUTE_NORMAL, None)
    try:
        yield
    finally:
        handle.Close()


def owned_files(target):
    return {p.relative_to(target).as_posix(): digest(p) for p in target.rglob("*") if p.is_file()}


def capture(out, report, dialog, scenario):
    image = out / (scenario + ".png")
    dialog.capture_as_image().save(image)
    report["screenshots"].append(dict(name=image.name, sha256=digest(image), **geometry(dialog)))



def rounded_progress_pixels(frame, dialog_rect, bar_rect, dpi):
    """Measure exact-color runs in the unretouched native capture; no golden image."""
    pixels = frame.convert("RGB")
    if pixels.size != (dialog_rect.right-dialog_rect.left, dialog_rect.bottom-dialog_rect.top):
        return {"result": "not-measured", "reason": "capture/window bounds differ"}
    left, top, right, bottom = (
        bar_rect[0]-dialog_rect.left, bar_rect[1]-dialog_rect.top,
        bar_rect[2]-dialog_rect.left, bar_rect[3]-dialog_rect.top)
    if not (0 <= left < right <= pixels.width and 0 <= top < bottom <= pixels.height):
        return {"result": "fail", "reason": "native progress control clips outside its window"}
    track = max(6, round(8*dpi/96))
    y = bottom-track//2-1
    if y < top or right-left < round(100*dpi/96):
        return {"result": "fail", "reason": "progress bounds too small"}
    fill, inactive, border = (52,120,246), (16,25,37), (41,57,77)
    colors = [pixels.getpixel((x,y)) for x in range(left,right)]
    active = [i for i,c in enumerate(colors) if c == fill]
    painted = sum(c in (fill,inactive,border) for c in colors)
    if painted < .9*len(colors):
        return {"result": "fail", "reason": "legacy/unexpected progress track paint", "painted_pixels": painted}
    if not active:
        return {"result": "not-measured", "reason": "track sampled before active fill was painted"}
    gaps = active[-1]-active[0]+1-len(active)
    # Rounded endcaps must leave the track's outer corners painted in the card
    # surface. Pixel count tolerance covers the rounded edge rasterization.
    vertical = bottom-track
    surface = (19,30,45)
    rounded = all(pixels.getpixel(point) == surface for point in
        ((left,vertical),(right-1,vertical),(left,bottom-1),(right-1,bottom-1)))
    return {"result": "pass" if gaps <= 2 and rounded else "fail",
            "active_fill_pixels": len(active), "fill_gap_pixels": gaps, "rounded_corners": rounded}

def progress_evidence(out, report, dialog, scenario):
    """Observe the genuine NSIS progress control; never slow down installation."""
    if scenario in report["progress"]:
        return
    heading = ("Uninstalling" if "uninstall" in scenario else "Installing") + " You Want Download"
    # Direct HWND enumeration avoids repeated pywinauto tree queries while the
    # native progress page is alive; look for its specific title and control.
    controls = []
    def visit(hwnd, items):
        if win32gui.IsWindowVisible(hwnd):
            items.append(hwnd)
        return True
    try:
        win32gui.EnumChildWindows(dialog.handle, visit, controls)
        if not any(win32gui.GetClassName(hwnd) == "Static"
                   and win32gui.GetWindowText(hwnd) == heading for hwnd in controls):
            return
        hwnd = next((hwnd for hwnd in controls
                     if win32gui.GetClassName(hwnd) == "msctls_progress32"
                     and win32gui.GetDlgCtrlID(hwnd) == 1004), None)
        if not hwnd:
            return
        position = int(win32gui.SendMessage(hwnd, 0x408, 0, 0))  # PBM_GETPOS
        maximum = int(win32gui.SendMessage(hwnd, 0x407, 0, 0))   # PBM_GETRANGE
        receipt = {"observed_native_control": True, "position": position, "maximum": maximum}
        report["progress"][scenario] = receipt
        # The result page might replace this one during GDI capture. Verify
        # that the same progress HWND still exists and is visible afterward.
        from PIL import Image
        outer = dialog.rectangle()
        bar = win32gui.GetWindowRect(hwnd)
        capture(out, report, dialog, scenario+"-progress")
        if not win32gui.IsWindow(hwnd) or not win32gui.IsWindowVisible(hwnd):
            report["screenshots"].pop()
            (out / (scenario+"-progress.png")).unlink(missing_ok=True)
            receipt["screenshot_unavailable"] = "page changed during capture"
        else:
            receipt["screenshot"] = scenario+"-progress.png"
            with Image.open(out / receipt["screenshot"]) as frame:
                receipt["premium_pixels"] = rounded_progress_pixels(
                    frame, outer, bar, USER32.GetDpiForWindow(dialog.handle))
            # Real native button and live NSIS list-view only; no fabricated
            # progress, no delayed extraction. If the page transitions during
            # either click, explicitly mark that operation unobserved.
            if win32gui.IsWindow(hwnd):
                page = win32gui.GetParent(hwnd)
                details = win32gui.GetDlgItem(page, 1027)
                log = win32gui.GetDlgItem(page, 1016)
                if details and log and win32gui.IsWindowVisible(details) and not win32gui.IsWindowVisible(log):
                    caption = win32gui.GetWindowText(details)
                    receipt["details_initial_caption"] = caption
                    win32gui.SendMessage(details, 0x00F5, 0, 0)
                    if win32gui.IsWindow(hwnd) and win32gui.IsWindowVisible(hwnd):
                        assert win32gui.IsWindowVisible(log), "Show details did not reveal the genuine NSIS log"
                        assert win32gui.IsWindowVisible(details) and "Hide details" in win32gui.GetWindowText(details), "Show details did not leave a usable Hide details button"
                        receipt["details_show"] = True
                        receipt["details_native_items"] = win32gui.SendMessage(log, 0x1004, 0, 0)  # LVM_GETITEMCOUNT
                        capture(out, report, dialog, scenario+"-progress-expanded-details")
                        if win32gui.IsWindow(hwnd) and win32gui.IsWindowVisible(log):
                            receipt["expanded_details_screenshot"] = scenario+"-progress-expanded-details.png"
                            copy_log=win32gui.GetDlgItem(page,0x6A03)
                            assert copy_log and win32gui.IsWindowVisible(copy_log),"Expanded live log has no Copy details action"
                            if receipt["details_native_items"]>0:
                                # Snapshot immutable log lines before copy. More lines may
                                # arrive between reads; the copied live log must include the
                                # entire prior prefix exactly, not a truncated excerpt.
                                try:
                                    view=dialog.child_window(handle=log).wrapper_object()
                                    prior_count=view.item_count()
                                    prior=[view.get_item(i).text() for i in range(prior_count)]
                                except Exception:
                                    if win32gui.IsWindow(hwnd) and win32gui.IsWindowVisible(log):
                                        raise
                                    prior=[]
                                if prior and win32gui.IsWindow(hwnd) and win32gui.IsWindowVisible(copy_log):
                                    sequence=USER32.GetClipboardSequenceNumber()
                                    win32gui.SendMessage(copy_log,0x00F5,0,0)
                                    if win32gui.IsWindow(copy_log):
                                        assert win32gui.GetWindowText(copy_log)=="Copied details","Progress log copy failed"
                                        assert USER32.GetClipboardSequenceNumber()!=sequence
                                        win32clipboard.OpenClipboard()
                                        try:
                                            copied=win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
                                        finally:win32clipboard.CloseClipboard()
                                        assert copied.startswith("\r\n".join(prior)+"\r\n"),"Incomplete or altered native log copy"
                                        receipt["progress_copy"]={"prior_lines":len(prior),"copied_chars":len(copied)}
                                else:
                                    receipt["progress_copy_unobserved"]="Install transitioned before copy or log was empty"
                            if win32gui.IsWindow(details) and win32gui.IsWindowVisible(details):
                                win32gui.SendMessage(details, 0x00F5, 0, 0)
                            if win32gui.IsWindow(hwnd) and win32gui.IsWindowVisible(hwnd):
                                assert not win32gui.IsWindowVisible(log), "Hide details did not collapse the live log"
                                assert not win32gui.IsWindowVisible(copy_log), "Hidden live log left Copy details visible"
                                assert win32gui.IsWindowVisible(details) and "Show details" in win32gui.GetWindowText(details), "Hide details did not restore the Show details button"
                                receipt["details_hide"] = True
                                capture(out, report, dialog, scenario+"-progress-collapsed-details")
                                if win32gui.IsWindow(hwnd) and win32gui.IsWindowVisible(hwnd):
                                    receipt["collapsed_details_screenshot"] = scenario+"-progress-collapsed-details.png"
                                else:
                                    report["screenshots"].pop()
                                    (out/(scenario+"-progress-collapsed-details.png")).unlink(missing_ok=True)
                        else:
                            report["screenshots"].pop()
                            (out/(scenario+"-progress-expanded-details.png")).unlink(missing_ok=True)
                if not receipt.get("details_hide"):
                    receipt["details_hide_unavailable"] = "Live progress page completed before repeatable Show/Hide observation"
    except (pywintypes.error, RuntimeError) as error:
        # A disappearing child is not proof of progress unless already read.
        receipt = report["progress"].get(scenario)
        if receipt is not None:
            receipt["screenshot_unavailable"] = type(error).__name__


def observe_progress_status(dialog, report, scenario):
    """Record actual native progress captions on all transition polls.

    This is deliberately separate from the first screenshot capture, which
    returns after observing progress once. Fast removal may still finish
    between polls; recordings are the independent visual check.
    """
    controls = []
    def visit(hwnd, items):
        if win32gui.IsWindowVisible(hwnd) and win32gui.GetDlgCtrlID(hwnd) == 1006 and win32gui.GetClassName(hwnd) == "Static":
            if win32gui.GetDlgItem(win32gui.GetParent(hwnd), 1004):
                items.append(hwnd)
        return True
    try:
        win32gui.EnumChildWindows(dialog.handle, visit, controls)
        captions = [win32gui.GetWindowText(hwnd).strip() for hwnd in controls if win32gui.IsWindow(hwnd)]
    except (pywintypes.error, RuntimeError):
        return  # Native progress window can disappear during enumeration.
    for caption in captions:
        if not caption:
            continue
        observations = report.setdefault("progress_status_observations", {}).setdefault(scenario, [])
        if caption not in observations:
            observations.append(caption)
        assert caption.casefold() != "completed", "Native progress page prematurely claims success before final outcome"


def assert_no_legacy_back(dialog):
    # Native NSIS IDC_BACK remains allocated, but has no valid navigation
    # target in the single-configuration / progress / outcome flow.
    hwnd = win32gui.GetDlgItem(dialog.handle, 3)
    if hwnd:
        left, top, right, bottom = win32gui.GetWindowRect(hwnd)
        assert not win32gui.IsWindowVisible(hwnd), (
            "Unexpected visible legacy Back HWND", (left, top, right, bottom))


def inspect_completion_launch_choice(out, report, dialog, scenario, final_checked=False):
    from pywinauto.keyboard import send_keys
    box = button(dialog, "Launch You Want Download").wrapper_object()
    assert box.get_check_state() == 0, "Launch should default to unchecked"
    box.set_focus()
    send_keys("{SPACE}")
    until(lambda: box.get_check_state() == 1, "Space did not select launch preference", 3)
    capture(out, report, dialog, scenario+"-launch-keyboard-focus")
    send_keys("{SPACE}")
    until(lambda: box.get_check_state() == 0, "Space did not clear launch preference", 3)
    report["checks"]["completion_only_launch_keyboard_activation"] = True
    if final_checked:
        send_keys("{SPACE}")
        until(lambda: box.get_check_state() == 1, "Space did not select launch preference before Finish", 3)
        capture(out, report, dialog, scenario+"-launch-checked")


def inspect_welcome_controls(out, report, dialog, destination, target, scenario):
    from pywinauto.keyboard import send_keys
    from pywinauto import mouse

    destination.click_input()
    send_keys("^a")
    capture(out, report, dialog, scenario+"-path-keyboard-focus")
    assert Path(destination.window_text()).resolve() == target.resolve()
    # Inspect activation of the desktop option using the actual keyboard. Restore
    # its original preference so this visual test does not alter installation defaults.
    box = button(dialog, "Create a desktop shortcut").wrapper_object()
    original = box.get_check_state()
    box.set_focus()
    send_keys("{SPACE}")
    until(lambda: box.get_check_state() != original, "Space did not toggle desktop shortcut", 3)
    capture(out, report, dialog, scenario+"-desktop-keyboard-focus")
    send_keys("{SPACE}")
    until(lambda: box.get_check_state() == original, "Desktop shortcut option was not restored", 3)
    browse = button(dialog, "Browse...")
    mid = browse.rectangle().mid_point()
    mouse.move(coords=(mid.x, mid.y))
    time.sleep(.15)
    capture(out, report, dialog, scenario+"-browse-hover")
    report["checks"]["desktop_checkbox_keyboard_activation"] = True
    # Fresh fixture deliberately opts in, so actual optional shortcut target is
    # checked by the packaged run, rather than merely testing a checkbox.
    _,links=shortcut_paths()
    assert not any(path.exists() for path in links.values()), "Refusing to overwrite preexisting shortcuts"
    if box.get_check_state()==0:
        box.set_focus();send_keys("{SPACE}")
        until(lambda: box.get_check_state()==1, "Could not select desktop shortcut for isolated fixture",3)


def record(out, dialog, scenario):
    frame = wintypes.RECT()
    dwm = ctypes.WinDLL("dwmapi", use_last_error=True)
    visible_frame = dwm.DwmGetWindowAttribute(ctypes.c_void_p(dialog.handle), 9, ctypes.byref(frame), ctypes.sizeof(frame))
    rect = frame if visible_frame == 0 else dialog.rectangle()
    desktop_width, desktop_height = USER32.GetSystemMetrics(0), USER32.GetSystemMetrics(1)
    # Capture inside the visible frame so invisible DWM borders and any
    # runner desktop behind the window never become part of the recording.
    left, top = max(0, rect.left + 5), max(0, rect.top + 5)
    right, bottom = min(desktop_width, rect.right - 5), min(desktop_height, rect.bottom - 5)
    return record_region(out / (scenario + ".mp4"), (left, top, right-left, bottom-top), 2)


def video_receipt(out, report, scenario):
    clip = out / (scenario + ".mp4")
    assert clip.is_file() and clip.stat().st_size >= 4096, f"No recording for {scenario}"
    report["videos"].append(dict(name=clip.name, sha256=digest(clip), bytes=clip.stat().st_size))


def explorer_windows(target):
    shell = win32com.client.Dispatch("Shell.Application")
    handles = set()
    for window in shell.Windows():
        try:
            if Path(window.Document.Folder.Self.Path).resolve() == target.resolve():
                handles.add(int(window.HWND))
        except (AttributeError, OSError, TypeError, pywintypes.com_error):
            continue
    return handles


def setup_scenario(setup, target, out, report, scenario, *, absent_error=None, open_folder=False,
                   registered_default=False, launch_after_finish=False):
    started = time.monotonic()
    launch_env = None
    owned_config = None
    proc = None
    try:
        if launch_after_finish:
            # The installer uses native $DESKTOP/$SMPROGRAMS shell folders.
            # Do NOT change APPDATA/USERPROFILE/LOCALAPPDATA in its environment:
            # that creates a different, incomplete shell profile from the parent
            # WScript shortcut verifier and the subsequent native uninstaller.
            # We only run on a disposable hosted runner. Refuse existing YWD
            # configuration, and create/delete only this explicitly owned fixture.
            config = Path(os.environ["APPDATA"])/"YouWantDownload"
            assert not config.exists(), f"Refusing to overwrite preexisting configuration: {config}"
            config.mkdir(parents=False,exist_ok=False)
            owned_config = config
            (config/"startup-choice-v1").write_text("dismissed\n",encoding="ascii")
            launch_env = dict(os.environ,WEBVIEW2_USER_DATA_FOLDER=str(target.parent/"Finish launch WebView2"))
            _,links=shortcut_paths()
            assert links["desktop"].parent.is_dir(), "Hosted shell desktop is missing"
            assert links["start"].parent.parent.is_dir(), "Hosted shell Programs is missing"
            report["checks"]["fresh_shell_identity"]={
                "actual_profile":os.environ["USERPROFILE"],"actual_appdata":os.environ["APPDATA"],
                "actual_localappdata":os.environ["LOCALAPPDATA"],
                "shortcuts":{key:str(value) for key,value in links.items()},
                "test_owned_config":str(owned_config),"isolated_webview":launch_env["WEBVIEW2_USER_DATA_FOLDER"]}
        proc = nsis(setup, None if registered_default else target, launch_env)
        desktop = Desktop(backend="win32")

        def welcome():
            for candidate in desktop.windows(class_name="#32770", process=proc.pid, visible_only=True):
                if not candidate.window_text().startswith("You Want Download"):
                    continue
                dialog = desktop.window(handle=candidate.handle)
                marker = dialog.child_window(title="Install You Want Download", class_name="Static")
                if marker.exists(timeout=0) and marker.is_visible():
                    return dialog

        window = until(welcome, "Unique visible Nova installer Welcome did not appear", seconds=35)
        destination = window.child_window(class_name="Edit")
        destination.wait("visible", timeout=12)
        assert Path(destination.window_text()).resolve() == target.resolve(), "Unexpected destination in actual welcome"
        rendered_label(window, "Installation location")
        rendered_label(window, r"^Required:.*Available:", regex=True)
        disk_label = window.child_window(title_re=r"^Required:.*Available:", class_name="Static").window_text()
        disk_match = re.search(r"Required: (\d+) MiB \(estimate\).*Available: (\d+) MiB", disk_label)
        assert disk_match, disk_label
        existing_parent = target
        while not existing_parent.exists():
            assert existing_parent.parent != existing_parent
            existing_parent = existing_parent.parent
        free = ctypes.c_ulonglong()
        disk_api = ctypes.WinDLL("kernel32", use_last_error=True).GetDiskFreeSpaceExW
        disk_api.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_ulonglong), ctypes.c_void_p, ctypes.c_void_p]
        disk_api.restype = wintypes.BOOL
        assert disk_api(str(existing_parent), ctypes.byref(free), None, None)
        available = free.value // (1024*1024)
        required, shown_available = map(int, disk_match.groups())
        assert required >= 1 and abs(available-shown_available)<64, (disk_label, available)
        report["checks"][scenario+"-disk-space"] = {"required_estimate_mib": required, "displayed_available_mib": shown_available, "measured_free_mib": available}
        assert_no_legacy_back(window)
        assert not any(c.is_visible() and "Launch after installation" in c.window_text().replace("&", "") for c in window.descendants(class_name="Button")), "Launch must only appear on completion"
        capture(out, report, window, scenario+"-welcome")
        visible_time = time.monotonic() - started
        with record(out, window, scenario):
            if scenario == "candidate-fresh":
                inspect_welcome_controls(out, report, window, destination, target, scenario)
                box=button(window,"Create a desktop shortcut").wrapper_object()
                assert box.get_check_state()==1, "Desktop shortcut option not checked before Install"
                report["checks"]["fresh_desktop_checked_before_install"]=True
                capture(out,report,window,"candidate-fresh-desktop-checked-before-install")
            install = button(window, "Install")
            clicked = time.monotonic()
            install.click_input()
            expected = "Installation failed" if absent_error else "Installation completed"
            outcomes = ("Installation failed", "Installation completed")

            def visible_outcome():
                assert_no_legacy_back(window)
                observe_progress_status(window, report, scenario)
                for text in outcomes:
                    marker = window.child_window(title=text, class_name="Static")
                    if marker.exists(timeout=0) and marker.is_visible():
                        return text
                for other in desktop.windows(class_name="#32770", process=proc.pid, visible_only=True):
                    if win32gui.GetWindow(other.handle, win32con.GW_OWNER) == window.handle:
                        notices = [ctrl.window_text() for ctrl in other.children()
                                   if ctrl.class_name() == "Static" and ctrl.is_visible() and ctrl.window_text()]
                        if notices:
                            return "Unexpected modal: " + " ".join(notices)
                progress_evidence(out, report, window, scenario)

            actual = until(visible_outcome, "No installer completion, failure, or modal appeared", 45, interval=.02)
            outcome_time = time.monotonic() - clicked
            capture(out, report, window, scenario+"-result")
            report["checks"][scenario+"-outcome"] = actual
            assert actual == expected, (actual, expected)
            if not absent_error:
                rendered_label(window, "Installation location")
                rendered_label(window, f"Version {VERSION}")
                result_path = window.child_window(class_name="Edit")
                result_path.wait("visible", timeout=8)
                baseline=measure_path_copy_baseline(window,result_path.wrapper_object())
                elided=assert_completion_path_copy(window,result_path,target)
                if scenario=="candidate-fresh":assert elided,"Long Unicode completion path was not middle-elided"
                report["checks"][scenario+"-completion-path-readable"] = {"copy_exact":True,"elided":elided,"alignment":baseline}
                if scenario == "candidate-fresh":
                    _,links=shortcut_paths()
                    report["checks"]["fresh_shortcut_observation_before_finish"]={
                        "desktop_registered":readreg(UNINSTALL,"DesktopShortcut"),
                        "links":{key:{"path":str(value),"exists":value.is_file()} for key,value in links.items()}}
                    inspect_completion_launch_choice(out, report, window, scenario, launch_after_finish)
            if absent_error:
                rendered_label(window, absent_error)
                rendered_label(window, "Close Setup and restart it to choose another folder."
                               if scenario == "candidate-foreign-destination" else
                               "Close Setup, resolve the issue, then run Setup again.")
                button(window, "Show technical details").click_input()
                button(window, "Hide technical details")
                diagnostic = window.child_window(class_name="Edit")
                diagnostic.wait("visible",timeout=8)
                assert "Installation folder:" in diagnostic.window_text()
                assert f"Package {VERSION}" in diagnostic.window_text()
                assert absent_error in diagnostic.window_text()
                assert USER32.GetWindowLongW(diagnostic.handle, -16) & 0x800, "Diagnostics must be read only"
                assert not USER32.GetWindowLongW(diagnostic.handle, -16) & 0x100000, "Diagnostics should wrap without horizontal scrollbar"
                assert_diagnostic_copy(window, diagnostic)
                report["checks"][scenario+"-diagnostic-copy"] = True
                capture(out, report, window, scenario+"-technical-details")
                diagnostic_hwnd=diagnostic.wrapper_object().handle
                copy_hwnd=button(window, "Copy diagnostic details").wrapper_object().handle
                button(window, "Hide technical details").click_input()
                button(window, "Show technical details")
                assert win32gui.IsWindow(diagnostic_hwnd) and not win32gui.IsWindowVisible(diagnostic_hwnd), "Collapsed failure diagnostics stayed visible or were replaced"
                assert win32gui.IsWindow(copy_hwnd) and not win32gui.IsWindowVisible(copy_hwnd), "Hidden failure diagnostics left Copy active"
                capture(out, report, window, scenario+"-technical-details-collapsed")
        if open_folder:
            # Evidence of the actual Shell dispatch, not just of the button.
            before = explorer_windows(target)
            button(window, "Open Install Folder").click_input()
            handles = until(lambda: explorer_windows(target)-before, "Expected Explorer at actual installation path")
            for hwnd in handles:
                win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
            window.set_focus()
            report["checks"]["opened_exact_install_folder"] = True
        # Stop the desktop recorder before the test window disappears.
        # This prevents unrelated runner windows from entering the evidence.
        assert not exact_running_pids(target/EXE), "Fresh launch check needs no already-running target"
        button(window, "Close" if absent_error else "Finish").click_input()
        launch_seen=set()
        # Poll while the setup exits, including the normally brief launch
        # boundary. Sampling cannot prove absence of arbitrarily short-lived
        # transients; it does prove one sustained installed application PID.
        started_sampling=time.monotonic()
        while proc.poll() is None and time.monotonic()-started_sampling<25:
            launch_seen.update(exact_running_pids(target/EXE))
            time.sleep(.05)
        rc = proc.wait(timeout=25)
        assert (rc != 0) == bool(absent_error), f"{scenario} unexpected exit: {rc}"
        if not absent_error:
            payload_mib = ((target/EXE).stat().st_size+(target/"Uninstall.exe").stat().st_size+1048575)//1048576
            assert required >= payload_mib, (required, payload_mib, "Disk estimate is smaller than the installed payload")
            report["checks"][scenario+"-disk-space"]["actual_payload_mib_rounded_up"] = payload_mib
        if launch_after_finish:
            # The installer, not the test, must start the exact installed app.
            app = window_for(Desktop(backend="uia"), target / EXE)
            pid = app.element_info.process_id
            assert Path(psutil.Process(pid).exe()).samefile(target / EXE)
            until(lambda:exact_running_pids(target/EXE)=={pid},"Expected one exact installed application PID",5)
            settle=time.monotonic()+1.0
            while time.monotonic()<settle:
                launch_seen.update(exact_running_pids(target/EXE))
                time.sleep(.05)
            assert launch_seen=={pid}, ("Unexpected additional application processes",launch_seen,pid)
            app.capture_as_image().save(out/(scenario+"-launched-app.png"))
            report["checks"]["checked_finish_launched_exact_installed_app"] = {
                "pid": pid, "observed_exact_pids": sorted(launch_seen), "sha256": digest(target/EXE), "screenshot": scenario+"-launched-app.png"
            }
            shutdown(target / EXE)
        elif not absent_error:
            # Unchecked Finish must not start this exact installed executable.
            time.sleep(.8)
            assert not launch_seen, "Unchecked Finish unexpectedly started target"
            for app in psutil.process_iter(["exe"]):
                try:
                    path = app.info.get("exe")
                    assert not path or Path(path).resolve() != (target/EXE).resolve(), "Unchecked Finish launched the application"
                except (psutil.NoSuchProcess, psutil.AccessDenied, OSError):
                    pass
            report["checks"]["unchecked_finish_did_not_launch"] = True
        video_receipt(out, report, scenario)
        report["checks"][scenario] = dict(exit=rc, startup_to_welcome_seconds=round(visible_time, 3),
            install_to_outcome_seconds=round(outcome_time, 3))
    finally:
        if proc is not None and proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=10)
        if owned_config is not None:
            shutdown(target/EXE)
            assert not exact_running_pids(target/EXE), "Unable to stop isolated app before cleanup"
            # Exact directory this function created only, never a preexisting
            # profile, and never shell links or user Downloads.
            shutil.rmtree(owned_config)


def ui_uninstall(target, out, report, *, locked_app=False):
    exe = target / "Uninstall.exe"
    assert exe.is_file()
    desktop = Desktop(backend="win32")
    known = {w.handle for w in desktop.windows(class_name="#32770")}
    proc = subprocess.Popen([str(exe)])
    scenario = "candidate-locked-uninstall" if locked_app else "candidate-interactive-uninstall"
    heading = "Uninstallation failed" if locked_app else "Uninstallation completed"
    try:
        def find():
            for candidate in desktop.windows(class_name="#32770"):
                if not candidate.is_visible() or candidate.handle in known or "You Want Download" not in candidate.window_text():
                    continue
                dialog = desktop.window(handle=candidate.handle)
                control = dialog.child_window(title_re=r"(?:&)?Uninstall", class_name="Button")
                if control.exists(timeout=0) and control.is_visible():
                    return dialog
        window = until(find, "Actual NSIS uninstaller confirmation not found")
        # Save the genuine confirmation before assertions so a missing or
        # clipped policy caption still leaves actionable failure evidence.
        capture(out, report, window, scenario+"-confirmation")
        rendered_label(window, "Remove: installed app, shortcuts and owned browser registration.")
        rendered_label(window, "Keep: downloads, history, queues, settings and partial/temporary data.")
        rendered_label(window, "Optional external media tools are untouched.")
        assert_no_legacy_back(window)
        path=window.child_window(class_name="Edit");path.wait("visible",timeout=8)
        alignment=measure_path_copy_baseline(window,path.wrapper_object())
        elided=assert_completion_path_copy(window,path,target)
        report["checks"][scenario+"-confirmation-path"]={"copy_exact":True,"elided":elided,"alignment":alignment}
        with record(out, window, scenario):
            start = time.monotonic()
            button(window, "Uninstall").click_input()
            def complete():
                assert_no_legacy_back(window)
                observe_progress_status(window, report, scenario)
                progress_evidence(out, report, window, scenario)
                marker = window.child_window(title=heading, class_name="Static")
                return marker.exists(timeout=0) and marker.is_visible()
            until(complete, "Actual uninstall outcome not observed", 45, interval=.02)
            elapsed = time.monotonic() - start
            capture(out, report, window, scenario+("-error" if locked_app else "-success"))
            if not locked_app:
                rendered_label(window, "Preserved on this computer")
                rendered_label(window, "Downloads, history, queues, settings and partial/temporary data.")
                rendered_label(window, "Optional external media tools are untouched.")
            if locked_app:
                rendered_label(window, "Close You Want Download and run Uninstall again.")
                rendered_label(window, "Close this window before trying another removal.")
                button(window, "Show technical details").click_input()
                button(window, "Hide technical details")
                diagnostic = window.child_window(class_name="Edit")
                diagnostic.wait("visible",timeout=8)
                assert "Installation folder:" in diagnostic.window_text()
                assert f"Package {VERSION}" in diagnostic.window_text()
                assert "Close You Want Download and run Uninstall again." in diagnostic.window_text()
                assert USER32.GetWindowLongW(diagnostic.handle, -16) & 0x800, "Diagnostics must be read only"
                assert not USER32.GetWindowLongW(diagnostic.handle, -16) & 0x100000, "Diagnostics should wrap without horizontal scrollbar"
                assert_diagnostic_copy(window, diagnostic)
                report["checks"][scenario+"-diagnostic-copy"] = True
                capture(out, report, window, scenario+"-technical-details")
                diagnostic_hwnd=diagnostic.wrapper_object().handle
                copy_hwnd=button(window, "Copy diagnostic details").wrapper_object().handle
                button(window, "Hide technical details").click_input()
                button(window, "Show technical details")
                assert win32gui.IsWindow(diagnostic_hwnd) and not win32gui.IsWindowVisible(diagnostic_hwnd), "Collapsed failure diagnostics stayed visible or were replaced"
                assert win32gui.IsWindow(copy_hwnd) and not win32gui.IsWindowVisible(copy_hwnd), "Hidden failure diagnostics left Copy active"
                capture(out, report, window, scenario+"-technical-details-collapsed")
        button(window, "Close" if locked_app else "Finish").click_input()
        until(lambda: not window.exists(timeout=0), "Uninstaller stayed open after final action")
        if locked_app:
            proc.wait(timeout=25)
            assert (target/EXE).is_file() and exe.is_file(), "Failed uninstall removed the installation"
            assert Path(readreg(UNINSTALL, "InstallLocation")).resolve() == target.resolve()
        else:
            assert proc.wait(timeout=25) == 0
            assert not (target/EXE).exists() and not exe.exists()
            assert readreg(UNINSTALL, "InstallLocation") is None
        video_receipt(out, report, scenario)
        report["checks"][scenario] = dict(remove_to_outcome_seconds=round(elapsed, 3))
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=10)


def diagnose_silent_uninstall(target, root, report, *, cwd=None):
    """Reproduce stock public update QA's /S invocation and parent CWD.

    NSIS's ordinary initial launcher returns before its temporary copy runs.
    Exit 0 alone does not establish removal. If the stock invocation fails,
    use an exact temporary copy with NSIS's documented `_?=` argument to
    obtain the actual uninstall section's exit status. Never convert that
    diagnostic retry into a passing ordinary-uninstall receipt.
    """
    exe = target / EXE
    uninstaller = target / "Uninstall.exe"
    assert root.resolve() == target.parent.resolve()
    assert exe.is_file() and uninstaller.is_file()
    assert Path(readreg(UNINSTALL, "InstallLocation") or "").resolve() == target.resolve()
    working_dir = root if cwd is None else cwd
    receipt = {"ordinary_launcher_exit": None, "ordinary_removal": None,
               "diagnostic_copy_exit": None, "installed_uninstaller_sha256": digest(uninstaller),
               "cwd": "disposable installation parent" if cwd is None else "unchanged inherited QA checkout directory, matching the prior in-app upgrade test"}
    report["checks"]["stock_silent_uninstall"] = receipt

    def state():
        return {"app_exists": exe.exists(), "uninstaller_exists": uninstaller.exists(),
                "registration_exists": readreg(UNINSTALL, "InstallLocation") is not None}

    # Keep an exact copy before removal, not a rebuilt or fixture executable.
    diagnostic = root / "uninstall-diagnostic-copy.exe"
    shutil.copyfile(uninstaller, diagnostic)
    assert digest(diagnostic) == receipt["installed_uninstaller_sha256"]
    launcher = subprocess.run([str(uninstaller), "/S"], cwd=working_dir, timeout=90, check=False)
    receipt["ordinary_launcher_exit"] = launcher.returncode
    def removed():
        receipt["ordinary_removal"] = state()
        return not any(receipt["ordinary_removal"].values())
    try:
        until(removed, "Stock silent uninstall left application, uninstaller or registration", 45)
        assert launcher.returncode == 0
        receipt["passed"] = True
    except AssertionError:
        # Only reproduce the section with all three originals intact and the
        # registry still owned by this disposable install. Avoid running two
        # removals on a partially removed install or a foreign registration.
        receipt["passed"] = False
        current = state()
        if all(current.values()) and Path(readreg(UNINSTALL, "InstallLocation") or "").resolve() == target.resolve():
            # The normal launcher had 45 seconds. If its child still runs,
            # do not race a second removal. Detect the NSIS temporary copy
            # specifically by its standard path/name and command line.
            import psutil
            child_running = False
            for proc in psutil.process_iter(["cmdline"]):
                try:
                    command = " ".join(proc.info.get("cmdline") or ())
                    if "_?=" in command:
                        candidate = command.split("_?=", 1)[1].strip().strip(chr(34))
                        if candidate and Path(candidate).resolve() == target.resolve():
                            child_running = True
                            break
                except (psutil.NoSuchProcess, psutil.AccessDenied, OSError):
                    continue
            receipt["ordinary_child_still_running"] = child_running
            if not child_running:
                # _?= must be the final raw, unquoted value, including spaces.
                worker = subprocess.run(f'"{diagnostic}" /S _?={target}', executable=str(diagnostic),
                                        cwd=working_dir, timeout=90, check=False)
                receipt["diagnostic_copy_exit"] = worker.returncode
                receipt["diagnostic_copy_removal"] = state()
        raise
    finally:
        diagnostic.unlink(missing_ok=True)


@contextmanager
def browser_registration_fixture(root):
    """Use only the disposable runner user hive; never replace an existing value."""
    suffix = r"\NativeMessagingHosts\com.you_want_download.browser"
    owned_key = r"Software\Google\Chrome"+suffix
    foreign_key = r"Software\Microsoft\Edge"+suffix
    sentinel = "NovaLifecycleFixture"
    views = (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY)
    owned = str(Path(os.environ["APPDATA"])/"YouWantDownload"/"browser-setup"/"com.you_want_download.browser.json")
    foreign = str(root/"manual registration not owned by setup.json")
    entries = ((owned_key, "", owned), (owned_key, sentinel, "preserve non-default data"), (foreign_key, "", foreign))

    def get(path, name, view):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_READ|view) as key:
                return winreg.QueryValueEx(key, name)[0]
        except FileNotFoundError:
            return None

    for view in views:
        for path, name, _ in entries:
            assert get(path, name, view) is None, "Disposable registry fixture unexpectedly collides"
    try:
        for view in views:
            for path, name, value in entries:
                with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE|view) as key:
                    winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
        yield
        for view in views:
            assert get(owned_key, "", view) is None, "Uninstall left the owned native messaging registration"
            assert get(owned_key, sentinel, view)=="preserve non-default data", "Uninstall deleted unrelated registry metadata"
            assert get(foreign_key, "", view)==foreign, "Uninstall changed a manually configured native messaging registration"
    finally:
        for view in views:
            for path, name, value in entries:
                if get(path, name, view)==value:
                    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE|view) as key:
                        winreg.DeleteValue(key, name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("setup", "baseline", "portable", "out"):
        parser.add_argument("--"+name, required=True, type=Path)
    args = parser.parse_args()
    if os.name != "nt" or os.getenv("RUNNER_ENVIRONMENT") != "github-hosted":
        raise RuntimeError("Run only on disposable hosted Windows with an interactive desktop")
    args.out.mkdir(parents=True, exist_ok=True)
    setup, baseline, portable = [p.resolve(strict=True) for p in (args.setup, args.baseline, args.portable)]
    assert shutil.which("ffmpeg"), "Native videos require FFmpeg"
    assert digest(baseline) == BASELINE_SETUP_SHA and baseline.stat().st_size == BASELINE_SETUP_BYTES
    assert setup.stat().st_size <= 7_500_000
    assert readreg(UNINSTALL, "InstallLocation") is None, "Refusing to touch an existing installation"
    image = lambda p: {"sha256": digest(p), "bytes": p.stat().st_size}
    report = dict(passed=False, candidate_commit=os.getenv("GITHUB_SHA"), ci_run_id=os.getenv("GITHUB_RUN_ID"),
                  runner=platform.platform(), setup=image(setup), baseline_setup=image(baseline),
                  portable=image(portable), checks={}, screenshots=[], videos=[], progress={},
                  evidence_limits=["DPI recorded as measured on hosted Windows; other scales not implied.",
                                   "Fast progress may finish before a real frame can be observed."])
    try:
        report["icon_groups"]={"setup":inspect_pe_icon_groups(setup),"portable":inspect_pe_icon_groups(portable)}
        ico_dir=Path(__file__).resolve().parents[1]/"build/windows"
        sheet=[]
        report["exact_icon_frames"]={}
        report["caption_source_identity"]=validate_caption_frames(ico_dir)
        for label,exe,expected in [("setup",setup,"yd-installer.ico"),("portable",portable,"icon.ico")]:
            receipt,frames=check_icon_identity(exe,ico_dir/expected)
            report["exact_icon_frames"][label]=receipt;sheet.append((label,frames))
        with tempfile.TemporaryDirectory(prefix="nova lifecycle ", ignore_cleanup_errors=True) as folder:
            root = Path(folder)
            fresh = root / ("Fresh نصب in another folder " + "Long destination " * 4 + "end")
            foreign = root / "Foreign installation fixture"
            install = root / "Existing مسیر with spaces"
            candidate = root / "Nova-Setup-Isolated.exe"
            shutil.copyfile(setup, candidate)
            assert image(setup) == image(candidate)
            # Disposable user documents: preserved even if an installation/UI step fails.
            downloaded = root / "Downloads" / "do not remove.bin"
            downloaded.parent.mkdir()
            downloaded.write_bytes(b"Nova QA: preexisting user-owned download")
            preserve = {downloaded: digest(downloaded)}
            try:
                with network_denied_for_installer(candidate) as isolated:
                    report["checks"]["fresh-egress"] = isolated
                    setup_scenario(candidate, fresh, args.out, report, "candidate-fresh", open_folder=True, launch_after_finish=True)
                report["fresh_version_info"] = installed(fresh, VERSION)
                report["icon_groups"]["installed"]=inspect_pe_icon_groups(fresh/EXE)
                report["icon_groups"]["uninstaller"]=inspect_pe_icon_groups(fresh/"Uninstall.exe")
                assert digest(fresh/EXE) == image(portable)["sha256"]
                for label,exe,expected in [("installed",fresh/EXE,"icon.ico"),("uninstaller",fresh/"Uninstall.exe","yd-uninstaller.ico")]:
                    receipt,frames=check_icon_identity(exe,ico_dir/expected)
                    report["exact_icon_frames"][label]=receipt;sheet.append((label,frames))
                save_icon_sheet(args.out/"packaged-icon-frames.png",sheet)
                verify_shortcut_targets(fresh,args.out,report)
                verify_shortcut_launches(fresh,args.out,report)
                fresh_receipt = owned_files(fresh)
                with held_without_delete(fresh/EXE):
                    ui_uninstall(fresh, args.out, report, locked_app=True)
                assert owned_files(fresh) == fresh_receipt, "Failed uninstall modified owned files"
                assert digest(downloaded) == preserve[downloaded], "Failed uninstall altered the existing download"
                ui_uninstall(fresh, args.out, report)
                _,links=shortcut_paths()
                assert not any(path.exists() for path in links.values()), "Owned shortcuts survived removal"
                report["checks"]["shortcut_removal"]=True
                # A non-owned executable is a real collision, not a simulated error.
                # Preserve it byte-for-byte, explain restarting Setup, and verify
                # that the failed setup does not create an uninstaller.
                foreign.mkdir()
                foreign_exe = foreign / EXE
                foreign_exe.write_bytes(b"Unrelated fixture - no permission to overwrite")
                foreign_hash = digest(foreign_exe)
                setup_scenario(candidate, foreign, args.out, report, "candidate-foreign-destination",
                               absent_error="This folder contains application files not owned by this installation.")
                assert digest(foreign_exe) == foreign_hash and not (foreign/"Uninstall.exe").exists()
                report["checks"]["foreign-destination-preserved"] = True
                baseline_start = time.monotonic()
                run_setup(baseline, install, BASELINE_VERSION)
                report["checks"]["public-baseline-silent-fixture"] = dict(elapsed_seconds=round(time.monotonic()-baseline_start,3))
                assert digest(install/EXE) == BASELINE_EXE_SHA
                preserved_in_folder = install / "do not remove.txt"
                preserved_in_folder.write_bytes(b"Nova QA: unrelated documents inside the install folder")
                preserve[preserved_in_folder] = digest(preserved_in_folder)
                prior = owned_files(install)
                with held_without_delete(install/"Uninstall.exe"):
                    setup_scenario(candidate, install, args.out, report, "candidate-failed-manual-upgrade",
                                   registered_default=True,
                                   absent_error="Setup could not replace the uninstaller. Close Uninstall and try again.")
                installed(install, BASELINE_VERSION)
                assert owned_files(install) == prior, "Failure left changes in the owned installation or user documents"
                report["checks"]["real-second-replacement-rollback"] = True
                setup_scenario(candidate, install, args.out, report, "candidate-retry-manual-upgrade",
                               registered_default=True)
                report["upgraded_version_info"] = installed(install, VERSION)
                assert digest(install/EXE) == image(portable)["sha256"]
                report["checks"]["upgraded-payload"] = {name:image(install/name) for name in [EXE,"Uninstall.exe"]}
                # Exercise real uninstall with owned and foreign registration
                # in both registry views, and with a pre-existing user file.
                with browser_registration_fixture(root):
                    diagnose_silent_uninstall(install, root, report)
                report["checks"]["uninstall-owned-browser-registration-only"] = True
                for path, before in preserve.items():
                    assert path.is_file() and digest(path) == before, f"Uninstall altered a non-owned document: {path.name}"
                report["checks"]["uninstall-preserved-user-files"] = True
            finally:
                # Only touch the unique test directory and exact portably verified executable.
                active = readreg(UNINSTALL, "InstallLocation")
                if active and Path(active).resolve() in (fresh, install):
                    uninstall(Path(active))
            observed = [item for item in report["progress"].values() if item.get("details_show")]
            report["checks"]["native_progress_show_hide"] = {
                "show_observed": len(observed), "hide_observed": sum(bool(item.get("details_hide")) for item in observed),
                "limitations": "A fast successful install or removal may transition before a screenshot; no delay was injected."
            }
            measured = {case: item.get("premium_pixels", {})
                        for case, item in report["progress"].items()}
            failures = {case: result for case, result in measured.items()
                        if result.get("result") == "fail"}
            assert not failures, ("Premium continuous progress rendering failed", failures)
            assert any(case.startswith("candidate-") and "uninstall" not in case
                       and result.get("result") == "pass" for case,result in measured.items()), (
                "No genuine installer frame verified the continuous rounded progress", measured)
            # Actual captured caption on each visited custom wizard step;
            # exact source bytes alone do not prove that the window drew the logo.
            from PIL import Image
            caption_results={}
            for screenshot in report["screenshots"]:
                filename=screenshot["name"]
                with Image.open(args.out/filename) as frame:
                    caption_results[filename]=caption_pixel_receipt(frame,ico_dir,screenshot["dpi"])
            report["checks"]["native_plain_caption"]=caption_results
            # Verify the actual actionless progress canvas and restored action
            # footer on native Windows. Sample clear space at the left of the
            # action strip, not a styled control or an altered screenshot.
            footer_receipts={}
            for screenshot in report["screenshots"]:
                filename=screenshot["name"]
                if not filename.startswith("candidate-") or caption_results[filename]["result"]!="pass":
                    continue
                is_progress=("-progress" in filename)
                # All custom welcome, confirmation and outcome pages have a
                # native action strip; only the real progress phase has none.
                expected=(13,20,32) if is_progress else (19,30,45)
                with Image.open(args.out/filename) as opened:
                    frame=opened.convert("RGB")
                    x=frame.width//4
                    y=frame.height-round(24*screenshot["dpi"]/96)
                    sample=Counter(frame.crop((x-2,y-2,x+3,y+3)).getdata())
                    actual=sample.most_common(1)[0][0]
                footer_receipts[filename]={"expected_rgb":expected,"actual_rgb":actual,
                    "progress":is_progress,"result":"pass" if actual==expected else "fail"}
            report["checks"]["native_progress_footer_surface"]=footer_receipts
            assert any(r["progress"] for r in footer_receipts.values()), "No real progress footer captured"
            assert any(not r["progress"] for r in footer_receipts.values()), "No real interactive footer captured"
            assert all(r["result"]=="pass" for r in footer_receipts.values()), footer_receipts
            assert not any(v["result"]=="fail" for v in caption_results.values()), caption_results
            assert any(n.startswith("candidate-fresh") and v["result"]=="pass" for n,v in caption_results.items())
            assert any(n.startswith("candidate-interactive-uninstall") and v["result"]=="pass" for n,v in caption_results.items())
            # Captures remain unmodified and are individually included with
            # digests. Probe both opening and closing; not just control visibility.
            disclosure_results={}
            for scenario,initial_suffix in (
                ("candidate-foreign-destination","-result"),
                ("candidate-failed-manual-upgrade","-result"),
                ("candidate-locked-uninstall","-error")
            ):
                names=[scenario+initial_suffix+".png", scenario+"-technical-details.png",
                       scenario+"-technical-details-collapsed.png"]
                frames=[Image.open(args.out/n) for n in names]
                try:
                    dpi=next(s["dpi"] for s in report["screenshots"] if s["name"]==names[0])
                    disclosure_results[scenario]=failure_card_disclosure_pixels(*frames,dpi)
                finally:
                    for frame in frames:frame.close()
            report["checks"]["native_failure_disclosure_pixels"]=disclosure_results
            assert all(v["result"]=="pass" for v in disclosure_results.values()), disclosure_results
            report["passed"] = True
    except Exception as error:
        report["error"] = repr(error)
        raise
    finally:
        write_json(args.out/"nova-installer-lifecycle-results.json", report)

if __name__ == "__main__":
    main()
