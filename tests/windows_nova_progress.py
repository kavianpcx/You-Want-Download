"""Film real Nova downloads and sample the unmodified packaged WebView2 while stalled."""
import argparse
import ctypes
from ctypes import wintypes
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from threading import Event, Lock, Thread
import time

from pywinauto import Desktop
import win32api
from windows_design_v2_qa import screen_mode, wait
from windows_portable_capture import NativeManifest, WebViewObserver, record_region, require_expected_receipt, write_json

LIVE='nova-actual-active'
NAMES={LIVE:'Nova real transfer.bin', 'nova-paused':'Nova paused partial.bin',
       'nova-complete':'Nova completed.bin','nova-queued':'Nova not started.bin','nova-paused-empty':'Nova paused empty.bin'}
SIZE=8 * 1024 * 1024
AT_STALL=2 * 1024 * 1024
CHUNK=bytes(range(256))*256
DIGEST=sha256(CHUNK*(SIZE//len(CHUNK))).hexdigest()


class Fixture(BaseHTTPRequestHandler):
    def log_message(self,*_): pass
    def do_HEAD(self): self.respond(False)
    def do_GET(self): self.respond(True)
    def respond(self,write):
        if self.path!='/active.bin':
            self.send_error(404); return
        start, end = 0, SIZE-1
        segment = re.fullmatch(r'bytes=(\d+)-(\d*)',self.headers.get('Range',''))
        if segment:
            start=int(segment[1]); end=min(end,int(segment[2])) if segment[2] else end
            if start>end:
                self.send_error(416);return
        self.send_response(206 if segment else 200)
        self.send_header('Content-Length',str(end-start+1))
        self.send_header('Accept-Ranges','bytes')
        self.send_header('ETag','"nova-qa-stall-20261218"')
        if segment:self.send_header('Content-Range',f'bytes {start}-{end}/{SIZE}')
        self.end_headers()
        if write:
            with self.server.state_lock:
                self.server.request_spans.append([start,end])
            try:
                for offset in range(start,end+1,len(CHUNK)):
                    if offset>=AT_STALL and not self.server.release_body.is_set():
                        self.server.stalled.set()
                        if not self.server.release_body.wait(14):
                            raise TimeoutError('QA did not release stalled response in time')
                    data=CHUNK[:min(len(CHUNK),end-offset+1)]
                    self.wfile.write(data); self.wfile.flush()
                    with self.server.state_lock: self.server.sent += len(data)
                    if end>start:time.sleep(.054)
            except OSError:
                pass


TRACE_START=r"""(ids) => {
 const list=document.querySelector('#download-list');
 if(document.documentElement.dataset.interfaceDesign!=='v2')throw Error('Not V2');
 const idsByNode=new WeakMap();let nextID=0;
 const trace={frames:0, changes:[], last:'', activeReinsertions:0, keep:true};
 window.__novaQaTrace=trace;
 function id(el){
  if(!el)return null;
  if(!idsByNode.has(el))idsByNode.set(el,++nextID);
  return idsByNode.get(el);
 }
 const progress=(el)=>{
   if(!el)return false;
   const box=el.getBoundingClientRect(), computed=getComputedStyle(el);
   return !el.hidden&&el.getAttribute('aria-hidden')!=='true'&&
     computed.display!=='none'&&computed.visibility==='visible'&&
     parseFloat(computed.opacity)>0&&box.width>0&&box.height>0;
 };
 const mo=new MutationObserver(records=>{
  for(const record of records)for(const removed of record.removedNodes){
   if(removed.nodeType!==1)continue;
   if(removed.matches(`[data-id="${ids[0]}"],.bar-track`)&&
       (removed.dataset.id===ids[0]||record.target.closest?.(`[data-id="${ids[0]}"]`))||
       removed.querySelector(`[data-id="${ids[0]}"]`))trace.activeReinsertions++;
  }
 });
 mo.observe(list,{childList:true,subtree:true});
 function frame(){
  if(!trace.keep){mo.disconnect();return}
  trace.frames++;
  const rows=ids.map(key=>{
   const row=list.querySelector(`[data-id="${key}"]`),track=row?.querySelector('.bar-track');
   const r=row?.getBoundingClientRect(),s=row?.querySelector('.status-cell');
   return row&&track?{
    key,instance:id(track),status:row.dataset.transferState||s?.textContent.trim().toLowerCase(),
    speed:row.querySelector('.v2-row-stats small')?.textContent.trim(),
    mode:row.dataset.v2Progress||'none',visible:progress(track),
    width:track.firstElementChild?.style.width||'',
    percent:track.getAttribute('aria-valuenow'),
    top:Math.round(r.top*10)/10,height:Math.round(r.height*10)/10,
    selected:row.getAttribute('aria-selected'),
   }:null;
  });
  const fact={rows,scrollTop:list.scrollTop};
  const ser=JSON.stringify(fact);
  if(ser!==trace.last){trace.last=ser;trace.changes.push({...fact,t:performance.now(),frame:trace.frames});}
  requestAnimationFrame(frame);
 }
 requestAnimationFrame(frame);
}"""
OBSERVE="() => {const t=window.__novaQaTrace; return t && {frames:t.frames,activeReinsertions:t.activeReinsertions,changes:t.changes}}"


def run(exe,out):
    if os.name!='nt' or os.getenv('RUNNER_ENVIRONMENT')!='github-hosted':
        raise RuntimeError('Disposable hosted Windows CI only')
    if not shutil.which('ffmpeg'):
        raise RuntimeError('FFmpeg is required for continuous native evidence.')
    commit,digest=require_expected_receipt(exe,(None,None))
    out.mkdir(parents=True,exist_ok=True)
    manifest=NativeManifest(out/'CAPTURE-MANIFEST.json',exe,'native desktop pixels + read-only packaged WebView2 probe')
    orig=screen_mode()
    report={'commit':commit,'sha256':digest,'checks':{},'fixture_expected_sha256':DIGEST,
            'limit':'Windows hosted native desktop recording. CDP samples render state of the exact app; no application state or event injection.'}
    try:
        with tempfile.TemporaryDirectory(prefix='ywd-nova-progress-',ignore_cleanup_errors=True) as tmp, ThreadingHTTPServer(('127.0.0.1',0),Fixture) as server:
            server.release_body=Event();server.stalled=Event();server.state_lock=Lock()
            server.request_spans=[];server.sent=0
            Thread(target=server.serve_forever,daemon=True).start()
            profile=Path(tmp);config=profile/'Roaming'/'YouWantDownload'
            config.mkdir(parents=True)
            dest=profile/'Downloads';dest.mkdir()
            (config/'interface-design').write_text('v2\n')
            (config/'startup-choice-v1').write_text('dismissed\n')
            url=f'http://127.0.0.1:{server.server_port}/active.bin'
            phase=['queued','paused','completed','queued','paused']
            seeded=[]
            for index,(key,name) in enumerate(NAMES.items()):
                downloaded=SIZE if index==2 else AT_STALL if index==1 else 0
                seeded.append(dict(id=key,fileName=name,url=url if index==0 else f'{url}?unused={index}',
                    directory=str(dest),target=str(dest/name),status=phase[index],total=SIZE,downloaded=downloaded,
                    queueHeld=index==3, createdAt=f'2026-12-01T10:00:{59-index:02d}Z',
                    parts=[dict(start=0,end=SIZE-1)] if index==1 else [],
                    sha256=DIGEST if index==0 else ''))
                if index==1:
                    (dest/f'.ywd-{key}-0.part').write_bytes(CHUNK*(AT_STALL//len(CHUNK)))
                if index==2:
                    (dest/name).write_bytes(CHUNK*(SIZE//len(CHUNK)))
            # Force the actual list to window its rows; keep the mixed-state
            # fixtures near the first visible boundary and interact at a
            # non-zero scroll position.
            for index in range(34):
                name=f'Nova untouched history {index+1:02d}.bin'
                seeded.append(dict(id=f'nova-history-{index}',fileName=name,url=f'{url}?history={index}',
                    directory=str(dest),target=str(dest/name),status='paused',total=SIZE,downloaded=0,
                    createdAt='2026-12-01T09:00:00Z'))
            # The live row is paused until the real Play control is clicked;
            # begin both video and instrumentation before any payload arrives.
            seeded[0]['status']='paused'
            write_json(config/'downloads.json',dict(items=seeded,
                settings=dict(concurrency=1,segments=1,downloadDirectory=str(dest),autoPaste=False)))
            observer=WebViewObserver()
            env=dict(os.environ,APPDATA=str(config.parent),LOCALAPPDATA=str(profile/'Local'),
                     USERPROFILE=str(profile),WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'),**observer.env())
            with (out/'app.log').open('wb') as log:
                proc=subprocess.Popen([str(exe)],cwd=profile,env=env,stdout=log,stderr=subprocess.STDOUT)
            try:
                d=Desktop(backend='uia')
                wnd=wait(lambda:next((w for w in d.windows(title='You Want Download')
                   if w.is_visible() and w.element_info.process_id==proc.pid),None),'Native app window missing',35)
                work=wintypes.RECT();user32=ctypes.windll.user32
                if not user32.SystemParametersInfoW(0x0030,0,ctypes.byref(work),0):raise ctypes.WinError()
                width,height=min(1280,work.right-work.left-32),min(850,work.bottom-work.top-30)
                assert width>=850 and height>=650,(width,height)
                assert user32.SetWindowPos(ctypes.c_void_p(wnd.handle),0,work.left+12,work.top+10,width,height,0x14)
                wnd.set_focus()
                wait(lambda:observer.observe(lambda _,page:page.locator(
                    '#download-list [data-id="'+LIVE+'"]').count()==1),'Native fixture row absent',20)
                def scroll(_,p):
                    listing=p.locator('#download-list')
                    assert listing.locator('.download-list-spacer').count()>0, 'Fixture did not exercise the windowed list'
                    box=listing.bounding_box()
                    assert box
                    p.mouse.move(box['x']+box['width']/2,box['y']+100)
                    p.mouse.wheel(0,20)
                    p.wait_for_function("document.querySelector('#download-list').scrollTop > 0",timeout=3500)
                observer.observe(scroll)
                observer.observe(lambda _,p:p.evaluate(TRACE_START,list(NAMES)))
                def samples():
                    return observer.observe(lambda _,p:p.evaluate(OBSERVE))
                rn=wnd.rectangle()
                region=(rn.left,rn.top,rn.width(),rn.height())
                def screenshot(name):
                    img=out/(name+'.png');wnd.capture_as_image().save(img)
                    manifest.add_window(img,wnd,name,'classic','en')
                with record_region(out/'nova-native-progress.mp4',region,minimum_seconds=5):
                    def action(_,page):
                        row=page.locator('#download-list [data-id="'+LIVE+'"]')
                        # Both clicks go through real rendered controls.
                        paused=page.locator('#download-list [data-id="nova-paused"]')
                        paused.get_by_role('checkbox').click()
                        play=row.get_by_role('button',name=re.compile(r'^(Play|Resume|Download|Start)',re.I))
                        play.first.click()
                    observer.observe(action)
                    wait(server.stalled.is_set,'Server did not reach deliberate no-body window',10)
                    assert not server.release_body.is_set()
                    clock=time.monotonic();bytes_before=server.sent
                    wait(lambda:(data:=samples()) and data['changes'][-1]['rows'][0]['mode']=='active',
                         'No visible genuine active row while server stalled',6)
                    wait(lambda:(data:=samples()) and data['changes'][-1]['rows'][0]['speed']=='0 B/s',
                         'Actual transfer speed never reached 0 B/s during the held response',6)
                    screenshot('native-active-during-stall')
                    while time.monotonic()-clock<5:time.sleep(.1)
                    assert server.sent==bytes_before,'Server transmitted additional bytes during the stall'
                    stall_trace=samples()
                    assert stall_trace['changes'][-1]['rows'][0]['speed']=='0 B/s',stall_trace
                    server.release_body.set()
                    wait(lambda:server.sent>bytes_before+len(CHUNK),'Response did not truly resume',6)
                    screenshot('native-active-after-stall')
                    wait(lambda:(dest/NAMES[LIVE]).exists(),'Verified file missing after response resumed',17)
                    wait(lambda:(t:=samples()) and t['changes'][-1]['rows'][0]['mode']=='none',
                         'Completed row did not settle with track hidden',9)
                    screenshot('native-completed-track-hidden')
                assert (out/'nova-native-progress.mp4').stat().st_size>10000,'Native video missing or too small'
                assert sha256((dest/NAMES[LIVE]).read_bytes()).hexdigest()==DIGEST
                trace=samples(); changes=trace['changes']
                first=next(i for i,s in enumerate(changes) if s['rows'][0] and s['rows'][0]['mode']=='active')
                completion=next(i for i in range(first+1,len(changes)) if changes[i]['rows'][0] and changes[i]['rows'][0]['mode']=='none' and
                    'complete' in (changes[i]['rows'][0]['status'] or ''))
                active=[s['rows'][0] for s in changes[first:completion]]
                assert len(active)>=4, active
                assert all(row and row['mode']=='active' and row['visible'] for row in active),active
                assert len({row['instance'] for row in active})==1, active
                assert len({(row['top'],row['height']) for row in active})==1, active
                scroll_positions={s['scrollTop'] for s in changes[first:completion]}
                assert len(scroll_positions)==1 and min(scroll_positions)>0,scroll_positions
                widths=[float(row['width'].rstrip('%')) for row in active]
                assert widths==sorted(widths) and widths[-1]>widths[0],widths
                paused_widths=set()
                for state in changes[first:completion]:
                    paused,complete,queued,empty=state['rows'][1:]
                    assert paused and paused['mode']=='retained' and paused['visible'] and paused['selected']=='true',state
                    paused_widths.add(paused['width'])
                    assert all(row and not row['visible'] and row['mode']=='none' for row in (complete,queued,empty)),state
                assert len(paused_widths)==1, paused_widths
                assert stall_trace['frames']-changes[first]['frame']>=25,stall_trace
                report.update(checks=dict(continuous_native_video=True,active_track_stable=True,no_extra_inactive_tracks=True,
                    muted_paused_partial=True,stable_layout_and_selection=True,stable_nonzero_scroll=True,
                    native_stall_zero_speed=True,verified_download=True), trace=trace,
                    active_samples=len(active),stall_bytes=bytes_before,body_bytes=server.sent,
                    requests=server.request_spans,video_sha256=sha256((out/'nova-native-progress.mp4').read_bytes()).hexdigest())
            finally:
                server.release_body.set()
                if proc.poll() is None:subprocess.run(['taskkill','/pid',str(proc.pid),'/t','/f'],capture_output=True,check=False)
                server.shutdown()
    except Exception as e:
        report['error']=f'{type(e).__name__}: {e}'
        raise
    finally:
        write_json(out/'run-notes.json',report)
        if orig:win32api.ChangeDisplaySettings(orig,0)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('exe',type=lambda x:Path(x).resolve(strict=True))
    cli.add_argument('--out',required=True,type=lambda x:Path(x).resolve())
    args=cli.parse_args()
    run(args.exe,args.out)
