"""Verifies the actual Windows shell property sheet, not a web preview."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

from PIL import ImageGrab
from pywinauto import Desktop, mouse
from pywinauto.keyboard import send_keys
from windows_design_v2_qa import pick, wait
from windows_portable_capture import NativeManifest, record_region


def run(exe, out, mode, manifest=None):
    with tempfile.TemporaryDirectory(prefix='ywd-file-props-',ignore_cleanup_errors=True) as tmp:
        home=Path(tmp)
        cfg=home/'Roaming'/'YouWantDownload'
        cfg.mkdir(parents=True)
        dst=home/'Downloads'
        dst.mkdir()
        (cfg/'startup-choice-v1').write_text('dismissed\n')
        if mode=='v2':
            (cfg/'interface-design').write_text('v2\n')
        records=[]
        actual='Verification sample - گزارش.txt'
        for name,status,exists in [(actual,'completed',True),('Unavailable file.txt','completed',False),('Pending file.txt','paused',False)]:
            p=dst/name
            if exists:
                p.write_bytes(b'local control data\n')
            records.append(dict(id=f'windows-properties-{len(records)+1}',fileName=name,directory=str(dst),
                                target=str(p),status=status,total=19,downloaded=19 if status=='completed' else 0,
                                url='https://example.test/fixture-'+str(len(records)+1),createdAt='2026-01-02T10:00:00Z'))
        records[0]['sha256']=sha256((dst/actual).read_bytes()).hexdigest()
        (cfg/'downloads.json').write_text(json.dumps(dict(items=records,settings=dict(concurrency=2,segments=1,downloadDirectory=str(dst)))),encoding='utf-8')
        env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(home/'Local'),USERPROFILE=str(home),
                 WEBVIEW2_USER_DATA_FOLDER=str(home/'WebView2'))
        proc=subprocess.Popen([str(exe)],cwd=home,env=env)
        desktop=Desktop(backend='uia')
        def win(title,pid=None,timeout=30):
            return wait(lambda:next((w for w in desktop.windows(title=title) if w.is_visible() and (pid is None or w.element_info.process_id==pid)),None),title+' window did not appear',timeout)
        def screenshot(w,name):
            w.set_focus()
            time.sleep(.2)
            r=w.rectangle()
            path=out/(mode+'-'+name+'.png')
            ImageGrab.grab((r.left,r.top,r.right,r.bottom),all_screens=True).save(path)
            if manifest:manifest.add_window(path,w,name,'Windows system' if name=='windows-properties' else 'classic','en')
        try:
            w=win('You Want Download',proc.pid)
            def row(name):
                return pick(w,'Select '+name,('DataItem',),True,20)
            def properties(name):
                row(name).click_input(coords=(110,max(4,row(name).rectangle().height()//2)))
                send_keys('%{ENTER}')
                win('You Want Download - Download properties',timeout=15)
                dialog=win('You Want Download - Download properties',timeout=15)
                pick(dialog,name,('Text','Edit'),True,12)
                return dialog
            for name in ['Pending file.txt','Unavailable file.txt']:
                pwin=properties(name)
                time.sleep(.45)
                assert not any(b.is_visible() and b.window_text()=='Windows Properties…' for b in pwin.descendants(control_type='Button')),name+' incorrectly offered shell properties'
                screenshot(pwin,'unavailable-'+name.split()[0].lower())
                pick(pwin,'Close',('Button',),False,10).click_input()
                wait(lambda:not any(win.is_visible() for win in desktop.windows(title='You Want Download - Download properties')),'Transfer Properties did not close normally',8)
            advanced_proof={'status':'not-applicable' if mode!='v2' else 'not-run'}
            def completed_properties():
                done=row(actual)
                done.click_input(button='right',coords=(110,max(4,done.rectangle().height()//2)))
                menu_label='Download properties…' if mode=='v2' else 'Properties…'
                menu=pick(w,menu_label,('MenuItem','Button'),False,10)
                screenshot(w,'file-context-menu')
                menu.click_input()
                pwin=win('You Want Download - Download properties',timeout=15)
                pick(pwin,actual,('Text','Edit'),True,12)
                btn=pick(pwin,'Windows Properties…',('Button',),False,12)
                pick(pwin,'Date added',('Text',),False,10)
                screenshot(pwin,'transfer-properties')
                if mode=='v2':
                    # Advanced is below the fold in the native 640×620
                    # companion. Scroll its body, not the fixed action footer.
                    rect=pwin.rectangle()
                    at=(rect.left+rect.width()//2,rect.top+rect.height()*2//3)
                    try:
                        mouse.scroll(coords=at,wheel_dist=-9)
                        time.sleep(.4)
                        advanced=pick(pwin,'Advanced',('Button','Group','Text','Custom','Hyperlink'),False,7)
                        advanced.click_input()
                        mouse.scroll(coords=at,wheel_dist=-6)
                        time.sleep(.4)
                        pick(pwin,'Configured default connections',('Text','Group','DataItem'),False,7)
                        screenshot(pwin,'transfer-properties-advanced')
                        advanced_proof['status']='pass'
                    except AssertionError as error:
                        advanced_proof.update(status='failure',reason=str(error))
                        screenshot(pwin,'diagnostic-properties-bottom')
                else:
                    pick(pwin,'Configured default connections',('Text',),False,10)
                # Refetch after scrolling; the fixed footer must remain clickable.
                pick(pwin,'Windows Properties…',('Button',),False,8).click_input()
                def shell():
                    for x in desktop.windows():
                        if not x.is_visible() or ('Verification sample' not in x.window_text()) or 'Properties' not in x.window_text():
                            continue
                        if x.class_name()=='#32770':return x
                real=wait(shell,'No real Windows file Properties dialog',20)
                pick(real,'General',('TabItem',),False,10)
                pick(real,'Cancel',('Button',),False,10)
                screenshot(real,'windows-properties')
                pick(real,'Cancel',('Button',),False,10).click_input()
                wait(lambda:shell() is None,'Native sheet did not close',8)
                assert (dst/actual).read_bytes()==b'local control data\n','Opening Properties changed the file'
            video=out/'motion-properties-context.mp4'
            if mode=='v2' and manifest:
                rect=w.rectangle()
                with record_region(video,(rect.left,rect.top,rect.width(),rect.height()),minimum_seconds=1.3):
                    completed_properties()
            else:completed_properties()
            (out/(mode+'.json')).write_text(json.dumps(dict(mode=mode,childClass='#32770',file=actual,completedAvailable=True,pausedUnavailable=True,missingUnavailable=True,fileUnchanged=True,propertiesFromContextMenu=True,advanced=advanced_proof,recording=video.name if mode=='v2' and video.is_file() else None),ensure_ascii=False),encoding="utf-8")
        finally:
            subprocess.run(['taskkill','/pid',str(proc.pid),'/t','/f'],capture_output=True,check=False)


if __name__=='__main__':
    if os.name!='nt' or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted':
        raise RuntimeError('Run only on disposable hosted Windows CI')
    p=argparse.ArgumentParser()
    p.add_argument('exe',type=lambda val:Path(val).resolve(strict=True))
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    manifest=NativeManifest(a.out/'CAPTURE-MANIFEST.json',a.exe) if a.exe.with_name('COMMIT.txt').exists() else None
    for mode in ('original','v2'):
        run(a.exe,a.out,mode,manifest)
