"""Test the opted-in desktop link on an isolated native Windows runner."""
import ctypes
import os
import subprocess
import sys
import time
from pathlib import Path
import winreg

from pywinauto import Application
from win32com.client import Dispatch
from win32com.shell import shell, shellcon


def wait_for(predicate, message, timeout=30):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(0.15)
    raise AssertionError(message)


setup, target = map(lambda value: Path(value).resolve(), sys.argv[1:3])
desktop = Path(shell.SHGetFolderPath(0, shellcon.CSIDL_DESKTOPDIRECTORY, None, 0))
programs = Path(shell.SHGetFolderPath(0, shellcon.CSIDL_PROGRAMS, None, 0))
shortcut = desktop / "You Want Download.lnk"
start_menu = programs / "You Want Download" / "You Want Download.lnk"
installed = target / "You-Want-Download.exe"
uninstaller = target / "Uninstall.exe"
key = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\YouWantDownload"
assert installed.is_file() and start_menu.is_file(), "The preceding silent install did not finish"
assert not shortcut.exists(), "Desktop shortcut must be opt-in on first setup"

def command_line(silent=False):
    # NSIS consumes an unquoted /D= path as the last argument, even with spaces.
    return f'"{setup}"'+(' /S' if silent else '')+f' /D={target}'

proc = subprocess.Popen(command_line(), executable=str(setup))
try:
    app = Application(backend="win32").connect(process=proc.pid, timeout=30)
    dlg = app.window(class_name="#32770", title_re=r"You Want Download .*")
    dlg.wait("visible", timeout=30)
    option = dlg.child_window(title_re=r"Create a (?:&)?desktop shortcut", class_name="Button")
    nova = option.exists(timeout=2)
    if not nova:
        dlg.child_window(control_id=1, class_name="Button").click_input()
    option.wait("visible enabled", timeout=15)
    evidence = os.environ.get("YWD_NOVA_INSTALLER_EVIDENCE")
    if evidence and nova:
        evidence=Path(evidence);evidence.mkdir(parents=True,exist_ok=True)
        dlg.capture_as_image().save(evidence / "01-setup-welcome.png")
    if nova:
        # Native styles: never let the welcome dialog turn into a resizable or
        # maximizable window. Query client geometry at the actual monitor DPI.
        from ctypes import wintypes
        user32=ctypes.WinDLL("user32",use_last_error=True)
        user32.GetWindowLongW.argtypes=[wintypes.HWND,ctypes.c_int]
        user32.GetClientRect.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.RECT)]
        user32.GetDpiForWindow.argtypes=[wintypes.HWND]
        hwnd=dlg.handle
        style=user32.GetWindowLongW(hwnd,-16)
        assert not style & (0x00040000|0x00010000), f"Unexpected thick frame/maximize styles: {style:#x}"
        rect=wintypes.RECT()
        assert user32.GetClientRect(hwnd,ctypes.byref(rect)), "Unable to measure installer client size"
        dpi=user32.GetDpiForWindow(hwnd)
        logical=(round(rect.right*96/dpi),round(rect.bottom*96/dpi))
        if dpi==96 and user32.GetSystemMetrics(0)>=830 and user32.GetSystemMetrics(1)>=680:
            assert abs(logical[0]-760)<=4 and abs(logical[1]-520)<=4,logical
        print(f"PASS Nova fixed installer client {logical[0]}×{logical[1]} logical px, DPI={dpi}",flush=True)
    checkbox = option.wrapper_object()
    assert checkbox.get_check_state() == 0, "Shortcut must not be preselected on initial setup"
    if nova:
        bounds = checkbox.rectangle()
        user32.WindowFromPoint.argtypes = [wintypes.POINT]
        user32.WindowFromPoint.restype = wintypes.HWND
        center = wintypes.POINT((bounds.left + bounds.right)//2, (bounds.top + bounds.bottom)//2)
        assert user32.WindowFromPoint(center) == checkbox.handle, "A sibling covers the desktop checkbox hit target"
    checkbox.click_input()
    assert checkbox.get_check_state() == 1
    dlg.child_window(control_id=1, class_name="Button").click_input()
    wait_for(shortcut.is_file, "Opt-in did not create a desktop shortcut")
    outcome=dlg.child_window(control_id=1, title_re=r"^(?:&)?(?:Finish|Close)$", class_name="Button")
    outcome.wait("visible enabled", timeout=30)
    if evidence and nova:
        dlg.capture_as_image().save(evidence / "02-setup-outcome.png")
    outcome.click()
    assert proc.wait(timeout=30) == 0
finally:
    if proc.poll() is None:
        proc.terminate()
        proc.wait(timeout=10)

wsh = Dispatch("WScript.Shell")
assert Path(wsh.CreateShortcut(str(shortcut)).TargetPath).resolve() == installed, (wsh.CreateShortcut(str(shortcut)).TargetPath, str(installed))
with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as reg:
    assert winreg.QueryValueEx(reg, "DesktopShortcut")[0] == 1

# Remove just the test link; a silent upgrade remembers the explicit choice.
shortcut.unlink()
subprocess.run(command_line(silent=True), executable=str(setup), check=True, timeout=60)
assert Path(wsh.CreateShortcut(str(shortcut)).TargetPath).resolve() == installed, (wsh.CreateShortcut(str(shortcut)).TargetPath, str(installed))
if nova:
    # NSIS first opens a temp-copy process; use an exact uninstaller window
    # and wait for actual removal, rather than assuming original PID owns UI.
    from pywinauto import Desktop
    uninstall_proc=subprocess.Popen([str(uninstaller)])
    try:
        desktop_ui=Desktop(backend="win32")
        def removal_dialog():
            for candidate in desktop_ui.windows(class_name="#32770"):
                if not candidate.is_visible() or "You Want Download" not in candidate.window_text():
                    continue
                try:
                    spec=desktop_ui.window(handle=candidate.handle)
                    ctl=spec.child_window(title_re=r"(?:&)?Uninstall",class_name="Button")
                    if ctl.exists(timeout=0) and ctl.is_visible():return spec
                except (RuntimeError,AttributeError):continue
            return None
        dlg=wait_for(removal_dialog,"No interactive Nova Uninstall confirmation")
        if evidence:dlg.capture_as_image().save(evidence / "03-uninstall-confirmation.png")
        dlg.child_window(title_re=r"(?:&)?Uninstall",class_name="Button").click_input()
        try:
            result = dlg.child_window(title="Uninstallation completed", class_name="Static")
            result.wait("visible", timeout=35)
            finish=dlg.child_window(control_id=1,class_name="Button")
            finish.wait("visible enabled",timeout=10)
        except Exception:
            if evidence and dlg.exists():
                dlg.capture_as_image().save(evidence / "04-uninstall-unexpected.png")
            if dlg.exists():
                print("Uninstaller controls:", [(c.control_id(),c.window_text(),c.is_enabled(),c.is_visible())
                    for c in dlg.descendants()][:60],flush=True)
            raise
        if evidence:dlg.capture_as_image().save(evidence / "04-uninstall-outcome.png")
        finish.click_input()
        wait_for(lambda:not installed.exists(),"Interactive uninstaller did not remove the app")
        assert uninstall_proc.wait(timeout=15)==0
    finally:
        if uninstall_proc.poll() is None:uninstall_proc.terminate()
else:
    subprocess.run([str(uninstaller), "/S"], check=True, timeout=60)
wait_for(lambda: not shortcut.exists() and not start_menu.exists(), "Uninstall left its shortcuts behind")
def package_removed():
    if installed.exists() or uninstaller.exists():
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key):
            return False
    except FileNotFoundError:
        return True

wait_for(package_removed, "Uninstall left the app, its uninstaller, or its registration behind")
if nova:
    wait_for(lambda:not dlg.exists(timeout=0), "Uninstaller dialog did not close after Finish")

print("PASS Windows optional Desktop shortcut, exact target, silent persistence, and cleanup")
