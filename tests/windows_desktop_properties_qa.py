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
import win32clipboard
from pywinauto.keyboard import send_keys
from windows_design_v2_qa import pick, wait


def run(exe, out, mode):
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
        records[0]['queueId']='qa-media'
        queues=[dict(id='qa-media',name='QA media گزارش',concurrency=1)]
        (cfg/'downloads.json').write_text(json.dumps(dict(items=records,queues=queues,settings=dict(concurrency=2,segments=1,downloadDirectory=str(dst)))),encoding='utf-8')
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
            ImageGrab.grab((r.left,r.top,r.right,r.bottom),all_screens=True).save(out/(mode+'-'+name+'.png'))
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
            pwin=properties(actual)
            pick(pwin,'Windows Properties…',('Button',),False,12)
            pick(pwin,'Date added',('Text',),False,10)
            pick(pwin,'.TXT',('Text',),True,10)
            pick(pwin,'QA media گزارش',('Text',),True,10)
            pick(pwin,'Configured default connections',('Text',),False,10)
            screenshot(pwin,'transfer-properties')
            pick(pwin,'Windows Properties…',('Button',),False,12).click_input()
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
            pwin.set_focus()
            exact=False
            elements=[]
            disclosure_error=''
            try:
                r=pwin.rectangle()
                # Scroll the actual field area rather than clicking a UIA target
                # that may be geometrically underneath the sticky action footer.
                mouse.scroll(coords=(r.right-35,r.bottom-120),wheel_dist=-10)
                details=pick(pwin,'File path and checksum',('Button','Text','Group'),False,10)
                details.set_focus()
                send_keys('{SPACE}')
                mouse.scroll(coords=(r.right-35,r.bottom-120),wheel_dist=-10)
                screenshot(pwin,'expected-checksum-disclosure')
                expected=records[0]['sha256']
                def probe():
                    results=[]
                    for control in pwin.descendants():
                        label=control.window_text()
                        if label:results.append([control.element_info.control_type,label])
                    return results
                elements=probe()
                exact=any(expected in label for _,label in elements)
                if not exact:
                    # The accessibility tree can split long inline text. A real
                    # native clipboard copy from the rendered document verifies
                    # the exact value without relying on one UIA label.
                    win32clipboard.OpenClipboard(pwin.handle)
                    try:
                        win32clipboard.EmptyClipboard()
                        win32clipboard.SetClipboardText('ywd-properties-copy-pending',win32clipboard.CF_UNICODETEXT)
                    finally:win32clipboard.CloseClipboard()
                    send_keys('^a^c')
                    def copied():
                        win32clipboard.OpenClipboard(pwin.handle)
                        try:return win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)
                        finally:win32clipboard.CloseClipboard()
                    try:
                        text=wait(lambda: (v if (v:=copied())!='ywd-properties-copy-pending' else None),'Could not read the property document from clipboard',5)
                        exact=expected in ''.join(text.split())
                    except AssertionError:exact=False
            except Exception as e:
                disclosure_error=str(e)
            (out/(mode+'-checksum-accessibility.json')).write_text(json.dumps({'exact':exact,'elements':elements,'error':disclosure_error},ensure_ascii=False,indent=2),encoding='utf-8')
            (out/(mode+'.json')).write_text(json.dumps(dict(mode=mode,childClass='#32770',file=actual,completedAvailable=True,pausedUnavailable=True,missingUnavailable=True,fileUnchanged=True,checksumExact=exact),ensure_ascii=False))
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
    for mode in ('original','v2'):
        run(a.exe,a.out,mode)
