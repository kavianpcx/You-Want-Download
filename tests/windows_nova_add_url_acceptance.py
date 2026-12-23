"""Exact no-browser Add URL acceptance for installed Setup and Portable, in separate Windows CI jobs."""
import argparse
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from threading import Lock, Thread
import traceback
from urllib.parse import urlsplit

import win32api
import win32con
import win32gui
import win32process
from pywinauto import Desktop, mouse
from pywinauto.keyboard import send_keys
from windows_design_v2_qa import click, clipboard, pick, wait
from windows_nova_installer_upgrade import EXE, UNINSTALL, VERSION, digest, profile, readreg, run_setup, uninstall
from windows_portable_capture import NativeManifest, require_expected_receipt, write_json


def set_text(window, control, text):
    control.click_input()
    clipboard(window,text)
    send_keys('^a')
    send_keys('^v')


def version(executable):
    info = win32api.GetFileVersionInfo(str(executable), '\\')
    return '.'.join(str(part) for part in (info['FileVersionMS'] >> 16,
                    info['FileVersionMS'] & 65535, info['FileVersionLS'] >> 16))


def run(portable, out, setup, mode):
    assert os.name == 'nt' and os.getenv('RUNNER_ENVIRONMENT') == 'github-hosted', 'Disposable hosted Windows CI only'
    commit, exact = require_expected_receipt(portable, (None, None))
    distribution = 'installed' if setup else 'portable'
    if setup:
        setup_pin = os.environ.get('EXPECTED_SETUP', '').lower()
        assert re.fullmatch(r'[a-f0-9]{64}', setup_pin) and digest(setup) == setup_pin, 'Setup receipt mismatch'
        assert readreg(UNINSTALL, 'InstallLocation') is None, 'Installed QA requires a clean runner, not an existing installation'
    else:
        setup_pin = None
    expected_version = os.environ.get('VERSION', VERSION)
    out.mkdir(parents=True, exist_ok=True)
    manifest = NativeManifest(out/'CAPTURE-MANIFEST.json', portable, f'native Add URL, {distribution}, {mode}')
    manifest.flush()
    report = dict(commit=commit, portable_sha256=exact, setup_sha256=setup_pin, distribution=distribution,
                  interface=mode, expected_version=expected_version, checks={}, result='failed')
    names = ('nova-single.bin', 'Nova Signed+.bin', 'nova-deselected.bin', 'nova-multi-sibling.bin')
    single, signed, skipped, sibling = ('/nova-single.bin',
        '/Nova%20Signed%2B.bin?Signature=fixture%2B%2F%3D&token=a%26b%3Dc&literal=x+y',
        '/nova-deselected.bin', '/nova-multi-sibling.bin')
    paths = (single, signed, skipped, sibling)
    approved_paths = {single, signed, sibling}
    payloads = {route: (f'Exact QA payload for {name}\\n'.encode() * 2048) for route,name in zip(paths,names)}
    requests, guard = [], Lock()
    def network():
        with guard:
            return list(requests)

    class Fixture(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def respond(self, write):
            with guard:
                # Record raw URL, not a decoded/re-normalized approximation.
                requests.append((self.command, self.path, self.headers.get('Range', '')))
            data = payloads.get(self.path)
            if data is None:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header('Content-Type', 'application/octet-stream')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            if write:
                try:
                    self.wfile.write(data)
                except (BrokenPipeError, ConnectionResetError):
                    pass  # The initial range probe can close a non-range body.

        def do_HEAD(self):
            self.respond(False)

        def do_GET(self):
            self.respond(True)

    def item_state(path):
        return json.loads(path.read_text(encoding='utf-8-sig'))['items']

    with tempfile.TemporaryDirectory(prefix='Nova acceptance space ', dir=os.getenv('RUNNER_TEMP'),
                                     ignore_cleanup_errors=True) as tmp, ThreadingHTTPServer(('127.0.0.1',0),Fixture) as server:
        root = Path(tmp)
        default = root/'Downloads'
        alternate = root/'Explicit destination with spaces'
        alternate.mkdir()
        dest = root/'Install fixture'
        cfg, env = profile(root)
        # USERPROFILE is redirected by profile(). The real Windows Shell
        # starts this dialog on Desktop, and rejects an absent known folder
        # with a nested "Location is not available" modal.
        (root/'Desktop').mkdir()
        (cfg/'interface-design').write_text(mode+'\n', encoding='ascii')
        state = cfg/'downloads.json'
        write_json(state, dict(items=[], settings=dict(concurrency=2,segments=1,retries=1,autoPaste=False,
                        downloadDirectory=str(default),networkMode='system'),
                        queues=[dict(id='qa-first',name='QA not selected',concurrency=2),
                                dict(id='qa-held',name='QA Held Queue',concurrency=2)]))
        server_thread = Thread(target=server.serve_forever,daemon=True)
        server_thread.start()
        base = f'http://127.0.0.1:{server.server_port}'
        exe = (dest/EXE) if setup else root/f'You-Want-Download-{expected_version}-Portable.exe'
        app = wnd = None
        desktop = Desktop(backend='uia')

        def snap(label):
            image = out/(label+'.png')
            wnd.capture_as_image().save(image)
            manifest.add_window(image,wnd,label,'classic','en')

        def button(label):
            return pick(wnd,label,('Button',),timeout=30)

        def checkbox(index):
            return pick(wnd,f'Select link {index}',('CheckBox',),timeout=22)

        def add(routes, expected_visible=1):
            clipboard(wnd,'Nova acceptance: no URL on clipboard')
            button('Add URL').click_input()
            set_text(wnd,pick(wnd,'Paste links',('Edit',)), '\r\n'.join(base+route for route in routes))
            assert checkbox(expected_visible).get_toggle_state() == 1, 'Valid link not selected after preview'

        def choose_folder():
            def shell_windows():
                found=[]
                def collect(handle,_):
                    if (win32gui.IsWindowVisible(handle)
                            and win32process.GetWindowThreadProcessId(handle)[1]==app.pid
                            and win32gui.GetClassName(handle)=='#32770'):
                        found.append(dict(handle=handle, owner=win32gui.GetWindow(handle,win32con.GW_OWNER),
                                          caption=win32gui.GetWindowText(handle)))
                    return True
                win32gui.EnumWindows(collect,None)
                return found

            def chooser_handle():
                visible=shell_windows()
                report['native_folder_windows']=visible
                if any(entry['caption']=='Location is not available' for entry in visible):
                    raise AssertionError('The native chooser is blocked by a Windows Shell location error')
                exact=[entry['handle'] for entry in visible if entry['caption']=='Choose download folder']
                assert len(exact)<=1, 'Multiple same-process native folder dialogs'
                return exact[0] if exact else None

            button('Choose another folder').click_input()
            picker_hwnd=wait(chooser_handle,'Native folder picker did not open in the exact application process',15)
            picker=desktop.window(handle=picker_hwnd)
            picker.wait('visible enabled',timeout=15)
            picker.set_focus()
            # Use the genuine Shell control the user sees, independent of
            # Explorer's initial folder across isolated hosted machines.
            field=pick(picker,'Folder',('Edit',),prefix=True,timeout=12)
            set_text(picker,field,str(alternate))
            wait(lambda: field.get_value()==str(alternate), 'The native Folder field did not retain the chosen path',8)
            image=out/'native-folder-picker.png'
            picker.capture_as_image().save(image)
            manifest.add_window(image,picker,'native-folder-picker','system','en')
            pick(picker,'Select Folder',('Button',),timeout=15).click_input()
            wait(lambda:not win32gui.IsWindow(picker_hwnd) or not win32gui.IsWindowVisible(picker_hwnd),
                 'Windows did not close the native folder picker after selection',15)
            wait(lambda: Path(pick(wnd,'Save to',('Edit',),timeout=2).get_value()).resolve()==alternate.resolve(),
                 'Application did not retain the chosen folder',15)

        try:
            if setup:
                run_setup(setup,dest,expected_version)
            else:
                exe.write_bytes(portable.read_bytes())
            assert digest(exe)==exact, 'Executed package binary differs from the accepted Portable bytes'
            assert version(exe)==expected_version, 'Packaged executable version differs from release gate'
            report.update(file_version=version(exe), artifact_bytes=exe.stat().st_size,
                          fixture_drive=alternate.drive, windows_os_drive=os.getenv('SystemDrive'))
            with (out/'app.log').open('wb') as log:
                app=subprocess.Popen([str(exe)],cwd=root,env=env,stdout=log,stderr=subprocess.STDOUT)
                wnd=desktop.window(title='You Want Download',process=app.pid)
                wnd.wait('visible',timeout=40)
                button('Maximize').click_input()
                button('Restore')
                add([single])
                assert not network(), 'Single preview made a network request'
                button('Start download').click_input()
                first = default/names[0]
                wait(lambda: first.is_file() and digest(first)==sha256(payloads[single]).hexdigest(),
                     'Confirmed single URL not saved intact to default folder',45)
                assert ('GET', single) in [(method,path) for method,path,_ in network()]
                report['checks']['single'] = dict(filename=first.name,sha256=digest(first),default_destination=True)

                before = network()
                add([signed, skipped, sibling],expected_visible=3)
                checkbox(2).click_input()
                assert [checkbox(i).get_toggle_state() for i in (1,2,3)]==[1,0,1]
                choose_folder()
                snap('selected-signed-url-and-custom-folder')
                assert network()==before, 'Preview/folder selection made a request before confirmation'
                button('Start 2 downloads').click_input()
                signed_file = alternate/names[1]
                sibling_file = alternate/names[3]
                wait(lambda: signed_file.is_file() and digest(signed_file)==sha256(payloads[signed]).hexdigest(),
                     'Escaped/signed URL did not produce the intact file in the chosen folder',45)
                wait(lambda: sibling_file.is_file() and digest(sibling_file)==sha256(payloads[sibling]).hexdigest(),
                     'The second selected URL was lost or saved incorrectly',45)
                assert not (alternate/names[2]).exists() and not (default/names[2]).exists()
                assert all(path in approved_paths for _,path,_ in network()), 'Deselected or changed signed URL reached fixture'
                assert {path for method,path,_ in network() if method=='GET'}==approved_paths
                report['checks']['multi'] = dict(signed_url_exact=True, deselected_requests=0,
                    chosen_destination=True, selected_hashes={p.name:digest(p) for p in (signed_file,sibling_file)})

                wait(lambda: len(item_state(state))==3, 'The three approved downloads did not all persist',25)
                before = network()
                add([single])
                button('Start download').click_input()
                if mode=='v2':
                    button('Review request').click_input()
                button('Keep a copy')
                assert network()==before, 'Duplicate fetched bytes before explicit Keep a copy'
                snap('duplicate-confirmation')
                # The duplicate guard must not submit or change the original unless expressly approved.
                assert len(item_state(state))==3 and digest(first)==report['checks']['single']['sha256']
                assert not (default/'nova-single (1).bin').exists()
                button('Close Add URLs').click_input()
                assert network()==before
                report['checks']['duplicate'] = dict(requests_before_approval=0, original_unchanged=True, jobs_unchanged=True)

                if mode=='v2':
                    def held(routes, drop=0):
                        before_held = network()
                        add(routes)
                        if drop:
                            checkbox(drop).click_input()
                            assert checkbox(drop).get_toggle_state()==0
                        if len(routes)==200:
                            # Full batches clip the radio below the outer form viewport.
                            # Scroll over the destination control, outside the nested link list.
                            scroll_anchor=button('Choose another folder').rectangle().mid_point()
                            mouse.scroll(coords=(scroll_anchor.x,scroll_anchor.y),wheel_dist=-4)
                        radio=click(wnd,'Add to queue',('RadioButton',))
                        point=radio.rectangle().mid_point()
                        # The queue selector is below the clipped scrolling
                        # body on the hosted 1024px desktop. Normal Tab moves
                        # focus from the radio group to the newly enabled
                        # selector, bringing it above the sticky footer.
                        send_keys('{TAB}')
                        try:
                            queue=pick(wnd,'Queue',('ComboBox','Button'),timeout=5)
                        except AssertionError:
                            # If that native focus gesture didn't scroll,
                            # use the real pointer wheel over the dialog body,
                            # not over its independently scrolling link list.
                            mouse.scroll(coords=(point.x,point.y),wheel_dist=-3)
                            queue=pick(wnd,'Queue',('ComboBox','Button'),timeout=12)
                        queue.click_input()
                        pick(wnd,'QA Held Queue',('ListItem','DataItem','Text'),timeout=15).click_input()
                        button(('Add download to queue' if len(routes)-bool(drop)==1 else f'Add {len(routes)-bool(drop)} downloads to queue')).click_input()
                        expected={base+route for ix,route in enumerate(routes,1) if ix!=drop}
                        def saved():
                            actual=[it for it in item_state(state) if urlsplit(it['url']).path.startswith('/held-')]
                            matching=[it for it in actual if it['url'] in {base+r for r in routes}]
                            return (len(matching)==len(expected) and {i['url'] for i in matching}==expected
                                    and all(i.get('queueHeld') and i.get('queueId')=='qa-held' and not i.get('downloaded') for i in matching))
                        wait(saved,'Selected URLs missing or persisted outside the chosen held queue',45)
                        assert network()==before_held, 'Held batch made unexpected requests'
                        assert all(not (default/Path(route).name).exists() for route in routes), 'Held batch unexpectedly saved a file'
                        return len(expected)
                    routes=['/held-multipart/NovaParts.part01.rar','/held-multipart/NovaParts.part02.rar']
                    assert held(routes)==2
                    button('NovaParts').click_input()
                    pick(wnd,'Select NovaParts.part01.rar',('CheckBox',),timeout=18)
                    pick(wnd,'Select NovaParts.part02.rar',('CheckBox',),timeout=18)
                    snap('actual-multipart-group')
                    many=[f'/held-mass/part-{i:03}.bin' for i in range(200)]
                    assert held(many,drop=1)==199
                    assert all(not urlsplit(it['url']).path==many[0] for it in item_state(state))
                    report['checks']['held'] = dict(multipart_children=2, batch_input_links=200,
                        batch_exact_selected_urls=199, queue='QA Held Queue', fixture_requests=0)
                assert network()==before, 'Unapproved duplicate, deselected or held endpoints made an unexpected request'
                report['result'] = 'pass'
            # Keep snapshots on real failures without calling a missing assertion a pass.
        except Exception:
            report['error']=traceback.format_exc()
            if wnd is not None:
                try:
                    snap('failure')
                except Exception:
                    pass
            if state.exists():
                (out/'failure-state.json').write_bytes(state.read_bytes())
            raise
        finally:
            report['loopback_requests']=network()
            write_json(out/'acceptance.json',report)
            if app and app.poll() is None:
                app.terminate()
                app.wait(timeout=12)
            if setup and (dest/'Uninstall.exe').exists():
                uninstall(dest)
            server.shutdown()
            server_thread.join(timeout=3)


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('exact_portable',type=Path)
    parser.add_argument('--setup',type=Path)
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--interface',choices=('v2','original'),default='v2')
    args=parser.parse_args()
    run(args.exact_portable.resolve(),args.out.resolve(),args.setup.resolve() if args.setup else None,args.interface)
