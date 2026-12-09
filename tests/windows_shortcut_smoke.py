"""Test the opted-in desktop link on an isolated native Windows runner."""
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
        if predicate():
            return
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
    dlg.child_window(control_id=1, class_name="Button").click_input()
    option = dlg.child_window(title="Create a desktop shortcut", class_name="Button")
    option.wait("visible enabled", timeout=15)
    checkbox = option.wrapper_object()
    assert checkbox.get_check_state() == 0, "Shortcut must not be preselected on initial setup"
    checkbox.click_input()
    assert checkbox.get_check_state() == 1
    dlg.child_window(control_id=1, class_name="Button").click_input()
    wait_for(shortcut.is_file, "Opt-in did not create a desktop shortcut")
    dlg.child_window(title_re=r"(?:&)?Close", class_name="Button").wait("visible enabled", timeout=30).click()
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
subprocess.run([str(uninstaller), "/S"], check=True, timeout=60)
wait_for(lambda: not shortcut.exists() and not start_menu.exists(), "Uninstall left its shortcuts behind")
print("PASS Windows optional Desktop shortcut, exact target, silent persistence, and cleanup")
