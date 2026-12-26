"""Hosted X11 desktop QA of installed candidate DEB. No debugger / DOM injection.
Adapted from independent v0.6.0 run 51234952976; locate *visible* actual
Download now caption rather than the obsolete label or fixed pixel position.
"""
from __future__ import annotations

import argparse
from collections import deque
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import os
import shutil
import signal
import subprocess as sp
import tempfile
import threading
import time

from PIL import Image, ImageOps


def digest(path):
    with open(path, "rb") as stream:
        h = sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def run(*args, **kw):
    return sp.run(args, check=True, **kw)


def output(*args):
    return sp.check_output(args, text=True, stderr=sp.DEVNULL).strip()


def eventually(action, timeout, message):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        result = action()
        if result:
            return result
        time.sleep(0.35)
    raise AssertionError(message)


def screenshot(path):
    run("import", "-window", "root", str(path))


def blue_buttons(image):
    """Connected bright-blue Classic surfaces, rejecting 1px focus edges.

    This is based on the real published Linux screenshot and supports shifted
    modal geometry. Recognition also requires exact OCR of the visible caption.
    No click if none or ambiguous. Color thresholds aren't general theme claims.
    """
    im = image.convert("RGB")
    w, h = im.size
    pixels = im.tobytes()
    mask = bytearray(w*h)
    for i in range(w*h):
        r,g,b = pixels[i*3:i*3+3]
        # Original uses RGB(107,159,241), while the exact V2 primary
        # uses RGB(46,99,209). Recognize both enabled Classic fills.
        if b >= 175 and g >= 90 and b-g >= 30 and g-r >= 22:
            mask[i] = 1
    boxes = []
    for i in range(w*h):
        if not mask[i]:
            continue
        x = i % w
        y = i // w
        xmin=xmax=x; ymin=ymax=y; area=0
        mask[i] = 0
        queue=deque([i])
        while queue:
            j=queue.popleft(); x=j%w; y=j//w; area+=1
            xmin=min(xmin,x); xmax=max(xmax,x); ymin=min(ymin,y); ymax=max(ymax,y)
            for k, valid in ((j-1,x>0),(j+1,x<w-1),(j-w,y>0),(j+w,y<h-1)):
                if valid and mask[k]:
                    mask[k]=0; queue.append(k)
        width=xmax-xmin+1; height=ymax-ymin+1
        if 75 <= width <= 360 and 24 <= height <= 60 and width/height >= 2 and area >= width*height*.52:
            boxes.append((xmin,ymin,xmax+1,ymax+1))
    return boxes


def recognize_start(path, artifacts):
    image=Image.open(path)
    hits=[]
    for idx, box in enumerate(blue_buttons(image)):
        crop=image.crop(box)
        enlarged=crop.resize((crop.width*5, crop.height*5), Image.Resampling.BICUBIC)
        prep=ImageOps.autocontrast(enlarged.convert('L')).point(lambda v: 255 if v>117 else 0)
        target=artifacts/f"primary-{idx}.png"; prep.save(target)
        label=output('tesseract',str(target),'stdout','--psm','7')
        if re.search(r'\bDownload\s+now\b',label,re.I):
            hits.append((box,label))
    if len(hits)>1:
        raise AssertionError('Ambiguous native Download now controls; refusing to guess')
    return hits[0] if hits else None


def processes(package, expected_version, receipt, commit, run_id):
    assert receipt['commit'] == commit and str(receipt['runId']) == run_id, 'Wrong same-run Linux receipt'
    assert receipt['name'] == package.name == f'You-Want-Download-{expected_version}-linux-amd64.deb'
    assert package.stat().st_size == receipt['bytes'] and digest(package)==receipt['sha256'], 'Wrong DEB bytes'
    assert output('dpkg-query','-W','-f=${Version}','you-want-download') == expected_version, 'Wrong installed version'
    installed=Path(shutil.which('you-want-download')).resolve()
    with tempfile.TemporaryDirectory() as extract:
        run('dpkg-deb','-x',str(package),extract)
        assert digest(Path(extract)/'usr/bin/you-want-download')==digest(installed), 'Installed executable differs from candidate DEB'
    return installed


PAYLOAD=bytes(range(256))*4096
EXPECTED=sha256(PAYLOAD).hexdigest()


def test_design(installed, design, out):
    out.mkdir(parents=True,exist_ok=False)
    reference=out/'reference.bin'; reference.write_bytes(PAYLOAD)
    receipt={'design':design,'expected_sha256':EXPECTED,'expected_bytes':len(PAYLOAD),'status':'failed','requests':[]}
    requests=receipt['requests']
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            with (out/'http.log').open('a') as f: f.write((fmt%args)+'\n')
        def answer(self, body):
            if self.path!='/audit-direct.bin':
                self.send_error(404); requests.append({'method':self.command,'path':self.path,'status':404,'body_bytes':0}); return
            self.send_response(200)
            self.send_header('Content-Type','application/octet-stream')
            self.send_header('Content-Length',str(len(PAYLOAD)))
            self.end_headers(); count=0
            if body:
                self.wfile.write(PAYLOAD); self.wfile.flush(); count=len(PAYLOAD)
            requests.append({'method':self.command,'path':self.path,'status':200,'body_bytes':count})
        def do_GET(self): self.answer(True)
        def do_HEAD(self): self.answer(False)
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True); thread.start()
    url=f'http://127.0.0.1:{server.server_port}/audit-direct.bin'
    with tempfile.TemporaryDirectory(prefix='ywd-linux-candidate-') as tmp:
        home=Path(tmp); downloads=home/'Downloads'; downloads.mkdir()
        config=home/'.config/YouWantDownload'; config.mkdir(parents=True)
        (config/'interface-design').write_text(design+'\n')
        env=dict(os.environ, HOME=tmp, XDG_CONFIG_HOME=str(home/'.config'), XDG_DATA_HOME=str(home/'.local/share'), XDG_CACHE_HOME=str(home/'.cache'))
        with (out/'app.log').open('w') as log:
            app=sp.Popen([str(installed)],env=env,stdout=log,stderr=sp.STDOUT,start_new_session=True)
            try:
                def find_window():
                    assert app.poll() is None, 'Candidate exited before desktop opened'
                    p=sp.run(['xdotool','search','--onlyvisible','--name','^You Want Download$'],text=True,stdout=sp.PIPE,stderr=sp.DEVNULL)
                    return p.stdout.splitlines()[0] if p.returncode==0 and p.stdout.strip() else None
                win=eventually(find_window,45,'Candidate desktop window did not appear')
                run('xdotool','windowactivate','--sync',win); time.sleep(3)
                run('xdotool','key','ctrl+n'); time.sleep(1)
                run('xdotool','type','--clearmodifiers',url)
                before=out/'linux-before-confirm.png'
                def find_button():
                    screenshot(before)
                    return recognize_start(before,out)
                box,label=eventually(find_button,20,'Visible Download now primary caption not confirmed; review evidence before classifying product issue')
                review=output('tesseract',str(before),'stdout')
                (out/'review.txt').write_text(review)
                assert re.search(r'audit-direct',review,re.I), 'Expected reviewed fixture URL not visible'
                assert (config/'interface-design').read_text().strip()==design and app.poll() is None, 'Requested design/desktop not retained'
                assert not requests, f'Network activity occurred before explicit confirmation: {requests}'
                receipt['primary_label']=label; receipt['primary_bounds']=box; receipt['network_before_confirm']=len(requests)
                receipt['screen_dimensions']=Image.open(before).size
                x0,y0,x1,y1=box
                run('xdotool','mousemove',str((x0+x1)//2),str((y0+y1)//2),'click','1')
                def row_text(image):
                    # Fixed 1440x900 Xvfb, both designs. Exclude the desktop and
                    # raise text contrast before OCR. Preserve original images.
                    crop=out/'readback.png'
                    run('convert',str(image),'-crop','920x400+280+190','-resize','300%','-colorspace','Gray','-negate','-threshold','65%',str(crop))
                    return output('tesseract',str(crop),'stdout','--psm','6')
                transition=out/'linux-transition.png'
                screenshot(transition)
                transitional_text=row_text(transition)
                (out/'transition.txt').write_text(transitional_text)
                pending=bool(re.search('Waiting for confirmation|Adding',transitional_text,re.I))
                receipt['pending_observed']=pending
                assert not (pending and re.search('No downloads yet',transitional_text,re.I)), 'Contradictory pending and empty state'
                result=downloads/'audit-direct.bin'
                def completed_file(): return result.is_file() and result.stat().st_size==len(PAYLOAD) and digest(result)==EXPECTED
                eventually(completed_file,45,'Confirmed native download did not produce expected 1 MiB bytes')
                state=config/'downloads.json'
                def durable_completed():
                    try:
                        data=json.loads(state.read_text())
                        items=data.get('items') or []
                        return items if len(items)==1 and items[0].get('status')=='completed' else None
                    except (FileNotFoundError,json.JSONDecodeError): return None
                items=eventually(durable_completed,15,'Expected a single durable completed history record')
                def final_only():
                    files=[p.relative_to(downloads).as_posix() for p in downloads.rglob('*') if p.is_file()]
                    return files if files==['audit-direct.bin'] else None
                files=eventually(final_only,5,'Unexpected residual downloaded/temporary files in tested folder')
                assert requests==[{'method':'GET','path':'/audit-direct.bin','status':200,'body_bytes':len(PAYLOAD)}], f'Unexpected transfer traffic: {requests}'
                receipt.update(actual_sha256=digest(result),actual_bytes=result.stat().st_size,files=files,history_completed=len(items),status='pass')
                def settled():
                    after=out/'linux-after-download.png'
                    screenshot(after)
                    visible=row_text(after)
                    (out/'settled.txt').write_text(visible)
                    return re.search('audit.direct',visible,re.I) and not re.search('Waiting for confirmation|No downloads yet|Adding…',visible,re.I)
                eventually(settled,20,'Completed file did not replace the pending or empty state')
                receipt['settled_row']=True
            finally:
                if app.poll() is None:
                    os.killpg(app.pid,signal.SIGTERM)
                    try: app.wait(timeout=5)
                    except sp.TimeoutExpired:
                        os.killpg(app.pid,signal.SIGKILL); app.wait()
                server.shutdown(); server.server_close(); thread.join(timeout=3)
                (out/'run-notes.json').write_text(json.dumps(receipt,indent=2)+'\n')
    return receipt


def main():
    p=argparse.ArgumentParser(); p.add_argument('--package',type=Path); p.add_argument('--version'); p.add_argument('--commit'); p.add_argument('--run'); p.add_argument('--out',required=True,type=Path); p.add_argument('--locator-fixture',type=Path)
    args=p.parse_args(); args.out=args.out.resolve(); args.out.mkdir(parents=True,exist_ok=True)
    if args.locator_fixture:
        result=recognize_start(args.locator_fixture,args.out); assert result, 'Known baseline start button not recognized'; print(result); return
    package=args.package.resolve(); data=json.loads((package.parent/'ywd-linux-receipt.json').read_text())
    installed=processes(package,args.version,data,args.commit,args.run)
    print('Exact installed executable SHA-256:',digest(installed))
    (args.out/'candidate-receipt.json').write_text(json.dumps({'package':data,'installed_sha256':digest(installed)},indent=2)+'\n')
    with (args.out/'window-manager.log').open('w') as log:
        wm=sp.Popen(['openbox'],stdout=log,stderr=sp.STDOUT)
        try:
            time.sleep(1)
            for design in ('original','v2'): test_design(installed,design,args.out/design)
        finally:
            if wm.poll() is None: wm.terminate(); wm.wait(timeout=5)
    print('PASS: exact installed Linux package, both designs, one GET and exact 1 MiB each, no residual file')

if __name__=='__main__': main()
