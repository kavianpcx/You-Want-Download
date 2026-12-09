"""Opt-in native sign-in smoke, only for an isolated GitHub Windows runner."""
import ctypes
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import winreg

from pywinauto import Desktop

KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE = "KavianPCX.YouWantDownload"
FLAG = "--windows-sign-in"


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
            control(window,"Settings","Button").click_input()
            checkbox = control(window,"Start with Windows","CheckBox")
            assert checkbox.get_toggle_state() == 0 and value() is None
            checkbox.toggle()
            wait(lambda: value() == desired, "checkbox did not set the exact current-user startup command")
            checkbox = control(window,"Start with Windows","CheckBox")
            assert checkbox.get_toggle_state() == 1
            checkbox.toggle()
            wait(lambda: value() is None, "opting out did not remove the app's entry")
            control(window,"Start with Windows","CheckBox").toggle()
            wait(lambda: value() == desired, "second opt-in failed")
            stop(process)
            process = subprocess.Popen([str(exe), FLAG], env=env)
            window = app_window(process)
            handle = int(window.handle)
            wait(lambda: ctypes.windll.user32.IsIconic(handle), "sign-in launch is not minimized")
            duplicate = subprocess.Popen([str(exe)], env=env)
            assert duplicate.wait(timeout=15) == 0
            wait(lambda: not ctypes.windll.user32.IsIconic(handle), "normal shortcut did not restore existing window")
            assert process.poll() is None and int(app_window(process).handle) == handle
            control(window,"Settings","Button").click_input()
            checkbox = control(window,"Start with Windows","CheckBox")
            assert checkbox.get_toggle_state() == 1, "saved opt-in was not restored"
            checkbox.toggle()
            wait(lambda: value() is None, "last opt-out did not remove the app's entry")
            print("PASS Windows explicit sign-in opt-in/out, minimized first launch, ordinary shortcut restoration")
        finally:
            stop(duplicate)
            stop(process)
            # Never delete an unrelated or differently configured value.
            if value() == desired:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE) as key:
                    winreg.DeleteValue(key, VALUE)


if __name__ == "__main__":
    main()
