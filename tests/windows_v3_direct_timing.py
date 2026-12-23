"""Actual packaged native direct-file now/list journey; isolated loopback fixtures.
No renderer injection. Native UIA action + persisted IDs + request and byte checks.
Does not substitute an ordinary direct file for delayed media/provider verification.
"""
import argparse, ctypes, json, os, stat, subprocess, tempfile, time
from pathlib import Path
from hashlib import sha256
import win32api
from pywinauto import Desktop, mouse
from pywinauto.keyboard import send_keys
from windows_design_v2_qa import clipboard, pick, screen_mode, wait
from windows_next_wikimedia_qa import seed, focus_native, element_visible
from windows_next_mediajobs_qa import read_shared_json
from windows_portable_capture import NativeManifest, require_expected_receipt, write_json
from windows_v061_mixed_review import running_fixture, PAYLOADS

def destination_inventory(destination):
    """Report top-level data and owned-cache children without following aliases."""
    def describe(path):
        info=path.lstat()
        reparse=bool(getattr(info,'st_file_attributes',0)&getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',0))
        kind='alias' if reparse or stat.S_ISLNK(info.st_mode) else 'directory' if stat.S_ISDIR(info.st_mode) else 'file' if stat.S_ISREG(info.st_mode) else 'other'
        return {'name':path.name,'kind':kind,**({'bytes':info.st_size} if kind=='file' else {})}
    inventory=[]
    for path in sorted(destination.iterdir(),key=lambda entry:entry.name):
        entry=describe(path)
        # Production retains its shared parent directory but removes each
        # completed job's owned child and all part/marker files. No symlink,
        # junction, extra file, or nested cache directory is accepted.
        if path.name=='.ywd-cache' and entry['kind']=='directory':
            entry['children']=[describe(child) for child in sorted(path.iterdir(),key=lambda child:child.name)]
        inventory.append(entry)
    return inventory

def clean_destination(inventory):
    expected={'archive.zip','tone.wav'}
    ordinary={entry['name'] for entry in inventory if entry['kind']=='file'}
    if ordinary!=expected:
        return False
    return all((entry['kind']=='file' and entry['name'] in expected) or
               (entry['name']=='.ywd-cache' and entry['kind']=='directory' and entry.get('children')==[])
               for entry in inventory)

def run(exe,out):
    if os.name!='nt' or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted':
        raise RuntimeError('Exact-package UIA QA requires disposable hosted Windows')
    commit,digest=require_expected_receipt(exe,(None,None))
    out.mkdir(parents=True,exist_ok=True)
    report={'source_commit':commit,'portable_sha256':digest,'cases':{},
            'limitations':['Real packaged native UIA and loopback direct-file fixture only. No live media or physical DPI claims.']}
    write_json(out/'run-notes.json',report)
    desk=Desktop(backend='uia')
    user32=ctypes.windll.user32
    prior=screen_mode(prefer_large=True)
    try:
        with tempfile.TemporaryDirectory(prefix='ywd-v3-direct-',ignore_cleanup_errors=True) as outer, running_fixture() as server:
            origin=f'http://127.0.0.1:{server.server_port}'
            for interface in ('original','v2'):
                with server.state_lock:server.events.clear()
                case=report['cases'].setdefault(interface,{'status':'started'})
                profile=Path(outer)/interface;profile.mkdir()
                cfg,db,destination=seed(profile,interface)
                env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(profile/'Local'),USERPROFILE=str(profile),WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'))
                evidence=out/interface;evidence.mkdir()
                manifest=NativeManifest(evidence/'CAPTURE-MANIFEST.json',exe,'Exact packaged v0.6.2 direct timing workflow')
                proc=None
                def launch():
                    nonlocal proc
                    proc=subprocess.Popen([str(exe)],cwd=profile,env=env,creationflags=subprocess.CREATE_NO_WINDOW,stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
                    w=wait(lambda:next((c for c in desk.windows(title='You Want Download') if c.is_visible() and c.element_info.process_id==proc.pid),None),'Native app window absent',35)
                    pick(w,'All downloads',('Button',),True,25)
                    return w
                def stop():
                    nonlocal proc
                    if proc is not None and proc.poll() is None:proc.terminate();proc.wait(timeout=10)
                def rows():return read_shared_json(db)['items']
                def shot(w,name):
                    w.set_focus();r=w.rectangle();mouse.move(coords=(max(0,r.left-3),max(0,r.top-3)));time.sleep(.12)
                    p=evidence/(name+'.png');im=w.capture_as_image().convert('RGB');assert not all(a==b for a,b in im.getextrema()),'Blank capture';im.save(p)
                    manifest.add_window(p,w,interface+' '+name,'classic','en');manifest.flush()
                def activate(w,label,kinds=('Button',)):
                    focus_native(w,label,kinds);send_keys('{ENTER}',pause=.12)
                def draft(w,url):
                    activate(w,'Add URL')
                    clipboard(w,url)
                    edit=focus_native(w,'Paste one or more links',('Edit',));send_keys('^v',pause=.12)
                    wait(lambda:element_visible(w,'Download now',('Button',)) or element_visible(w,'Add to list',('Button',)), 'No direct timing primary action',15)
                    # Explicit focused paste verification: input is present or
                    # the resolved review shows the actual fixture filename.
                    try:value=edit.iface_value.CurrentValue
                    except Exception:value=''
                    assert value==url or element_visible(w,url.rsplit('/',1)[1],('Text','DataItem','Group'),True),'URL did not reach actual review'
                def complete(path):
                    return wait(lambda:next((r for r in rows() if r.get('url')==origin+path and r.get('status')=='completed'),None),'Expected durable completed row missing',45)
                def bytecheck(row,path):
                    p=Path(row['target']);data=p.read_bytes()
                    assert p.parent.resolve()==destination.resolve() and data==PAYLOADS[path],'Output bytes/path differ from intended file'
                    return {'id':row['id'],'bytes':len(data),'sha256':sha256(data).hexdigest()}
                try:
                    w=launch()
                    draft(w,origin+'/tone.wav')
                    assert rows()==[] and not server.events and not list(destination.iterdir()),'Ordinary direct draft caused request or admission'
                    shot(w,'01-download-now-review')
                    activate(w,'Download now')
                    now=complete('/tone.wav');assert len(rows())==1,'Download now did not create exactly one row'
                    case['now']=bytecheck(now,'/tone.wav')
                    shot(w,'02-download-now-complete')
                    draft(w,origin+'/archive.zip')
                    activate(w,'Choose download timing')
                    activate(w,'Add to list',('MenuItem','RadioButton','Button'))
                    # Choosing the timing menu is not submission.
                    assert len(rows())==1 and not [e for e in server.events if e['path']=='/archive.zip']
                    shot(w,'03-held-review')
                    activate(w,'Add to list')
                    held=wait(lambda:next((r for r in rows() if r.get('url')==origin+'/archive.zip'),None),'Durable held row absent',20)
                    assert len(rows())==2 and held.get('queueHeld') and held.get('status')=='held',held
                    time.sleep(2)
                    assert not [e for e in server.events if e['path']=='/archive.zip'],'Held row unexpectedly requested payload'
                    shot(w,'04-held-native')
                    stop();w=launch();time.sleep(3)
                    reloaded=next(r for r in rows() if r['id']==held['id'])
                    assert len(rows())==2 and reloaded.get('queueHeld') and reloaded.get('status')=='held',reloaded
                    assert not [e for e in server.events if e['path']=='/archive.zip'],'Held row auto-started on restart'
                    shot(w,'05-held-after-restart')
                    activate(w,'Start archive.zip')
                    output=complete('/archive.zip')
                    assert len(rows())==2 and output['id']==held['id'],'Explicit Start created another record'
                    case['held']=bytecheck(output,'/archive.zip')
                    case['held_restart_zero_request']=True
                    case['requests']=[dict(e) for e in server.events]
                    try:case['destination_before_cleanup_wait']=destination_inventory(destination)
                    except OSError as exc:case['destination_before_cleanup_wait']={'scan_error':str(exc)}
                    def cleanup_drained():
                        inventory=destination_inventory(destination)
                        case['destination_after_cleanup_wait']=inventory
                        receipts=read_shared_json(db).get('temporaryCleanup',[])
                        case['pending_cleanup_receipts']=[entry.get('id') for entry in receipts]
                        # Completion is persisted before the asynchronous
                        # receipt-based cleanup worker runs. Its bounded lock
                        # retries total 5.25 seconds; allow scheduling margin.
                        return not receipts and clean_destination(inventory)
                    wait(cleanup_drained,'Unexpected output or temporary residue after cleanup deadline',15)
                    case['destination_cleanup_verified']=True
                    assert bytecheck(now,'/tone.wav')==case['now'] and bytecheck(output,'/archive.zip')==case['held'],'Cleanup changed output bytes'
                    shot(w,'06-explicit-start-completed')
                    case['status']='pass';write_json(out/'run-notes.json',report)
                except Exception as exc:
                    case.update(status='failed',error=str(exc));write_json(out/'run-notes.json',report)
                    try:shot(w,'failure')
                    except Exception:pass
                    raise
                finally:stop()
    finally:
        if prior:
            try:win32api.ChangeDisplaySettings(prior,0)
            except Exception:pass
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('exe',type=Path);p.add_argument('--out',required=True,type=Path);a=p.parse_args()
    run(a.exe.resolve(strict=True),a.out.resolve())
