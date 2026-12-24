"""One disposable Windows desktop. No renderer injection or released binary."""
from pathlib import Path
import ctypes,hashlib,json,os,subprocess,tempfile,time,traceback
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from threading import Thread
from contextlib import contextmanager
from pywinauto import Desktop,mouse
from pywinauto.keyboard import send_keys
from windows_next_mediajobs_qa import actual_tool
from windows_next_wikimedia_qa import PAGE,clipboard,native_control
from windows_design_v2_qa import pick,wait,screen_mode
from windows_next_wikimedia_qa import seed,focus_native,paste_media_link,open_inline_media_review,element_visible
from windows_premium_compact_queue import install_fixture,QUEUE
from windows_queue_clock_controls import find_clock,clock_value

assert os.getenv('RUNNER_ENVIRONMENT')=='github-hosted'
exe=Path('build/bin/You-Want-Download.exe').resolve(strict=True)
out=Path('evidence');out.mkdir()
report=dict(commit=os.environ['GITHUB_SHA'],sha256=hashlib.sha256(exe.read_bytes()).hexdigest())
ctypes.windll.user32.SetProcessDPIAware()
screen_mode(prefer_large=True)
size=32*1024*1024
class File(BaseHTTPRequestHandler):
    def do_HEAD(self):
        self.send_response(200);self.send_header('Content-Length',str(size));self.end_headers()
    def do_GET(self):
        self.do_HEAD()
        for i in range(512):
            try:self.wfile.write(bytes(65536))
            except OSError:return
            self.server.sent+=65536
            time.sleep(.016+(i//50%3)*.02)

def run(mode,kind,tmp,srv):
    key=mode+'-'+kind
    import windows_next_wikimedia_qa as wiki
    wiki.PAGE=PAGE
    if kind=='wide':
        import urllib.request
        for filename in ['Big_Buck_Bunny_4K.webm','Big_Buck_Bunny.webm','Elephants_Dream.ogv']:
            url='https://commons.wikimedia.org/wiki/File:'+filename
            try:
                with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'YouWantDownload/0.6.2 (public Commons media UI QA)'}),timeout=7) as response:
                    html=response.read(2500000).decode(errors='replace')
                if 'creativecommons.org/licenses/by/' in html and ('Blender Foundation' in html or 'Orange Open Movie' in html):
                    wiki.PAGE=url;report['wide-source']=url;break
            except OSError:continue
        if wiki.PAGE==PAGE:
            report['wide-source']='No additional licensed page verified'
            return

    fa=kind.endswith('-fa')
    kind=kind.split('-')[0]
    if kind=='queue':
        cfg,_=install_fixture(tmp)
        (cfg/'interface-design').write_text(mode+'\n')
        db=cfg/'downloads.json'
    else:
        cfg,db,dest=seed(tmp,mode)
        if not fa:
            ledger=cfg/'media-jobs';ledger.mkdir()
            (ledger/'tools.json').write_text(json.dumps(dict(version=1,ffmpeg=actual_tool('ffmpeg')[1],ffprobe=actual_tool('ffprobe')[1])))
        if kind=='speed':
            state=json.loads(db.read_text())
            state['items']=[dict(id='live',fileName='sample.bin',url=f'http://127.0.0.1:{srv.server_port}/sample.bin',
                directory=str(dest),target=str(dest/'sample.bin'),status='queued',total=size,downloaded=0,createdAt='2025-01-01T00:00:00Z')]
            db.write_text(json.dumps(state))
    env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(tmp/'Local'),USERPROFILE=str(tmp),WEBVIEW2_USER_DATA_FOLDER=str(tmp/'WebView2'))
    proc=subprocess.Popen([str(exe)],cwd=tmp,env=env)
    def shot(label):
        time.sleep(.5)
        im=w.capture_as_image().convert('RGB')
        assert any(a!=b for a,b in im.getextrema())
        im.save(out/(key+'-'+label+'.png'))
    def resize(x,y):
        assert ctypes.windll.user32.SetWindowPos(ctypes.c_void_p(w.handle),0,0,0,x,y,4)
        time.sleep(.6)
    try:
        desk=Desktop(backend='uia')
        w=wait(lambda:next((c for c in desk.windows(title='You Want Download') if c.is_visible() and c.element_info.process_id==proc.pid),None),'No window',35)
        pick(w,'All downloads',prefix=True,timeout=25);w.set_focus();resize(1440,900)
        if fa:
            pick(w,'Settings',prefix=True).click_input()
            if mode=='v2':
                pick(w,'General',('TabItem','Button'),True).click_input()
                pick(w,'App language',('ComboBox',),True).click_input()
                pick(w,'فارسی',('ListItem','Text'),True).click_input()
            else:
                pick(w,'Appearance',('TabItem','Button'),True).click_input()
                native_control(w,'فارسی',('RadioButton',),15).click_input()
                pick(w,'ذخیرهٔ تنظیمات').click_input()
            time.sleep(1)
            pick(w,'همهٔ دانلودها',prefix=True).click_input()
            time.sleep(.7)
        if kind=='queue':
            pick(w,'صف‌ها' if fa else 'Queues').click_input();time.sleep(.6);shot('overview')
            pick(w,('باز کردن صف: ' if fa else 'Open queue: ')+QUEUE,prefix=True).click_input();shot('files')
            resize(800,560)
            pick(w,'تنظیمات' if fa else 'Settings',('TabItem',)).click_input();shot('compact')
            send_keys('{ESC}');time.sleep(.5);shot('compact-files')
            if fa:return
            resize(1440,900)
            def edit(kind,text):
                field=wait(lambda:find_clock(w,kind),'clock',8)
                field.set_focus();send_keys('^a'+text,pause=.08)
                wait(lambda:clock_value(find_clock(w,kind))==text,'time mismatch',8)
            def toggle():
                pick(w,'Stop downloads at',('CheckBox',)).set_focus();send_keys('{SPACE}');time.sleep(.5)
            def save(end):
                pick(w,'Save schedule').set_focus();send_keys('{ENTER}')
                def persisted():
                    q=json.loads(db.read_text())['queues'][0]['weeklySchedule']
                    return q['localTime']=='22:07' and q.get('endLocalTime','')==end
                wait(persisted,'schedule mismatch',10)
            edit('start','22:07');toggle();shot('unlimited');save('')
            toggle();edit('stop','06:04');shot('overnight');save('06:04')
        elif kind=='speed':
            wait(lambda:srv.sent>0,'loopback did not start',14);a=srv.sent;time.sleep(7)
            assert srv.sent>a;shot('active');resize(800,560);shot('compact')
        else:
            focus_native(w,'افزودن لینک' if fa else 'Add URL');send_keys('{ENTER}')
            if fa:
                time.sleep(1)
                rect=w.rectangle()
                def point(x,y):
                    mouse.click(coords=(rect.left+int(rect.width()*x),rect.top+int(rect.height()*y)))
                point(.50,.505)
                time.sleep(.3)
                if mode=='original':
                    send_keys(PAGE,with_spaces=True,vk_packet=True,pause=.028)
                else:
                    clipboard(w,PAGE)
                    time.sleep(.2)
                    send_keys('^v',pause=.15)
                time.sleep(1.5);shot('paste')
                def editor():
                    return next((c for c in w.descendants(control_type='Edit') if c.is_visible() and c.rectangle().height()>40),None)
                edit=editor()
                if edit and edit.iface_value.CurrentValue=='':
                    point(.50,.505)
                    send_keys(PAGE,with_spaces=True,vk_packet=True,pause=.035)
                    time.sleep(1.5);shot('typed')
                action=element_visible(w,'تنظیم رسانهٔ انتخاب‌شده',('Button',))
                if action and action.is_enabled():action.click_input()
                elif editor():
                    point(.37,.615)
            else:
                focus_native(w,'Links',('Edit',))
                case={};paste_media_link(w,db,dest,case);open_inline_media_review(w,db,dest,case)
            time.sleep(4);shot('review')
            # The truthful one-format state deliberately omits the dropdown.
            # The real review must have an enabled primary action, not an empty editor.
            primary=wait(lambda:element_visible(w,'دانلود اکنون' if fa else 'Download now',('Button',)),'Media review primary action',20)
            assert primary.is_enabled(), 'Media review was not ready'
            texts=[c.window_text() for c in w.descendants() if c.is_visible()]
            combo=next((c for c in w.descendants(control_type='ComboBox') if c.is_visible() and c.rectangle().width()>150),None)
            if combo is None:
                assert any('WEBM' in value.upper() or 'OGV' in value.upper() for value in texts), 'Single-format summary missing'
            shot('verified')
            if kind=='wide':
                report['wide-controls']=[c.window_text() for c in w.descendants(control_type='RadioButton') if c.is_visible()]
                return
            if not fa:
                for name in ['Audio only','Video only']:
                    radio=native_control(w,name,('RadioButton','Button'),12)
                    radio.click_input();time.sleep(.8)
                    if name=='Audio only':
                        picker=next((c for c in w.descendants(control_type='ComboBox') if c.is_visible() and c.rectangle().width()>150),None)
                        if picker:
                            picker.set_focus();send_keys('{HOME}')
                            for i in range(12):
                                time.sleep(.18)
                                if any('FLAC' in c.window_text().upper() for c in w.descendants() if c.is_visible()):break
                                send_keys('{DOWN}')
                    shot(name.split()[0])
            resize(800,560);shot('compact')
            assert not json.loads(db.read_text())['items']
    except Exception:
        if 'w' in locals():shot('failure')
        raise
    finally:
        proc.terminate();proc.wait(timeout=8);time.sleep(1)

@contextmanager
def fixture_server():
    class Server(ThreadingHTTPServer):
        daemon_threads=False
    with Server(('127.0.0.1',0),File) as server:
        worker=Thread(target=server.serve_forever)
        worker.start()
        try:
            yield server
        finally:
            server.shutdown()
            worker.join()

with fixture_server() as srv:
    for kind in ['media-fa','media','wide']:
        for mode in (['v2','original'] if kind in ('media-fa','media') else ['v2']):
            key=mode+'-'+kind
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
                srv.sent=0
                try:run(mode,kind,Path(tmp),srv);report[key]='skipped' if kind=='wide' and report.get('wide-source','').startswith('No ') else 'pass'
                except Exception:report[key]=traceback.format_exc();traceback.print_exc()
                (out/'results.json').write_text(json.dumps(report,indent=2))
assert all(report[k]=='pass' for k in ('v2-media-fa','original-media-fa','v2-media','original-media'))
