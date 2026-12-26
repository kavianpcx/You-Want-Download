"""Native packaged Combine mode sanity on one actual Windows interface.
Host-local HTTP Range fixture; no claim of separate ISP throughput.
"""
import ctypes
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from threading import Lock, Thread
import time
import traceback

from pywinauto import Desktop
from windows_design_v2_qa import pick, wait, screen_mode
from windows_next_wikimedia_qa import seed
from windows_next_mediajobs_qa import read_shared_json
from windows_portable_capture import write_json

assert os.name == 'nt' and os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
out = Path('multilink-native-evidence')
out.mkdir()
root = Path('release')
receipt = json.loads((root/'nova-windows-receipt.json').read_text(encoding='utf-8-sig'))
assert receipt['commit'] == os.environ['GITHUB_SHA'] and str(receipt['runId']) == os.environ['GITHUB_RUN_ID']
portable = root/'You-Want-Download-0.6.4-Portable.exe'
package_sha = next(x['sha256'] for x in receipt['assets'] if x['name'] == portable.name)
assert hashlib.sha256(portable.read_bytes()).hexdigest() == package_sha
portable = portable.resolve()
payload = bytes(range(256))*32768
expected = hashlib.sha256(payload).hexdigest()
report = {'commit': receipt['commit'], 'portable_sha256': package_sha, 'source_sha256': expected,
          'payload_bytes': len(payload), 'cases': {}, 'limitation': 'One physical/virtual OS interface selected, local range server, not a dual-ISP speed test.'}
write_json(out/'acceptance.json', report)
config = subprocess.check_output(['powershell.exe','-NoProfile','-NonInteractive','-Command',
    "$c=Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway -and $_.IPv4Address } | Select-Object -First 1; if(-not $c){throw 'No default IPv4 interface'}; $a=$c.IPv4Address | Select-Object -First 1; @{alias=$c.InterfaceAlias; address=$a.IPAddress} | ConvertTo-Json -Compress"],
    encoding='utf-8')
route = json.loads(config)
address, alias = route['address'], route['alias']
events, lock = [], Lock()

class Fixture(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass
    def do_GET(self):
        if self.path != '/combined.bin':
            self.send_error(404)
            return
        match = re.fullmatch(r'bytes=(\d+)-(\d+)', self.headers.get('Range',''))
        if not match:
            self.send_error(400)
            return
        first, last = map(int, match.groups())
        if not 0 <= first <= last < len(payload):
            self.send_error(416)
            return
        self.send_response(206)
        self.send_header('Content-Type','application/octet-stream')
        self.send_header('ETag','"multiroute-native"')
        self.send_header('Accept-Ranges','bytes')
        self.send_header('Content-Range',f'bytes {first}-{last}/{len(payload)}')
        self.send_header('Content-Length',str(last-first+1))
        self.end_headers()
        sent=0
        try:
            for offset in range(first,last+1,32768):
                chunk=payload[offset:min(offset+32768,last+1)]
                self.wfile.write(chunk)
                sent+=len(chunk)
                if last>first:
                    time.sleep(.007)
        except OSError:
            pass
        finally:
            with lock:
                events.append({'first':first,'last':last,'sent':sent,'bound_source_matches':self.client_address[0]==address})

def check_events():
    with lock:
        spans=[entry.copy() for entry in events]
    assert spans and all(x['bound_source_matches'] for x in spans), spans
    # Ignore the single-byte probe; count actual body bytes separately.
    body=[x for x in spans if (x['first'],x['last'])!=(0,0)]
    assert sum(x['sent'] for x in body)==len(payload), spans
    cursor=0
    for span in sorted(body,key=lambda x:x['first']):
        assert span['first']==cursor and span['sent']==span['last']-span['first']+1, spans
        cursor=span['last']+1
    assert cursor==len(payload), spans
    return spans

ctypes.windll.user32.SetProcessDPIAware()
screen_mode(prefer_large=True)
desk=Desktop(backend='uia')
with tempfile.TemporaryDirectory(prefix='ywd-combine-',ignore_cleanup_errors=True) as outer, ThreadingHTTPServer((address,0),Fixture) as server:
    thread=Thread(target=server.serve_forever,daemon=True);thread.start()
    for mode in ('original','v2'):
        with lock: events.clear()
        case=report['cases'].setdefault(mode,{'status':'started'})
        profile=Path(outer)/mode;profile.mkdir()
        cfg,db,destination=seed(profile,mode)
        state=json.loads(db.read_text())
        state['settings'].update(networkMode='combine',interfaces=[alias],segments=4,retries=0)
        target=destination/'combined.bin'
        state['items']=[{'id':'native-combine','fileName':target.name,'url':f'http://{address}:{server.server_port}/{target.name}',
            'directory':str(destination),'target':str(target),'status':'queued','total':len(payload),'downloaded':0,
            'sha256':expected,'createdAt':'2026-01-01T00:00:00Z'}]
        db.write_text(json.dumps(state),encoding='utf-8')
        env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(profile/'Local'),USERPROFILE=str(profile),
                 WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'))
        proc=subprocess.Popen([str(portable)],cwd=profile,env=env)
        try:
            w=wait(lambda:next((c for c in desk.windows(title='You Want Download') if c.is_visible() and c.element_info.process_id==proc.pid),None),'Native app window absent',35)
            pick(w,'All downloads',prefix=True,timeout=25)
            w.set_focus()
            ctypes.windll.user32.SetWindowPos(ctypes.c_void_p(w.handle),0,0,0,1440,900,4)
            def completed():
                saved=read_shared_json(db)
                jobs=saved.get('items',[])
                if len(jobs)==1 and jobs[0]['status']=='failed':
                    raise AssertionError('Combine job failed: '+str(jobs[0].get('error')))
                return saved if len(jobs)==1 and jobs[0]['status']=='completed' and not jobs[0].get('cleanupPending') and target.is_file() else None
            saved=wait(completed,'Native Combine download did not complete',40)
            item=saved['items'][0]
            assert target.stat().st_size==len(payload) and hashlib.sha256(target.read_bytes()).hexdigest()==expected
            assert item.get('verified') and item.get('downloaded')==len(payload)
            assert saved['settings']['networkMode']=='combine' and saved['settings']['interfaces']==[alias]
            routes=item.get('routes',[])
            assert len(routes)==1 and routes[0]['bytes']==len(payload) and routes[0]['label'].endswith(address)
            spans=check_events()
            cache=destination/'.ywd-cache'
            assert not cache.exists() or not list(cache.iterdir())
            time.sleep(.6)
            im=w.capture_as_image().convert('RGB');assert any(a!=b for a,b in im.getextrema()),'Blank native capture'
            im.save(out/(mode+'-completed.png'))
            case.update(status='PASS',contributing_routes=len(routes),committed_bytes=item['downloaded'],
                        verified_sha256=expected,server_ranges=spans,window_dpi=int(ctypes.windll.user32.GetDpiForWindow(ctypes.c_void_p(w.handle))))
        except Exception:
            case.update(status='FAIL',error=traceback.format_exc().replace(address,'<fixture IPv4>').replace(alias,'<selected adapter>'))
            raise
        finally:
            if proc.poll() is None:
                proc.terminate();proc.wait(timeout=10)
            write_json(out/'acceptance.json',report)
    server.shutdown()
