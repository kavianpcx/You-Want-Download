"""Verify the shipped cleanup UI and real Windows deletion in a disposable profile.

The fixture uses the same durable receipt schema as the downloader’s native
locked-file test. It uses actual Win32 file identities and a real sharing
lock, not a replaced Wails bridge or a test mode in the application.
"""
import argparse
import ctypes
from ctypes import wintypes
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import tempfile
import time

from pywinauto import Desktop
import win32api
import win32con
import win32file
from windows_design_v2_qa import click, pick, screen_mode, wait
from windows_portable_capture import NativeManifest, require_expected_receipt, write_json

DONE = 'a54e5d3442134303aafbb783b3e00fd1'
PAUSED = 'b57f01f126bc4aac8479c596c0607afd'
UNKNOWN = 'f97adf3c6b224597b150e19ee90b32ba'
DONE_OWNER = '7512a609c95c4a959af3060d1905c320'
PAUSED_OWNER = '31b65259d6f446bca29006483ad6670f'
SEGMENT = b'Nova cleanup fixture bytes\r\n'.ljust(4096, b'x')
PAUSED_BYTES = b'Nova retained resumable prefix'.ljust(2048, b'y')
UNRELATED = b'Unclaimed file that merely uses a segment-like filename'


class NativeFileInfo(ctypes.Structure):
    _fields_ = [('attrs', wintypes.DWORD), ('created', wintypes.FILETIME),
                ('accessed', wintypes.FILETIME), ('modified', wintypes.FILETIME),
                ('volume', wintypes.DWORD), ('size_high', wintypes.DWORD),
                ('size_low', wintypes.DWORD), ('links', wintypes.DWORD),
                ('index_high', wintypes.DWORD), ('index_low', wintypes.DWORD)]


def temporary_identity(handle):
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    get_info = kernel.GetFileInformationByHandle
    get_info.argtypes = [wintypes.HANDLE, ctypes.POINTER(NativeFileInfo)]
    get_info.restype = wintypes.BOOL
    info = NativeFileInfo()
    if not get_info(int(handle), ctypes.byref(info)):
        raise ctypes.WinError(ctypes.get_last_error())
    assert info.links == 1 and not (info.attrs & (0x10 | 0x400))
    def stamp(value):
        return f'{value.dwHighDateTime:08x}{value.dwLowDateTime:08x}'
    return (f'{info.volume:08x}:{info.index_high:08x}{info.index_low:08x}:'
            f'{stamp(info.created)}:{stamp(info.modified)}:{info.size_high:08x}{info.size_low:08x}')


def owned_segment(dest, job_id, token, blob):
    folder = dest / '.ywd-cache' / job_id
    folder.mkdir(parents=True)
    (folder / '.ywd-owner-v1').write_bytes(token.encode('ascii'))
    path = folder / f'.ywd-{job_id}-0.part'
    path.write_bytes(blob)
    return path


def job(dest, job_id, token, status, filename, downloaded):
    return dict(id=job_id, fileName=filename, directory=str(dest),
                target=str(dest / filename),
                url='http://127.0.0.1:1/nova-cleanup-fixture',
                status=status, total=len(SEGMENT), downloaded=downloaded,
                verified=status == 'completed', tempToken=token,
                parts=[dict(start=0, end=len(SEGMENT)-1)],
                createdAt='2026-12-01T10:00:00Z')


def cleanup_rows(window, status, expected):
    def locate():
        visible = [(node.window_text().strip(), node.rectangle())
                   for node in window.descendants(control_type='Text')
                   if node.is_visible()]
        if not any(name == status for name, _ in visible):
            return None
        values = {}
        for label, value in expected.items():
            lefts = [rect for name, rect in visible if name == label and rect.width() > 0]
            rights = [rect for name, rect in visible if name == value and rect.width() > 0]
            if not any(a.right <= b.left + 2 and
                       abs((a.top+a.bottom)-(b.top+b.bottom)) <= 16
                       for a in lefts for b in rights):
                return None
            values[label] = value
        return values
    return wait(locate, f'Native cleanup text/value rows missing: {status!r}, {expected}', 12)


def run(exe, out):
    if os.name != 'nt' or os.getenv('RUNNER_ENVIRONMENT') != 'github-hosted':
        raise RuntimeError('Disposable hosted Windows CI only')
    commit, digest = require_expected_receipt(exe, (None, None))
    manifest = NativeManifest(out / 'CAPTURE-MANIFEST.json', exe,
                              'native Windows UI Automation and real Win32 sharing lock')
    report = dict(commit=commit, portable_sha256=digest, checks={},
                  fixture='Real isolated files and native identities in the persisted production receipt schema.')
    out.mkdir(parents=True, exist_ok=True)
    orig = screen_mode()
    try:
        with tempfile.TemporaryDirectory(prefix='ywd-nova-cleanup-', ignore_cleanup_errors=True) as tmp:
            profile = Path(tmp)
            config = profile / 'Roaming' / 'YouWantDownload'
            config.mkdir(parents=True)
            dest = profile / 'Downloads'
            dest.mkdir()
            (config / 'interface-design').write_text('v2\n', encoding='ascii')
            (config / 'startup-choice-v1').write_text('dismissed\n', encoding='ascii')
            complete = dest / 'Nova verified completed file.bin'
            complete.write_bytes(SEGMENT)
            owned = owned_segment(dest, DONE, DONE_OWNER, SEGMENT)
            paused = owned_segment(dest, PAUSED, PAUSED_OWNER, PAUSED_BYTES)
            unrelated = dest / '.ywd-cache' / UNKNOWN / f'.ywd-{UNKNOWN}-0.part'
            unrelated.parent.mkdir()
            unrelated.write_bytes(UNRELATED)
            lock = win32file.CreateFile(str(owned), win32con.GENERIC_READ,
                                        win32con.FILE_SHARE_READ | win32con.FILE_SHARE_WRITE, None,
                                        win32con.OPEN_EXISTING, win32con.FILE_ATTRIBUTE_NORMAL, None)
            proc = None
            try:
                write_json(config / 'downloads.json', dict(
                    items=[job(dest, DONE, DONE_OWNER, 'completed', complete.name, len(SEGMENT)),
                           job(dest, PAUSED, PAUSED_OWNER, 'paused', 'Nova protected partial.bin', len(PAUSED_BYTES))],
                    settings=dict(concurrency=1, segments=1, downloadDirectory=str(dest), autoPaste=False),
                    temporaryCleanup=[dict(id=DONE, directory=str(dest), publishedFile=complete.name,
                                           parts=1, tempToken=DONE_OWNER, files={owned.name: temporary_identity(lock)})]))
                env = dict(os.environ, APPDATA=str(config.parent), LOCALAPPDATA=str(profile / 'Local'),
                           USERPROFILE=str(profile), WEBVIEW2_USER_DATA_FOLDER=str(profile / 'WebView2'))
                for key in ('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS', 'WEBVIEW2_PIPE_FOR_SCRIPT_DEBUGGER'):
                    env.pop(key, None)
                with (out / 'app.log').open('wb') as log:
                    proc = subprocess.Popen([str(exe)], cwd=profile, env=env, stdout=log, stderr=subprocess.STDOUT)
                desktop = Desktop(backend='uia')
                window = wait(lambda: next((w for w in desktop.windows(title='You Want Download')
                                            if w.is_visible() and w.element_info.process_id == proc.pid), None),
                              'Packaged app window missing', 35)
                user32 = ctypes.windll.user32
                work = wintypes.RECT()
                if not user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(work), 0):
                    raise ctypes.WinError()
                width = min(1120, work.right-work.left-20)
                height = min(800, work.bottom-work.top-20)
                if not user32.SetWindowPos(ctypes.c_void_p(window.handle), None,
                                           work.left+8, work.top+8, width, height, 0x14):
                    raise ctypes.WinError()
                window.set_focus()
                pick(window, 'Search or paste a link', ('Button',), True, 25)
                # Let the bounded startup retry schedule (0.25 + 1 + 4 s)
                # finish with deletion blocked. The manual path can then
                # distinguish explicit consent from background recovery.
                time.sleep(8)
                click(window, 'Settings', ('Button',), True)
                click(window, 'Files', ('TabItem', 'Button'), True)
                review = {'Removable files': '1', 'Reclaimable space': '4 KiB',
                          'Protected resumable downloads': '1'}
                ready = 'Only the eligible files from this review will be considered for removal.'

                def shot(stem):
                    path = out / (stem + '.png')
                    window.capture_as_image().save(path)
                    manifest.add_window(path, window, stem, 'classic', 'en')

                def preserved(check_owned):
                    assert complete.read_bytes() == SEGMENT, 'Published file changed'
                    assert paused.read_bytes() == PAUSED_BYTES, 'Resumable partial changed'
                    assert unrelated.read_bytes() == UNRELATED, 'Unknown artifact changed'
                    if check_owned:
                        assert owned.read_bytes() == SEGMENT, 'Review/cancel changed the locked candidate'

                click(window, 'Review files')
                report['preview'] = cleanup_rows(window, ready, review)
                shot('nova-cleanup-preview')
                preserved(True)
                click(window, 'Cancel')
                preserved(True)
                report['checks']['native_cancel_did_not_delete'] = True

                click(window, 'Review files')
                cleanup_rows(window, ready, review)
                click(window, 'Clean files')
                report['locked_result'] = cleanup_rows(window, 'Some files could not be removed.', {
                    'Files removed': '0', 'Space reclaimed': '0 B', 'Files not removed': '1'})
                shot('nova-cleanup-windows-lock')
                preserved(True)
                report['checks']['native_sharing_lock_truthful_result'] = True
                click(window, 'Close')

                click(window, 'Review files')
                cleanup_rows(window, ready, review)
                lock.Close()
                lock = None
                click(window, 'Clean files')
                report['final_result'] = cleanup_rows(window, 'Cleanup finished.', {
                    'Files removed': '1', 'Space reclaimed': '4 KiB', 'Files not removed': '0'})
                shot('nova-cleanup-confirmed')
                wait(lambda: not owned.exists(), 'Confirmed temporary file still exists', 8)
                preserved(False)
                report['checks'].update(exact_removable_count=True, reclaimable_bytes=len(SEGMENT),
                                        expected_owned_leftover_removed=True,
                                        paused_unrelated_and_completed_bytes_preserved=True)
                report['protected_sha256'] = {
                    'paused': sha256(paused.read_bytes()).hexdigest(),
                    'unrelated': sha256(unrelated.read_bytes()).hexdigest(),
                    'completed': sha256(complete.read_bytes()).hexdigest(),
                }
                report['passed'] = True
                print('PASS native preview, cancel, sharing lock, explicit deletion and protected bytes', flush=True)
            finally:
                if lock is not None:
                    lock.Close()
                if proc is not None and proc.poll() is None:
                    subprocess.run(['taskkill', '/pid', str(proc.pid), '/t', '/f'],
                                   capture_output=True, check=False)
    except Exception as error:
        report['error'] = str(error)
        raise
    finally:
        if orig:
            win32api.ChangeDisplaySettings(orig, 0)
        manifest.flush()
        write_json(out / 'run-notes.json', report)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('exe', type=lambda name: Path(name).resolve(strict=True))
    parser.add_argument('--out', type=lambda name: Path(name).resolve(), required=True)
    args = parser.parse_args()
    run(args.exe, args.out)
