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
import ctypes
from datetime import datetime, timezone
import hashlib
import html
import http.server
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import winreg

from pywinauto import Desktop, mouse
from pywinauto.keyboard import send_keys
import win32clipboard
import win32con

sys.path.insert(0,sys.argv[3])
from windows_queue_clock_controls import find_clock

exe, evidence = map(Path, sys.argv[1:3])
first_name, second_name = "batch-keep.bin", "batch-skip.bin"
slow_name = "row-pause-resume.bin"
limited_name = "range-refusal-retry.bin"
limited_requests = []
review_name, review_html = "browser-review-fixture.rar", "browser-review-index.html"
review_queued = "browser-review-queued.zip"
def batch_urls(route):
    return [f"https://files.example.org/{route}-part-{i:03}.rar?sig=a+b%2B!&part={i:03}"
            for i in range(7 if route == "plain" else 200)]
resume_fixture = threading.Event()
payloads = {
    "/" + first_name: bytes(range(256)) * 1024,
    "/" + second_name: b"must not be downloaded",
    "/" + slow_name: bytes(range(256)) * 2048,
    "/" + limited_name: bytes(range(256)) * 4096,
    "/" + review_name: b"exact browser-review fixture bytes",
    "/" + review_html: b"must remain hidden and must not be fetched",
    "/" + review_queued: b"queued browser bytes",
}
requests = []
lock = threading.Lock()


class Fixture(http.server.BaseHTTPRequestHandler):
    def respond(self, write):
        if self.path in ("/browser-qa-fixture", "/browser-qa-selection/bubble", "/browser-qa-selection/selection-menu", "/browser-qa-selection/plain"):
            base = f"http://127.0.0.1:{self.server.server_port}/"
            urls = "\n".join(base + name for name in (review_name, review_html))
            body = ('<!doctype html><meta charset="utf-8"><title>YWD Chrome QA fixture</title>'
                    '<link rel="icon" href="data:,">'
                    '<pre id="selection" style="font:20px Consolas;padding:32px">'
                    + html.escape(urls) + "</pre>").encode()
            if self.path.startswith("/browser-qa-selection/"):
                route = self.path.rsplit("/", 1)[-1]
                urls = batch_urls(route)
                anchors = ('<pre>' + html.escape("\n".join(urls)) + '</pre>') if route == "plain" else ' '.join(
                    f'<a href="{html.escape(url, quote=True)}">{i:03}</a>' for i, url in enumerate(urls))
                body = ('<!doctype html><meta charset="utf-8"><title>YWD Chrome QA selection</title>'
                        '<link rel="icon" href="data:,"><main style="padding:16px;font:12px/1.5 system-ui"><span id="selected-heading">Selected file links</span><br>' + anchors + '</main>').encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            if write:
                self.wfile.write(body)
            return
        if self.path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        with lock:
            requests.append((self.command, self.path))
        body = payloads.get(self.path)
        if body is None:
            self.send_error(404)
            return
        limited_attempt = 0
        if self.path == "/" + limited_name:
            range_header = self.headers.get("Range", "")
            with lock:
                limited_requests.append(range_header)
                limited_attempt = limited_requests.count("")
            if range_header:
                self.send_error(416)
                return
            if limited_attempt > 2:
                self.send_error(410)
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
                if self.path == "/" + limited_name and limited_attempt == 1:
                    self.wfile.write(body[:44000])
                    self.close_connection = True
                else:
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


def pick(window, text, kinds, timeout=15, prefix=False, *, enabled=False):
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
        for item, kind, name in info():
            if kind not in kinds or not (name.startswith(text) if prefix else name == text):
                continue
            try:
                if not enabled or item.is_enabled():
                    return item
            except COMError:
                # A reviewed batch can replace this UIA object before it
                # becomes actionable. Only repeat observation, never clicks.
                continue
        return None

    try:
        qualifier = "enabled " if enabled else ""
        return wait_for(find, "Missing " + qualifier + "accessible control: " + text, timeout)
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


def verify_no_caption(hwnd):
    # Wails keeps standard style flags for resize/snap, but its frameless mode
    # maps the client area to the entire window. Measure that actual inset.
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    user32.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.RECT)]
    user32.ClientToScreen.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.POINT)]
    user32.GetDpiForWindow.argtypes = [ctypes.c_void_p]
    user32.GetDpiForWindow.restype = ctypes.c_uint
    rect, point = wintypes.RECT(), wintypes.POINT(0, 0)
    assert user32.GetWindowRect(hwnd, ctypes.byref(rect))
    assert user32.ClientToScreen(hwnd, ctypes.byref(point))
    dpi = user32.GetDpiForWindow(hwnd) or 96
    assert (point.y - rect.top) * 96 / dpi < 16, "Unexpected native window caption"


def click_chrome_selection_menu(chrome_window, menu_name):
    """Select the genuine Chrome command, including Chrome-owned popup HWNDs."""
    desktop = Desktop(backend="uia")
    pid = chrome_window.element_info.process_id
    seen = set()
    expanded = set()

    def find():
        roots = [chrome_window]
        roots.extend(w for w in desktop.windows()
                     if w.handle != chrome_window.handle and w.element_info.process_id == pid and w.is_visible())
        candidates = []
        for root in roots:
            try:
                for control in [root, *root.descendants(control_type="MenuItem")]:
                    name = control.window_text()
                    if (control.element_info.control_type == "MenuItem" and control.is_visible()
                            and control.is_enabled() and name):
                        candidates.append((control, name))
                        seen.add(name)
            except (COMError, KeyError):
                # Native Chrome may replace its Menu HWND during expansion.
                continue
        direct = next((control for control, name in candidates if name == menu_name), None)
        if direct:
            return direct
        parent = next((control for control, name in candidates if name == "You Want Download"), None)
        if parent:
            key = tuple(parent.element_info.runtime_id or [parent.handle])
            if key not in expanded:
                try:
                    parent.click_input()
                    expanded.add(key)
                except (COMError, KeyError):
                    pass
        return None

    try:
        item = wait_for(find, "Chrome native selection command not found: " + menu_name, 12)
    except AssertionError:
        print("Chrome PID", pid, "native menu labels:", sorted(seen), flush=True)
        # Preserve evidence at the failing browser, not the unrelated
        # desktop Downloads window. Controlled loopback data only.
        try:
            from PIL import ImageGrab
            ImageGrab.grab().save(evidence / f"chrome-native-menu-missing-{pid}.png")
        except Exception as capture_error:
            print("Chrome menu screenshot unavailable:", type(capture_error).__name__, flush=True)
        raise
    item.click_input()


def right_click_selected_heading(page, expected_count):
    # Click on glyphs in the real selected Range, never at the center of the
    # fixture's element box. Reject clicks through the floating review toolbar.
    point = page.locator("#selected-heading").evaluate(r"""heading => {
      const selection = getSelection(), text = heading.firstChild;
      if (!text || text.nodeType !== Node.TEXT_NODE || selection.isCollapsed
          || !selection.containsNode(text, false)) return null;
      const chars = document.createRange();
      for (let i=0;i<text.length;i++) {
        if (!/\S/.test(text.textContent[i])) continue;
        chars.setStart(text,i); chars.setEnd(text,i+1);
        for (const rect of chars.getClientRects()) {
          const x=(rect.left+rect.right)/2, y=(rect.top+rect.bottom)/2;
          if (rect.width && rect.height && document.elementFromPoint(x,y)===heading) return {x,y};
        }
      }
      return null;
    }""")
    assert point is not None, "No selected plain-text glyph is unobscured by the review toolbar"
    # Confirm the target actually received a trusted contextmenu on that
    # selection; observing the event does not synthesize or cancel it.
    page.evaluate("""() => {
      window.ywdQANativeMenuEvent=null;
      document.addEventListener('contextmenu', event => {
        window.ywdQANativeMenuEvent = {trusted:event.isTrusted,heading:event.target.id==='selected-heading',
          selected:[...document.links].filter(link=>getSelection().containsNode(link,true)).length};
      },{capture:true,once:true});
    }""")
    page.mouse.click(point["x"],point["y"],button="right")
    event = page.evaluate("window.ywdQANativeMenuEvent")
    assert event == {"trusted": True, "heading": True, "selected": expected_count}, (
        "Chrome right-click did not hit selected plain text while preserving the link selection", event)

def chrome_handoff(chrome, bundle, manifest, uri, env, root, read_review_window, route="simple-menu"):
    """Use a real browser context-menu command and real native host without opening any real site."""
    from playwright.sync_api import sync_playwright
    root = Path(root)
    registry = r"Software\Google\Chrome\NativeMessagingHosts\com.you_want_download.browser"
    # This fixture is only for the disposable GitHub runner. Do not disturb
    # a real install: refuse to run if a registration is already present.
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, registry):
            raise AssertionError("Chrome QA requires an empty native-host registration")
    except FileNotFoundError:
        pass
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, registry) as key:
        winreg.SetValueEx(key, "", 0, winreg.REG_SZ, str(manifest))
    try:
        bundle = str(bundle)
        with sync_playwright() as pw:
            context = pw.chromium.launch_persistent_context(
                str(root / ("chrome-profile-" + route)), executable_path=chrome, env=env, headless=False,
                no_viewport=True, ignore_default_args=["--disable-extensions"],
                args=["--load-extension=" + bundle, "--disable-extensions-except=" + bundle,
                      "--window-position=0,0", "--window-size=980,720",
                      "--no-proxy-server", "--no-first-run",
                      "--host-resolver-rules=EXCLUDE localhost, EXCLUDE 127.0.0.1, MAP * ~NOTFOUND"],
            )
            try:
                # The exact extension worker must have started; no patched Chrome
                # APIs or fabricated service-worker events are used in this test.
                worker = next(iter(context.service_workers), None) or context.wait_for_event("serviceworker", timeout=25000)
                assert worker.url == "chrome-extension://bbgoclldighafaailfbnaobahnoagabm/worker.js"
                # The installed app's on-disk bundle is byte-checked before
                # loading it. Playwright's worker utility world does not
                # reliably expose Chrome's extension globals during startup.
                page = context.pages[0]
                source_url = uri + ("/browser-qa-selection/" + route if route != "simple-menu" else "/browser-qa-fixture")
                page.goto(source_url, wait_until="load")
                tabs = list(context.pages)
                created = []
                context.on("page", lambda new_page: created.append(new_page))
                assert len(tabs) == 1, "The Chrome test must start with exactly one tab"
                page.bring_to_front()
                if route != "simple-menu":
                    if route in ("bubble", "plain"):
                        # Wait for the real content script and its preference to
                        # initialize. The browser does not guarantee this at load.
                        controller = 'span[data-ywd-browser-review-bbgoclldighafaailfbnaobahnoagabm-controller="on"]'
                        page.locator(controller).wait_for(state="attached", timeout=10000)
                    page.locator("main").click(position={"x": 4, "y": 4})
                    page.keyboard.press("Control+a")
                    expected = batch_urls(route)
                    if route == "plain":
                        selected_text = page.evaluate("getSelection().toString()")
                        assert all(url in selected_text for url in expected)
                    else:
                        assert page.evaluate("[...document.links].filter(a => getSelection().containsNode(a, true)).length") == len(expected)
                    if route in ("bubble", "plain"):
                        bubble = page.locator("span[style*='2147483647']").first
                        bubble.wait_for(state="visible", timeout=10000)
                        box = bubble.bounding_box()
                        assert box is not None
                        page.mouse.click(box["x"]+13, box["y"]+box["height"]/2)
                    else:
                        chrome_window = Desktop(backend="uia").window(title_re=r"YWD Chrome QA selection.*")
                        chrome_window.wait("visible", timeout=10)
                        for attempt in range(2):
                            right_click_selected_heading(page,len(expected))
                            try:
                                click_chrome_selection_menu(chrome_window,"Review selected links in You Want Download")
                                break
                            except AssertionError:
                                if attempt:
                                    raise
                                # The disposable browser creates the extension
                                # menus asynchronously on first installation.
                                # A menu already open need not reflect that
                                # registration. Re-open the real selection menu
                                # once; absence still fails the test.
                                print("Re-opening Chrome selection menu after initial registration wait", flush=True)
                                chrome_window.type_keys("{ESC}")
                                page.keyboard.press("Control+a")
                    review = read_review_window()
                    page.evaluate("document.title")
                    assert not created and context.pages == tabs and page.url == source_url
                    pick(review, f"{route}-part-000.rar", {"CheckBox", "Text"}, timeout=20)
                    pick(review, f"{len(expected)} links visible", {"Text"}, timeout=20)
                    print(f"PASS Chrome {route} → native host → Windows review with {len(expected)} visible links; no new tab", flush=True)
                    return review
                # Select on screen like the browser user. The fixture's only
                # text is two local URLs; no browser link navigation occurs.
                selection = page.locator("#selection")
                selection.click(position={"x": 44, "y": 45})
                page.keyboard.press("Control+a")
                assert get_browser_selection(page) == [uri + "/" + review_name, uri + "/" + review_html]
                selection.click(button="right", position={"x": 44, "y": 45})
                menu_name = "Review selected links in You Want Download"
                chrome_window = Desktop(backend="uia").window(title_re=r"YWD Chrome QA fixture.*")
                chrome_window.wait("visible", timeout=10)
                pick(chrome_window, menu_name, {"MenuItem"}, timeout=10).click_input()
                review = read_review_window()
                # Flush Playwright's browser event queue and assert both the
                # destination and that no intermediary tab ever opened.
                page.evaluate("document.title")
                assert page.url == uri + "/browser-qa-fixture"
                assert not created and context.pages == tabs, "Extension opened an intermediary browser tab"
                pick(review, review_name, {"CheckBox", "Text"}, timeout=20)
                print("PASS actual Chrome context menu → native host → separate installed Windows review; no new tab", flush=True)
                return review
            finally:
                context.close()
    finally:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, registry)


def get_browser_selection(page):
    return page.evaluate("window.getSelection().toString().trim().split(/\\s+/u)")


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
    # Seed the stable folder the ordinary app setup owns, including an old
    # manifest/worker and a previous host. The installer-tested application,
    # not this script or browser, must refresh both from its own bundled bytes.
    bundled_extension = Path("browser-extension").resolve()
    prepared_extension = state.parent / "browser-setup" / "browser-extension"
    shutil.copytree(bundled_extension, prepared_extension)
    next_manifest_bytes = (bundled_extension / "manifest.json").read_bytes()
    next_manifest = json.loads(next_manifest_bytes)
    (prepared_extension / "manifest.json").write_text(json.dumps({**next_manifest, "version":"0.4.6"}), encoding="utf-8")
    (prepared_extension / "worker.js").write_text("// Previous worker marker\n", encoding="utf-8")
    native_host = Path("browser-setup-payload/ywd-browser-host.exe").resolve()
    old_host = prepared_extension.parent / "ywd-browser-host-previous.exe"
    old_host.write_bytes(b"MZ old fixture helper")
    prepared_manifest = prepared_extension.parent / "com.you_want_download.browser.json"
    prepared_manifest.write_text(json.dumps({
        "name":"com.you_want_download.browser",
        "description":"You Want Download browser handoff",
        "path":str(old_host),
        "type":"stdio",
        "allowed_origins":["chrome-extension://bbgoclldighafaailfbnaobahnoagabm/"],
    }), encoding="utf-8")
    def prepared_upgrade_complete():
        try:
            if (prepared_extension / "manifest.json").read_bytes() != next_manifest_bytes:
                return False
            if (prepared_extension / "worker.js").read_bytes() != (bundled_extension / "worker.js").read_bytes():
                return False
            upgraded = json.loads(prepared_manifest.read_text(encoding="utf-8"))
            upgraded_host = Path(upgraded["path"])
            return (upgraded_host != old_host and upgraded_host.parent == prepared_extension.parent
                    and upgraded_host.read_bytes() == native_host.read_bytes()
                    and upgraded["allowed_origins"] == ["chrome-extension://bbgoclldighafaailfbnaobahnoagabm/"])
        except (OSError, ValueError, KeyError):
            return False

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
            wait_for(prepared_upgrade_complete, "Installed app did not refresh its existing extension and stable host manifest", 30)
            print("PASS app startup upgraded synthetic older prepared extension and helper at the same path", flush=True)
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
            pick(window, "Start download", {"Button"}, enabled=True).click_input()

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

            # A second click for the same file must not start another transfer
            # until the user expressly keeps a copy.
            before_duplicate = snapshot_requests()
            set_clipboard(window, uri + "/" + first_name)
            send_keys("^v")
            pick(window, "Paste links", {"Edit"}, timeout=30)
            # The footer is visible during the debounced clipboard review
            # but disabled until the single file has been reviewed and selected.
            start_duplicate = pick(window, "Start download", {"Button"}, timeout=30, enabled=True)
            assert pick(window, "Select link 1", {"CheckBox"}).get_toggle_state() == 1
            start_duplicate.click_input()
            duplicate_keep = pick(window, "Keep a copy", {"Button"}, timeout=30, enabled=True)
            assert snapshot_requests() == before_duplicate, "Duplicate initiated a request before approval"
            assert not (downloads / "batch-keep (1).bin").exists()
            duplicate_keep.click_input()
            copy_target = downloads / "batch-keep (1).bin"
            wait_for(lambda: copy_target.is_file() and copy_target.read_bytes() == payloads["/" + first_name],
                     "Approved duplicate did not save an intact numbered copy", 45)
            assert saved.read_bytes() == copy_target.read_bytes(), "Original file was changed"
            print("PASS Windows duplicate stayed idle until explicit Keep a copy; original unchanged", flush=True)

            # Real Play entry: the first full stream is cut short, and the
            # second can succeed only on the same saved link without Range.
            set_clipboard(window, "No URL in the smoke fixture clipboard yet")
            pick(window, "Add URL", {"Button"}, timeout=30, prefix=True).click_input()
            limited_edit = pick(window, "Paste links", {"Edit"})
            set_clipboard(window, uri + "/" + limited_name)
            limited_edit.click_input()
            send_keys("^v")
            assert pick(window, "Select link 1", {"CheckBox"}).get_toggle_state() == 1
            pick(window, "Start download", {"Button"}, timeout=25, enabled=True).click_input()
            pick(window, "Resume " + limited_name, {"Button"}, timeout=40).click_input()
            limited_file = downloads / limited_name
            limited_expected = payloads["/" + limited_name]
            wait_for(lambda: limited_file.is_file() and limited_file.read_bytes() == limited_expected,
                     "Play did not complete the same file with one full stream", 45)
            with lock:
                assert limited_requests == ["bytes=0-0", "", "bytes=0-0", ""], limited_requests
            print("PASS Windows Play resumes failed single-stream download with the same link, no extra full GET, exact bytes", flush=True)

            set_clipboard(window, "No URL in the smoke fixture clipboard yet")
            pick(window, "Add URL", {"Button"}, timeout=30, prefix=True).click_input()
            slow_edit = pick(window, "Paste links", {"Edit"})
            set_clipboard(window, uri + "/" + slow_name)
            slow_edit.click_input()
            send_keys("^v")
            assert pick(window, "Select link 1", {"CheckBox"}).get_toggle_state() == 1
            pick(window, "Start download", {"Button"}, timeout=25, enabled=True).click_input()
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
            opened_at = time.monotonic()
            wait_for(open_current_properties, "Properties could not open on the paused download", 20)
            properties_window = Desktop(backend="uia").window(title="You Want Download - Download properties")
            properties_window.wait("visible", timeout=30)
            source = pick(properties_window, "Download URL", {"Edit"}, timeout=30).get_value()
            folder = pick(properties_window, "Save to folder", {"Edit"}, timeout=30).get_value()
            assert source == uri + "/" + slow_name and Path(folder) == downloads
            assert properties_window.element_info.process_id != app.pid, "Properties should be an independent native window"
            elapsed = time.monotonic() - opened_at
            screenshot(properties_window, "windows-download-properties.png")
            user32 = ctypes.windll.user32
            user32.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]
            style = user32.GetWindowLongW(properties_window.handle, -16)
            assert style & 0x00CB0000 == 0, f"Windows Properties caption style: {style:#x}"
            extra_controls = [item.window_text() for item in properties_window.descendants(control_type="Button")
                              if item.is_visible() and item.window_text() in {"Minimize","Maximize","Restore","Close app window"}]
            assert not extra_controls, f"Properties shows extra title controls: {extra_controls}"
            print(f"Properties opened and rendered its fields in {elapsed:.2f}s on this runner", flush=True)
            pick(properties_window, "Close download properties", {"Button"}, timeout=30).click_input()
            properties_window.wait_not("visible", timeout=15)
            pick(window, "Close details", {"Button"}, timeout=15).click_input()
            print("PASS Windows Properties opened a separate native window and showed the exact URL and folder", flush=True)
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
            # v0.5.39 deliberately replaces the primary companion-window route
            # with Overview → Details in the existing app window.
            queue_window = window
            pick(queue_window, "No queues yet", {"Text", "Group", "Pane"}, timeout=30)
            screenshot(queue_window, "windows-queues-empty-overview.png")
            pick(queue_window, "New queue", {"Button"}, timeout=30).click_input()
            queue_name = pick(queue_window, "Queue name", {"Edit"}, timeout=30)
            queue_name.click_input()
            send_keys("Later", with_spaces=True)
            pick(queue_window, "Create", {"Button"}, timeout=30).click_input()
            queue_card = pick(queue_window, "Open queue: Later", {"Button"}, timeout=30)
            assert not Desktop(backend="uia").window(title="You Want Download - Queues").exists(timeout=0)
            screenshot(queue_window, "windows-queues-overview.png")
            queue_card.click_input()
            pick(queue_window, "Back to Queues", {"Button"}, timeout=30)
            pick(queue_window, "No downloads in this queue yet.", {"DataItem", "Custom", "ListItem", "Text"}, timeout=30)
            assert pick(queue_window, "Add downloads", {"Button"}).is_enabled()
            pick(queue_window, "Rename queue: Later", {"Button"})
            pick(queue_window, "Delete queue: Later", {"Button"})
            # Wide Original presents both sections with a genuine heading; only compact mode uses tabs.
            pick(queue_window, "Files in the queue", {"TabItem", "Button", "Header", "Heading", "Text"}, timeout=30)
            pick(queue_window, "Add downloads", {"Button"}).click_input()
            pick(queue_window, "Import downloads", {"Text", "Group", "Pane"}, timeout=30)
            import_action = pick(queue_window, "Import selected", {"Button"}, timeout=30)
            assert not import_action.is_enabled()
            screenshot(queue_window, "windows-queue-import.png")
            import_search = pick(queue_window, "Find downloads", {"Edit"}, timeout=30)
            import_search.click_input()
            send_keys(slow_name, with_spaces=True)
            pick(queue_window, "No matching downloads.", {"Text"}, timeout=30)
            assert not import_action.is_enabled(), "Completed download is not eligible for import"
            pick(queue_window, "Close import", {"Button"}, timeout=30).click_input()
            assert snapshot_requests() == before_queue, "Creating a queue initiated a transfer"
            screenshot(queue_window, "windows-new-empty-queue.png")
            pick(queue_window, "Schedule", {"TabItem", "Button"}, timeout=30).click_input()
            pick(queue_window, "Start downloads at", {"CheckBox"}, timeout=30).click_input()
            start_hour = wait_for(lambda:find_clock(queue_window,"start"),"Start clock Edit unavailable",30)
            # Original in-window details may require vertical scrolling at
            # hosted desk size, unlike the retired standalone companion.
            mid = start_hour.rectangle().mid_point()
            mouse.scroll(coords=(mid.x, mid.y), wheel_dist=-2)
            pick(queue_window, "Stop downloads at", {"CheckBox"}, timeout=30).click_input()
            wait_for(lambda:find_clock(queue_window,"stop"),"Stop clock Edit unavailable",30)
            assert snapshot_requests() == before_queue, "Viewing schedule initiated a transfer"
            screenshot(queue_window, "windows-queue-schedule.png")
            pick(queue_window, "Back to Queues", {"Button"}, timeout=30).click_input()
            pick(queue_window, "Discard", {"Button"}, timeout=15).click_input()
            pick(queue_window, "Open queue: Later", {"Button"}, timeout=30)
            assert window.exists() and app.poll() is None and snapshot_requests() == before_queue
            print("PASS Windows queue overview, creation, details, schedule and back without starting transfers", flush=True)
            # Review opens in a companion and does not change the main view.
            # The next assertions inspect actual download rows, not queue cards.
            pick(window, "All downloads", {"Button"}, timeout=30).click_input()
            pick(window, "Select " + slow_name, {"CheckBox"}, timeout=30)
            before_review = snapshot_requests()
            origin = "chrome-extension://bbgoclldighafaailfbnaobahnoagabm/"
            review_title = "You Want Download - Review browser downloads"
            user32 = ctypes.windll.user32
            user32.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
            user32.FindWindowW.restype = ctypes.c_void_p
            user32.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]
            user32.GetWindowLongW.restype = ctypes.c_long
            user32.IsWindow.argtypes = [ctypes.c_void_p]
            user32.IsWindow.restype = ctypes.c_bool

            def review_closes(action):
                # WebView2 unregisters UIA providers as it shuts down. Poll the native
                # handle instead of querying a disappearing COM accessibility object.
                hwnd = review.handle
                pick(review, action, {"Button"}, timeout=30).click_input()
                wait_for(lambda: not user32.IsWindow(hwnd), "Review did not close after " + action, 15)

            def wait_review():
                hwnd = wait_for(lambda: user32.FindWindowW(None, review_title), "Review window did not appear", 40)
                assert user32.GetWindowLongW(hwnd, -20) & 0x8, "Review must initially rise above ordinary windows"
                companion = Desktop(backend="uia").window(handle=hwnd)
                companion.wait("visible", timeout=40)
                return companion

            def send_browser_links(names=(review_name, review_html)):
                # Match the extension's native messaging request and the bundled helper.
                payload = json.dumps({"links":[uri + "/" + name for name in names]}).encode()
                reply = subprocess.run([str(native_host), origin], capture_output=True,
                                       input=struct.pack("<I", len(payload)) + payload,
                                       env=env, check=True, timeout=15).stdout
                assert len(reply) >= 4 and len(reply)==4+struct.unpack("<I",reply[:4])[0]
                assert json.loads(reply[4:]) == {"ok": True}
                return wait_review()

            chrome = os.environ.get("YWD_CHROME_FOR_TESTING")
            review = chrome_handoff(chrome, prepared_extension, prepared_manifest, uri, env, root, wait_review) if chrome else send_browser_links()
            assert review.handle != window.handle, "Review must be a new top-level HWND"
            verify_no_caption(review.handle)
            assert review.element_info.process_id != app.pid, "Review must be owned by the independent companion process"
            user32 = ctypes.windll.user32
            user32.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
            user32.GetAncestor.restype = ctypes.c_void_p
            user32.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]
            user32.GetWindowLongW.restype = ctypes.c_long
            assert user32.GetAncestor(review.handle, 3) == review.handle, "The review is not an independent root-owner window"
            assert not (user32.GetWindowLongW(review.handle, -20) & 0x80), "The review window is hidden from the taskbar as a tool window"
            assert window.exists(), "The main app has been replaced by review instead of staying open"
            pick(review, "Cancel", {"Button"}, timeout=30)
            assert snapshot_requests() == before_review, "Opening browser review made a request before approval"
            screenshot(review, "windows-browser-review-companion.png")
            wait_for(lambda: not (user32.GetWindowLongW(review.handle, -20) & 0x8),
                     "Review stayed always-on-top after opening", 12)
            review_closes("Cancel")
            if chrome:
                for route in ("bubble", "selection-menu", "plain"):
                    review = chrome_handoff(chrome, prepared_extension, prepared_manifest, uri, env, root, wait_review, route=route)
                    pick(review, "Select all visible", {"CheckBox"}, timeout=30).click_input()
                    pick(review, "Add to queue", {"CheckBox"}, timeout=30).click_input()
                    expected_urls = batch_urls(route)
                    review_closes(f"Add {len(expected_urls)} downloads to queue")
                    def exact_batch_was_held():
                        try:
                            snapshot = json.loads(state.read_text(encoding="utf-8"))
                            later = next(item for item in snapshot["queues"] if item.get("name") == "Later")
                            received = [item for item in snapshot["items"]
                                        if item.get("url", "").startswith(f"https://files.example.org/{route}-part-")]
                            return (len(received) == len(expected_urls)
                                    and {item["url"] for item in received} == set(expected_urls)
                                    and all(item.get("queueHeld") and item.get("queueId") == later["id"] for item in received))
                        except (OSError, ValueError, KeyError, StopIteration):
                            return False
                    wait_for(exact_batch_was_held, f"{route}: not all {len(expected_urls)} exact URLs were saved in the manual-only queue", 30)
                    assert snapshot_requests() == before_review, "Queueing a browser batch contacted the fixture"
                    print(f"PASS Chrome {route}: all {len(expected_urls)} exact URLs saved without fetching", flush=True)
            assert window.exists() and app.poll() is None, "Closing review closed the main application"
            assert snapshot_requests() == before_review, "Canceling browser review made a network request"
            review = send_browser_links()
            pick(review, "Hide HTML and web pages", {"CheckBox"}, timeout=30)
            pick(review, "Select all visible", {"CheckBox"}, timeout=30).click_input()
            review_closes("Start download")
            def review_bytes_match():
                path = downloads / review_name
                try:
                    return path.read_bytes() == payloads["/" + review_name]
                except OSError:
                    return False
            wait_for(review_bytes_match, "The selected file was not downloaded intact by the main app", 30)
            assert all(path != "/" + review_html for _, path in snapshot_requests()), "Hidden HTML was requested"
            pick(window, "Select " + review_name, {"CheckBox"}, timeout=30)
            before_held = snapshot_requests()
            review = send_browser_links((review_queued, review_html))
            pick(review, "Select all visible", {"CheckBox"}, timeout=30).click_input()
            pick(review, "Add to queue", {"CheckBox"}, timeout=30).click_input()
            # Earlier in this same test we created one named queue, "Later".
            pick(review, "Queue", {"ComboBox"}, timeout=30)
            review_closes("Add download to queue")
            pick(window, "Select " + review_queued, {"CheckBox"}, timeout=30)
            def selected_queue_was_saved():
                try:
                    snapshot = json.loads(state.read_text(encoding="utf-8"))
                    job = next(item for item in snapshot["items"] if item.get("fileName") == review_queued)
                    later = next(item for item in snapshot["queues"] if item.get("name") == "Later")
                    return job.get("queueHeld") and job.get("queueId") == later["id"]
                except (OSError, ValueError, KeyError, StopIteration):
                    return False
            wait_for(selected_queue_was_saved, "Links were not saved in manual-only queue Later", 15)
            assert snapshot_requests() == before_held, "Queued link was downloaded before a start command"
            assert not (downloads / review_queued).exists()
            print("PASS Windows native handoff: foreground, cancel, download, and add-to-queue", flush=True)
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
'@ | & python - $exe $out $PSScriptRoot
if ($LASTEXITCODE -ne 0) { throw "Windows batch UI smoke failed (exit $LASTEXITCODE)" }
