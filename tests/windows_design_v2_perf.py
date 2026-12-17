"""Isolated Windows Wails benchmark. No production networking/data or cache flushing."""
import json, math, re, os, platform, statistics, subprocess, sys, tempfile, time
from pathlib import Path
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock
from threading import Event, Thread
import psutil
from pywinauto import Desktop
from windows_design_v2_qa import wait

DESKTOP=Desktop(backend='uia')
OUT=Path('qa-design-v2-perf')

def tree(proc):
    work=private=cpu=0
    count=0
    groups={}
    try: processes=[proc,*proc.children(recursive=True)]
    except psutil.Error: return {}
    for p in processes:
        try:
            m=p.memory_info();t=p.cpu_times()
            key='main' if p.pid==proc.pid else 'webview2' if 'webview2' in p.name().lower() else 'other_descendants'
            g=groups.setdefault(key,dict(processes=0,working_set_bytes=0,private_bytes=0,cpu_seconds=0))
            g['processes']+=1;g['working_set_bytes']+=m.rss;g['private_bytes']+=getattr(m,'private',0);g['cpu_seconds']+=t.user+t.system
            work+=m.rss;private+=getattr(m,'private',0);cpu+=t.user+t.system;count+=1
        except psutil.Error: pass
    return dict(processes=count,working_set_bytes=work,private_bytes=private,cpu_seconds=cpu,groups=groups)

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

def qa_dir(env):
    directory=Path(env['USERPROFILE'])/'qa-webview-probe'
    directory.mkdir(exist_ok=True)
    env['YWD_QA_RESULT_DIR']=str(directory)
    for name in ['startup.json','soak.json','scroll.json','transfer-patch.json','command']:
        (directory/name).unlink(missing_ok=True)
    return directory

def trace(directory,name,timeout=6):
    return wait(lambda:json.loads((directory/(name+'.json')).read_text(encoding='utf-8')),
                'QA bridge did not produce '+name,timeout)

def measure(exe,env,n,label):
    directory=qa_dir(env)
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
        def ready():
            probe=json.loads((directory/'startup.json').read_text(encoding='utf-8'))
            m=probe['marks']
            if 'ywd-history-error' in m:raise RuntimeError('History probe reported failure')
            if 'ywd-history-complete' in m or (probe['ready'] is None and (('qa-rows-observed' in m) if n else any(c['method']=='State' for c in probe['entries']))):return probe
        data=wait(ready,'History never became ready',9)
        before=tree(proc); clock=time.perf_counter(); time.sleep(.65);after=tree(proc); interval=time.perf_counter()-clock
        stop.set();sampler.join(1)
        if samples:data['startup_sampled_peak']=dict(interval_ms=100, samples=len(samples),working_set_bytes=max(x['working_set_bytes'] for x in samples),private_bytes=max(x['private_bytes'] for x in samples))
        data.update(native_window_ms=window, webview_time_origin_from_launch_ms=data['timeOrigin']-t0,
           idle_tree_before=before,idle_tree_after=after,idle_sample_seconds=interval,cpu_core_equivalent_pct=100*(after.get('cpu_seconds',0)-before.get('cpu_seconds',0))/interval)
        if n>=100 and label=='first':
            for command,key,timeout in [('scroll','scroll_probe',6),('soak','navigation_probe',12)]:
                (directory/'command').write_text(command)
                try:data[key]=trace(directory,command,timeout)
                except AssertionError as error:data[key+'_error']=str(error)
        if n in [0,10000] and label=='first':
            OUT.mkdir(exist_ok=True);w.capture_as_image().save(OUT/f'{exe.stem}-{data["design"]}-{n}.png')
        return data
    finally:
        stop.set();sampler.join(1)
        subprocess.run(['taskkill','/pid',str(child.pid),'/t','/f'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=False)

def transfer_soak(exe, edition, design, repeat=0):
    """Four throttled loopback files plus three bounded navigation bursts."""
    chunk=bytes(range(256))*256
    phase_buffer=chunk+chunk[:255]
    file_size=len(chunk)*256
    expected=sha256(chunk*256).hexdigest()
    tracking={'active_large_requests':0,'max_overlapping_large_requests':0,'started':None,'last_write':None,'bytes_written':0}
    guard=Lock()

    class Fixture(BaseHTTPRequestHandler):
        def log_message(self, *_): pass
        def do_HEAD(self): self.reply(False)
        def do_GET(self): self.reply(True)
        def reply(self, body):
            if not re.fullmatch(r'/transfer-[0-3]\.bin',self.path):
                self.send_error(404);return
            span=re.fullmatch(r'bytes=(\d+)-(\d*)',self.headers.get('Range',''))
            first,last=0,file_size-1
            if span:
                first=int(span[1]);last=min(last,int(span[2])) if span[2] else last
                if first>last:self.send_error(416);return
            self.send_response(206 if span else 200)
            if span:self.send_header('Content-Range',f'bytes {first}-{last}/{file_size}')
            self.send_header('Content-Length',str(last-first+1))
            self.send_header('Content-Type','application/octet-stream')
            self.send_header('Accept-Ranges','bytes')
            self.send_header('ETag','"ywd-perf-fixed-fixture"')
            self.end_headers()
            if not body:return
            large=last-first>=len(chunk)
            if large:
                with guard:
                    tracking['started']=tracking['started'] or time.perf_counter()
                    tracking['active_large_requests']+=1
                    tracking['max_overlapping_large_requests']=max(tracking['max_overlapping_large_requests'],tracking['active_large_requests'])
            try:
                for offset in range(first,last+1,len(chunk)):
                    count=min(len(chunk),last-offset+1)
                    # Preserve deterministic bytes at arbitrary Range offsets.
                    self.wfile.write(phase_buffer[offset%256:offset%256+count])
                    if large:
                        with guard:
                            tracking['last_write']=time.perf_counter()
                            tracking['bytes_written']+=count
                        if offset+count<=last:time.sleep(.035)
            except OSError:pass
            finally:
                if large:
                    with guard:tracking['active_large_requests']-=1

    report=dict(edition=edition,design=design,bytes_per_file=file_size,files=4,repeat=repeat,chunk_bytes=len(chunk),throttle_seconds_per_chunk=.035,
                expected_fixture_sha256=expected,seeded_history=1000)
    with tempfile.TemporaryDirectory(prefix='ywd-perf-soak-',ignore_cleanup_errors=True) as temp, ThreadingHTTPServer(('127.0.0.1',0),Fixture) as server:
        server.daemon_threads=True
        service=Thread(target=server.serve_forever,daemon=True);service.start()
        root=Path(temp);env=seed(root,1000,design)
        state=Path(env['APPDATA'])/'YouWantDownload'/'downloads.json'
        fixture=json.loads(state.read_text())
        folder=root/'Downloads'
        fixture['settings']=dict(concurrency=4,segments=1,downloadDirectory=str(folder),networkMode='system',interfaces=[],retries=0,autoPaste=False)
        paths=[folder/f'transfer-{i}.bin' for i in range(4)]
        for i,path in enumerate(paths):fixture['items'].append(dict(id=f'transfer-{i}',url=f'http://127.0.0.1:{server.server_port}/{path.name}',fileName=path.name,directory=str(folder),target=str(path),status='queued',downloaded=0,createdAt='2026-01-02T00:00:00Z'))
        state.write_text(json.dumps(fixture),encoding='utf-8')
        directory=qa_dir(env)
        child=subprocess.Popen([str(exe)],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        proc=psutil.Process(child.pid); samples=[]; stop=Event()
        def sample_loop():
            while not stop.is_set():
                sample=tree(proc)
                if sample:samples.append(dict(monotonic_s=time.perf_counter(),**sample))
                stop.wait(.15)
        sampler=Thread(target=sample_loop,daemon=True);sampler.start()
        try:
            w=wait(lambda:next((x for x in DESKTOP.windows(title='You Want Download') if x.element_info.process_id==child.pid and x.is_visible()),None),'Transfer QA window absent',20)
            def completed():
                # Disk contents and terminal model status are both required.
                if not all(p.is_file() and p.stat().st_size==file_size for p in paths):return False
                jobs=[x for x in json.loads(state.read_text(encoding='utf-8-sig'))['items'] if x['id'].startswith('transfer-')]
                return len(jobs)==4 and all(x['status']=='completed' for x in jobs)
            wait(completed,'Four bounded fixture transfers did not complete',40)
            finished=time.perf_counter()
            report['actual_sha256']=[sha256(p.read_bytes()).hexdigest() for p in paths]
            report['max_overlapping_large_requests']=tracking['max_overlapping_large_requests']
            active=[x for x in samples if tracking['started'] and tracking['started']<=x['monotonic_s']<=finished]
            if active:
                duration=active[-1]['monotonic_s']-active[0]['monotonic_s']
                report['active_tree_summary']=dict(samples=len(active),sampling_interval_ms=150,
                    peak_working_set_bytes=max(x['working_set_bytes'] for x in active),
                    peak_private_bytes=max(x['private_bytes'] for x in active),
                    sampled_cpu_core_equivalent_pct=100*(active[-1]['cpu_seconds']-active[0]['cpu_seconds'])/duration if duration else None)
            assert tracking['started'] and tracking['max_overlapping_large_requests']==4,'Expected four concurrent long requests'
            assert report['actual_sha256']==[expected]*4,'Fixture SHA-256 integrity mismatch'
            with guard:
                server_end=tracking['last_write']; delivered=tracking['bytes_written']
            assert server_end and delivered==4*file_size,'Unexpected long-request byte count'
            report['server_payload_elapsed_s']=server_end-tracking['started']
            report['server_payload_mib_s']=delivered/1048576/report['server_payload_elapsed_s']
            report['server_payload_bytes']=delivered
            report['tail_to_observed_completion_s']=finished-server_end
            report['elapsed_s_to_observed_persisted_completion']=finished-tracking['started']
            report['aggregate_mib_s']=4*file_size/1048576/report['elapsed_s_to_observed_persisted_completion']
            if design=='v2':
                (directory/'command').write_text('transfer-patch')
                report['incremental_patch']=trace(directory,'transfer-patch')
            report['navigation']=[]
            for _ in range(3 if repeat==0 else 0):
                w.set_focus();before=tree(proc)
                (directory/'soak.json').unlink(missing_ok=True)
                (directory/'command').write_text('soak')
                navigation=trace(directory,'soak',15)
                time.sleep(.65)
                report['navigation'].append(dict(browser=navigation,before=before,after=tree(proc)))
                assert 'error' not in navigation and len(navigation['timings'])==40,navigation.get('error','Incomplete navigation test')
        except Exception as error:report['error']=str(error)
        finally:
            stop.set();sampler.join(1)
            if repeat==0:
                time.sleep(2)
                report['settled_after_navigation']=tree(proc)
            report['process_tree_samples']=samples
            subprocess.run(['taskkill','/pid',str(child.pid),'/t','/f'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=False)
            server.shutdown();service.join(2)
    return report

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

def paired_throughput(rows):
    out=[]
    for design in sorted({r['design'] for r in rows}):
        matched={}
        for r in rows:
            if r['design']==design and 'error' not in r:
                matched.setdefault(r['repeat'],{})[r['edition']]=r
        for field in ('server_payload_mib_s','aggregate_mib_s','tail_to_observed_completion_s'):
            valid=[(i,r['baseline'][field],r['candidate'][field]) for i,r in sorted(matched.items()) if set(r)=={'baseline','candidate'}]
            if not valid:continue
            base=[x[1] for x in valid]; after=[x[2] for x in valid]
            out.append(dict(design=design,metric=field,pairs=len(valid),trial_pairs=valid,
                baseline_median=statistics.median(base),candidate_median=statistics.median(after),
                baseline_range=[min(base),max(base)],candidate_range=[min(after),max(after)],
                median_paired_delta=statistics.median(y-x for _,x,y in valid)))
    return out

def paired_startup(rows):
    """Match baseline and candidate from one repeat, on one runner, by exact startup marker."""
    grouped={}
    marks={'usable_shell':'ywd-shell-usable','first_rows':'ywd-history-first-window',
           'full_hydration':'ywd-history-complete'}
    for row in rows:
        if row.get('error') or row['kind'] not in ('warm','fresh-profile'): continue
        key=(row['dataset'],row['requested_design'],row['kind'],row['repeat'])
        grouped.setdefault(key,{})[row['edition']]=row
    output=[]
    for n,design,kind in sorted({k[:3] for k in grouped}):
        for label,marker in marks.items():
            samples=[]
            for (size,which,phase,i),pair in sorted(grouped.items()):
                if (size,which,phase)!=(n,design,kind) or pair.keys()!={'baseline','candidate'}:continue
                if any(marker not in r['marks'] for r in pair.values()):continue
                before,after=(pair[k]['webview_time_origin_from_launch_ms']+pair[k]['marks'][marker] for k in ('baseline','candidate'))
                samples.append({'repeat':i,'baseline_ms':round(before,2),'candidate_ms':round(after,2),'delta_ms':round(after-before,2)})
            if samples:
                deltas=[r['delta_ms'] for r in samples]
                output.append(dict(dataset=n,design=design,kind=kind,metric=label,pairs=len(deltas),
                    median_paired_delta_ms=statistics.median(deltas),delta_range_ms=[min(deltas),max(deltas)],
                    candidate_slower_pairs=sum(x>0 for x in deltas),trials=samples))
    return output

def main():
    if os.name!='nt' or os.environ.get('GITHUB_ACTIONS')!='true':raise RuntimeError('Disposable Windows GitHub runner only')
    OUT.mkdir(exist_ok=True)
    rows=[];soaks=[]
    requested=os.environ.get('YWD_PERF_DESIGN','')
    group=os.environ.get('YWD_PERF_GROUP','')
    designs=[requested] if requested in ('original','v2') else ['original','v2']
    targeted=group in ('warm-prior','warm-public')
    repeats=int(os.environ.get('YWD_PERF_REPEATS') or (8 if targeted else 3))
    if repeats not in range(1,11):raise ValueError('YWD_PERF_REPEATS must be between 1 and 10')
    datasets={'patch-live':[],'fresh100':[100],'warm-prior':[10000],'warm-public':[10000],'small':[0,10],'medium':[100,1000],'large':[5000,10000]}.get(group,[0,10,100,1000,5000,10000])
    limits={'cold':'First launch with a new WebView user-data directory; OS disk cache is not flushed. Baseline/candidate alternate order.',
            'warm':'Second process launch with the same profile, still a new main process.',
            'sampling':f'{repeats} fresh-profile / warm pairs per design, edition, dataset; sample p95 is descriptive. Exact-marker per-pair deltas are also reported; no interpolation of missing baseline markers.',
            'memory':'Descendants visible to psutil only; no excluded/shared process attribution or lifetime peak claimed. Startup peak is sampled at 100ms before and after ready.',
            'pressure':'Optional bounded single-process CPU workload; no memory/storage pressure imposed on hosted Windows.',
            'missing':'No OS-exhaustion tests, Internet/maximum throughput claims, GPU benchmarks, or true system-cold result. Historical baseline lacks production hydration marks.',
            'scroll':'Programmatic scroll and WebView requestAnimationFrame intervals; not presented FPS or input-device latency.',
            'transfer_soak':'Four paired trials per build/design, alternated order on the same runner, each with four overlapping 16-MiB loopback files and SHA-256 verification. Report first long request to final server write separately from durable client completion; server writes can be buffered. CPU covers living descendants only. First trial also performs 120 DOM navigation switches; not physical input or a long-duration leak test.',
            'native_window':'First UIA visibility observation includes probe overhead; not the usable shell milestone.'}
    def save():
        (OUT/'windows-performance.json').write_text(json.dumps(dict(host=platform.platform(),cpu_count=os.cpu_count(),physical_ram=psutil.virtual_memory().total,source=dict(baseline=os.environ.get('YWD_PERF_BASELINE_SHA'),candidate=os.environ.get('YWD_PERF_CANDIDATE_SHA')),limits=limits,scenarios=rows,summary=summary(rows),paired_startup=paired_startup(rows),transfer_soak=soaks,paired_throughput=paired_throughput(soaks)),indent=2))
    for design in designs if group in ('','small','patch-live') else []:
        for repeat in range(4):
            executions=list(zip(['baseline','candidate'],map(lambda p:Path(p).resolve(strict=True),sys.argv[1:3])))
            if repeat%2:executions.reverse()
            for edition,exe in executions:
                try:result=transfer_soak(exe,edition,design,repeat)
                except Exception as error:result=dict(edition=edition,design=design,repeat=repeat,error=str(error))
                soaks.append(result);save()
                print('transfer-soak',repeat,edition,design,result.get('error','ok'),flush=True)
    for n in datasets:
      for design in designs:
       for repeat in range(repeats):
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
    pressure_builds=zip(['baseline','candidate'],map(lambda p:Path(p).resolve(strict=True),sys.argv[1:3])) if 'v2' in designs and group in ('','large') else []
    for edition,exe in pressure_builds:
        with tempfile.TemporaryDirectory(prefix='ywd-perf-cpu-',ignore_cleanup_errors=True) as temp:
            row=dict(edition=edition,dataset=10000,requested_design='v2',repeat=0,kind='single-cpu-worker')
            load=subprocess.Popen([sys.executable,'-c','import time; end=time.monotonic()+35; x=1; exec("while time.monotonic()<end: x=(x*3+1)%999983")'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            try:
                row.update(measure(exe,seed(Path(temp),10000,'v2'),10000,''))
                if row['design']!='v2':raise AssertionError('The selected interface did not load')
            except Exception as error:row['error']=str(error)
            finally:load.terminate();load.wait(5)
            rows.append(row);save()
    if any('error' in r for r in rows+soaks):sys.exit(1)

if __name__=='__main__':main()
