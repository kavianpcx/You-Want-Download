"""One disposable Windows desktop. No renderer injection or released binary."""
from pathlib import Path
import ctypes,hashlib,json,os,subprocess,tempfile,time,traceback
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from threading import Thread,Event
from PIL import ImageGrab
from contextlib import contextmanager
from pywinauto import Desktop
from pywinauto.keyboard import send_keys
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
size=96*1024*1024
class File(BaseHTTPRequestHandler):
    def do_HEAD(self):
        self.send_response(200);self.send_header('Content-Length',str(size));self.end_headers()
    def do_GET(self):
        self.do_HEAD()
        for i in range(1536):
            try:self.wfile.write(bytes(65536))
            except OSError:return
            self.server.sent+=65536
            time.sleep(.016+(i//50%3)*.02)

def run(mode,kind,tmp,srv):
    key=mode+'-'+kind
    fa=kind.endswith('-fa')
    kind=kind.split('-')[0]
    if kind in ('queue','rules'):
        cfg,_=install_fixture(tmp)
        (cfg/'interface-design').write_text(mode+'\n')
        db=cfg/'downloads.json'
        rules=cfg/'collections.json'
        rules.write_text(json.dumps(dict(version=1,collections=[],smartRules=[dict(id='rule-test',name='Fixture archive',enabled=False,match=dict(extensions=['zip']),action=dict(category='Archive'))])))
        data=json.loads(db.read_text())
        for i,j in enumerate(data['items']):
            j['url']=f'http://127.0.0.1:{srv.server_port}/fixture-{i}.bin'
            j['total']=size
        data['queues'] += [dict(id=f'demo-{i}',name=f'Archive {i:02}',concurrency=1) for i in range(1,13)]
        db.write_text(json.dumps(data))
    else:
        cfg,db,dest=seed(tmp,mode)
        if kind=='speed':
            state=json.loads(db.read_text())
            state['items']=[dict(id='live',fileName='sample.bin',url=f'http://127.0.0.1:{srv.server_port}/sample.bin',
                directory=str(dest),target=str(dest/'sample.bin'),status='queued',total=size,downloaded=0,createdAt='2025-01-01T00:00:00Z')]
            state['queues']=[dict(id=f'demo-{i}',name=f'Archive {i:02}',concurrency=1) for i in range(1,9)]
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
    @contextmanager
    def record(label):
        done=Event()
        def frames():
            i=0
            while not done.is_set() and i<50:
                image=ImageGrab.grab((0,0,1440,900))
                image.resize((960,600)).save(out/(key+'-'+label+'-%03d.jpg'%i),quality=77)
                i+=1
                done.wait(.2)
        t=Thread(target=frames);t.start()
        try:yield
        finally:done.set();t.join()
    try:
        desk=Desktop(backend='uia')
        w=wait(lambda:next((c for c in desk.windows(title='You Want Download') if c.is_visible() and c.element_info.process_id==proc.pid),None),'No window',35)
        pick(w,'All downloads',prefix=True,timeout=25);w.set_focus();resize(1440,900)
        (out/'dpi.txt').write_text(str(ctypes.windll.user32.GetDpiForWindow(ctypes.c_void_p(w.handle))))
        if fa:
            pick(w,'Settings',prefix=True).click_input()
            if mode=='v2':
                pick(w,'General',('TabItem','Button'),True).click_input()
                with record('popup'):
                    pick(w,'App language',('ComboBox',),True).click_input();shot('popup')
                    send_keys('{DOWN}{ESC}');time.sleep(.4)
                pick(w,'App language',('ComboBox',),True).click_input()
                pick(w,'فارسی',('ListItem','Text'),True).click_input()
            else:
                pick(w,'Appearance',('TabItem','Button'),True).click_input()
                native_control(w,'فارسی',('RadioButton',),15).click_input()
                pick(w,'ذخیرهٔ تنظیمات').click_input()
            time.sleep(1)
            pick(w,'همهٔ دانلودها',prefix=True).click_input()
            time.sleep(.7)
        if kind=='rules':
            shot('idle')
            if mode=='original':
                with record('properties'):
                    target=pick(w,'Distribution build.zip',('Text','DataItem'),True)
                    target.click_input();shot('wide-selection')
                    resize(800,560);shot('compact-selection')
                    resize(1440,900)
                    pick(w,'Distribution build.zip',('Text','DataItem'),True).click_input()
                    send_keys('%{ENTER}')
                    dialog=wait(lambda:next((c for c in desk.windows(title='You Want Download - Download properties') if c.is_visible()),None),'properties',15)
                    pick(dialog,'Close',timeout=12);time.sleep(.6)
                    ImageGrab.grab((0,0,1440,900)).save(out/'original-properties.png')
                    pick(dialog,'Close').click_input();time.sleep(.7)
                    w.set_focus();shot('returned')
            pick(w,'Collections',prefix=True).click_input()
            pick(w,'Smart rules').click_input()
            pick(w,'New rule').click_input();shot('new')
            with record('discard'):
                send_keys('AuditDraft',pause=.07);send_keys('{ESC}');time.sleep(.5);shot('discard')
                pick(w,'Discard changes').click_input();time.sleep(.4)
            pick(w,'Edit').click_input();resize(800,560);shot('edit')
            pick(w,'Cancel').click_input()
            resize(1440,900);assert json.loads(rules.read_text())['smartRules']
            pick(w,'Edit').click_input();pick(w,'Delete rule').click_input();shot('confirm')
            pick(w,'Delete rule').click_input()
            wait(lambda:not json.loads(rules.read_text()).get('smartRules'),'delete',5)
            assert len(json.loads(db.read_text())['items'])==6
            return
        if kind=='queue':
            pick(w,'صف‌ها' if fa else 'Queues').click_input();time.sleep(.6);shot('overview')
            pick(w,('باز کردن صف: ' if fa else 'Open queue: ')+QUEUE,prefix=True).click_input();shot('files')
            if mode=='v2':
                def focused(label):
                    return next((c for c in w.descendants(control_type='TabItem') if c.window_text().startswith(label) and c.element_info.element.CurrentHasKeyboardFocus),None)
                first=pick(w,QUEUE,('TabItem',),True)
                first.set_focus()
                wait(lambda:focused(QUEUE),'initial tab did not take keyboard focus',8)
                send_keys('{END}',pause=0)
                wait(lambda:focused('Archive 12'),'End did not move focus',8)
                shot('last')
                send_keys('{HOME}',pause=0)
                wait(lambda:focused(QUEUE),'Home did not restore focus',8)
                for _ in range(3):
                    send_keys('{END}{HOME}',pause=0)
                    wait(lambda:focused(QUEUE),'rapid Home/End did not return',8)
                shot('home')
                (out/(key+'-focus.txt')).write_text('UIA focus verified on End and Home, three rapid End/Home pairs without refocus.')
            resize(800,560)
            pick(w,'تنظیمات' if fa else 'Settings',('TabItem',)).click_input();shot('compact')
            send_keys('{ESC}');time.sleep(.5);shot('compact-files')
            if fa:
                pick(w,'تنظیمات',('TabItem',)).click_input()
                pick(w,'یک‌بار',('RadioButton',)).click_input();time.sleep(.5);shot('once')
                return
            resize(1440,900)
            def edit(kind,text):
                field=wait(lambda:find_clock(w,kind),'clock',8)
                field.set_focus();wait(lambda:field.element_info.element.CurrentHasKeyboardFocus,'edit focus',6);send_keys('^a'+text,pause=.08)
                wait(lambda:clock_value(find_clock(w,kind))==text,'time mismatch',8)
            def toggle():
                cb=pick(w,'Stop downloads at',('CheckBox',));cb.set_focus();wait(lambda:cb.element_info.element.CurrentHasKeyboardFocus,'stop focus',5);send_keys('{SPACE}');time.sleep(.5)
            def save(end):
                saveButton=pick(w,'Save schedule');saveButton.set_focus();wait(lambda:saveButton.element_info.element.CurrentHasKeyboardFocus,'save focus',6);send_keys('{ENTER}')
                def persisted():
                    q=json.loads(db.read_text())['queues'][0]['weeklySchedule']
                    return q['localTime']=='22:07' and q.get('endLocalTime','')==end
                wait(persisted,'schedule mismatch',10)
            edit('start','22:07');toggle();shot('unlimited');save('')
            toggle();edit('stop','06:04');shot('overnight');save('06:04')
            pick(w,'Once',('RadioButton',)).click_input();time.sleep(.5)
            pick(w,'Choose date',prefix=True).click_input()
            pick(w,'Next month').click_input();time.sleep(.4)
            import re
            days=[c for c in w.descendants(control_type='Button') if re.search(r'20[2-9]\d',c.window_text()) and c.is_visible()]
            assert len(days)>=20, [c.window_text() for c in days]
            with record('calendar'):
                days[3].click_input();time.sleep(.45);send_keys('{RIGHT 3}{ENTER}',pause=.14);time.sleep(.4);shot('dates')
            send_keys('{ENTER}');time.sleep(.4);shot('range');send_keys('{ESC}');time.sleep(.4)
            assert json.loads(db.read_text())['queues'][0].get('weeklySchedule')
            saveButton=pick(w,'Save schedule');saveButton.set_focus();wait(lambda:saveButton.element_info.element.CurrentHasKeyboardFocus,'save focus',6);send_keys('{ENTER}');time.sleep(1)
            q=json.loads(db.read_text())['queues'][0]
            assert q['scheduledAt'][:10]!=q['stopAt'][:10],q
            pick(w,'Clear date').click_input();shot('cleared')
            assert json.loads(db.read_text())['queues'][0]['stopAt']==q['stopAt']
            if mode=='v2':
                pick(w,'Start now').click_input()
                wait(lambda:srv.sent>0,'queue did not transfer',10);shot('running')
                wait(lambda:next((c for c in w.descendants(control_type='Button') if c.is_visible() and c.window_text() in ('Stop queue','Stop and clear schedule')),None),'stop queue',6).click_input();time.sleep(1);shot('stopped')
                saved=json.loads(db.read_text())
                assert len(saved['items'])==6 and not saved['queues'][0].get('stopAt')
        elif kind=='speed':
            wait(lambda:srv.sent>0,'loopback did not start',14);a=srv.sent;time.sleep(5)
            assert srv.sent>a;shot('active')
            def row():
                return wait(lambda:next((c for c in w.descendants() if 'sample.bin'==c.window_text() and c.is_visible() and c.rectangle().width()>0),None),'row',6)
            with record('selection'):
                row().click_input();shot('selected');resize(800,560);shot('shrink')
            row().click_input();shot('compact')
            row().right_click_input();shot('menu')
            pick(w,'افزودن به صف' if fa else 'Add to queue',('MenuItem','Button'),True).click_input();shot('assignment')
            send_keys('{ESC}');time.sleep(.4)
            assert len(json.loads(db.read_text())['items'])==1
            row().right_click_input();pick(w,'Show details',('MenuItem','Button'),True).click_input();shot('details')
            send_keys('{ESC}');resize(1440,900);shot('restored')
    except Exception:
        if 'w' in locals():shot('failure')
        raise
    finally:
        subprocess.run(['taskkill','/pid',str(proc.pid),'/t','/f'],capture_output=True);proc.wait(timeout=8);time.sleep(1)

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
    for kind in ['queue','speed','queue-fa','speed-fa','rules']:
        for mode in (['v2'] if kind in ('speed','speed-fa','queue-fa') else ['v2','original']):
            key=mode+'-'+kind
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
                srv.sent=0
                try:run(mode,kind,Path(tmp),srv);report[key]='pass'
                except Exception:report[key]=traceback.format_exc();traceback.print_exc()
                (out/'results.json').write_text(json.dumps(report,indent=2))
assert list(report.values()).count('pass')==7
