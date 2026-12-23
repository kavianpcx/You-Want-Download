"""Non-distributable playlist fixture build; genuine packaged Wails UI and engine.
Only the resolver metadata and sentinel-host byte transport are deterministic.
No Wails bridge calls, injected browser state, fake history, or provider contact.
"""
import argparse
from contextlib import contextmanager
import ctypes
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
from urllib.request import ProxyHandler, build_opener
import win32api
from pywinauto import Desktop, mouse
from playwright.sync_api import sync_playwright,expect
from windows_design_v2_qa import screen_mode, wait
from windows_next_wikimedia_qa import seed
from windows_next_mediajobs_qa import read_shared_json,actual_tool,run_tool
from windows_portable_capture import NativeManifest,require_expected_receipt,record_region,write_json,WebViewObserver

MP4_HASH='433e5c3f2768486a03462de7bfc5454a87725f32a13c6da2f9a296e1b3722aae'
WEBM_HASH='5f7450fa8560a249bec83307b6946808f6dc15fdb6ca41f0917e367c00166445'
HOST='https://www.youtube.com/'
def video(n):return HOST+f'watch?v=YWDQA{n:06}'
def playlist(n):return HOST+f'playlist?list=YWDQAPL{n:06}'
def watch_playlist(n=2,size=10):return video(n)+f'&list=YWDQAPL{size:06}'

class ActualPackagedApp:
    """Connect to the actual hosted native WebView solely for DOM readback,
    ordinary pointer, keyboard, text editing, and geometry. No mocked JS APIs."""
    def __init__(self, exe,profile,cfg,db,download,log):
        self.exe,self.profile,self.cfg,self.db,self.download,self.log=exe,profile,cfg,db,download,log
        self.proc=None
    def connect(self,pw):
        self.observer=WebViewObserver()
        env=dict(os.environ,APPDATA=str(self.cfg.parent),LOCALAPPDATA=str(self.profile/'Local'),USERPROFILE=str(self.profile),WEBVIEW2_USER_DATA_FOLDER=str(self.profile/'WebView2'),YWD_PLAYLIST_QA='deterministic-v1',YWD_PLAYLIST_QA_LOG=str(self.log),**self.observer.env())
        for key in ('HTTP_PROXY','HTTPS_PROXY','ALL_PROXY','http_proxy','https_proxy','all_proxy'):env.pop(key,None)
        self.proc=subprocess.Popen([str(self.exe)],cwd=self.profile,env=env,creationflags=subprocess.CREATE_NO_WINDOW,stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
        self.w=wait(lambda:next((w for w in Desktop(backend='uia').windows(title='You Want Download') if w.is_visible() and w.element_info.process_id==self.proc.pid),None),'Native fixture package window absent',35)
        user32=ctypes.windll.user32
        if user32.GetSystemMetrics(0)>=1440 and user32.GetSystemMetrics(1)>=900:
            assert user32.SetWindowPos(ctypes.c_void_p(self.w.handle),0,4,4,1440,900,0x04)
        self.w.set_focus()
        direct=build_opener(ProxyHandler({}))
        def endpoint():
            with direct.open(self.observer.endpoint+'/json/version',timeout=1) as r:return json.load(r)['webSocketDebuggerUrl']
        url=wait(endpoint,'Actual native WebView CDP endpoint unavailable',25)
        self.browser=pw.chromium.connect_over_cdp(url,timeout=10000)
        self.page=wait(lambda:next((p for c in self.browser.contexts for p in c.pages if p.locator('#download-list').count()),None),'Native renderer unavailable',20)
        expect(self.page.get_by_role('button',name='All downloads',exact=False).first).to_be_visible(timeout=30000)
        self.page.set_default_timeout(12000)
        return self.page
    def close(self):
        if self.proc is not None and self.proc.poll() is None:self.proc.terminate();self.proc.wait(timeout=15)
        if hasattr(self,'browser'):
            try:self.browser.close()
            except Exception:pass
    def payloads(self):
        return [r for r in self.log.read_text().splitlines() if r.startswith(('HEAD\t','GET\t'))] if self.log.exists() else []
    def no_jobs(self):
        assert read_shared_json(self.db)['items']==[]
        assert not list(self.download.iterdir())
        assert not self.payloads(),self.payloads()
    def shot(self,name,evidence,manifest,shell):
        self.w.set_focus()
        r=self.w.rectangle();mouse.move(coords=(max(0,r.left-3),max(0,r.top-3)));time.sleep(.12)
        p=evidence/(name+'.png');im=self.w.capture_as_image().convert('RGB');assert im.getbbox() and not all(a==b for a,b in im.getextrema()),'Blank native capture'
        im.save(p);manifest.add_window(p,self.w,shell+' controlled fixture '+name,'classic','en')

def open_links(page,raw):
    dialog=page.locator('#add-dialog')
    if dialog.is_visible():page.keyboard.press('Escape');expect(dialog).not_to_be_visible()
    page.keyboard.press('Control+n')
    if not dialog.is_visible():page.get_by_role('button',name='Add URL',exact=False).first.click()
    field=page.locator('#add-url');expect(field).to_be_visible()
    field.fill(raw);expect(field).to_have_value(raw)
    action=page.locator('#paste-start')
    expect(action).to_have_text(re.compile('Configure selected media|Review selected media|Review files and media'),timeout=20000);expect(action).to_be_enabled(timeout=20000);action.click()
    expect(page.locator('dialog[open]')).to_have_count(1)
    return dialog

def clear(page,panel):
    control=panel.get_by_role('button',name='Clear all selections')
    if control.is_enabled():control.click()
    expect(panel.get_by_role('status')).to_contain_text('0 selected')

def select_row(panel,n):
    row=panel.locator('.next-batch-row').filter(has_text=f'QA track {n:04}')
    expect(row).to_have_count(1)
    return row

def toggle(panel,n,checked=True):
    box=select_row(panel,n).get_by_role('checkbox')
    if box.is_checked()!=checked:box.click()
    expect(box).to_be_checked(checked=checked)

def wait_batch(page,n):
    panel=page.locator('#next-media-batch')
    expect(panel).to_be_visible(timeout=30000)
    expect(panel.locator('.next-batch-row')).to_have_count(min(n,25),timeout=20000)
    expect(panel.locator('.next-batch-row').first.get_by_role('checkbox')).to_be_enabled(timeout=30000)
    return panel

def close_review(page,app):
    page.keyboard.press('Escape');expect(page.locator('#add-dialog')).not_to_be_visible()
    app.no_jobs()

def common_routes(page,app,shot):
    # Ordinary direct file input must stay in the normal Add URL workflow.
    page.keyboard.press('Control+n')
    direct=page.locator('#add-url');expect(direct).to_be_visible()
    direct.fill('https://ywd-playlist-fixture.invalid/ordinary.zip')
    expect(page.locator('#paste-rows')).to_contain_text('ordinary.zip')
    expect(page.locator('#next-inline-media-region')).to_have_count(0)
    expect(page.locator('#next-inline-mixed-region')).to_have_count(0)
    shot('00-ordinary-direct-no-media-options')
    close_review(page,app)
    open_links(page,video(1))
    expect(page.locator('#next-media-results')).to_contain_text('QA track 0001')
    expect(page.locator('#next-media-download')).to_be_enabled()
    expect(page.locator('#next-media-collection')).to_have_count(0)
    shot('01-single-video')
    close_review(page,app)
    open_links(page,video(1)+'\n'+video(2))
    panel=wait_batch(page,2)
    expect(panel.locator('.next-batch-row')).to_contain_text(['QA track 0001','QA track 0002'])
    shot('02-two-independent')
    close_review(page,app)
    open_links(page,watch_playlist())
    expect(page.locator('#next-media-results')).to_contain_text('This video')
    expect(page.locator('#next-media-collection')).to_be_visible()
    expect(page.locator('#next-media-download')).to_be_enabled()
    expect(page.locator('#next-media-batch')).not_to_be_visible()
    shot('03-watch-ambiguous-single-default')
    app.no_jobs()
    page.locator('#next-media-collection').click()
    panel=wait_batch(page,10)
    expect(select_row(panel,3).get_by_role('checkbox')).to_be_disabled()
    shot('04-explicit-playlist-review')
    close_review(page,app)

def large_routes(page,app,shot):
    for count in (100,1000):
        open_links(page,playlist(count))
        rows=page.locator('#next-media-items li.next-playlist-row')
        expect(rows).to_have_count(25,timeout=30000)
        summary=page.locator('#next-media-items-summary')
        expect(page.locator('#next-media-enumeration-summary')).to_contain_text(f'{count:,} inspected')
        expect(rows.nth(3).get_by_role('checkbox')).to_be_disabled()
        first=rows.first.locator('.next-playlist-identity')
        first.focus();page.keyboard.press('Space');expect(summary).to_contain_text('1 selected')
        page.keyboard.press('End')
        expect(rows.last).to_have_attribute('data-ordinal',str(count))
        assert rows.count()==25
        expect(rows.nth(23)).to_contain_text('Repeated link')
        expect(rows.nth(23).get_by_role('checkbox')).to_be_disabled()
        expect(rows.last.locator('.next-playlist-identity')).to_be_focused()
        page.keyboard.press('Shift+Space')
        expect(summary).to_contain_text(f'{count-2:,} selected')
        assert page.locator('#next-media-results img').count()<=25
        shot(f'05-{count}-keyboard-end-range')
        page.locator('#next-media-items-clear').click()
        page.keyboard.press('Home') if page.locator('.next-playlist-identity:focus').count() else None
        page.locator('#next-media-items-search').fill('QA track 0002')
        expect(rows).to_have_count(1)
        rows.first.get_by_role('checkbox').check()
        page.locator('#next-media-items-search').fill(f'QA track {count:04}')
        expect(rows).to_have_count(1);expect(summary).to_contain_text('1 off this page')
        # Open the shared per-item review for a different item without losing
        # the previous checked item, then Back restores the list/filter.
        rows.first.get_by_label('Item actions').click()
        rows.first.get_by_role('button',name='Review this item').click()
        panel=wait_batch(page,1)
        expect(panel.locator('.next-batch-row')).to_contain_text(f'QA track {count:04}')
        shot(f'06-{count}-item-inspector')
        page.locator('#next-mixed-back').click()
        expect(page.locator('#next-media-items-search')).to_have_value(f'QA track {count:04}')
        expect(summary).to_contain_text('1 off this page')
        page.locator('#next-media-items-search').fill('QA track 0002')
        expect(rows.first.get_by_role('checkbox')).to_be_checked()
        close_review(page,app)

def two_selected(page,app,shot,cancel):
    open_links(page,playlist(10))
    panel=wait_batch(page,10)
    expect(select_row(panel,3).get_by_role('checkbox')).to_be_disabled()
    clear(page,panel);toggle(panel,2);toggle(panel,7)
    # Row click focuses inspector independently from its checkbox.
    select_row(panel,7).locator('strong').click()
    expect(select_row(panel,7).get_by_role('checkbox')).to_be_checked()
    chip=panel.locator('.next-batch-format-chips button[data-format-id=qa-webm]')
    expect(chip).to_be_visible();chip.click()
    expect(chip).to_have_attribute('aria-pressed','true')
    filterbox=panel.get_by_role('textbox',name='Filter media batch results')
    filterbox.fill('QA track 0007')
    expect(panel.locator('.next-batch-row')).to_have_count(1)
    expect(panel.get_by_role('status')).to_contain_text('1 hidden')
    shot('07-hidden-selection-'+('cancel' if cancel else 'confirm'))
    filterbox.fill('')
    failed=select_row(panel,3)
    retry=failed.get_by_role('button',name=re.compile('Retry'))
    if not retry.is_visible():
        failed.locator('strong').click()
        retry=panel.locator('.next-batch-inspector').get_by_role('button',name=re.compile('Retry')).first
    expect(retry).to_be_visible();retry.click()
    expect(select_row(panel,3).get_by_role('checkbox')).to_be_enabled(timeout=30000)
    expect(select_row(panel,3).get_by_role('checkbox')).not_to_be_checked()
    expect(select_row(panel,2).get_by_role('checkbox')).to_be_checked()
    expect(select_row(panel,7).get_by_role('checkbox')).to_be_checked()
    expect(panel.get_by_role('status')).to_contain_text('2 selected')
    expect(select_row(panel,2)).to_contain_text('QA track 0002.mp4')
    expect(select_row(panel,7)).to_contain_text('QA track 0007.webm')
    app.no_jobs()
    shot('08-retry-preserved-overrides-'+('cancel' if cancel else 'confirm'))
    confirm=panel.get_by_role('button',name='Download 2 now',exact=True)
    expect(confirm).to_be_enabled()
    timing=panel.locator('.next-media-timing')
    timing.locator('summary').click()
    expect(timing.get_by_role('button',name='Add to list')).to_be_disabled()
    expect(timing.get_by_role('button',name='Add to queue')).to_be_disabled()
    expect(timing).to_contain_text('Manual start supports direct files and verified publisher originals only.')
    timing.locator('summary').click()
    if cancel:
        close_review(page,app);return
    confirm.click()
    # Intentionally do not invoke any confirmation bridge or fake receipts.
    # A robust second keyboard activation may occur only while confirmation
    # is still mounted; the product must prevent duplicate admission.
    if confirm.is_visible() and confirm.is_enabled():page.keyboard.press('Enter')
    expect(panel.get_by_role('status')).to_contain_text('2 downloads accepted',timeout=30000)
    receipts=panel.locator('#next-media-batch-receipts p').all_text_contents()
    assert len(receipts)==2 and 'QA track 0002' in receipts[0] and 'QA track 0007' in receipts[1],receipts
    shot('09-real-acceptance')
    return receipts

def verify_outputs(app,ffprobe):
    def completed():
        data=read_shared_json(app.db)['items']
        assert len(data)<=2,data
        if any(j['status']=='failed' for j in data):raise AssertionError(str(data))
        return data if len(data)==2 and all(j['status']=='completed' for j in data) else None
    data=wait(completed,'Actual packaged fixture output did not complete',40)
    expected={2:('QA track 0002.mp4',MP4_HASH,['h264','aac']),7:('QA track 0007.webm',WEBM_HASH,['vp9','opus'])}
    result=[]
    assert sorted(j['mediaGroupIndex'] for j in data)==[2,7]
    assert len({j['mediaGroupId'] for j in data})==1
    for j in sorted(data,key=lambda j:j['mediaGroupIndex']):
        index=j['mediaGroupIndex'];name,digest,codecs=expected[index]
        p=Path(j['target']);assert p.parent.resolve()==app.download.resolve() and p.name==name and p.is_file()
        assert sha256(p.read_bytes()).hexdigest()==digest and j.get('publicMedia') and j['mediaGroupTotal']==2
        assert j['url']==f'https://ywd-playlist-fixture.invalid/track/{index:06}.'+p.suffix.lstrip('.')
        probe=json.loads(run_tool(ffprobe,'-v','error','-show_entries','stream=codec_name,codec_type:format=duration','-of','json','-i',str(p)))
        assert [x['codec_name'] for x in probe['streams']]==codecs and float(probe['format']['duration'])>0,probe
        result.append(dict(job_id=j['id'],source_position=index,target=name,bytes=p.stat().st_size,sha256=digest,probe=probe))
    assert {p.name for p in app.download.iterdir() if p.is_file()}=={v[0] for v in expected.values()}
    payloads=app.payloads()
    assert payloads and {s.split('\t')[1] for s in payloads}=={f'https://ywd-playlist-fixture.invalid/track/000002.mp4',f'https://ywd-playlist-fixture.invalid/track/000007.webm'}
    return result

def run(exe,out):
    if os.name!='nt' or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted':raise RuntimeError('Disposable hosted Windows required')
    commit,sha=require_expected_receipt(exe,(None,None));out.mkdir(parents=True,exist_ok=True)
    build_info=subprocess.check_output(['go','version','-m',str(exe)],text=True)
    assert 'ywd_playlist_qa' in build_info,'Ordinary package cannot run a deterministic provider fixture test'
    (out/'fixture-build-info.txt').write_text(build_info)
    report={'source_commit':commit,'fixture_portable_sha256':sha,'build_tag':'ywd_playlist_qa','fixture_only':True,'live_youtube_verified':False,'method':'Actual native Wails WebView pointer/keyboard and Go engine with deterministic metadata and exact-host in-memory synthetic HTTP payloads; not a public binary or live provider claim.', 'cases':{}}
    user32=ctypes.windll.user32;prior=screen_mode(prefer_large=True)
    taskbar=user32.FindWindowW('Shell_TrayWnd',None);hide=bool(taskbar and user32.IsWindowVisible(taskbar))
    if hide:user32.ShowWindow(taskbar,0)
    ffprobe,_=actual_tool('ffprobe')
    try:
        with tempfile.TemporaryDirectory(prefix='ywd-p8-playlist-',ignore_cleanup_errors=True) as outer, sync_playwright() as pw:
            for shell in ('original','v2'):
                evidence=out/shell;evidence.mkdir();manifest=NativeManifest(evidence/'CAPTURE-MANIFEST.json',exe,'Non-distributable playlist-fixture TAGGED build; actual native window and admission, no live YouTube.')
                profile=Path(outer)/shell;profile.mkdir();cfg,db,download=seed(profile,shell)
                log=evidence/'provider-events.tsv';app=ActualPackagedApp(exe,profile,cfg,db,download,log.resolve())
                case=report['cases'].setdefault(shell,{'status':'started'})
                try:
                    page=app.connect(pw)
                    shot=lambda name:app.shot(name,evidence,manifest,shell)
                    common_routes(page,app,shot)
                    large_routes(page,app,shot)
                    r=app.w.rectangle();movie=evidence/'actual-10-item-cancel-and-confirm.mp4'
                    with record_region(movie,(r.left,r.top,r.width(),r.height())):
                        two_selected(page,app,shot,True)
                        admission_order=two_selected(page,app,shot,False)
                        receipt=verify_outputs(app,ffprobe)
                    assert movie.exists() and movie.stat().st_size>=4096
                    app.close()
                    page=app.connect(pw)
                    actual=verify_outputs(app,ffprobe)
                    assert actual==receipt,'Restart altered IDs, positions or final files'
                    shot('10-restart-completed')
                    case.update(status='pass',routes=['single video','two independent','watch plus explicit playlist','playlist only 10/100/1000'],selected_source_order=[2,7],acceptance_receipt_order=admission_order,outputs=receipt,exact_job_count=2,zero_preconfirmation_payloads=True,retry_without_reselection=True,restart_preserved=True)
                except Exception as exc:
                    case.update(status='failed',error=str(exc))
                    try:app.shot('failure-visible-state',evidence,manifest,shell)
                    except Exception:pass
                    raise
                finally:
                    app.close();manifest.flush();write_json(out/'run-notes.json',report)
    finally:
        if hide:user32.ShowWindow(taskbar,5)
        if prior:win32api.ChangeDisplaySettings(prior,0)
        write_json(out/'run-notes.json',report)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('exe',type=Path);p.add_argument('--out',required=True,type=Path);a=p.parse_args()
    run(a.exe.resolve(strict=True),a.out.resolve())
