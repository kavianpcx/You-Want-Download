"""Install/upgrade acceptance against real NSIS packages, on disposable Windows CI only."""
import argparse
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import os
import re
from pathlib import Path
import struct
import subprocess
import tempfile
import time
import winreg
from urllib.request import Request, urlopen

import psutil
from pywinauto import Desktop, mouse

from windows_design_v2_qa import pick, click, wait

BASELINE_VERSION = '0.5.36'
BASELINE_SETUP_SHA256 = 'be49f8e65080e5fcfbdb7fc69bf0184b1e7dc020371d189a160114af15c1858b'
BASELINE_EXE_SHA256 = '4e06b1e6fc5659dd6124d28649dfb3e50225e8d81598c8ebb38e9a038f289dc9'
EXE = 'You-Want-Download.exe'
UNINSTALL = r'Software\Microsoft\Windows\CurrentVersion\Uninstall\YouWantDownload'
HOST = 'com.you_want_download.browser'
ORIGIN = 'chrome-extension://bbgoclldighafaailfbnaobahnoagabm/'
BROWSERS = (r'Google\Chrome', r'Microsoft\Edge', r'BraveSoftware\Brave-Browser', r'Vivaldi', 'Chromium')


def digest(path):
    with path.open('rb') as f:
        from hashlib import file_digest
        return file_digest(f, 'sha256').hexdigest()


def readreg(key, value=''):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
            return winreg.QueryValueEx(handle, value)[0]
    except FileNotFoundError:
        return None


def installed(path, expected_version):
    actual=readreg(UNINSTALL, 'DisplayVersion')
    assert actual==expected_version, f'Unexpected installer registry version: {actual!r}; expected {expected_version!r}'
    location = readreg(UNINSTALL, 'InstallLocation')
    assert location and Path(location).resolve() == path.resolve(), f'Unexpected install location: {location}'
    assert (path / EXE).is_file() and (path / 'Uninstall.exe').is_file(), 'Distribution payload missing'


def run_setup(setup, path, expected_version):
    # NSIS requires the last /D argument unquoted, including spaces in its value.
    subprocess.run(f'"{setup}" /S /D={path}', executable=str(setup), check=True, timeout=100)
    installed(path, expected_version)


def shutdown(path):
    matches=[]
    for process in psutil.process_iter(['exe']):
        try:
            if process.info['exe'] and Path(process.info['exe']).resolve() == path.resolve():
                process.terminate();matches.append(process)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    _, alive=psutil.wait_procs(matches,timeout=7)
    for process in alive:
        try:process.kill()
        except psutil.NoSuchProcess:pass
    psutil.wait_procs(alive,timeout=4)


def uninstall(path):
    shutdown(path / EXE)
    uninstaller=path / 'Uninstall.exe'
    if uninstaller.exists():
        subprocess.run([str(uninstaller), '/S'], check=True, timeout=90)
        wait(lambda:not (path / EXE).exists() and readreg(UNINSTALL,'InstallLocation') is None,
             'Silent uninstall did not remove the installer-owned files/registration',14)


def profile(root):
    cfg = root/'Roaming'/'YouWantDownload'
    cfg.mkdir(parents=True)
    (root/'Downloads').mkdir()
    # Prevent an unrelated first-launch suggestion from covering the real app.
    (cfg/'startup-choice-v1').write_text('dismissed\n')
    (root/'Local').mkdir()
    env=dict(os.environ, APPDATA=str(cfg.parent), LOCALAPPDATA=str(root/'Local'), USERPROFILE=str(root), WEBVIEW2_USER_DATA_FOLDER=str(root/'WebView2'))
    return cfg,env


def window_for(desktop, path, old=None):
    def matching():
        for window in desktop.windows(title='You Want Download'):
            pid=window.element_info.process_id
            if pid==old or not window.is_visible():continue
            try:
                if Path(psutil.Process(pid).exe()).resolve()==path.resolve():return window
            except (psutil.NoSuchProcess, psutil.AccessDenied):pass
    return wait(matching,'Installed Wails main window did not appear',35)


def capture(window,path):
    window.set_focus()
    r=window.rectangle()
    mouse.move(coords=(max(0,r.left-6),max(0,r.top-6)))
    time.sleep(.28)
    image=window.capture_as_image()
    assert image.getbbox(), 'Captured window is empty'
    image.save(path)


def action(window,label):
    return click(window,label,('Button','TabItem','MenuItem'),True)


def assert_mode(window,mode):
    if mode=='original':
        pick(window,'Tasks',('Button','MenuItem','Group','Text'),True,22)
    else:
        pick(window,'Search or paste a link',('Button','Edit','Group','Text'),True,22)
    pick(window,'Add URL',('Button',),True,14)


def change(desktop, window, exe, cfg, mode):
    window.set_focus()
    action(window,'Settings')
    action(window,'Appearance')
    if mode=='v2':action(window,'Version 2')
    else:
        original=pick(window,'Original',('Button',),False,12)
        original.click_input()
    old=window.element_info.process_id
    action(window,'Apply and restart')
    next_window=window_for(desktop,exe,old)
    assert_mode(next_window,mode)
    wait(lambda:not psutil.pid_exists(old),'Previously selected interface process did not stop',12)
    assert (cfg/'interface-design').read_text(encoding='utf-8-sig').strip()==mode
    return next_window


def fixture(cfg, root):
    d=root/'Downloads'
    completed=d/'Upgrade completed proof.bin'
    completed.write_bytes(b'Installed upgrade must preserve exact existing download bytes.\n'*96)
    now=datetime.now(timezone.utc)
    items=[
        dict(id='rc-completed',url='https://downloads.example.com/rc-completed.bin',fileName=completed.name,
             directory=str(d),target=str(completed),status='completed',downloaded=completed.stat().st_size,
             total=completed.stat().st_size,createdAt=now.isoformat()),
        dict(id='rc-queued',url='https://downloads.example.com/rc-held.zip',fileName='Upgrade queued proof.zip',
             directory=str(d),target=str(d/'Upgrade queued proof.zip'),status='held',queueId='rc-history-queue',
             queuePosition=1,queueHeld=True,downloaded=0,total=4096,createdAt=now.isoformat()),
    ]
    state=dict(items=items,settings=dict(concurrency=2,segments=8,retries=1,autoPaste=False,downloadDirectory=str(d),networkMode='system'),
               queues=[dict(id='rc-history-queue',name='Upgrade retained queue',concurrency=2,
                            scheduledAt=(now+timedelta(days=7)).isoformat())])
    path=cfg/'downloads.json';path.write_text(json.dumps(state),encoding='utf-8')
    (cfg/'interface-design').write_text('original\n')
    return path,state,completed,digest(completed)


def assert_retained(path, expected, completed, original_hash):
    current=json.loads(path.read_text(encoding='utf-8-sig'))
    lookup={x['id']:x for x in current['items']}
    assert len(lookup)==len(current['items'])==len(expected['items']), 'History IDs duplicated or lost'
    for old in expected['items']:
        item=lookup[old['id']]
        for key in ('fileName','url','target','status','downloaded','total','queueId','queuePosition','queueHeld'):
            assert item.get(key)==old.get(key),(key,item.get(key),old.get(key))
    queues={q['id']:q for q in current['queues']}
    for old in expected['queues']:
        for key in ('id','name','concurrency'):
            assert queues[old['id']].get(key)==old.get(key),(key,queues)
        loaded=datetime.fromisoformat(queues[old['id']]['scheduledAt'].replace('Z','+00:00'))
        saved=datetime.fromisoformat(old['scheduledAt'])
        assert abs((loaded-saved).total_seconds())<1, (loaded,saved)
    for key in ('concurrency','segments','retries','autoPaste','downloadDirectory','networkMode'):
        assert current['settings'].get(key,False if key=='autoPaste' else None)==expected['settings'][key],key
    assert digest(completed)==original_hash,'Installer altered downloaded file contents'


def release_version(value):
    """Match the updater's non-prerelease X.Y.Z release family."""
    normalized=value.lstrip('v') if value.startswith('v') else value
    if not re.fullmatch(r'(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)',normalized) or value not in (normalized,'v'+normalized):
        raise ValueError(f'Unsupported release version: {value!r}')
    return normalized


def release_relation(candidate, public):
    key=lambda value:tuple(map(int,release_version(value).split('.')))
    left,right=key(candidate),key(public)
    return 'candidate-ahead' if left>right else 'available-not-installed' if right>left else 'current'


def public_update_check(window, exe, image_hash, env, out, candidate_version, expect_candidate_ahead=False):
    release_api='https://api.github.com/repos/kavianpcx/You-Want-Download/releases/latest'
    req=Request(release_api,headers={'Accept':'application/vnd.github+json','User-Agent':'YWD-Windows-Release-QA'})
    with urlopen(req,timeout=18) as response:
        tag=json.load(response)['tag_name']
    relation=release_relation(candidate_version,tag)
    if expect_candidate_ahead:
        assert relation=='candidate-ahead',f'Pre-publication check expected the candidate to be newer, but public latest is {tag} and candidate is {candidate_version}'
    cache=Path(env['LOCALAPPDATA'])/'YouWantDownload'/'updates'
    before={entry.name for entry in cache.glob('update-*')}
    pid=window.element_info.process_id
    action(window,'Updates')
    control=pick(window,'Check for updates',('Button',),True,14)
    wait(control.is_enabled,'Update check button stayed busy before manual discovery',18)
    control.click_input()
    expected={
        'candidate-ahead':('This build is newer than the latest published release.',),
        'current':('You have the latest published version.',),
        'available-not-installed':('A verified update is available','A newer version is available'),
    }[relation]
    def readable_update_result():
        for item in window.descendants():
            if item.element_info.control_type not in ('Text','Group','DataItem') or not item.is_visible():continue
            if (value:=item.window_text()).startswith(expected):return value
    text=wait(readable_update_result,'Installed app did not agree with official public release metadata',23)
    wait(lambda:any(item.is_visible() and item.window_text().startswith(("You're using v"+candidate_version,'v'+candidate_version))
                    for item in window.descendants() if item.element_info.control_type in ('Text','Group','DataItem')),
         'Installed UI did not report current version v'+candidate_version,10)
    if relation=='available-not-installed':
        recorded_tag=tag.lstrip('v')
        wait(lambda:any(recorded_tag in item.window_text() and 'available' in item.window_text().lower()
                        for item in window.descendants() if item.is_visible()),
             'Installed app did not show the exact newer public release version',8)
    else:
        install_controllers=('Download and install','Update now')
        assert not any(item.is_visible() and item.window_text().startswith(install_controllers)
                       for item in window.descendants()), 'Public update install action was offered to a current or newer build'
    time.sleep(1.0)
    assert psutil.pid_exists(pid) and window.is_visible(),'App exited or restarted without update consent'
    assert digest(exe)==image_hash,'Installed executable changed during read-only public discovery'
    assert before=={entry.name for entry in cache.glob('update-*')},'Read-only discovery started staging an installer'
    active_labels=('Downloading and verifying the update','Starting update download','Downloading update','Update verified. Closing')
    assert not any(item.is_visible() and item.window_text().startswith(active_labels)
                   for item in window.descendants()),'Update progress visible without consent'
    capture(window,out/'rc-public-updates-discovery.png')
    return {'latest_release_tag':tag,'installed_version':candidate_version,'result':relation,
            'displayed_message':text,'automatic_install_started':False}


def prepare_host(window,cfg,env,out,expected_hash):
    window.set_focus()
    settings=action(window,'Settings')
    # A fresh Original restart already opens the General pane. The settings
    # tab strip can be collapsed, so do not require a separate visible tab.
    try:
        launcher=pick(window,'Set up in browser',('Button',),True,5)
    except AssertionError:
        try:settings.invoke()
        except Exception:settings.click_input()
        try:
            launcher=pick(window,'Set up in browser',('Button',),True,5)
        except AssertionError:
            general=pick(window,'General',('TabItem','Button','Text'),True,5)
            general.click_input()
            launcher=pick(window,'Set up in browser',('Button',),True,10)
    launcher.click_input()
    button=pick(window,'Prepare extension folder',('Button',),True,15)
    wait(button.is_enabled,'No standard-location browser available for registration',12)
    button.click_input()
    pick(window,'Extension package',('Text','Group'),True,18)
    registrations=[]
    for browser in BROWSERS:
        key=fr'Software\{browser}\NativeMessagingHosts\{HOST}'
        if value:=readreg(key):registrations.append((key,value))
    assert len(registrations)==1,'Installed app did not create exactly one optional native messaging registration'
    key,registered=registrations[0]
    manifest=Path(registered).resolve(strict=True)
    assert manifest.is_relative_to(cfg.resolve()),'Native host registered in wrong profile'
    spec=json.loads(manifest.read_text(encoding='utf-8-sig'))
    helper=Path(spec['path']).resolve(strict=True)
    assert spec['name']==HOST and spec['allowed_origins']==[ORIGIN] and spec['type']=='stdio'
    assert helper.is_relative_to(cfg.resolve()) and helper.suffix.lower()=='.exe'
    if expected_hash:assert digest(helper)==expected_hash.lower(),'Installed helper differs from build'
    extensions=list(cfg.rglob('selection-button.js'))
    assert len(extensions)==1 and (extensions[0].parent/'manifest.json').is_file(),'Bundled extension files missing'
    capture(window,out/'rc-bundled-browser-setup.png')
    # Exercise exact installed helper's real Windows native-message framing.
    # No browser profile or external network needed for this additional check.
    message=json.dumps({'links':['https://downloads.example.com/rc-distribution-check.zip']}).encode()
    response=subprocess.run([str(helper),ORIGIN],input=struct.pack('<I',len(message))+message,
                            stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,env=env,timeout=10).stdout
    assert len(response)>=4 and struct.unpack('<I',response[:4])[0]==len(response)-4
    assert json.loads(response[4:]).get('ok') is True
    return {'registration':key,'helper_sha256':digest(helper),'extension_script_sha256':digest(extensions[0])}


def main():
    if os.name!='nt' or os.environ.get('GITHUB_ACTIONS')!='true':
        raise RuntimeError('Real NSIS checks permitted only on a disposable Windows GitHub runner.')
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--candidate',type=Path,required=True)
    cli.add_argument('--baseline',type=Path,required=True)
    cli.add_argument('--baseline-sha256',default=BASELINE_SETUP_SHA256)
    cli.add_argument('--candidate-version',default=BASELINE_VERSION,type=release_version,help='Version embedded in the exact candidate and its installer (default: %(default)s)')
    cli.add_argument('--expect-candidate-ahead',action='store_true',help='Pre-publication gate: require public latest older than this candidate; no install action must be offered')
    cli.add_argument('--portable',type=Path,required=True)
    cli.add_argument('--expected-host-sha256')
    cli.add_argument('--out',type=Path,default=Path('qa-rc-install'))
    args=cli.parse_args()
    candidate=args.candidate.resolve(strict=True);baseline=args.baseline.resolve(strict=True)
    expected_hash=digest(args.portable.resolve(strict=True)) if args.portable else None
    assert digest(baseline)==args.baseline_sha256.lower()==BASELINE_SETUP_SHA256,'Official baseline installer SHA-256 mismatch'
    assert digest(candidate)!=digest(baseline),'Candidate is the original official baseline, not a separately built installer'
    assert readreg(UNINSTALL,'InstallLocation') is None,'Existing registered installation; refusing modification'
    registration_keys=[fr'Software\{b}\NativeMessagingHosts\{HOST}' for b in BROWSERS]
    assert not any(readreg(k) for k in registration_keys),'Existing native host registration; refusing modification'
    out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
    report={'candidate_source':os.environ.get('YWD_RELEASE_TESTED_SHA'),'package_run':os.environ.get('YWD_RELEASE_BUILD_RUN'),'baseline_version':BASELINE_VERSION,'candidate_version':args.candidate_version,
            'baseline_setup_sha256':digest(baseline),'candidate_setup_sha256':digest(candidate),'checks':{}}
    def passed(name):
        report['checks'][name]='pass';print('PASS '+name,flush=True)
    desktop=Desktop(backend='uia')
    with tempfile.TemporaryDirectory(prefix='ywd rc ',ignore_cleanup_errors=True) as temp:
        t=Path(temp);clean=t/'Clean install';upgrade=t/'Upgrade install'
        try:
            if args.portable:
                portable_dir=t/'Standalone portable';portable_dir.mkdir()
                standalone=portable_dir/'You-Want-Download-Portable.exe'
                standalone.write_bytes(args.portable.read_bytes())
                cfg,env=profile(t/'portable profile')
                try:
                    subprocess.Popen([str(standalone)],env=env,cwd=portable_dir)
                    window=window_for(desktop,standalone)
                    assert_mode(window,'original')
                    capture(window,out/'rc-standalone-portable-original.png')
                    assert readreg(UNINSTALL,'InstallLocation') is None,'Portable created installation registration'
                    passed('standalone-portable-launches-without-installation')
                finally:shutdown(standalone)
            run_setup(candidate,clean,args.candidate_version)
            cfg,env=profile(t/'clean profile')
            image_hash=digest(clean/EXE)
            if expected_hash:assert image_hash==expected_hash,'Installed executable differs from candidate portable'
            subprocess.Popen([str(clean/EXE)],env=env)
            window=window_for(desktop,clean/EXE)
            assert_mode(window,'original')
            assert not (cfg/'interface-design').exists() or (cfg/'interface-design').read_text().strip()=='original'
            capture(window,out/'rc-clean-installed-original.png');passed('real-nsis-clean-install-original-default')
            try:
                report['public_update_discovery']=public_update_check(window,clean/EXE,image_hash,env,out,args.candidate_version,args.expect_candidate_ahead)
                passed('public-update-channel-read-only-discovery')
            except Exception as exc:
                report['public_update_discovery']={'failure':str(exc)}
                print('FAIL public update discovery: '+str(exc),flush=True)
            uninstall(clean)
            assert (cfg/'startup-choice-v1').is_file(), 'Uninstall deleted isolated user profile'
            passed('real-nsis-uninstall-keeps-profile')

            run_setup(baseline,upgrade,BASELINE_VERSION)
            baseline_app_hash=digest(upgrade/EXE)
            assert baseline_app_hash==BASELINE_EXE_SHA256,'Official .36 installed executable does not equal its verified public portable'
            assert baseline_app_hash!=image_hash,'Official and candidate binaries are identical'
            p=t/'upgrade profile';cfg,env=profile(p)
            settings,old,completed,file_hash=fixture(cfg,p)
            subprocess.Popen([str(upgrade/EXE)],env=env)
            window=window_for(desktop,upgrade/EXE)
            assert_mode(window,'original')
            pick(window,'Select Upgrade completed proof.bin',('CheckBox','DataItem','Text'),True,18)
            assert_retained(settings,old,completed,file_hash)
            window=change(desktop,window,upgrade/EXE,cfg,'v2')
            assert_retained(settings,old,completed,file_hash)
            capture(window,out/'rc-official-baseline-v2-before-upgrade.png');passed('official-0.5.36-launch-with-existing-profile-and-v2-selection')
            shutdown(upgrade/EXE)

            run_setup(candidate,upgrade,args.candidate_version)
            assert digest(upgrade/EXE)==image_hash,'In-place setup did not install the same candidate binary'
            assert_retained(settings,old,completed,file_hash)
            subprocess.Popen([str(upgrade/EXE)],env=env)
            window=window_for(desktop,upgrade/EXE)
            assert_mode(window,'v2')
            pick(window,'Select Upgrade completed proof.bin',('CheckBox','DataItem','Text'),True,18)
            assert (cfg/'interface-design').read_text().strip()=='v2'
            capture(window,out/'rc-upgraded-installed-v2.png')
            passed('in-place-upgrade-retains-history-queue-settings-and-selected-v2')
            pick(window,'Select Upgrade completed proof.bin',('CheckBox','DataItem','Text'),True,18)
            pick(window,'Select Upgrade queued proof.zip',('CheckBox','DataItem','Text'),True,10)
            assert_retained(settings,old,completed,file_hash)
            capture(window,out/'rc-upgraded-installed-v2.png')
            # The compact V2 Downloads view may hide queue shortcuts. Inspect
            # the explicit Queues screen, including across UIA text/heading roles.
            try:
                action(window,'Queues')
                queue=wait(lambda:next((item for item in window.descendants()
                    if item.is_visible() and 'Upgrade retained queue' in item.window_text()),None),
                    'The retained queue name was not exposed in the V2 Queues screen',12)
                report['retained_queue_uia_role']=queue.element_info.control_type
                capture(window,out/'rc-upgraded-installed-v2-queue.png')
                passed('upgraded-v2-exposes-retained-queue-in-queues-screen')
            except Exception as exc:
                report['retained_queue_screen_failure']=str(exc)
                print('FAIL retained V2 queue UI: '+str(exc),flush=True)
                capture(window,out/'rc-upgraded-v2-queue-diagnostic.png')
                report['retained_queue_visible_labels']=[(item.element_info.control_type,item.window_text())
                    for item in window.descendants() if item.is_visible() and item.window_text()][:100]
            action(window,'All downloads')
            window=change(desktop,window,upgrade/EXE,cfg,'original')
            pick(window,'Select Upgrade completed proof.bin',('CheckBox','DataItem','Text'),True,18)
            assert_retained(settings,old,completed,file_hash)
            passed('installed-original-v2-original-real-restarts-retain-profile')
            report['native_host']=prepare_host(window,cfg,env,out,args.expected_host_sha256)
            passed('installed-bundled-extension-and-native-host-registration')
            child=wait(lambda:next((w for w in desktop.windows(title='You Want Download - Review browser downloads') if w.is_visible()),None),
                       'Production app did not open the native review after shipped host handoff',20)
            try:
                pick(child,'rc-distribution-check.zip',('CheckBox','DataItem','Text'),True,10)
                capture(child,out/'rc-installed-native-import.png')
            finally:child.close()
            passed('shipped-native-host-opens-installed-independent-review')
            report['installed_executable_sha256']=image_hash
            assert 'failure' not in report.get('public_update_discovery',{}),'Public update discovery unverified; see separate result'
            assert 'retained_queue_screen_failure' not in report,'Retained V2 queue UI unverified; see diagnostic'
        except Exception as exc:
            report['failure']=str(exc)
            raise
        finally:
            (out/'installer-qa.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
            for path in (clean,upgrade):
                try:uninstall(path)
                except Exception as exc:print('Cleanup: '+str(exc),flush=True)
            for key in registration_keys:
                path=readreg(key)
                if path and Path(path).resolve().is_relative_to(t.resolve()):
                    winreg.DeleteKey(winreg.HKEY_CURRENT_USER,key)


if __name__=='__main__':
    main()
