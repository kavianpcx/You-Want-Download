"""Installed Chromium-family extension and real Go host with a disposable Linux profile.

Checks the transport and inbox, not Windows browser launch or native review UI.
Pass paths to full Chrome for Testing/Chromium and the matching Go helper via
YWD_SETUP_QA_CHROME and YWD_SETUP_QA_HOST. Does not modify a real profile.
"""
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright

NAME = 'com.you_want_download.browser'
ORIGIN = 'chrome-extension://bbgoclldighafaailfbnaobahnoagabm/'
EXTENSION = Path(__file__).resolve().parents[1] / 'browser-extension'
CHECK = {'check': 'native-host-v1'}


def run(chrome, helper):
    with TemporaryDirectory(prefix='ywd-browser-setup-qa-') as name, sync_playwright() as pw:
        root = Path(name)
        profile = root / 'profile'
        config = root / 'config'
        hosts = profile / 'NativeMessagingHosts'
        hosts.mkdir(parents=True)
        manifest = hosts / (NAME + '.json')
        subprocess.run([helper, '--manifest', str(manifest)], check=True)
        browser = pw.chromium.launch_persistent_context(
            str(profile), executable_path=chrome, headless=True,
            env=dict(os.environ, HOME=str(root), XDG_CONFIG_HOME=str(config)),
            ignore_default_args=['--disable-extensions'],
            args=['--no-sandbox', '--disable-dev-shm-usage',
                  f'--load-extension={EXTENSION}', f'--disable-extensions-except={EXTENSION}'],
        )
        try:
            worker = browser.service_workers[0] if browser.service_workers else browser.wait_for_event('serviceworker', timeout=15000)
            assert worker.url.startswith(ORIGIN), worker.url
            send = lambda message: worker.evaluate("""request =>
                chrome.runtime.sendNativeMessage('com.you_want_download.browser',request)
            """, message)
            packet = config / 'YouWantDownload' / 'browser-inbox' / 'review.json'
            assert send(CHECK) == {'ok': True, 'check': 'native-host-v1'}
            assert not packet.exists(), 'connection check unexpectedly created a download review'
            assert send({**CHECK, 'links':['https://example.test/no.zip']}) == {'ok': False}
            assert not packet.exists(), 'mixed protocol unexpectedly wrote a review'
            for n in (1, 200):
                links = [f'https://example.test/file.part{i:03d}.rar' for i in range(1, n+1)]
                assert send({'links': links}) == {'ok': True}
                assert json.loads(packet.read_text())['links'] == links
                before = packet.read_bytes()
                assert send(CHECK) == {'ok': True, 'check': 'native-host-v1'}
                assert packet.read_bytes() == before, 'connection check replaced the pending review'
            manifest.unlink()
            result = worker.evaluate("""async request => {
                try { await chrome.runtime.sendNativeMessage('com.you_want_download.browser',request); return 'unexpected'; }
                catch { return 'unavailable'; }
            }""", CHECK)
            assert result == 'unavailable'
        finally:
            browser.close()
    print('PASS: installed extension + real Go host; no-op check, mixed request rejection, 1/200 links, unavailable host')


if __name__ == '__main__':
    run(os.environ['YWD_SETUP_QA_CHROME'], os.environ['YWD_SETUP_QA_HOST'])
