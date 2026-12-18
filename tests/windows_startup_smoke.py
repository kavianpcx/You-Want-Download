"""Opt-in native sign-in smoke, only for an isolated GitHub Windows runner."""
import ctypes
import json
import os
from pathlib import Path
import subprocess
import struct
import sys
import tempfile
import time
import winreg
import win32gui
import win32process

from pywinauto import Desktop

KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE = "KavianPCX.YouWantDownload"
FLAG = "--windows-sign-in"
ORIGIN = "chrome-extension://bbgoclldighafaailfbnaobahnoagabm/"


def value():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as key:
            return winreg.QueryValueEx(key, VALUE)
    except FileNotFoundError:
        return None


def wait(check, description, seconds=25):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if result := check():
            return result
        time.sleep(0.20)
    raise AssertionError(description)


def app_window(process):
    win = Desktop(backend="uia").window(title="You Want Download", process=process.pid)
    win.wait("exists", timeout=30)
    return win


def control(window, name, kind):
    result = window.child_window(title=name, control_type=kind)
    result.wait("visible enabled", timeout=15)
    return result.wrapper_object()


def stop(process):
    if process and process.poll() is None:
        process.terminate()
        process.wait(timeout=15)


def main():
    if os.environ.get("GITHUB_ACTIONS") != "true" or os.environ.get("RUNNER_OS") != "Windows":
        raise RuntimeError("run Windows sign-in smoke only in an isolated CI Windows user profile")
    if value() is not None:
        raise RuntimeError("unexpected existing startup value; refusing to alter it")
    exe = Path(sys.argv[1]).resolve(strict=True)
    desired = (f'"{exe}" {FLAG}', winreg.REG_SZ)
    process = duplicate = None
    with tempfile.TemporaryDirectory(prefix="ywd-startup-qa-", ignore_cleanup_errors=True) as temp:
        home = Path(temp)
        appdata = home / "AppData" / "Roaming"
        appdata.mkdir(parents=True)
        (home / "Downloads").mkdir()
        env = dict(os.environ, APPDATA=str(appdata), USERPROFILE=str(home))
        try:
            process = subprocess.Popen([str(exe)], env=env)
            window = app_window(process)
            control(window,"No thanks","Button").click_input()
            choice = appdata / "YouWantDownload" / "startup-choice-v1"
            wait(choice.exists, "declining the offer did not save its dismissal")
            assert value() is None, "declining the offer unexpectedly enabled sign-in"
            control(window,"Settings","Button").click_input()
            checkbox = control(window,"Start with Windows","CheckBox")
            assert checkbox.get_toggle_state() == 0 and value() is None
            checkbox.toggle()
            assert value() is None, "draft startup option wrote before Save"
            control(window,"Save settings","Button").click_input()
            wait(lambda: value() == desired, "Save did not set the exact current-user startup command")
            checkbox = control(window,"Start with Windows","CheckBox")
            assert checkbox.get_toggle_state() == 1
            checkbox.toggle()
            assert value() == desired, "draft opt-out wrote before Save"
            control(window,"Save settings","Button").click_input()
            wait(lambda: value() is None, "opting out did not remove the app's entry")
            control(window,"Start with Windows","CheckBox").toggle()
            control(window,"Save settings","Button").click_input()
            wait(lambda: value() == desired, "second opt-in failed")
            stop(process)
            process = subprocess.Popen([str(exe), FLAG], env=env)
            window = app_window(process)
            handle = int(window.handle)
            wait(lambda: ctypes.windll.user32.IsIconic(handle), "sign-in launch is not minimized")
            duplicate = subprocess.Popen([str(exe)], env=env)
            assert duplicate.wait(timeout=15) == 0
            wait(lambda: not ctypes.windll.user32.IsIconic(handle), "normal shortcut did not restore existing window")
            # UI Automation omits the intentionally hidden main window. Query the
            # original HWND directly and make sure it still belongs to this process.
            owner_pid = ctypes.c_ulong()
            owner = ctypes.windll.user32.GetWindowThreadProcessId
            owner.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
            owner.restype = ctypes.c_ulong
            assert process.poll() is None and owner(handle, ctypes.byref(owner_pid))
            assert owner_pid.value == process.pid, "the original main window changed ownership"
            control(window,"Settings","Button").click_input()
            checkbox = control(window,"Start with Windows","CheckBox")
            assert checkbox.get_toggle_state() == 1, "saved opt-in was not restored"
            # Click the custom X, not a process-kill: the app should disappear
            # from the Windows taskbar and keep the same process alive.
            control(window,"Close app window","Button").click_input()
            wait(lambda: not ctypes.windll.user32.IsWindowVisible(handle), "opted-in X did not hide the main window")
            assert process.poll() is None, "X exited the app instead of sending it to the tray"
            ctrl = ctypes.windll.user32.FindWindowW
            ctrl.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
            ctrl.restype = ctypes.c_void_p
            assert ctrl("KavianPCX.YouWantDownload.Tray", None), "native tray controller window is missing"
            # Feed the exact Chromium native-message framing to the bundled host.
            # No browser or external website is opened and nothing is downloaded.
            helper = Path(__file__).resolve().parents[1] / "browser-setup-payload" / "ywd-browser-host.exe"
            url = "https://example.org/ywd-tray-fixture.zip?ref=tray%2Bfixture"
            data = json.dumps({"links":[url]}, separators=(",",":")).encode()
            reply = subprocess.run([str(helper), ORIGIN], input=struct.pack("<I", len(data)) + data,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, check=True, timeout=15).stdout
            assert len(reply) >= 4 and len(reply) == 4 + struct.unpack("<I", reply[:4])[0], "invalid native host reply"
            assert json.loads(reply[4:]) == {"ok":True}, "native host rejected the fixture"
            review_title = "You Want Download - Review browser downloads"
            def review_handle():
                found = []
                def scan(hwnd, _):
                    if win32gui.IsWindowVisible(hwnd) and win32gui.GetWindowText(hwnd) == review_title:
                        if win32process.GetWindowThreadProcessId(hwnd)[1] != process.pid:
                            found.append(hwnd)
                win32gui.EnumWindows(scan, None)
                return found[0] if len(found) == 1 else None
            try:
                native_handle = wait(review_handle, "native review HWND did not appear", seconds=40)
            except AssertionError:
                visible = []
                def collect(hwnd, _):
                    if win32gui.IsWindowVisible(hwnd):
                        title = win32gui.GetWindowText(hwnd)
                        if title.startswith("You Want Download"):
                            visible.append((title, win32process.GetWindowThreadProcessId(hwnd)[1]))
                win32gui.EnumWindows(collect, None)
                inbox = appdata / "YouWantDownload" / "browser-inbox"
                print("Diagnostics:", {"native_review_windows": visible, "main_hidden": not bool(ctypes.windll.user32.IsWindowVisible(handle)),
                                      "inbox_still_pending": (inbox / "review.json").is_file(), "main_exit_code": process.poll()})
                raise
            review = Desktop(backend="uia").window(handle=native_handle)
            review.wait("visible", timeout=15)
            assert review.handle != handle, "browser handoff reused the main window"
            assert not ctypes.windll.user32.IsWindowVisible(handle), "browser review brought the main window out of the tray"
            # UI Automation omits the intentionally hidden main window. Query the
            # original HWND directly and make sure it still belongs to this process.
            owner_pid = ctypes.c_ulong()
            owner = ctypes.windll.user32.GetWindowThreadProcessId
            owner.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
            owner.restype = ctypes.c_ulong
            assert process.poll() is None and owner(handle, ctypes.byref(owner_pid))
            assert owner_pid.value == process.pid, "the original main window changed ownership"
            wait(lambda: any(element.window_text() == url for element in review.descendants()),
                 "review did not retain the exact browser URL")
            control(review,"Start download","Button")
            state_file = appdata / "YouWantDownload" / "downloads.json"
            assert not state_file.exists() or url not in state_file.read_text(encoding="utf-8"), "link was downloaded before approval"
            control(review,"Cancel","Button").click_input()
            wait(lambda: not win32gui.IsWindow(native_handle) or not win32gui.IsWindowVisible(native_handle),
                 "Cancel did not dismiss the native review window", 15)
            assert not ctypes.windll.user32.IsWindowVisible(handle), "closing review changed the tray state"
            duplicate = subprocess.Popen([str(exe)], env=env)
            assert duplicate.wait(timeout=15) == 0
            wait(lambda: ctypes.windll.user32.IsWindowVisible(handle), "normal shortcut did not reopen the hidden window")
            checkbox = control(window,"Start with Windows","CheckBox")
            checkbox.toggle()
            control(window,"Save settings","Button").click_input()
            wait(lambda: value() is None, "last opt-out did not remove the app's entry")
            control(window,"Close app window","Button").click_input()
            assert process.wait(timeout=15) == 0, "X did not quit after opting out"
            print("PASS Windows prompt, sign-in opt-in/out, minimized launch, X-to-tray, browser review without downloading, old-window restore and clean exit")
        finally:
            stop(duplicate)
            stop(process)
            # Never delete an unrelated or differently configured value.
            if value() == desired:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE) as key:
                    winreg.DeleteValue(key, VALUE)


if __name__ == "__main__":
    main()
