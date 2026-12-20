"""Public v0.5.37 Portable updates itself using the public v0.5.38 feed."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import psutil
from pywinauto import Desktop
from windows_design_v2_qa import pick, wait
from windows_nova_installer_upgrade import (
    BASELINE_EXE_SHA, action, assert_mode, assert_retained, capture, digest, fixture,
    profile, shutdown, text_match, wait_window, write_json,
)
from windows_nova_portable_upgrade import portable_mode_no_install

TARGET_SHA = 'f0c3723b2c9a73040551494cc0272933eef6179ca7ea89cde1119aa58fc3953d'


def run(original, out):
    if os.name != 'nt' or os.environ.get('RUNNER_ENVIRONMENT') != 'github-hosted':
        raise RuntimeError('Disposable hosted Windows only')
    assert digest(original) == BASELINE_EXE_SHA
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='nova-public-updater-',ignore_cleanup_errors=True) as scratch:
        root=Path(scratch)
        data=root/'profile'
        cfg,env=profile(data)
        env={k:v for k,v in env.items() if not k.startswith(('YWD_QA_','YWD_RC_','YWD_NOVA_PRIVATE_'))}
        state_path,expected,completed,preexisting=fixture(cfg,data)
        write_json(state_path,expected)
        (cfg/'interface-design').write_text('v2\n',encoding='utf-8')
        target=root/'You-Want-Download-0.5.37-Portable.exe'
        shutil.copyfile(original,target)
        desk=Desktop(backend='uia')
        report={'public_source':'v0.5.37','public_target':'v0.5.38','baseline_sha256':BASELINE_EXE_SHA,
                'expected_updated_sha256':TARGET_SHA,'feed_override':False,'checks':[]}
        current=None
        try:
            portable_mode_no_install(target)
            proc=subprocess.Popen([str(target)],cwd=root,env=env)
            current=wait_window(desk,target,None,45)
            old_pid=current.element_info.process_id
            assert old_pid==proc.pid
            assert_mode(current,'v2')
            action(current,'Updates')
            wait(lambda:text_match(current,'v0.5.38'),'Public updater did not offer v0.5.38',35)
            pick(current,'Not now',('Button',),False,12).invoke()
            wait(lambda:not text_match(current,'Update v0.5.38 is available'),'Updater prompt did not dismiss',10)
            still_actual=digest(target)
            assert still_actual==BASELINE_EXE_SHA,still_actual
            report['checks'].append('public update offer before consent')
            capture(current,out/'01-public-v0537-offers-v0538.png')
            button=pick(current,'Download and install',('Button',),False,20)
            wait(button.is_enabled,'Update was not ready for consent',12)
            button.invoke()
            current=wait_window(desk,target,old_pid,240)
            wait(lambda:not psutil.pid_exists(old_pid),'Old process did not exit',25)
            assert digest(target)==TARGET_SHA
            assert_mode(current,'v2')
            portable_mode_no_install(target)
            assert (cfg/'interface-design').read_text(encoding='utf-8-sig').strip()=='v2'
            assert_retained(state_path,expected,completed,preexisting)
            report['checks'] += ['verified replacement is byte-identical to public release',
                                 'restarted the exact updated executable without NSIS',
                                 'retained settings, V2, seeded history, queue and completed file']
            report['updated_sha256']=digest(target)
            capture(current,out/'02-public-v0538-after-in-app-restart.png')
        except Exception as error:
            report['failure']=str(error)
            if current is not None:
                try: capture(current,out/'diagnostic-failure.png')
                except Exception: pass
            raise
        finally:
            write_json(out/'public-upgrade-receipt.json',report)
            shutdown(target)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--baseline',required=True,type=lambda s:Path(s).resolve(strict=True))
    p.add_argument('--out',required=True,type=lambda s:Path(s).resolve())
    args=p.parse_args()
    run(args.baseline,args.out)
