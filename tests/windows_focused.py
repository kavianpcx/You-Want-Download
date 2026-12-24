"""One disposable Windows desktop. No renderer injection or released binary."""
from pathlib import Path
import ctypes,hashlib,json,os,subprocess,tempfile,time,traceback
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from threading import Thread
from contextlib import contextmanager
from pywinauto import Desktop
from pywinauto.keyboard import send_keys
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
    if kind=='queue':
        cfg,_=install_fixture(tmp)
        (cfg/'interface-design').write_text(mode+'\n')
        db=cfg/'downloads.json'
    else:
        cfg,db,dest=seed(tmp,mode)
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
        pick(w,'All downloads',prefix=True,timeout=25);w.set_focus();resize(1220,750)
        if kind=='queue':
            pick(w,'Queues').click_input();time.sleep(.6);shot('overview')
            pick(w,'Open queue: '+QUEUE,prefix=True).click_input();shot('files')
            resize(800,560)
            pick(w,'Schedule',('TabItem','Button')).click_input();shot('compact')
            resize(1220,750)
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
            focus_native(w,'Add URL');send_keys('{ENTER}');focus_native(w,'Links',('Edit',))
            case={};paste_media_link(w,db,dest,case);open_inline_media_review(w,db,dest,case)
            shot('review')
            expand=element_visible(w,'All formats',('Button',))
            if expand:expand.click_input()
            original=wait(lambda:element_visible(w,'Keep original file',('RadioButton',),True),'Original not offered',18)
            original.set_focus();send_keys('{SPACE}');time.sleep(.5)
            assert original.iface_selection_item.CurrentIsSelected
            shot('original')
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
    for kind in ['queue','speed','media']:
        for mode in ['v2','original']:
            key=mode+'-'+kind
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
                srv.sent=0
                try:run(mode,kind,Path(tmp),srv);report[key]='pass'
                except Exception:report[key]=traceback.format_exc();traceback.print_exc()
                (out/'results.json').write_text(json.dumps(report,indent=2))
assert list(report.values()).count('pass')==6
