param(
    [Parameter(Mandatory = $true)][string]$Executable,
    [string]$EvidenceDirectory = "qa-output"
)

# Requires an interactive Windows runner, Python, and pywinauto==0.6.9.
# The same script can target an installed app or the portable candidate.
$ErrorActionPreference = 'Stop'
$exe = (Resolve-Path -LiteralPath $Executable).Path
$out = (New-Item -ItemType Directory -Force -Path $EvidenceDirectory).FullName
@'
from _ctypes import COMError
import hashlib
import http.server
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

from pywinauto import Desktop
from pywinauto.keyboard import send_keys
import win32clipboard
import win32con

exe, evidence = map(Path, sys.argv[1:3])
first_name, second_name = "batch-keep.bin", "batch-skip.bin"
slow_name = "row-pause-resume.bin"
resume_fixture = threading.Event()
payloads = {
    "/" + first_name: bytes(range(256)) * 1024,
    "/" + second_name: b"must not be downloaded",
    "/" + slow_name: bytes(range(256)) * 2048,
}
requests = []
lock = threading.Lock()


class Fixture(http.server.BaseHTTPRequestHandler):
    def respond(self, write):
        with lock:
            requests.append((self.command, self.path))
        body = payloads.get(self.path)
        if body is None:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("ETag", '"native-batch-fixture-v1"')
        self.end_headers()
        if write:
            try:
                if self.path == "/" + slow_name:
                    resume_fixture.wait(timeout=45)
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                # The engine may close its initial range probe after seeing no range support.
                pass

    def do_GET(self):
        self.respond(True)

    def do_HEAD(self):
        self.respond(False)

    def log_message(self, *_):
        pass


def wait_for(predicate, message, timeout=15):
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        result = predicate()
        if result:
            return result
        time.sleep(0.15)
    raise AssertionError(message)


def pick(window, text, kinds, timeout=15, prefix=False):
    def info():
        try:
            return [
                (item, item.element_info.control_type, item.window_text())
                for item in window.descendants()
                if item.is_visible()
            ]
        except KeyError as error:
            # WebView2 can drop an element while UIA is wrapping the old
            # tree. Retry the observation, not the user's action.
            if error.args != (None,):
                raise
            return []

    def find():
        return next(
            (
                item for item, kind, name in info()
                if kind in kinds and (name.startswith(text) if prefix else name == text)
            ),
            None,
        )

    try:
        return wait_for(find, "Missing accessible control: " + text, timeout)
    except AssertionError:
        print("Visible controls:", [(kind, name) for _, kind, name in info() if name][:90])
        raise


def snapshot_requests():
    with lock:
        return list(requests)


def set_clipboard(window, value):
    for attempt in range(10):
        try:
            win32clipboard.OpenClipboard(window.handle)
            break
        except Exception:
            if attempt == 9:
                raise
            time.sleep(0.1)
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, value)
    finally:
        win32clipboard.CloseClipboard()


def screenshot(window, name):
    try:
        image = window.capture_as_image()
        if image is not None:
            image.save(evidence / name)
    except Exception as error:
        print("Screenshot unavailable:", type(error).__name__, flush=True)


with tempfile.TemporaryDirectory(prefix="ywd-batch-ui-", ignore_cleanup_errors=True) as root:
    home = Path(root) / "home"
    roaming = home / "AppData" / "Roaming"
    downloads = home / "Downloads"
    roaming.mkdir(parents=True)
    downloads.mkdir()
    state = roaming / "YouWantDownload" / "downloads.json"
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as server:
        server_thread = threading.Thread(target=server.serve_forever, daemon=True)
        server_thread.start()
        uri = "http://127.0.0.1:" + str(server.server_port)
        env = dict(os.environ, APPDATA=str(roaming), USERPROFILE=str(home))
        app = subprocess.Popen([str(exe)], env=env)
        window = None
        try:
            window = Desktop(backend="uia").window(title="You Want Download", process=app.pid)
            window.wait("visible", timeout=40)
            pick(window, "Maximize", {"Button"}, timeout=30).click_input()
            pick(window, "Restore", {"Button"}, timeout=15)
            pick(window, "File type", {"ComboBox"}, timeout=30)
            pick(window, "Add URL", {"Button"}, timeout=30, prefix=True)
            window.set_focus()
            pick(window, "All downloads", {"Button"}, timeout=30).click_input()
            set_clipboard(window, uri + "/" + first_name + "\r\n" + uri + "/" + second_name)
            send_keys("^v")
            pick(window, "Paste links", {"Edit"}, timeout=30)
            first = pick(window, "Select link 1", {"CheckBox"})
            second = pick(window, "Select link 2", {"CheckBox"})
            assert first.get_toggle_state() == second.get_toggle_state() == 1, "Valid pasted links were not selected for review"
            save_to = pick(window, "Save to", {"Edit"})
            assert Path((save_to.get_value() or "").strip()) == downloads, "Saved Downloads folder is not shown"
            # Check all intentionally denies loopback links. The actual download path permits them.
            time.sleep(0.7)
            assert not snapshot_requests(), "Review unexpectedly contacted the HTTP fixture"
            screenshot(window, "windows-batch-two-links.png")

            second.click_input()
            assert pick(window, "Select link 2", {"CheckBox"}).get_toggle_state() == 0
            assert pick(window, "Select link 1", {"CheckBox"}).get_toggle_state() == 1
            pick(window, "Start selected now", {"Button"}).click_input()

            expected = hashlib.sha256(payloads["/" + first_name]).hexdigest()
            saved = downloads / first_name

            def saved_hash_matches():
                try:
                    return saved.is_file() and hashlib.sha256(saved.read_bytes()).hexdigest() == expected
                except OSError:
                    return False

            wait_for(saved_hash_matches, "Selected file was not saved intact to the default Downloads folder", 45)
            assert not (downloads / second_name).exists(), "Unchecked link was saved"
            seen = snapshot_requests()
            assert ("GET", "/" + first_name) in seen, "No actual HTTP download of the selected file"
            assert all(path != "/" + second_name for _, path in seen), "Unchecked link reached the loopback server"
            print("PASS Windows Ctrl+V, local review, deselection, default folder, and exact saved bytes", flush=True)
            (evidence / "windows-batch-smoke.json").write_text(json.dumps({
                "selected": first_name, "deselected": second_name,
                "destination": "default Downloads", "SHA256": expected,
                "fixtureRequests": seen,
            }, indent=2), encoding="utf-8")
            screenshot(window, "windows-batch-after-download.png")

            set_clipboard(window, "No URL in the smoke fixture clipboard yet")
            pick(window, "Add URL", {"Button"}, timeout=30, prefix=True).click_input()
            slow_edit = pick(window, "Paste links", {"Edit"})
            set_clipboard(window, uri + "/" + slow_name)
            slow_edit.click_input()
            send_keys("^v")
            assert pick(window, "Select link 1", {"CheckBox"}).get_toggle_state() == 1
            pick(window, "Start selected now", {"Button"}, timeout=25).click_input()
            wait_for(lambda: ("GET", "/" + slow_name) in snapshot_requests(), "Slow transfer never started", 30)
            def pause_current_row():
                try:
                    pick(window, "Resume " + slow_name, {"Button"}, timeout=1)
                    return True
                except AssertionError:
                    pass
                try:
                    control = pick(window, "Pause " + slow_name, {"Button"}, timeout=2)
                    if control.is_enabled():
                        control.click_input()
                except (AssertionError, COMError):
                    pass
                return False
            wait_for(pause_current_row, "Could not pause the active download from its row", 25)
            assert not (downloads / slow_name).exists(), "Paused transfer completed before consent to resume"
            # The Chromium test covers the actual right-click menu. Use the
            # same editor from the visible details panel to verify the native
            # WebView bridge without relying on UIA's transient menu tree.
            def open_current_properties():
                try:
                    details_button = pick(window, "Properties", {"Button"}, timeout=1)
                except AssertionError:
                    # A checkbox is batch selection, not an instruction to open details.
                    try:
                        row = pick(window, "Select " + slow_name, {"DataItem"}, timeout=2, prefix=True)
                        # UIA exposes the filename inside the grid item, not
                        # as a standalone Text control. Click its name area,
                        # to the right of the checkbox and file icon.
                        row.click_input(coords=(96, max(5, row.rectangle().height() // 2)))
                    except (AssertionError, COMError):
                        pass
                    return False
                try:
                    details_button.click_input()
                    return True
                except COMError:
                    return False
            wait_for(open_current_properties, "Properties could not open on the paused download", 20)
            source = pick(window, "Download URL", {"Edit"}, timeout=30).get_value()
            folder = pick(window, "Save to folder", {"Edit"}, timeout=30).get_value()
            assert source == uri + "/" + slow_name and Path(folder) == downloads
            pick(window, "Close download properties", {"Button"}, timeout=30).click_input()
            pick(window, "Close details", {"Button"}, timeout=15).click_input()
            print("PASS Windows Properties shows the exact source URL and save folder", flush=True)
            screenshot(window, "windows-row-paused.png")
            resume_fixture.set()
            def click_current_resume():
                try:
                    current = pick(window, "Resume " + slow_name, {"Button"}, timeout=2)
                    if current.is_enabled():
                        current.click_input()
                        return True
                except COMError as error:
                    if error.args[0] != -2147220991:
                        raise
                except AssertionError:
                    pass
                return False
            wait_for(click_current_resume, "Resume remains disabled")
            slow_hash = hashlib.sha256(payloads["/" + slow_name]).hexdigest()
            def resumed_bytes_match():
                try:
                    path = downloads / slow_name
                    return path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == slow_hash
                except OSError:
                    return False
            wait_for(resumed_bytes_match, "Resumed row did not produce the expected bytes", 40)
            assert ("GET", "/" + slow_name) in snapshot_requests()
            pick(window, "More actions for " + slow_name, {"Button"}, timeout=30)
            print("PASS Windows inline Pause/Resume and exact resumed bytes", flush=True)

            before_queue = snapshot_requests()
            pick(window, "Queues", {"Button"}, timeout=30).click_input()
            pick(window, "New queue", {"Button"}, timeout=30).click_input()
            queue_name = pick(window, "Queue name", {"Edit"}, timeout=30)
            queue_name.click_input()
            send_keys("Later", with_spaces=True)
            pick(window, "Create", {"Button"}, timeout=30).click_input()
            pick(window, "Queue created.", {"Text"}, timeout=30, prefix=True)
            pick(window, "No downloads in this queue yet.", {"DataItem", "Custom", "ListItem", "Text"}, timeout=30)
            assert pick(window, "Add downloads", {"Button"}).is_enabled()
            rename_icon = pick(window, "Rename queue: Later", {"Button"})
            delete_icon = pick(window, "Delete queue: Later", {"Button"})
            queue_header = pick(window, "Files in the queue", {"TabItem", "Button"}, timeout=30)
            assert rename_icon.rectangle().right < queue_header.rectangle().left
            assert delete_icon.rectangle().right < queue_header.rectangle().left
            pick(window, "Add downloads", {"Button"}).click_input()
            pick(window, "Import downloads", {"Text", "Group", "Pane"}, timeout=30)
            import_action = pick(window, "Import selected", {"Button"}, timeout=30)
            assert not import_action.is_enabled()
            screenshot(window, "windows-queue-import.png")
            pick(window, "Close import", {"Button"}, timeout=30).click_input()
            assert snapshot_requests() == before_queue, "Creating a queue initiated a transfer"
            screenshot(window, "windows-new-empty-queue.png")
            pick(window, "Schedule", {"TabItem", "Button"}, timeout=30).click_input()
            pick(window, "Start downloads at", {"CheckBox"}, timeout=30).click_input()
            pick(window, "Stop downloads at", {"CheckBox"}, timeout=30).click_input()
            pick(window, "Start hour", {"ComboBox", "Button"}, timeout=30)
            pick(window, "End hour", {"ComboBox", "Button"}, timeout=30)
            assert snapshot_requests() == before_queue, "Viewing schedule initiated a transfer"
            screenshot(window, "windows-queue-schedule.png")
            print("PASS Windows Queues → New queue and Schedule controls without starting transfers", flush=True)
        except Exception:
            if window is not None:
                screenshot(window, "windows-batch-failure.png")
            try:
                if state.is_file():
                    (evidence / "windows-batch-failure-state.json").write_bytes(state.read_bytes())
            except OSError:
                pass
            raise
        finally:
            resume_fixture.set()
            app.terminate()
            try:
                app.wait(timeout=10)
            except subprocess.TimeoutExpired:
                app.kill()
                app.wait(timeout=10)
            server.shutdown()
            server_thread.join(timeout=3)
'@ | & python - $exe $out
if ($LASTEXITCODE -ne 0) { throw "Windows batch UI smoke failed (exit $LASTEXITCODE)" }
