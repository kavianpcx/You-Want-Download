"""Isolated Windows Wails benchmark. No production networking/data or cache flushing."""
import json, math, os, platform, statistics, subprocess, sys, tempfile, time
from pathlib import Path
from threading import Event, Thread
import psutil
from pywinauto import Desktop
from pywinauto.keyboard import send_keys
import win32clipboard
from windows_design_v2_qa import wait, clipboard

DESKTOP=Desktop(backend='uia')
OUT=Path('qa-design-v2-perf')

def tree(proc):
    work=private=cpu=0
    count=0
    try: processes=[proc,*proc.children(recursive=True)]
    except psutil.Error: return {}
    for p in processes:
        try:
            m=p.memory_info();t=p.cpu_times()
            work+=m.rss;private+=getattr(m,'private',0);cpu+=t.user+t.system;count+=1
        except psutil.Error: pass
    return dict(processes=count,working_set_bytes=work,private_bytes=private,cpu_seconds=cpu)

def seed(profile,n,design):
    config=profile/'Roaming'/'YouWantDownload'
    config.mkdir(parents=True,exist_ok=True)
    (profile/'Downloads').mkdir(exist_ok=True)
    (config/'startup-choice-v1').write_text('dismissed\n')
    (config/'interface-design').write_text(design+'\n')
    rows=[]
    for i in range(n):
        name=f'Archive fixture {i:05d} - گزارش آزمایش.zip'
        target=profile/'Downloads'/name
        status=('paused','completed','error','held')[i%4]
        rows.append(dict(id=f'job-{i}',fileName=name,url=f'http://127.0.0.1:1/file-{i}',directory=str(target.parent),target=str(target),total=1048576,downloaded=1048576 if status=='completed' else 0,status=status,queueHeld=status=='held',error='Fixture failure' if status=='error' else '',createdAt='2026-01-01T10:00:00Z'))
    (config/'downloads.json').write_text(json.dumps(dict(items=rows)),encoding='utf-8')
    return dict(os.environ,APPDATA=str(config.parent),USERPROFILE=str(profile),
                WEBVIEW2_USER_DATA_FOLDER=str(profile/'WebView2'))

def measure(exe,env,n,label):
    t0=time.time()*1000
    child=subprocess.Popen([str(exe)],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    proc=psutil.Process(child.pid)
    samples=[]; stop=Event()
    def sample_loop():
        while not stop.is_set():
            sample=tree(proc)
            if sample:samples.append(sample)
            stop.wait(.1)
    sampler=Thread(target=sample_loop,daemon=True);sampler.start()
    try:
        w=wait(lambda:next((x for x in DESKTOP.windows(title='You Want Download') if x.element_info.process_id==child.pid and x.is_visible()),None),'Native window absent',20)
        window=time.time()*1000-t0
        w.set_focus()
        def pull():
            clipboard(w,'YWD-PENDING');send_keys('^%{F7}')
            def read():
                win32clipboard.OpenClipboard(w.handle)
                try:
                    line=win32clipboard.GetClipboardData()
                    return json.loads(line[len('YWD-PERF:'):]) if isinstance(line,str) and line.startswith('YWD-PERF:') else None
                finally:win32clipboard.CloseClipboard()
            return wait(read,'WebView performance probe absent',4)
        def ready():
            probe=pull();m=probe['marks']
            if 'ywd-history-error' in m:raise RuntimeError('History probe reported failure')
            if 'ywd-history-complete' in m or (probe['ready'] is None and (('qa-rows-observed' in m) if n else any(c['method']=='State' for c in probe['entries']))):return probe
        data=wait(ready,'History never became ready',25)
        before=tree(proc); clock=time.perf_counter(); time.sleep(.65);after=tree(proc); interval=time.perf_counter()-clock
        stop.set();sampler.join(1)
        if samples:data['startup_sampled_peak']=dict(interval_ms=100, samples=len(samples),working_set_bytes=max(x['working_set_bytes'] for x in samples),private_bytes=max(x['private_bytes'] for x in samples))
        data.update(native_window_ms=window, webview_time_origin_from_launch_ms=data['timeOrigin']-t0,
           idle_tree_before=before,idle_tree_after=after,idle_sample_seconds=interval,cpu_core_equivalent_pct=100*(after.get('cpu_seconds',0)-before.get('cpu_seconds',0))/interval)
        if n>=1000 and label=='first':
            clipboard(w,'YWD-PENDING');send_keys('^%{F6}')
            def scroll_probe():
                win32clipboard.OpenClipboard(w.handle)
                try:
                    line=win32clipboard.GetClipboardData()
                    return json.loads(line[len('YWD-SCROLL:'):]) if isinstance(line,str) and line.startswith('YWD-SCROLL:') else None
                finally:win32clipboard.CloseClipboard()
            try:data['scroll_probe']=wait(scroll_probe,'Scroll probe absent',5)
            except AssertionError as error:data['scroll_probe_error']=str(error)
        if n in [0,10000] and label=='first':
            OUT.mkdir(exist_ok=True);w.capture_as_image().save(OUT/f'{exe.stem}-{data["design"]}-{n}.png')
        return data
    finally:
        stop.set();sampler.join(1)
        subprocess.run(['taskkill','/pid',str(child.pid),'/t','/f'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=False)

def summary(rows):
    out=[]
    for edition,n,design,kind in sorted({tuple(r[k] for k in ['edition','dataset','requested_design','kind']) for r in rows}):
        matched=[r for r in rows if (r['edition'],r['dataset'],r['requested_design'],r['kind'])==(edition,n,design,kind) and 'error' not in r]
        stats={}
        for metric,marks in {'observed_visible_shell_ms':['qa-v2-shell-observed'] if design=='v2' else ['qa-shell-observed'],
                             'instrumented_usable_shell_ms':['ywd-shell-usable'],
                             'initial_rows_ms':['ywd-history-first-window','qa-rows-observed'],
                             'hydration_ms':['ywd-history-complete']}.items():
            v=sorted(r['webview_time_origin_from_launch_ms']+r['marks'][m] for r in matched if (m:=next((x for x in marks if x in r['marks']),None)))
            if v:stats[metric]=dict(median=statistics.median(v),p95_nearest_rank=v[math.ceil(.95*len(v))-1],samples=len(v))
        out.append(dict(edition=edition,dataset=n,design=design,kind=kind,metrics=stats))
    return out

def main():
    if os.name!='nt' or os.environ.get('GITHUB_ACTIONS')!='true':raise RuntimeError('Disposable Windows GitHub runner only')
    OUT.mkdir(exist_ok=True)
    rows=[]
    limits={'cold':'First launch with a new WebView user-data directory; OS disk cache is not flushed. Baseline/candidate alternate order.',
            'warm':'Second process launch with the same profile, still a new main process.',
            'sampling':'Three fresh-profile / warm pairs per design, edition, dataset; small sample p95 is descriptive.',
            'memory':'Descendants visible to psutil only; no excluded/shared process attribution or lifetime peak claimed. Startup peak is sampled at 100ms before and after ready.',
            'pressure':'Optional bounded single-process CPU workload; no memory/storage pressure imposed on hosted Windows.',
            'missing':'No OS-exhaustion tests, throughput claims, GPU benchmarks, or true system-cold result. Historical baseline lacks production hydration marks.',
            'scroll':'Programmatic scroll and WebView requestAnimationFrame intervals; not presented FPS or input-device latency.',
            'native_window':'First UIA visibility observation includes probe overhead; not the usable shell milestone.'}
    def save():
        (OUT/'windows-performance.json').write_text(json.dumps(dict(host=platform.platform(),cpu_count=os.cpu_count(),physical_ram=psutil.virtual_memory().total,limits=limits,scenarios=rows,summary=summary(rows)),indent=2))
    for n in [0,10,100,1000,5000,10000]:
      for design in ['original','v2']:
       for repeat in range(3):
        executions=list(zip(['baseline','candidate'],map(lambda p:Path(p).resolve(strict=True),sys.argv[1:3])))
        if repeat%2:executions.reverse()
        for edition,exe in executions:
         with tempfile.TemporaryDirectory(prefix='ywd-perf-',ignore_cleanup_errors=True) as temp:
          for kind in ['fresh-profile','warm']:
           row=dict(edition=edition,dataset=n,requested_design=design,repeat=repeat,kind=kind)
           try:
            env=seed(Path(temp),n,design)
            row.update(measure(exe,env,n,'first' if kind=='fresh-profile' and repeat==0 else ''))
            if row['design']!=design:raise AssertionError('The selected interface did not load')
           except Exception as error:row['error']=str(error)
           rows.append(row);save()
           print(edition,n,design,kind,'error='+row['error'] if 'error' in row else 'ok',flush=True)
    for edition,exe in zip(['baseline','candidate'],map(lambda p:Path(p).resolve(strict=True),sys.argv[1:3])):
        with tempfile.TemporaryDirectory(prefix='ywd-perf-cpu-',ignore_cleanup_errors=True) as temp:
            row=dict(edition=edition,dataset=10000,requested_design='v2',repeat=0,kind='single-cpu-worker')
            load=subprocess.Popen([sys.executable,'-c','import time; end=time.monotonic()+35; x=1; exec("while time.monotonic()<end: x=(x*3+1)%999983")'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            try:
                row.update(measure(exe,seed(Path(temp),10000,'v2'),10000,''))
                if row['design']!='v2':raise AssertionError('The selected interface did not load')
            except Exception as error:row['error']=str(error)
            finally:load.terminate();load.wait(5)
            rows.append(row);save()
    if any('error' in r for r in rows):sys.exit(1)

if __name__=='__main__':main()
