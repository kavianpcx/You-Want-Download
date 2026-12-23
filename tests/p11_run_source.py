"""Run focused renderer regressions and retain individual logs even if a test fails."""
import sys, subprocess, time, json, os
from pathlib import Path
out=Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True)
names=list(dict.fromkeys(sys.argv[2:]+[p.name for pattern in ('p11_*_ui.py','p11_*_visual.py','p12_*_ui.py') for p in sorted(Path('tests').glob(pattern))]))
results=[]
for name in names:
    p=Path('tests')/name
    assert p.is_file() and p.parent==Path('tests'),name
    t=time.monotonic()
    env=os.environ.copy();evidence=out.resolve().parent;env['P11_EVIDENCE_ROOT']=str(evidence);env['P11_MEDIA_SHOTS']=str(evidence/'media-composition');env['P11_PLAYLIST_OUT']=str(evidence/'playlist');env['YWD_SHELL_OUT']=str(evidence/'shell');env['P11_CONTROL_EVIDENCE']=str(evidence/'controls');env['P12_CHECKBOX_OUT']=str(evidence/'checkbox-pixels');cmd=[sys.executable,str(p)]
    env['P13_MEDIA_SHOTS']=str(evidence/'p13-media-focus');env['P13_SETTINGS_EVIDENCE']=str(evidence/'p13-settings');env['P13_SHELL_OUT']=str(evidence/'p13-shell')
    if name in ('p11_mixed_design_ui.py','p11_mixed_receipt_ui.py','p12_mixed_back_scope_ui.py','p13_playlist_context_ui.py'):cmd+=['--out',str(evidence/name.removesuffix('_ui.py'))]
    if name=='p11_mixed_design_ui.py':env['P11_MIXED_THEME']='classic'
    try:
        r=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=420 if name.startswith(('p11_','p12_','p13_')) else 180,env=env)
        rc=r.returncode;log=r.stdout
    except subprocess.TimeoutExpired as e:
        rc=124;log=(e.stdout or b'')+b'\nTIMEOUT\n'
    (out/(name+'.log')).write_bytes(log)
    results.append(dict(test=name,status=rc,seconds=round(time.monotonic()-t,2)))
    print(name,rc,flush=True)
(out/'results.json').write_text(json.dumps(results,indent=2))
raise SystemExit(any(x['status'] for x in results))
