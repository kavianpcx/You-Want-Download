"""Compare two exact production YWD Windows executables without injecting a QA bridge."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import statistics
import subprocess
import tempfile
import time

import psutil
from pywinauto import Desktop


TITLE = 'You Want Download'
FIXTURE_STEM = 'Startup fixture '
MATCHED_THRESHOLD = 0.75
# Both absolute floor and relative limit must be exceeded to call a material regression.
# Units are ms, MiB and percent of one logical CPU. Report raw paired deltas as well.
GATES = {
    'first_usable_shell_ms': (350.0, 0.20),
    'first_fixture_row_ms': (500.0, 0.25),
    'settings_response_ms': (300.0, 0.30),
    'idle_working_set_mib': (64.0, 0.15),
    'idle_private_mib': (64.0, 0.15),
    'idle_cpu_core_pct': (8.0, 0.35),
}


def digest(path):
    with path.open('rb') as src:
        return hashlib.file_digest(src,'sha256').hexdigest()


def wait_for(check, why, timeout=30):
    end=time.perf_counter()+timeout
    error=None
    while time.perf_counter()<end:
        try:
            if answer:=check():
                return answer
        except Exception as e:
            error=str(e)
        time.sleep(.10)
    raise AssertionError(f'{why} ({error})')


def seed(home, design, count):
    cfg=home/'Roaming'/'YouWantDownload'
    cfg.mkdir(parents=True)
    sink=home/'Downloads'
    sink.mkdir()
    (cfg/'interface-design').write_text(design+'\n',encoding='utf-8')
    (cfg/'startup-choice-v1').write_text('dismissed\n',encoding='utf-8')
    states=('paused','completed','error','held')
    items=[]
    for i in range(count):
        name=f'{FIXTURE_STEM}{i:04d} - Archive.zip'
        state=states[i%4]
        items.append(dict(id=f'rc-startup-{i}',fileName=name,url=f'http://127.0.0.1:1/fixture/{i}',
                          directory=str(sink),target=str(sink/name),status=state,total=1048576,
                          downloaded=1048576 if state=='completed' else 0,
                          error='Controlled QA error' if state=='error' else '',
                          queueHeld=state=='held',createdAt='2026-01-01T10:00:00Z'))
    (cfg/'downloads.json').write_text(json.dumps(dict(items=items,queues=[],settings=dict(
        segments=1,concurrency=2,autoPaste=False,downloadDirectory=str(sink)))),encoding='utf-8')
    env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(home/'Local'),
             USERPROFILE=str(home),WEBVIEW2_USER_DATA_FOLDER=str(home/'WebView2'))
    for key in ('YWD_QA_SCENARIO','YWD_QA_RESULT_DIR','WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS'):
        env.pop(key,None)
    return env


def native_window(desktop,pid):
    for win in desktop.windows(title=TITLE):
        if win.element_info.process_id==pid and win.is_visible():
            return win
    return None


def shown_controls(win):
    for ctrl in win.descendants():
        if not ctrl.is_visible():
            continue
        label=ctrl.window_text()
        if label:
            yield ctrl,label


def rect_inside_window(ctrl,win):
    a=ctrl.rectangle()
    b=win.rectangle()
    return (a.width()>0 and a.height()>0 and b.width()>=800 and b.height()>=480
            and a.left>=b.left-2 and a.right<=b.right+2 and a.top>=b.top-2 and a.bottom<=b.bottom+2)


def matched_shell(win,design):
    add=settings=None
    identity=False
    for ctrl,label in shown_controls(win):
        role=ctrl.element_info.control_type
        if label.startswith('Add URL') and role=='Button':
            add=ctrl
        elif label=='Settings' and role=='Button' and ctrl.is_enabled():
            settings=ctrl
        elif (design=='v2' and label.startswith('Search or paste a link')) or (design=='original' and label=='Tasks'):
            identity=True
    if not (add and settings and identity and add.is_enabled()):
        return None
    if not (rect_inside_window(add,win) and rect_inside_window(settings,win)):
        return None
    return settings


def check_row(win):
    # The shipped list's native UIA row labels are action-prefixed, e.g.
    # "Select Startup fixture 0001 …", not bare filenames.
    for ctrl,label in shown_controls(win):
        role=ctrl.element_info.control_type
        lead='Select '+FIXTURE_STEM
        if ((role=='CheckBox' and label.startswith(lead)) or
                (role in ('Text','DataItem') and (label.startswith(FIXTURE_STEM) or label.startswith(lead)))):
            if rect_inside_window(ctrl,win):
                return True
    return False


def check_settings(win):
    return next((True for ctrl,label in shown_controls(win)
                 if label=='Appearance' and ctrl.element_info.control_type in ('Button','TabItem')), False)


def sample_tree(root):
    rows={}
    for p in [root,*root.children(recursive=True)]:
        try:
            m=p.memory_info()
            c=p.cpu_times()
            private=getattr(m,'private',None)
            if private is None:
                raise RuntimeError('Private bytes unavailable on this psutil build')
            rows[(p.pid,p.create_time())]=dict(name=p.name(),rss=m.rss,private=private,cpu=c.user+c.system)
        except (psutil.NoSuchProcess,psutil.AccessDenied):
            continue
    if not any(pid==root.pid for pid,_ in rows):
        raise AssertionError('App left the running process tree')
    return rows


def idle_samples(root,seconds):
    start=time.perf_counter()
    before=sample_tree(root)
    time.sleep(seconds)
    after=sample_tree(root)
    duration=time.perf_counter()-start
    shared=before.keys() & after.keys()
    cpu=sum(max(0,after[key]['cpu']-before[key]['cpu']) for key in shared)
    return dict(idle_interval_s=duration,idle_matched_processes=len(shared),
                idle_begin_count=len(before),idle_end_count=len(after),
                idle_working_set_mib=sum(d['rss'] for d in after.values())/2**20,
                idle_private_mib=sum(d['private'] for d in after.values())/2**20,
                idle_cpu_core_pct=100*cpu/duration)


def stop_isolated_process(child):
    if child.poll() is None:
        subprocess.run(['taskkill','/pid',str(child.pid),'/t','/f'],capture_output=True,check=False)
        child.wait(timeout=10)


def run_once(exe, env, design, rows, idle, desktop, capture=None):
    begin=time.perf_counter()
    child=subprocess.Popen([str(exe)],cwd=env['USERPROFILE'],env=env)
    try:
        milliseconds=lambda: (time.perf_counter()-begin)*1000
        win=wait_for(lambda:native_window(desktop,child.pid),'Native app window not visible')
        native_ms=milliseconds()
        settings=wait_for(lambda:matched_shell(win,design),f'{design} usable native shell missing')
        shell_ms=milliseconds()
        wait_for(lambda:check_row(win),'Seeded native history did not become visible')
        row_ms=milliseconds()
        time.sleep(.65)  # fixed, symmetric settle window, not counted as startup
        sample=idle_samples(psutil.Process(child.pid),idle)
        settings=wait_for(lambda:matched_shell(win,design),'Usable shell moved or vanished')
        opened=time.perf_counter()
        try:
            settings.iface_invoke.Invoke()
        except (AttributeError,RuntimeError,NotImplementedError):
            win.set_focus()
            settings.click_input()
        wait_for(lambda:check_settings(win),'Native Settings did not open')
        settings_ms=(time.perf_counter()-opened)*1000
        if capture:
            win.capture_as_image().save(capture)
        return dict(native_window_ms=native_ms,first_usable_shell_ms=shell_ms,
                    first_fixture_row_ms=row_ms,settings_response_ms=settings_ms,**sample)
    finally:
        stop_isolated_process(child)
        time.sleep(.40)  # symmetric cooldown; no flush of OS or WebView caches.


def compare(raw):
    stats={}
    failed=[]
    for design in ('original','v2'):
        group=[r for r in raw if r['design']==design]
        stats[design]={}
        for metric,(absolute,relative) in GATES.items():
            left=[r['baseline'][metric] for r in group]
            right=[r['candidate'][metric] for r in group]
            paired=[b-a for a,b in zip(left,right)]
            left_median=statistics.median(left)
            paired_median=statistics.median(paired)
            threshold=max(absolute,relative*left_median)
            worse_share=sum(x>0 for x in paired)/len(group)
            material=paired_median>threshold and worse_share>=MATCHED_THRESHOLD
            if material:
                failed.append(f'{design}:{metric}')
            stats[design][metric]=dict(
                baseline_median=left_median,candidate_median=statistics.median(right),
                paired_median_delta=paired_median,paired_min=min(paired),paired_max=max(paired),
                practical_threshold=threshold,fraction_candidate_slower_or_higher=worse_share,
                material_regression=material)
    return stats,failed


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline',type=Path,required=True)
    parser.add_argument('--candidate',type=Path,required=True)
    parser.add_argument('--baseline-sha256',required=True)
    parser.add_argument('--candidate-sha256',required=True)
    parser.add_argument('--output',type=Path,default=Path('qa-release-startup'))
    parser.add_argument('--pairs',type=int,default=6)
    parser.add_argument('--rows',type=int,default=1000)
    parser.add_argument('--idle-seconds',type=float,default=2)
    args=parser.parse_args()
    if os.name!='nt' or os.environ.get('GITHUB_ACTIONS')!='true':
        parser.error('Run only on an isolated native Windows Actions worker.')
    if not (4<=args.pairs<=12 and 1<=args.rows<=5000 and 1<=args.idle_seconds<=10):
        parser.error('Use 4–12 pairs, 1–5000 controlled rows, 1–10 idle seconds.')
    sizes={}
    binaries={}
    hashes={}
    for name in ('baseline','candidate'):
        file=getattr(args,name).resolve(strict=True)
        expected=getattr(args,name+'_sha256').lower()
        if not re.fullmatch('[a-f0-9]{64}',expected) or digest(file)!=expected:
            parser.error(f'{name} executable failed pinned SHA-256 verification')
        binaries[name]=file
        hashes[name]=expected
        sizes[name]=file.stat().st_size
    if binaries['baseline']==binaries['candidate'] or hashes['baseline']==hashes['candidate']:
        parser.error('Pass two distinct candidate and baselines.')
    args.output.mkdir(parents=True,exist_ok=True)
    report=dict(
        status='failed',conditions=dict(os=platform.platform(),cpus=psutil.cpu_count(),
            total_memory_bytes=psutil.virtual_memory().total,hashes=hashes,bytes=sizes,
            fixture_rows=args.rows,pairs_per_design=args.pairs,idle_s=args.idle_seconds,
            warm_definition='One discarded launch per executable and interface; alternate AB/BA thereafter. Same isolated history, separate per-binary per-design WebView profiles; no OS cache flush.',
            timing_scope='Native UIA observation with 100 ms polling plus traversal overhead; not DOM-ready, cold start, FPS or input-device latency.',
            memory_scope='Resident working set sums can double-count shared pages. Private bytes and CPU for app tree only; CPU uses matched PIDs plus creation times and may omit brief children.',
            threshold_scope='Engineering smoke gate, not a significance test. Requires paired median delta over both relative/absolute limits and at least 75% same-direction differences. No subtle-regression or leak claims.'),
        raw_pairs=[],results={},regressions=[])
    try:
        desktop=Desktop(backend='uia')
        with tempfile.TemporaryDirectory(prefix='ywd-warm-compare-',ignore_cleanup_errors=True) as temp:
            path=Path(temp)
            env={(name,design):seed(path/(name+'-'+design),design,args.rows)
                 for name in binaries for design in ('original','v2')}
            for design,order in (('original',('baseline','candidate')),('v2',('candidate','baseline'))):
                for name in order:
                    run_once(binaries[name],env[(name,design)],design,args.rows,args.idle_seconds,desktop)
                for i in range(args.pairs):
                    pair_order=order if i%2==0 else order[::-1]
                    entry=dict(design=design,pair=i+1,order=pair_order)
                    for name in pair_order:
                        entry[name]=run_once(binaries[name],env[(name,design)],design,args.rows,
                                             args.idle_seconds,desktop)
                    report['raw_pairs'].append(entry)
                    print(design,i+1,pair_order,round(entry['baseline']['first_usable_shell_ms']),
                          round(entry['candidate']['first_usable_shell_ms']),flush=True)
        report['results'],report['regressions']=compare(report['raw_pairs'])
        report['status']='regression' if report['regressions'] else 'passed'
    except Exception as error:
        report['error']=str(error)
        raise
    finally:
        (args.output/'windows-startup-comparison.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    if report['regressions']:
        raise SystemExit('Measured material warm-start/resource regression: '+', '.join(report['regressions']))
    print('PASS: no material comparative regression under these isolated warm-start conditions.')


if __name__=='__main__':
    main()
