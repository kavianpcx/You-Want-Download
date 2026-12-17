"""Start the exact uninstrumented owner ZIP binary on an isolated Windows runner."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from pywinauto import Desktop
from windows_design_v2_qa import click, pick, wait
from windows_portable_capture import NativeManifest, record_region


def main():
    if os.name != 'nt' or os.environ.get('GITHUB_ACTIONS') != 'true':
        raise RuntimeError('Isolated Windows Actions only')
    exe = Path(sys.argv[1]).resolve(strict=True)
    file_hash = hashlib.sha256(exe.read_bytes()).hexdigest()
    assert file_hash == exe.with_name('SHA256SUMS.txt').read_text().split()[0]
    out = Path('qa-design-v2/owner-portable')
    out.mkdir(exist_ok=True, parents=True)
    manifest=NativeManifest(out/'CAPTURE-MANIFEST.json',exe)
    results = {'sha256': file_hash, 'commit': exe.with_name('COMMIT.txt').read_text().strip(), 'checks': {}}
    with tempfile.TemporaryDirectory(prefix='ywd-premium-owner-', ignore_cleanup_errors=True) as temp:
        profile = Path(temp)
        appdata = profile / 'AppData'
        config = appdata / 'YouWantDownload'
        config.mkdir(parents=True)
        (profile / 'Downloads').mkdir()
        (config / 'startup-choice-v1').write_text('dismissed\n')
        pref = config / 'interface-design'
        windows = Desktop(backend='uia')
        def new_window(previous):
            return wait(lambda: next((w for w in windows.windows(title='You Want Download')
                if w.is_visible() and w.element_info.process_id != previous), None),
                'Native app window did not appear', 40)
        def screenshot(w, name):
            png=out/(name+'.png')
            w.capture_as_image().save(png)
            manifest.add_window(png,w,name,'classic','en')
        def choose(w, design):
            w.set_focus()
            click(w, 'Settings', ('Button',), True)
            click(w, 'Appearance', ('Button', 'TabItem'), True)
            screenshot(w, 'selector-before-' + design)
            # Record the real chooser and confirmation while the native
            # application owns the foreground; don't include unrelated
            # desktop pixels during the process replacement.
            r=w.rectangle()
            clip=out/('motion-interface-picker-'+design+'.mp4')
            if design=='v2':
                with record_region(clip,(r.left,r.top,r.width(),r.height())):
                    click(w, 'Version 2', ('Button',), True)
                    pick(w,'Apply and restart',('Button',),True,8)
                    screenshot(w,'interface-switch-confirmation')
            else:click(w,'Original',('Button',),True)
            click(w, 'Apply and restart', ('Button',), True)
            window = new_window(w.element_info.process_id)
            wait(lambda: pref.read_text().strip() == design, 'Design preference not persisted')
            return window
        env = dict(os.environ, APPDATA=str(appdata), USERPROFILE=str(profile))
        proc = subprocess.Popen([str(exe)], env=env)
        try:
            w = new_window(-1)
            pick(w, 'Tasks', ('Button', 'MenuItem', 'Group', 'Text'), True, 30)
            results['checks']['cleanOriginalDefault'] = 'pass'
            screenshot(w, 'original')
            w = choose(w, 'v2')
            pick(w, 'Search or paste a link', ('Button',), True, 30)
            pick(w, 'No downloads yet', ('Text', 'DataItem'), True, 15)
            screenshot(w, 'v2-empty')
            results['checks']['restartIntoV2'] = 'pass'
            w = choose(w, 'original')
            pick(w, 'Tasks', ('Button', 'MenuItem', 'Group', 'Text'), True, 30)
            screenshot(w, 'return-to-original')
            results['checks']['returnToOriginal'] = 'pass'
        finally:
            subprocess.run(['taskkill', '/IM', exe.name, '/F'], capture_output=True, check=False)
            results['recordings']=[v.name for v in out.glob('motion-interface-picker-*.mp4')]
            (out / 'unmodified-portable.json').write_text(json.dumps(results, indent=2))
    print('PASS: exact owner binary, SHA-256, native startup and both design transitions.')


if __name__ == '__main__':
    main()
