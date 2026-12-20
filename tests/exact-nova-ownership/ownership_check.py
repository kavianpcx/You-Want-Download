"""Packaged Windows and actual Chrome acceptance assertions."""
from hashlib import sha256
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
from threading import Thread
import psutil
from pywinauto import mouse
from windows_portable_capture import write_json
from ownership_payload import HOST, OwnershipFixture, PAYLOAD, PAYLOAD_SHA256


def verify_packaged_ownership(*, desktop, chrome, page, worker, app, config, dst, extension, out,
                              wait, pick, click, extension_icon_point, review_title):
    with ThreadingHTTPServer(('127.0.0.1', 80), OwnershipFixture) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            page.goto(f'http://{HOST}/ownership', wait_until='domcontentloaded')
            page.bring_to_front()
            chrome.set_focus()
            point = wait(lambda: extension_icon_point(chrome, extension/'appicon-16.png'),
                         'Pinned extension not found for the opt-in click', 12)
            mouse.click(coords=point)
            wait(lambda: worker.evaluate("""async () => {
                const [tab] = await chrome.tabs.query({active:true,currentWindow:true});
                return tab && (await chrome.action.getBadgeText({tabId:tab.id})) === 'ON';
            }"""), 'Real toolbar click did not enable file review', 10)
            browser_events = []
            page.on('download', lambda item: browser_events.append(item.suggested_filename))
            page.locator('#eligible').click()

            def native_review():
                for w in desktop.windows(title=review_title):
                    if w.is_visible() and psutil.Process(w.element_info.process_id).ppid() == app.pid:
                        return w
                return None

            review = wait(native_review, 'One eligible click did not open the native review', 15)
            pick(review, 'eligible.zip', ('CheckBox','Text','DataItem'), True, 10)
            assert all(v['get_requests'] == 0 for v in OwnershipFixture.evidence()['/eligible.zip'].values())
            click(review, 'Start download')
            chosen = dst/'eligible.zip'
            wait(lambda: chosen.is_file() and chosen.stat().st_size == len(PAYLOAD),
                 'Packaged app did not create the expected completed file', 35)
            assert sha256(chosen.read_bytes()).hexdigest() == PAYLOAD_SHA256
            assert not browser_events, browser_events

            with page.expect_download(timeout=12000) as event:
                page.locator('#browser-owned').click()
            browser_file = event.value
            assert browser_file.suggested_filename == 'browser-owned.zip'
            assert sha256(Path(browser_file.path()).read_bytes()).hexdigest() == PAYLOAD_SHA256
            page.wait_for_timeout(1500)
            assert browser_events == ['browser-owned.zip'], browser_events
            assert native_review() is None
            assert not (dst/'browser-owned.zip').exists()

            def rows():
                try:
                    items = json.loads((config/'downloads.json').read_text('utf-8-sig'))['items']
                    matching = [x for x in items if x.get('url') == f'http://{HOST}/eligible.zip']
                    ineligible = [x for x in items if '/browser-owned.zip' in x.get('url', '')]
                    return (matching, ineligible) if matching else None
                except (OSError, ValueError, KeyError):
                    return None

            matched, ineligible = wait(rows, 'No native persisted history for eligible transfer', 8)
            assert len(matched) == 1 and not ineligible
            evidence = OwnershipFixture.evidence()
            positive, negative = evidence['/eligible.zip'], evidence['/browser-owned.zip']
            assert positive['chrome']['get_requests'] == positive['chrome']['body_bytes_written'] == 0, evidence
            assert len(PAYLOAD) <= positive['desktop']['body_bytes_written'] <= len(PAYLOAD)+1, evidence
            assert negative['chrome']['get_requests'] == 1 and negative['chrome']['body_bytes_written'] == len(PAYLOAD), evidence
            assert negative['desktop']['get_requests'] == negative['desktop']['body_bytes_written'] == 0, evidence
            write_json(out/'exact-windows-ownership.json', {
                'scope': 'packaged portable, pinned headed Chrome for Testing, genuine extension and native review UI',
                'candidate': os.environ['CANDIDATE'], 'portable_sha256': os.environ['EXPECTED_PORTABLE'],
                'browser_user_agent': worker.evaluate('navigator.userAgent'),
                'payload_sha256': PAYLOAD_SHA256, 'desktop_jobs': 1, 'browser_downloads': browser_events,
                'evidence': evidence, 'payload_per_file': len(PAYLOAD),
                'limit': 'positive transfer of an already-started browser download is neither enabled nor tested'})
        finally:
            write_json(out/'ownership-observed-traffic.json', OwnershipFixture.evidence())
            server.shutdown()
