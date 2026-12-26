"""Exact installed DEB and authorized NASA speech via native Add URL."""
import argparse
import json
import os
import re
import subprocess as sp
import tempfile
import time
from pathlib import Path

from PIL import Image
from linux_v061_direct_confirmation import (
    blue_buttons, digest, eventually, output, processes, recognize_start, run, screenshot,
)

p = argparse.ArgumentParser()
for key in ('package', 'version', 'commit', 'run', 'out'):
    p.add_argument('--'+key, required=True)
args = p.parse_args()
package, out = Path(args.package), Path(args.out)
out.mkdir(parents=True, exist_ok=True)
receipt = json.loads((package.parent/'ywd-linux-receipt.json').read_text())
exe = processes(package, args.version, receipt, args.commit, args.run)
url = 'https://archive.org/details/Gemini4/712-AAB.mp3'
sha = '7fdcca8f293041c87e03dc8baf698ff851699b6024f90c1445a034230a027a91'
results = {'package':receipt,'status':'fail'}

with tempfile.TemporaryDirectory(prefix='ywd-archive-linux-') as temp:
    home = Path(temp)
    config = home/'.config/YouWantDownload'
    config.mkdir(parents=True)
    (config/'interface-design').write_text('v2\n')
    download = home/'Downloads'
    download.mkdir()
    (config/'downloads.json').write_text(json.dumps({'items':[],'queues':[], 'settings':{'downloadDirectory':str(download),'segments':1,'concurrency':2,'networkMode':'system','autoPaste':False}}))
    env = dict(os.environ,HOME=temp,XDG_CONFIG_HOME=str(home/'.config'),XDG_DATA_HOME=str(home/'.local/share'),XDG_CACHE_HOME=str(home/'.cache'))
    with (out/'app.log').open('w') as log:
        proc = sp.Popen([str(exe)],env=env,stdout=log,stderr=sp.STDOUT)
        try:
            def find_window():
                found = sp.run(['xdotool','search','--onlyvisible','--name','^You Want Download$'],capture_output=True,text=True)
                return found.stdout.strip().splitlines()[0] if found.returncode==0 and found.stdout.strip() else None
            win=eventually(find_window,35,'No native window')
            run('xdotool','windowactivate','--sync',win)
            time.sleep(3)
            run('xdotool','key','ctrl+n')
            time.sleep(1)
            run('xdotool','type','--clearmodifiers',url)
            def click_bounds(box):
                x0,y0,x1,y1=box
                run('xdotool','mousemove',str((x0+x1)//2),str((y0+y1)//2),'click','1')
            def inspect():
                path=out/'source-entry.png'
                screenshot(path)
                with Image.open(path) as view:
                    for box in blue_buttons(view):
                        crop=view.crop(box)
                        target=out/'source-control.png'
                        crop.resize((crop.width*4,crop.height*4)).save(target)
                        if re.search(r'Configure selected media',output('tesseract',str(target),'stdout','--psm','7'),re.I):
                            return box
                return None
            click_bounds(eventually(inspect,35,'Native media review action not identified'))
            before=out/'archive-before-confirm.png'
            def primary():
                screenshot(before)
                return recognize_start(before,out)
            box,label=eventually(primary,35,'Native Archive Download now unavailable')
            review=output('tesseract',str(before),'stdout')
            (out/'native-review.txt').write_text(review)
            assert re.search('712-AAB',review,re.I) and re.search('MP3',review,re.I),review
            assert not json.loads((config/'downloads.json').read_text())['items'] and not list(download.iterdir())
            click_bounds(box)
            def completed():
                try:
                    items=json.loads((config/'downloads.json').read_text())['items']
                except (OSError,json.JSONDecodeError):
                    return None
                assert len(items)<=1
                if items and items[0]['status']=='error':
                    raise AssertionError(items[0].get('error'))
                return items[0] if items and items[0]['status']=='completed' else None
            row=eventually(completed,100,'No durable completed Archive file')
            result=Path(row['target'])
            assert result.is_relative_to(download) and result.stat().st_size==24754680 and digest(result)==sha
            assert row['url']=='https://archive.org/download/Gemini4/712-AAB.mp3'
            assert [f for f in download.rglob('*') if f.is_file()]==[result]
            screenshot(out/'archive-linux-completed.png')
            results.update(status='pass',jobs=1,bytes=result.stat().st_size,sha256=sha,primary=label)
        finally:
            (out/'results.json').write_text(json.dumps(results,indent=2))
            proc.terminate()
            proc.wait(timeout=10)
