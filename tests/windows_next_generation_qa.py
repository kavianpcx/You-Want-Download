"""Exact clean Windows candidate: real native UIA next-generation intake and settings.

Uses isolated held download records, a direct public example URI classified without
network I/O, and Spotify recognition without metadata credentials or any stream. It
never asserts real remote service extraction support or genuine media payload integrity.
"""
import argparse
import ctypes
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
from pywinauto import Desktop,mouse
from pywinauto.keyboard import send_keys
import win32api
from windows_design_v2_qa import click, clipboard, pick, screen_mode, wait
from windows_portable_capture import NativeManifest,require_expected_receipt,write_json
from windows_premium_compact_queue import install_fixture


def run(exe,out):
    if os.name!='nt' or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted':
        raise RuntimeError('Exact-package UIA QA requires disposable hosted Windows')
    commit,sha=require_expected_receipt(exe,(None,None))
    out.mkdir(parents=True,exist_ok=True)
    report={'source_commit':commit,'portable_sha256':sha,'cases':{},'limitations':['Only actual Win32/UIA/Png captures and measured display DPI. No remote media download attempted or claimed.','Spotify scenario is recognized metadata-only without credentials; no protected audio.']}
    user32=ctypes.windll.user32;desk=Desktop(backend='uia');prior=screen_mode(prefer_large=True)
    taskbar=user32.FindWindowW('Shell_TrayWnd',None);hide=bool(taskbar and user32.IsWindowVisible(taskbar))
    if hide:user32.ShowWindow(taskbar,0)
    try:
        for interface in ('original','v2'):
            evidence=out/interface;evidence.mkdir(exist_ok=True)
            manifest=NativeManifest(evidence/'CAPTURE-MANIFEST.json',exe,'Exact uninstrumented V0.6.0 Windows portable: real native UIA; isolated fixture')
            with tempfile.TemporaryDirectory(prefix='ywd-next-native-',ignore_cleanup_errors=True) as scratch:
                profile=Path(scratch);cfg,names=install_fixture(profile)
                (cfg/'interface-design').write_text(interface+'\n',encoding='ascii')
                db=cfg/'downloads.json';initial=json.loads(db.read_text())
                env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(profile/'Local'),USERPROFILE=str(profile),WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'))
                proc=None
                def launch():
                    nonlocal proc
                    proc=subprocess.Popen([str(exe)],cwd=profile,env=env,creationflags=subprocess.CREATE_NO_WINDOW,stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
                    return wait(lambda:next((candidate for candidate in desk.windows(title='You Want Download') if candidate.is_visible() and candidate.element_info.process_id==proc.pid),None),'Native app window absent',35)
                def stop():
                    nonlocal proc
                    if proc is not None and proc.poll() is None:
                        proc.terminate();proc.wait(timeout=10)
                try:
                    w=launch()
                    pick(w,'All downloads',('Button',),True,25)
                    def nav(label): click(w,label,('Button',),True,8)
                    def shot(name):
                        w.set_focus();r=w.rectangle();mouse.move(coords=(max(0,r.left-3),max(0,r.top-3)));time.sleep(.20)
                        path=evidence/(name+'.png');im=w.capture_as_image().convert('RGB')
                        assert im.getbbox() and not all(a==b for a,b in im.getextrema()),'Blank capture'
                        im.save(path);manifest.add_window(path,w,interface+' '+name,'classic','en');manifest.flush()
                    def resize(width,height):
                        if width>user32.GetSystemMetrics(0) or height>user32.GetSystemMetrics(1):
                            raise AssertionError('Native desktop does not contain requested frame')
                        assert user32.SetWindowPos(ctypes.c_void_p(w.handle),0,4,4,width,height,0x04)
                        time.sleep(.25)
                    def enter(label,value,kinds=('Edit',)):
                        control=pick(w,label,kinds,False,8);control.click_input();clipboard(w,value);send_keys('^a^v',pause=.08)
                    case=report['cases'].setdefault(interface,{})
                    resize(1440,900);nav('Media');pick(w,'Media URL',('Edit',),False,8);shot('media-empty-1440x900')
                    # Classification-only direct link on a controlled reserved domain.
                    enter('Media URL','https://files.example/ordinary.zip');click(w,'Inspect link',('Button',),False,8)
                    pick(w,'Open Add URL',('Button',),False,12);shot('direct-link-preserves-add-url');case['direct_classification']='pass'
                    # Metadata-only Spotify branch does not open its source or request protected streams.
                    enter('Media URL','https://open.spotify.com/track/fixture');click(w,'Inspect link',('Button',),False,8)
                    pick(w,'Open in Spotify',('Button',),False,12)
                    assert not any(c.window_text()=='Download media' and c.is_visible() and c.is_enabled() for c in w.descendants()),'Spotify incorrectly offers protected media download'
                    shot('spotify-metadata-only');case['spotify_no_download']='pass'
                    # Native collection create, persist, delete only metadata.
                    nav('Collections');click(w,'New collection',('Button',),False,8)
                    enter('Name','Fixture documents');click(w,'Save collection',('Button',),False,8)
                    pick(w,'Fixture documents',('Text','Heading','Header'),False,8);shot('created-collection');case['collection_create']='pass'
                    # Change traffic mode through the actual status selector and verify its persisted state later.
                    traffic=pick(w,'Traffic mode',('ComboBox','Button'),False,8);traffic.click_input();send_keys('{HOME}{DOWN}{DOWN}{ENTER}',pause=.12) # Balanced → Maximum → Background
                    wait(lambda:json.loads(db.read_text()).get('trafficMode')=='background','Traffic mode was not persisted',8)
                    case['traffic_mode_persistence']='pass';shot('background-mode-collections')
                    resize(800,560);shot('collections-compact-800x560');nav('Media');pick(w,'Media URL',('Edit',),False,8);shot('media-compact-800x560');case['compact']='pass'
                    # Genuine native mini window: global command, real HWND,
                    # measured DPI, topmost extended style, and restoration.
                    resize(1440,900);normal=w.rectangle();normal_size=(normal.width(),normal.height())
                    send_keys('^k',pause=.15)
                    enter('Search commands or paste link' if interface=='original' else 'Search or paste a link','Mini Mode',('Edit','ComboBox'))
                    send_keys('{ENTER}',pause=.1)
                    pick(w,'Restore main window',('Button',),False,12)
                    def mini_size():
                        rr=w.rectangle();dpi=user32.GetDpiForWindow(w.handle)
                        logical=(rr.width()*96/dpi,rr.height()*96/dpi) if dpi else (rr.width(),rr.height())
                        return (rr,dpi,logical) if 300<=logical[0]<=430 and 190<=logical[1]<=300 else None
                    rr,dpi,logical=wait(mini_size,'Mini Mode did not shrink the real native HWND',8)
                    case['mini_window']={'dpi':dpi,'logical_size':logical,'native_size':(rr.width(),rr.height())}
                    click(w,'Always on top',('Button',),False,8)
                    wait(lambda:bool(user32.GetWindowLongW(w.handle,-20)&8),'Always-on-top Win32 flag not set',6)
                    shot('mini-window-pinned');click(w,'Restore main window',('Button',),False,8)
                    wait(lambda:abs(w.rectangle().width()-normal_size[0])<=4 and abs(w.rectangle().height()-normal_size[1])<=4,'Native main geometry not restored',8)
                    assert not (user32.GetWindowLongW(w.handle,-20)&8),'Main window remained always on top'
                    case['mini_restore']='pass'
                    # Restart actual package and check collection & traffic configuration survives.
                    stop();w=launch();nav('Collections');pick(w,'Fixture documents',('Text','Heading','Header'),False,12)
                    wait(lambda:json.loads(db.read_text()).get('trafficMode')=='background','Traffic mode reset on app restart',8)
                    # Only the exact created manual card has this title; locate its action,
                    # not a generic Delete control that could target another collection.
                    title=pick(w,'Fixture documents',('Text','Heading','Header'),False,8);card=title.parent()
                    for _ in range(4):
                        candidates=[c for c in card.descendants(control_type='Button') if c.is_visible() and c.window_text()=='Delete']
                        if len(candidates)==1:break
                        card=card.parent()
                    assert len(candidates)==1,'Created collection Delete action not uniquely scoped'
                    candidates[0].click_input();click(w,'Delete collection',('Button',),False,8)
                    wait(lambda:not any(c.window_text()=='Fixture documents' and c.is_visible() for c in w.descendants()),'Deleted collection still present',8)
                    after=json.loads(db.read_text());assert {i['id'] for i in after['items']}=={i['id'] for i in initial['items']}
                    assert all(i['queueHeld'] for i in after['items']),'Mode or collection action unintentionally released held downloads'
                    case['restart_nondestructive_delete']='pass';shot('deleted-collection')
                finally:stop();manifest.flush();write_json(out/'run-notes.json',report)
    finally:
        if hide:user32.ShowWindow(taskbar,5)
        if prior:win32api.ChangeDisplaySettings(prior,0)
        write_json(out/'run-notes.json',report)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('exe',type=Path);parser.add_argument('--out',required=True,type=Path);args=parser.parse_args();run(args.exe.resolve(strict=True),args.out.resolve())
