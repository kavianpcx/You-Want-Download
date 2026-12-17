"""Fresh native evidence capture receipt helpers for the exact clean binary."""
from contextlib import contextmanager
import ctypes
from ctypes import wintypes
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import re
import shutil
import socket
import subprocess
import time
from urllib.request import ProxyHandler, build_opener


def require_receipt(executable):
    """Refuse instrumented/stale executables and require a matching build receipt."""
    production_name=re.fullmatch(r'You-Want-Download-(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)-Portable\.exe', executable.name)
    if executable.name != 'YWD-Premium-V2-Portable-QA.exe' and not production_name:
        raise ValueError(f'Not a clean Owner or production portable: {executable.name}')
    commit = executable.with_name('COMMIT.txt').read_text(encoding='ascii').strip()
    if not re.fullmatch('[a-f0-9]{40}', commit):
        raise ValueError('Missing exact full candidate commit')
    digest, filename = executable.with_name('SHA256SUMS.txt').read_text(encoding='ascii').split()
    if filename != executable.name or digest != sha256(executable.read_bytes()).hexdigest():
        raise ValueError('Owner portable checksum mismatch')
    return commit, digest


def require_expected_receipt(executable, legacy_pin):
    """Cross-check a trusted CI source/binary pin against the artifact receipt."""
    commit = os.getenv('CANDIDATE')
    digest = os.getenv('EXPECTED_PORTABLE')
    if commit is None and digest is None:
        commit, digest = legacy_pin
    if not commit or not digest:
        raise ValueError('Provide both CANDIDATE and EXPECTED_PORTABLE')
    if not re.fullmatch('[a-fA-F0-9]{40}', commit) or not re.fullmatch('[a-fA-F0-9]{64}', digest):
        raise ValueError('Expected full Git commit and portable SHA-256 pins')
    pin = (commit.lower(), digest.lower())
    if require_receipt(executable) != pin:
        raise ValueError('Owner portable receipt differs from the independently pinned candidate and SHA-256')
    return pin


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


class NativeManifest:
    def __init__(self, path, executable, source='native desktop app'):
        self.path = path
        self.commit, self.sha256 = require_receipt(executable)
        self.environment = dict(
            os=platform.platform(), machine=platform.machine(),
            runner_image=os.getenv('ImageOS'), runner_image_version=os.getenv('ImageVersion'),
            runner_environment=os.getenv('RUNNER_ENVIRONMENT'),
            run_id=os.getenv('GITHUB_RUN_ID'), run_attempt=os.getenv('GITHUB_RUN_ATTEMPT'),
            job=os.getenv('GITHUB_JOB'), capture_source=source,
        )
        self.entries = {}

    def add_window(self, image, window, component, theme, language, *, css=None):
        """Measure the window limit separately from the captured screenshot size."""
        user32 = ctypes.windll.user32
        handle = ctypes.c_void_p(window.handle)
        client = wintypes.RECT()
        area = wintypes.RECT()
        if not user32.GetClientRect(handle, ctypes.byref(client)):
            raise ctypes.WinError()
        if not user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(area), 0):
            raise ctypes.WinError()
        dpi = user32.GetDpiForWindow(handle) or None
        self.add(
            image, component, theme, language,
            client_px=[client.right-client.left, client.bottom-client.top],
            monitor_desktop_px=[user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)],
            work_area_bounds_px=[area.left, area.top, area.right, area.bottom],
            window_dpi=dpi, scaling_percent=round(dpi/96*100) if dpi else None,
            webview_css=css,
        )

    def add(self, image, component, theme, language, **details):
        from PIL import Image
        with Image.open(image) as rendered:
            dimensions = list(rendered.size)
        image_rel = image.relative_to(self.path.parent).as_posix()
        self.entries[image_rel] = dict(
            file=image_rel, component=component, theme=theme, language=language,
            image_px=dimensions, file_sha256=sha256(image.read_bytes()).hexdigest(), **details,
        )
        self.flush()

    def flush(self):
        write_json(self.path, dict(schema_version=1, candidate_commit=self.commit,
                   portable_sha256=self.sha256, environment=self.environment,
                   screenshots=list(self.entries.values())))


class WebViewObserver:
    """Read-only CDP observer launched outside the shipped app on an isolated runner."""
    def __init__(self):
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            self.port = sock.getsockname()[1]
        self.endpoint = 'http://127.0.0.1:'+str(self.port)
        self.trace_js = Path(__file__).with_name('design_v2_portable_observer.js').read_text()
        self.poll_version = None
        # The hosted runner can inherit Windows/HTTP corporate proxy state.
        # This endpoint is a private loopback socket, never an external request.
        self.direct = build_opener(ProxyHandler({}))
        if os.name == 'nt':
            os.environ['NO_PROXY'] = ','.join(filter(None,[os.getenv('NO_PROXY'),'127.0.0.1','localhost','::1']))

    def env(self):
        return dict(WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=f'--remote-debugging-port={self.port}')

    def observe(self, action):
        # The WebView process is replaced on interface restart. Do not retain
        # Page or Browser handles across process or profile boundaries.
        from playwright.sync_api import sync_playwright
        with self.direct.open(self.endpoint+'/json/version', timeout=1) as response:
            version = json.load(response)
        self.poll_version = version.get('Browser')
        with sync_playwright() as pw:
            browser = pw.chromium.connect_over_cdp(version['webSocketDebuggerUrl'], timeout=2500)
            try:
                for ctx in browser.contexts:
                    for page in ctx.pages:
                        if page.locator('#download-list').count():
                            return action(ctx, page)
            finally:
                browser.close()  # Disconnects an attached CDP session, does not own WebView2.
        raise LookupError('main application WebView target not ready')

    def chrome(self):
        return self.observe(lambda ctx, page: page.evaluate(
            '() => ({language:document.documentElement.lang,theme:document.documentElement.dataset.theme||"classic",'
            'width:innerWidth,height:innerHeight,dpr:devicePixelRatio})'))

    def layout(self):
        def read(ctx, page):
            snapshot = page.evaluate(self.trace_js)
            cdp = ctx.new_cdp_session(page)
            cdp.send('DOM.enable')
            cdp.send('CSS.enable')
            cdp.send('DOM.getDocument')
            selectors = ['.download-row .file-text strong', '#page-title', '#details-title',
                         '.setting-group:not([hidden]) h2', '.select-options:not([hidden]) [role=option]']
            fonts = {}
            for sel in selectors:
                try:
                    expression='[...document.querySelectorAll('+json.dumps(sel)+')].find(e=>e.checkVisibility({visibilityProperty:true}) && e.getClientRects().length)'
                    remote=cdp.send('Runtime.evaluate',dict(expression=expression))['result']
                    if remote.get('objectId'):
                        node=cdp.send('DOM.requestNode',dict(objectId=remote['objectId']))['nodeId']
                        if node: fonts[sel] = cdp.send('CSS.getPlatformFontsForNode', dict(nodeId=node))['fonts']
                except Exception as error:
                    fonts[sel] = dict(unavailable=str(error))
            snapshot['platformFonts'] = fonts
            return snapshot
        return self.observe(read)


@contextmanager
def record_region(path, region, minimum_seconds=0.8):
    """Record a native already-focused rectangular region without desktop pre-roll."""
    x,y,width,height = region
    ffmpeg = shutil.which('ffmpeg')
    if not ffmpeg:
        yield
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_suffix('.log').open('wb') as log:
        proc = subprocess.Popen(
            [ffmpeg,'-y','-loglevel','error','-f','gdigrab','-framerate','30',
             '-draw_mouse','1','-offset_x',str(x),'-offset_y',str(y),
             '-video_size',f'{width}x{height}','-i','desktop',
             '-vf','scale=trunc(iw/2)*2:trunc(ih/2)*2',
             '-c:v','libx264','-preset','ultrafast','-crf','25','-pix_fmt','yuv420p',str(path)],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=log,
        )
        start=time.monotonic()
        try:
            time.sleep(.25)
            yield
        finally:
            time.sleep(max(.1, minimum_seconds-(time.monotonic()-start)))
            if proc.poll() is None:
                try: proc.communicate(input=b'q\n', timeout=6)
                except subprocess.TimeoutExpired: proc.kill(); proc.wait(3)
            if proc.returncode or not path.exists() or path.stat().st_size < 4096:
                path.unlink(missing_ok=True)
