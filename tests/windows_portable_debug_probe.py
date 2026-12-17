"""Probe the exact clean binary's private WebView2 callback on a hosted Windows runner."""
import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time

import psutil
from windows_portable_capture import WebViewObserver, require_receipt, write_json

def main(exe, out):
    if os.name!='nt' or os.getenv('GITHUB_ACTIONS')!='true':
        raise RuntimeError('Disposable hosted Windows CI only')
    commit, digest = require_receipt(exe)
    observer = WebViewObserver()
    receipt={'commit':commit,'sha256':digest,'loopback_port':observer.port,'direct_http':True}
    out.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(prefix='ywd-cdp-probe-',ignore_cleanup_errors=True) as directory:
        root=Path(directory)
        cfg=root/'Roaming'/'YouWantDownload'
        cfg.mkdir(parents=True)
        (cfg/'interface-design').write_text('v2\n')
        (cfg/'startup-choice-v1').write_text('dismissed\n')
        (root/'Downloads').mkdir()
        env=dict(os.environ,APPDATA=str(cfg.parent),USERPROFILE=str(root),LOCALAPPDATA=str(root/'Local'),
                 WEBVIEW2_USER_DATA_FOLDER=str(root/'WebView2'),**observer.env())
        log=(out/'app.log').open('wb')
        proc=subprocess.Popen([str(exe)],cwd=root,env=env,stdout=log,stderr=subprocess.STDOUT)
        try:
            stop=time.monotonic()+26
            while time.monotonic()<stop:
                try:
                    with socket.create_connection(('127.0.0.1',observer.port),timeout=.5):pass
                    receipt['tcp']='connected'
                    receipt['observed']=observer.chrome()
                    receipt['webview']=observer.poll_version
                    break
                except Exception as error:
                    receipt['last_error']=str(error)
                    time.sleep(.15)
            receipt['processes']=[]
            try:
                for p in psutil.Process(proc.pid).children(recursive=True):
                    try:
                        a=p.cmdline()
                        receipt['processes'].append({'pid':p.pid,'name':p.name(),
                             'switch_present':f'--remote-debugging-port={observer.port}' in a,
                             'profile_override_present':any(str(root).lower() in x.lower() for x in a)})
                    except (psutil.NoSuchProcess,psutil.AccessDenied):
                        pass
            except (psutil.NoSuchProcess,psutil.AccessDenied):
                pass
            write_json(out/'probe.json',receipt)
            print(json.dumps(receipt),flush=True)
            assert receipt.get('observed',{}).get('width',0)>0,'No exact WebView2 client observation'
        finally:
            subprocess.run(['taskkill','/pid',str(proc.pid),'/t','/f'],capture_output=True,check=False)
            log.close()

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('exe',type=lambda x:Path(x).resolve(strict=True))
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    main(args.exe,args.out)
