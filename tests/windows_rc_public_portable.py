"""Verify the exact public portable through its actual Windows UI (hosted runner only)."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

from pywinauto import Desktop
from comtypes import COMError

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--executable',type=Path,required=True)
p.add_argument('--checksum',required=True)
p.add_argument('--out',type=Path,required=True)
a=p.parse_args()
assert os.name=='nt' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted'
exe=a.executable.resolve(strict=True)
digest=hashlib.sha256(exe.read_bytes()).hexdigest()
assert digest==a.checksum
out=a.out.resolve()
out.mkdir(parents=True,exist_ok=True)
result=dict(public_version='0.5.37',sha256=digest,launch=False,clean_shutdown=False)
with tempfile.TemporaryDirectory(prefix='ywd-public-smoke-',ignore_cleanup_errors=True) as scratch:
    root=Path(scratch)
    cfg=root/'AppData'/'YouWantDownload'
    cfg.mkdir(parents=True)
    (cfg/'startup-choice-v1').write_text('dismissed\n',encoding='ascii')
    env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(root/'Local'),USERPROFILE=str(root),WEBVIEW2_USER_DATA_FOLDER=str(root/'WebView2'))
    with (out/'native-startup.log').open('wb') as log:
        proc=subprocess.Popen([str(exe)],cwd=root,env=env,stdout=log,stderr=subprocess.STDOUT)
        desktop=Desktop(backend='uia')
        try:
            deadline=time.monotonic()+70
            labels=[]
            while time.monotonic()<deadline:
                if proc.poll() is not None:raise AssertionError(f'Portable exited early ({proc.returncode})')
                try:
                    win=next((x for x in desktop.windows(title='You Want Download') if x.is_visible() and x.element_info.process_id==proc.pid),None)
                    if win is not None:
                        controls=[x for x in win.descendants(control_type='Button') if x.is_visible()]
                        labels=[x.window_text() for x in controls]
                        if 'Add URL' in labels and 'Close app window' in labels:
                            result['launch']=True
                            break
                except (COMError,KeyError):pass
                time.sleep(.15)
            else:raise AssertionError(f'Actual usable Original window not observed; button names: {labels}')
            win.set_focus()
            next(x for x in controls if x.window_text()=='Close app window').click_input()
            proc.wait(timeout=20)
            assert proc.returncode==0
            result['clean_shutdown']=True
        finally:
            if proc.poll() is None:
                subprocess.run(['taskkill','/pid',str(proc.pid),'/t','/f'],capture_output=True,check=False)
            (out/'receipt.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print('PASS: publicly downloaded Windows portable, usable Original UI, clean shutdown.')
