"""Exact installed/portable Windows app + real Chromium, scoped review only.

Downloads the tiny LICENSE from the owner's public repository at the supplied
exact source commit, using Chrome's ordinary downloader. It verifies the
copy, exact scoped native messages, a real desktop refusal and approval, and
that YWD creates no download. It cannot certify a handoff/cancellation.
"""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import re
import winreg

from playwright.sync_api import sync_playwright, expect
import psutil
from pywinauto import Desktop
from pywinauto.keyboard import send_keys

from windows_design_v2_qa import click, pick, wait
from windows_nova_browser_handoff import ORIGIN, NATIVE_KEY
from windows_portable_capture import require_expected_receipt, write_json

URL_ROOT = "https://raw.githubusercontent.com/kavianpcx/You-Want-Download"
REGISTRATION = rf"Software\Chromium\NativeMessagingHosts\{NATIVE_KEY}"


@contextmanager
def isolated_browser_registration():
    # Keep an unrelated registration out of scope. The native app must make
    # the registration itself; this fixture never writes a replacement value.
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REGISTRATION):
            raise RuntimeError("Chromium native host already registered in this runner profile")
    except FileNotFoundError:
        pass
    try:
        yield
    finally:
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, REGISTRATION)
        except FileNotFoundError:
            pass


def type_review_value(app, label, value):
    patterns = {
        "Browser review code": r"[A-Fa-f0-9]{64}",
        "Publisher SHA-256": r"[A-Fa-f0-9]{64}",
        "Published byte size": r"[1-9][0-9]{0,18}",
    }
    assert label in patterns and re.fullmatch(patterns[label], value), "Invalid review fixture input"
    element = pick(app, label, ("Edit",), timeout=12)
    element.set_focus()
    wait(lambda: element.element_info.element.CurrentHasKeyboardFocus,
         f"Review field did not receive keyboard focus: {label}", 5)
    # Use ordinary keyboard input for the exact focused native field, without
    # exposing short-lived review material to the shared Windows clipboard.
    try:
        send_keys("^a", pause=.08)
        assert element.element_info.element.CurrentHasKeyboardFocus
        send_keys(value, pause=.02)
        wait(lambda: element.iface_value.CurrentValue == value,
             f"Review field did not retain the entered value: {label}", 5)
    except Exception:
        raise AssertionError(f"Native keyboard entry failed for review field: {label}") from None



def pairing_status(page):
    # Collect only fixed public status flags, never inputs, DOM HTML, a native
    # marker, a process command-line, or an exception that might include one.
    status = page.locator("#status")
    allowed = ("data-review-stage", "data-item-check",
               "data-item-state", "data-item-danger")
    def enum(name):
        value = status.get_attribute(name, timeout=1000)
        return value if re.fullmatch(r"[a-zA-Z0-9-]{1,48}", value or "") else None
    return {name: enum(name) for name in allowed}


def await_exact_pairing(page, out, commit, exe_sha):
    pairing, retry = page.locator("#pairing"), page.locator("#send")
    ready_or_retry = page.locator("#pairing:not([hidden]), #send:not([hidden])")
    observations = []
    try:
        # The original browser action is invoked exactly once. An intake
        # retry reuses the same ID/capability in the live extension page.
        expect(ready_or_retry).to_be_visible(timeout=16_000)
        for _ in range(2):
            observations.append(pairing_status(page))
            if pairing.is_visible():
                return
            expect(retry).to_be_visible(timeout=1000)
            retry.click()
            expect(ready_or_retry).to_be_visible(timeout=10_000)
        expect(pairing).to_be_visible(timeout=1000)
    except Exception as exc:
        out.mkdir(parents=True, exist_ok=True)
        try:
            observations.append(pairing_status(page))
        except Exception:
            pass
        write_json(out / "pairing-failure.json", {
            "commit": commit, "exact_exe_sha256": exe_sha, "status": observations,
            "browser_start_clicks": 1, "same_item_intake_retry_limit": 2,
            "error_type": type(exc).__name__,
        })
        try:
            # Even an unexpectedly late success cannot record an address,
            # review code, or desktop response in the failure screenshot.
            page.screenshot(path=str(out / "pairing-failure-redacted.png"),
                mask=[page.locator("#address"),page.locator("#code"),page.locator("#response")],timeout=3000)
        except Exception:
            pass
        raise AssertionError(f"Exact Chromium review pairing failed: {observations}") from None


def run(exe, helper, browser, extension, source, out):
    if os.name != "nt" or os.getenv("RUNNER_ENVIRONMENT") != "github-hosted":
        raise RuntimeError("Run only on disposable hosted Windows CI")
    commit, exact = require_expected_receipt(exe, (None, None))
    actual_rev = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
    if commit != actual_rev:
        raise RuntimeError("The exact browser bundle must come from the packaged app source commit")
    tracked = source / "browser-extension"
    assert {x.name for x in extension.iterdir() if x.is_file()} == {x.name for x in tracked.iterdir() if x.is_file()}
    for file in tracked.iterdir():
        if file.is_file():
            assert file.read_bytes() == (extension / file.name).read_bytes(), file.name
    expected_bytes = subprocess.check_output(["git", "-C", str(source), "show", f"{commit}:LICENSE"])
    assert 0 < len(expected_bytes) < 10_000
    expected_sha = hashlib.sha256(expected_bytes).hexdigest()
    exact_url = f"{URL_ROOT}/{commit}/LICENSE"
    desktop = Desktop(backend="uia")
    if desktop.windows(title="You Want Download"):
        raise RuntimeError("Refusing to disturb an existing desktop session")
    with tempfile.TemporaryDirectory(prefix="ywd-exact-scope-", ignore_cleanup_errors=True) as temp, sync_playwright() as pw:
        profile = Path(temp).resolve(strict=True)
        config = profile / "Roaming" / "YouWantDownload"
        native = config / "browser-setup"
        local, target = profile / "Local", profile / "Downloads"
        native.mkdir(parents=True)
        local.mkdir()
        target.mkdir()
        browser_downloads=profile / "BrowserDownloads"
        browser_downloads.mkdir()
        chrome_profile=profile / "Chromium"
        (chrome_profile/"Default").mkdir(parents=True)
        write_json(chrome_profile/"Default"/"Preferences", {
            "download":{"default_directory":str(browser_downloads),"prompt_for_download":False},
        })
        local = local.resolve(strict=True)
        write_json(config / "downloads.json", {"items": [], "settings": {
            "concurrency": 1, "segments": 1, "downloadDirectory": str(target), "autoPaste": False,
        }})
        (config / "interface-design").write_text("v2\n", encoding="utf-8")
        (config / "startup-choice-v1").write_text("dismissed\n", encoding="utf-8")
        env = dict(os.environ, APPDATA=str(config.parent), LOCALAPPDATA=str(local), USERPROFILE=str(profile),
                   WEBVIEW2_USER_DATA_FOLDER=str(profile / "WebView2"))
        staged = local / "Chromium" / "Application"
        shutil.copytree(browser.parent, staged)
        browser = (staged / browser.name).resolve(strict=True)
        assert browser.name.lower() == "chrome.exe"
        helper_sha = hashlib.sha256(helper.read_bytes()).hexdigest()
        prepared_extension = native / "browser-extension"
        manifest = native / f"{NATIVE_KEY}.json"
        with isolated_browser_registration():
            app = subprocess.Popen([str(exe)], cwd=profile, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
            context = None
            try:
                main = wait(lambda: next((w for w in desktop.windows(title="You Want Download")
                                          if w.is_visible() and w.element_info.process_id == app.pid), None),
                            "Exact Windows app did not launch", 35)
                main.set_focus()
                click(main, "Settings")
                click(main, "Set up in browser")
                click(main, "Browser", ("ComboBox", "Button"))
                click(main, "Chromium", ("ListItem", "MenuItem", "RadioButton", "Button", "Text"))
                click(main, "Manual setup")
                click(main, "Prepare folder")
                wait(lambda: manifest.is_file() and (prepared_extension / "handoff-pair.js").is_file(),
                     "The exact desktop app did not prepare its embedded Chromium review page and host", 25)
                registered = json.loads(manifest.read_text())
                assert registered["name"] == NATIVE_KEY and registered["allowed_origins"] == [ORIGIN]
                owned_helper = Path(registered["path"]).resolve(strict=True)
                assert owned_helper.parent == native.resolve(), 'Prepared helper not in the exact isolated app-owned directory'
                prepared_sha = hashlib.sha256(owned_helper.read_bytes()).hexdigest()
                assert prepared_sha == helper_sha, (
                    f'Prepared native helper {prepared_sha} differs from distributed helper {helper_sha}')
                def registered_path():
                    try:
                        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REGISTRATION) as key:
                            return Path(winreg.QueryValueEx(key, "")[0]).resolve(strict=True) == manifest.resolve()
                    except FileNotFoundError:
                        return False
                wait(registered_path, "Desktop app did not register the prepared Chromium native host", 10)
                assert {file.name for file in prepared_extension.iterdir() if file.is_file()} == {
                    file.name for file in extension.iterdir() if file.is_file()
                }
                for file in extension.iterdir():
                    if file.is_file():
                        assert (prepared_extension / file.name).read_bytes() == file.read_bytes(), file.name
                manual = pick(main, "Manual setup", ("Button",))
                wait(manual.is_enabled, "Browser setup did not finish its actual registration action", 10)
                click(main, "Close browser setup")
                context = pw.chromium.launch_persistent_context(str(chrome_profile), headless=False, downloads_path=str(browser_downloads),
                    no_viewport=True, env=env, executable_path=str(browser), accept_downloads=True,
                    ignore_default_args=["--disable-extensions"],
                    args=["--no-first-run", "--no-default-browser-check",
                          f"--load-extension={prepared_extension}", f"--disable-extensions-except={prepared_extension}"])
                page = context.pages[0]
                page.goto(ORIGIN + "handoff-pair.html")
                expect(page.locator("#start")).to_be_enabled(timeout=20_000)
                page.locator("#address").fill(exact_url)
                page.locator("#start").click()
                # Chrome mediates the actual optional permission. Approve only
                # an identified downloads permission prompt on this isolated
                # browser where the tester just invoked the deliberate action.
                def find_allow():
                    for win in desktop.windows():
                        if not win.is_visible():
                            continue
                        try:
                            process = Path(psutil.Process(win.element_info.process_id).exe()).resolve()
                        except (OSError, psutil.Error):
                            continue
                        if process != browser:
                            continue
                        text = " ".join(x.window_text().lower() for x in win.descendants() if x.is_visible())
                        if "manage your downloads" not in text and "downloads" not in text:
                            continue
                        buttons = [x for x in win.descendants(control_type="Button") if x.is_visible() and x.window_text() == "Allow"]
                        if len(buttons) == 1:
                            return buttons[0]
                    return None
                consent_step = "find_prompt"
                try:
                    import ctypes
                    allow = wait(find_allow, "No genuine downloads permission prompt exposed", 15)
                    # Verify this prompt owns the foreground before sending a
                    # real key, not merely that the UIA control reports focus.
                    consent_step = "focus_window"
                    owner = allow.top_level_parent().handle
                    allow.top_level_parent().set_focus()
                    allow = wait(find_allow, "Chromium consent prompt disappeared on focus", 5)
                    assert allow.top_level_parent().handle == owner, "Consent window changed"
                    foreground = ctypes.windll.user32.GetForegroundWindow
                    foreground.restype = ctypes.c_void_p
                    get_ancestor = ctypes.windll.user32.GetAncestor
                    get_ancestor.argtypes = (ctypes.c_void_p, ctypes.c_uint)
                    get_ancestor.restype = ctypes.c_void_p
                    root_owner = get_ancestor(owner, 3)  # GA_ROOTOWNER
                    def matching_foreground():
                        current = foreground()
                        return bool(root_owner and current and get_ancestor(current, 3) == root_owner)

                    consent_step = "focus_allow"
                    keyboard_ready = False
                    try:
                        allow.set_focus()
                        wait(lambda: allow.element_info.element.CurrentHasKeyboardFocus and matching_foreground(),
                             "The exact Chromium consent button never received foreground keyboard focus", 3)
                        keyboard_ready = True
                    except Exception:
                        # Some Chrome accessibility providers expose a real
                        # button but cannot move keyboard focus to it.
                        pass
                    if keyboard_ready:
                        consent_step = "activate_allow_keyboard"
                        assert matching_foreground(), "Chromium consent lost foreground"
                        send_keys("{SPACE}", pause=.08)
                    else:
                        from pywinauto import mouse
                        from pywinauto.uia_defines import IUIA
                        consent_step = "verify_allow_hit"
                        allow = wait(find_allow, "Chromium consent prompt no longer visible", 5)
                        assert allow.top_level_parent().handle == owner and matching_foreground(), (
                            "Cannot verify the original foreground consent prompt")
                        point = allow.rectangle().mid_point()
                        hit = desktop.from_point(point.x, point.y).element_info
                        for _ in range(8):
                            if hit is None:
                                break
                            if IUIA().iuia.CompareElements(hit.element, allow.element_info.element):
                                break
                            hit = hit.parent
                        else:
                            hit = None
                        assert hit is not None and matching_foreground(), "Allow is not the actual pointer target"
                        consent_step = "activate_allow_pointer"
                        mouse.click(coords=(point.x, point.y))
                    # Independently inspect the permission granted by Chromium;
                    # never grant it through Playwright or profile configuration.
                    consent_step = "wait_page"
                    expect(page.locator("#status")).not_to_have_attribute(
                        "data-review-stage", "request-browser-permission", timeout=12_000)
                    consent_step = "verify_grant"
                    assert page.evaluate("chrome.permissions.contains({permissions:['downloads']})"), (
                        "Chromium did not grant downloads after the native consent click")
                except Exception:
                    out.mkdir(parents=True, exist_ok=True)
                    granted = None
                    try:
                        granted = page.evaluate("chrome.permissions.contains({permissions:['downloads']})")
                    except Exception:
                        pass
                    write_json(out / "pairing-permission-failure.json", {
                        "commit": commit, "exact_exe_sha256": exact,
                        "status": pairing_status(page), "downloads_granted": granted,
                        "native_allow_still_visible": find_allow() is not None,
                        "consent_step": consent_step,
                    })
                    raise AssertionError("Chromium downloads consent did not complete") from None
                await_exact_pairing(page, out, commit, exact)
                code = page.locator("#code").input_value()
                assert len(code) == 64
                browser_item = page.locator("#item-status")
                item_id = browser_item.get_attribute("data-download-id")
                assert item_id and item_id.isdecimal()
                def find_file_bytes():
                    for file in browser_downloads.rglob("*"):
                        try:
                            if file.is_file() and len(expected_bytes)==file.stat().st_size and file.read_bytes()==expected_bytes:
                                return file
                        except OSError:
                            continue
                    return None
                path = wait(find_file_bytes,"Chrome did not retain the exact browser-owned public file",20)
                assert hashlib.sha256(path.read_bytes()).hexdigest() == expected_sha
                main.set_focus()
                click(main, "Set up in browser")
                click(main, "Browser", ("ComboBox", "Button"))
                click(main, "Chromium", ("ListItem", "MenuItem", "RadioButton", "Button", "Text"))
                pick(main, "Done", ("Button",), timeout=12)
                click(main, "Manual setup")
                # This section follows the manual actions and can start below
                # the WebView's dialog viewport. Focus the last manual action
                # and let ordinary Tab navigation scroll the exact next target.
                guide = pick(main, "Setup guide", ("Button",))
                guide.set_focus()
                wait(lambda: guide.element_info.element.CurrentHasKeyboardFocus,
                     "The last manual action did not receive keyboard focus", 5)
                send_keys("{TAB}", pause=.08)
                try:
                    summary = pick(main, "Review a published file",
                                   ("Button", "Text", "Group", "Hyperlink", "Custom"))
                    wait(lambda: summary.element_info.element.CurrentHasKeyboardFocus,
                         "The exact published-file summary did not receive Tab focus", 5)
                    # Activate the native HTML summary by keyboard, then let
                    # Tab reveal its first input in the scrollable dialog.
                    send_keys("{SPACE}{TAB}", pause=.12)
                    review_code = pick(main, "Browser review code", ("Edit",))
                    wait(lambda: review_code.element_info.element.CurrentHasKeyboardFocus,
                         "The expanded review code field did not receive Tab focus", 5)
                except AssertionError:
                    # No short-lived code has been entered into this window.
                    out.mkdir(parents=True, exist_ok=True)
                    main.capture_as_image().save(out / "desktop-review-entry-missing.png")
                    raise
                type_review_value(main, "Browser review code", code)
                type_review_value(main, "Publisher SHA-256", expected_sha)
                type_review_value(main, "Published byte size", str(len(expected_bytes)))
                native_desktop = Desktop(backend="win32")
                approval_title = "Review pinned browser artifact"

                def own_native_dialogs():
                    # Wails 2.10.1 calls Win32 MessageBox with the app HWND.
                    # Inspect actual top-level HWNDs rather than depending on
                    # WebView/UIA enumeration for the owned native modal.
                    return native_desktop.windows(process=app.pid, class_name="#32770")

                def exact_native_dialog():
                    candidates = [window for window in own_native_dialogs()
                                  if window.is_visible() and window.window_text() == approval_title]
                    return candidates[0] if len(candidates) == 1 else None

                def approval():
                    stage = "focus_review"
                    try:
                        review = pick(main, "Review exact artifact…", ("Button",))
                        review.set_focus()
                        wait(lambda: review.element_info.element.CurrentHasKeyboardFocus,
                             "Exact review button did not receive focus", 5)
                        stage = "wait_native_prompt"
                        send_keys("{SPACE}", pause=.08)
                        native_prompt = wait(exact_native_dialog, "Exact native review prompt not found", 12)
                        dialog = desktop.window(handle=native_prompt.handle).wrapper_object()
                    except Exception:
                        # Keep only closed-set state evidence. Inputs and
                        # live capabilities must not appear in artifacts.
                        labels = tuple(control.window_text() for control in main.descendants(control_type="Text")
                                       if control.is_visible())
                        states = {
                            "reviewing": "Reviewing the exact browser artifact",
                            "unmatched_intake": "no matching live browser artifact",
                            "unavailable": "this browser review is available",
                            "expired": "browser review expired",
                            "bad_pin": "independently verified SHA-256",
                            "bad_size": "exact published byte size",
                        }
                        matches = [key for key, prefix in states.items()
                                   if any(prefix.lower() in label.lower() for label in labels)]
                        write_json(out / "desktop-approval-failure.json", {
                            "commit": commit, "exact_exe_sha256": exact,
                            "phase": stage, "status_categories": matches,
                            "native_process_dialogs": min(8, len(own_native_dialogs())),
                            "native_exact_title_visible": exact_native_dialog() is not None,
                        })
                        raise AssertionError("Native artifact approval was not reached") from None
                    fields = "\n".join(ctrl.window_text() for ctrl in dialog.descendants() if ctrl.is_visible())
                    assert exact_url in fields and expected_sha in fields and str(len(expected_bytes)) in fields
                    return dialog
                dialog = approval()
                click(dialog, "No")
                pick(main, "Review cancelled.", ("Text",), prefix=True, timeout=12)
                assert not any((config / "browser-inbox" / "handoff-offers").glob("*.json"))
                dialog = approval()
                out.mkdir(parents=True, exist_ok=True)
                # The native consent dialog contains only public immutable
                # metadata. Do not capture either short-lived capability.
                dialog.capture_as_image().save(out / "desktop-approval.png")
                click(dialog, "Yes")
                try:
                    wait(lambda: exact_native_dialog() is None,
                         "Native approval dialog did not dismiss", 8)
                    receipt_field = pick(main, "Desktop review response", ("Edit",), timeout=15)
                except AssertionError:
                    # No browser code, response, URL, digest or free-form text
                    # in this diagnostic. Only known UI states are exported.
                    labels = tuple(control.window_text() for control in main.descendants(control_type="Text"))
                    states = {
                        "approved": "Desktop review approved.",
                        "refused": "Review cancelled.",
                        "expired": "browser review expired;",
                        "issue_failed": "browser review could not be approved;",
                        "pending": "Reviewing the exact browser artifact",
                        "connection_status": "Browser connection verified.",
                    }
                    write_json(out / "desktop-yes-failure.json", {
                        "commit": commit, "exact_exe_sha256": exact,
                        "native_dialog_still_visible": exact_native_dialog() is not None,
                        "status_categories": [key for key, prefix in states.items()
                                              if any(prefix.lower() in text.lower() for text in labels)],
                    })
                    raise
                receipt = receipt_field.get_value()
                assert {"nonce", "artifactFingerprint"} == set(json.loads(receipt))
                page.bring_to_front()
                page.locator("#response").fill(receipt)
                page.locator("#check").click()
                expect(page.locator("#status")).to_contain_text("remains browser-owned",timeout=15_000)
                assert browser_item.get_attribute("data-download-id")==item_id
                assert browser_item.get_attribute("data-download-state")=="complete"
                assert browser_item.get_attribute("data-browser-bytes")==str(len(expected_bytes))
                assert not json.loads((config / "downloads.json").read_text())["items"]
                assert not list(target.iterdir())
                assert len(list((config / "browser-inbox" / "handoff-offers").glob("*.seen"))) == 1
                write_json(out / "scope.json", dict(commit=commit, exact_exe_sha256=exact, native_helper_sha256=helper_sha,
                    app_prepared_exact_embedded_bundle=True, app_registered_native_helper=True,
                    optional_download_permission=True, native_refusal_no_offer=True, genuine_desktop_confirmation=True,
                    matched_original_browser_item=True, original_browser_bytes=len(expected_bytes), original_browser_sha256=expected_sha,
                    desktop_downloads=0, scope="browser observation only; no cancellation or desktop transfer"))
            finally:
                if context is not None:
                    context.close()
                app.terminate()
                app.wait(timeout=10)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("exe", "helper", "browser", "extension", "source", "out"):
        p.add_argument("--"+key, required=True, type=lambda s: Path(s).resolve())
    run(**vars(p.parse_args()))
