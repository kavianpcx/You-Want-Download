"""Browser integration for real frontend assets with a controlled native bridge."""
from functools import partial
from pathlib import Path
from threading import Thread
from http.server import ThreadingHTTPServer
import os
from playwright.sync_api import sync_playwright, expect
from everyday_ui_smoke import QuietHandler, BRIDGE


def select_native_language_control(page, language):
    page.locator('.select-control:has(#v2-settings-language) .select-trigger').click()
    page.locator(f'.select-options:not([hidden]) [data-value="{language}"]').click()


class Handler(QuietHandler):
    def do_GET(self):
        if self.path.split('?')[0] != '/':
            return super().do_GET()
        source = (Path(self.directory)/'index.html').read_text()
        payload = source.encode()
        self.send_response(200)
        self.send_header('Content-Type','text/html; charset=utf-8')
        self.send_header('Content-Length',str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def shell(base, browser, v2):
    page = browser.new_page(viewport={'width': 1000,'height':650})
    page.on('pageerror', lambda e: print('UI ERROR:', e))
    page.add_init_script(BRIDGE+'''
const selectedDesign = ''' + ('"v2"' if v2 else '"original"') + ''';
window.go.main.App.InterfaceDesign=async()=>selectedDesign;
window.go.main.App.NetworkInterfaces=async()=>[];
const snapshotForSettings=window.go.main.App.State;
window.go.main.App.State=async()=>({...await snapshotForSettings(),version:'0.5.33'});
window.go.main.App.ApplyInterfaceDesign=async next=>fixture.calls.push(['switch', next]);
window.go.main.App.ConfirmInterfaceDesignReady=async()=>{};
fixture.nextUpdate='current';
window.go.main.App.CheckUpdate=async()=>{
 if(fixture.nextUpdate==='deferred')return new Promise(resolve=>fixture.finishCheck=resolve);
 if(fixture.nextUpdate==='current')return {status:'current',message:'You are up to date.'};
 if(fixture.nextUpdate==='newer')return {status:'newer',message:'This build is newer than the latest published release.'};
 if(fixture.nextUpdate==='failure')return {status:'error',message:'Could not check for releases.'};
 return {status:'available',message:'A fixture update is available.',canInstall:fixture.nextUpdate!=='unsupported',version:'v9.0.0'};
};
window.go.main.App.InstallUpdate=async()=>new Promise(resolve=>fixture.finishInstall=resolve);
window.go.main.App.WindowClose=async()=>fixture.calls.push(['close-window']);
fixture.updateProgress=(phase,downloaded,total)=>hooks['update:progress']?.({phase,downloaded,total});

''')
    page.goto(base)
    page.evaluate('window.ywdStartupReady')
    page.locator('[data-view="settings"]').first.click()
    return page


def run(base):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
        original=shell(base,browser,False)
        expect(original.locator('.v2-settings-nav')).to_have_count(0)
        original.get_by_role('tab',name='Appearance').click()
        expect(original.locator('#v2-design-picker')).to_be_visible()
        original.get_by_role('button',name='Version 2',exact=True).click()
        original.get_by_role('button',name='Cancel',exact=True).click()
        expect(original.locator('.v2-switch-dialog')).to_have_count(0)
        original.locator('[data-settings-tab="connection"]').click()
        routing=original.locator('#settings-network-mode').locator('xpath=ancestor::div[contains(@class,"setting-card")]')
        expect(routing.get_by_role('heading',name='Routing mode')).to_be_visible()
        expect(routing.get_by_text('System default uses OS routing.',exact=False)).to_be_visible()
        original.locator('[data-settings-tab="save"]').click()
        split=original.locator('#settings-separate-programs')
        folder=original.locator('#settings-programs-dir')
        expect(folder).to_be_disabled()
        split.check()
        expect(folder).to_be_enabled()
        split.uncheck()
        expect(folder).to_be_disabled()
        original.locator('[data-view="updates"]').first.click()
        original.evaluate("fixture.nextUpdate='newer'")
        original.locator('#check-update').click()
        expect(original.locator('#updates-screen')).to_have_attribute('data-update-state','newer')
        expect(original.locator('#update-status')).to_have_text('This build is newer than the latest published release.')
        expect(original.locator('#install-update')).to_be_hidden()
        original.close()
        page=shell(base,browser,True)
        expect(page.get_by_role('tab',name='Appearance')).to_be_visible()
        for control in ('#browser-ext-setup','#v2-settings-language'):
            row=page.locator(control).locator('xpath=ancestor::div[contains(@class,"setting-card")]')
            expect(row.locator('.v2-setting-row-icon')).to_have_count(0)
        page.locator('#settings-autopaste').uncheck()
        page.wait_for_function("()=>fixture.calls.some(([op,s])=>op==='save-settings'&&s.autoPaste===false)")
        receipt=page.locator('#settings-saved-hint')
        expect(receipt).to_have_attribute('data-save-result','saved')
        toggle=page.get_by_role('switch',name='Read links from clipboard')
        size=toggle.bounding_box()
        assert size and size['width']==36 and size['height']==20,size
        page.emulate_media(reduced_motion='reduce')
        assert toggle.evaluate("el=>getComputedStyle(el,'::after').transitionProperty")=='none'
        page.evaluate("fixture.settingReject=true")
        toggle.check()
        expect(receipt).to_have_attribute('data-save-result','error')
        assert not page.evaluate("fixture.calls.some(([op,s])=>op==='save-settings'&&s.autoPaste===true)")
        page.evaluate("fixture.settingReject=false")
        toggle.uncheck()
        toggle.check()
        expect(receipt).to_have_attribute('data-save-result','saved')
        assert page.evaluate("fixture.calls.some(([op,s])=>op==='save-settings'&&s.autoPaste===true)")

        page.get_by_role('tab',name='Appearance').click()
        expect(page.get_by_role('button',name='Original',exact=True)).to_be_visible()
        expect(page.get_by_role('button',name='Back to Original design',exact=True)).to_have_count(0)
        page.get_by_role('button',name='Original',exact=True).click()
        expect(page.get_by_role('dialog')).to_be_visible()
        page.get_by_role('button',name='Cancel',exact=True).click()
        for width, height, max_cols in ((1440,900,3),(1024,690,3),(800,560,3)):
            page.set_viewport_size({'width':width,'height':height})
            metrics=page.locator('.appearance-choices:has([name="app-theme"])').evaluate("""el=>{
                const rect=el.getBoundingClientRect();
                const tiles=[...el.querySelectorAll('.appearance-choice')].map(e=>e.getBoundingClientRect());
                return {cols:getComputedStyle(el).gridTemplateColumns.split(' ').length, count:tiles.length,
                    fits:tiles.every(t=>t.width>0&&t.left>=rect.left-.1&&t.right<=rect.right+.1)};
            }""")
            assert metrics['count']==6 and metrics['fits'] and 1<=metrics['cols']<=max_cols, metrics
            if width==1440: assert metrics['cols']==3,metrics
            if width==800: assert metrics['cols']==2,metrics
        settings_tabs=page.locator('.v2-settings-nav [role="tablist"]')
        expect(settings_tabs).to_have_attribute('aria-orientation','horizontal')
        page.locator('[data-settings-tab="appearance"]').focus()
        page.keyboard.press('ArrowRight')
        expect(page.locator('[data-settings-tab="downloads"]')).to_be_focused()
        page.keyboard.press('ArrowLeft')
        expect(page.locator('[data-settings-tab="appearance"]')).to_be_focused()
        page.set_viewport_size({'width':1440,'height':900})
        expect(settings_tabs).to_have_attribute('aria-orientation','vertical')
        page.keyboard.press('ArrowDown')
        expect(page.locator('[data-settings-tab="downloads"]')).to_be_focused()
        page.keyboard.press('ArrowUp')
        expect(page.locator('[data-settings-tab="appearance"]')).to_be_focused()

        page.locator('input[name="app-theme"][value="matrix"]').check()
        expect(page.locator('html')).to_have_attribute('data-theme','matrix')
        page.get_by_role('button',name='Revert',exact=True).click()
        expect(page.locator('html[data-theme="matrix"]')).to_have_count(0)
        page.get_by_role('tab',name='Downloads').click()
        stepper=page.locator('#settings-segments + .v2-number-stepper')
        expect(stepper.locator('output')).to_have_text('4')
        stepper.get_by_role('button',name='Increase · Connections per download').click()
        expect(stepper.locator('output')).to_have_text('8')
        page.wait_for_function("()=>fixture.calls.some(([op,s])=>op==='save-settings'&&s.segments===8)")
        stepper.get_by_role('button',name='Decrease · Connections per download').click()
        expect(stepper.locator('output')).to_have_text('4')
        page.wait_for_function("()=>fixture.calls.some(([op,s])=>op==='save-settings'&&s.segments===4)")
        page.get_by_role('tab',name='Network').click()
        proxy=page.locator('#v2-proxy-draft')
        adaptive=page.get_by_role('switch',name='Adaptive connections')
        expect(adaptive).to_be_visible()
        adaptive.check()
        page.wait_for_function("()=>fixture.calls.some(([op,s])=>op==='save-settings'&&s.segmentsAuto===true)")
        # Exercise the native select's change handler underneath the enhanced picker.
        mode=page.locator('#settings-network-mode')
        routing=mode.locator('xpath=ancestor::div[contains(@class,"setting-card")]')
        expect(routing.get_by_role('heading',name='Routing mode')).to_be_visible()
        expect(routing.get_by_text('System default uses OS routing.',exact=False)).to_be_visible()
        mode.evaluate("(select)=>{select.value='combine';select.dispatchEvent(new Event('change',{bubbles:true}))}")
        page.wait_for_function("()=>fixture.calls.some(([op,s])=>op==='save-settings'&&s.networkMode==='combine')")
        proxy.fill('https://localhost:1151')
        page.get_by_role('button',name='Apply proxy',exact=True).click()
        expect(page.get_by_text('Select System default routing before applying a proxy.')).to_be_visible()
        assert mode.input_value() == 'combine'
        assert page.locator('#settings-proxy').input_value() == ''
        mode.evaluate("(select)=>{select.value='system';select.dispatchEvent(new Event('change',{bubbles:true}))}")
        expect(page.locator('#network-controls')).to_be_hidden()
        proxy.fill('http://placeholder-user:placeholder-secret@localhost:1151')
        page.get_by_role('button',name='Apply proxy',exact=True).click()
        expect(page.get_by_text('Enter an HTTP, HTTPS or SOCKS5 URL without credentials.')).to_be_visible()
        assert not page.evaluate("()=>fixture.calls.some(([op,s])=>op==='save-settings'&&s.proxyUrl?.includes('@'))")
        proxy.fill('https://localhost:1151')
        assert page.locator('#settings-proxy').input_value() == ''
        page.get_by_role('button',name='Apply proxy',exact=True).click()
        page.wait_for_function("()=>fixture.calls.some(([op,s])=>op==='save-settings'&&s.proxyUrl==='https://localhost:1151')")
        page.get_by_role('searchbox',name='Search settings').fill('zz genuine no results zz')
        expect(page.get_by_text('No settings found')).to_be_visible()
        page.get_by_role('searchbox',name='Search settings').fill('')
        expect(proxy).to_be_visible()
        for width in (800,1024,1440):
            page.set_viewport_size({'width':width,'height':650})
            for name in ('General','Appearance','Downloads','Files','Network'):
                page.get_by_role('tab',name=name,exact=True).click()
                bounds=page.locator('#settings-form').evaluate('(form)=>({width:form.clientWidth, scroll:form.scrollWidth})')
                assert bounds['scroll'] <= bounds['width']+1,(name,width,bounds)
                if name in ('Files','Network'):
                    for row in page.locator('#settings-screen .path-card:visible').all():
                        geometry=row.evaluate("""el=>{
                            const r=el.getBoundingClientRect(), l=el.querySelector('.setting-info').getBoundingClientRect(), p=el.querySelector('.setting-path').getBoundingClientRect();
                            return {height:r.height,compactGap:p.top-l.bottom,inlineGap:getComputedStyle(el).direction==='rtl'?l.left-p.right:p.left-l.right,
                                controlsFit:p.left>=r.left-1&&p.right<=r.right+1&&p.bottom<=r.bottom+1};
                        }""")
                        assert geometry['height']<150 and geometry['controlsFit'],(name,width,geometry)
                        assert 8<=geometry['compactGap']<=17 or geometry['inlineGap']>=8,(name,width,geometry)

        page.locator('[data-settings-tab="general"]').click()
        for code in ('fa','ar','de','fr','es','tr','ja','ko','zh-Hans','en'):
            select_native_language_control(page, code)
            expect(page.locator('html')).to_have_attribute('lang',code)
            expect(page.locator('html')).to_have_attribute('dir','rtl' if code in ('fa','ar') else 'ltr')
            if code in ('fa','ar'):
                page.set_viewport_size({'width':800,'height':560})
                expect(settings_tabs).to_have_attribute('aria-orientation','horizontal')
                page.locator('[data-settings-tab="general"]').focus()
                page.keyboard.press('ArrowLeft')
                expect(page.locator('[data-settings-tab="appearance"]')).to_be_focused()
                page.keyboard.press('ArrowRight')
                expect(page.locator('[data-settings-tab="general"]')).to_be_focused()
                page.set_viewport_size({'width':1440,'height':900})
            page.locator('[data-settings-tab="appearance"]').click()
            expect(page.locator('#v2-design-picker')).to_be_visible()
            page.locator('[data-settings-tab="general"]').click()
        page.close()
        update_page=shell(base,browser,True)
        update_page.locator('[data-view="updates"]').first.click()
        screen=update_page.locator('#updates-screen')
        expect(screen.locator('.v2-update-installed')).to_be_visible()
        expect(screen.get_by_role('heading',name='Official releases')).to_be_visible()
        expect(screen.locator('.v2-update-design')).to_have_count(0)
        expect(screen.locator('#install-update')).to_be_hidden()
        def update_state(name):
            expect(screen).to_have_attribute('data-update-state',name)
            if directory := os.environ.get('YWD_V2_SETTINGS_CAPTURE_DIR'):
                dest=Path(directory);dest.mkdir(parents=True,exist_ok=True)
                update_page.screenshot(path=str(dest/f'updates-{name}.png'),animations='disabled')
        update_page.set_viewport_size({'width':1440,'height':900})
        update_page.evaluate("fixture.nextUpdate='deferred'")
        update_page.locator('#check-update').click()
        update_state('checking')
        update_page.evaluate("fixture.finishCheck({status:'current',message:'You are up to date.'})")
        update_state('current')
        for w,h in ((800,560),(1024,690),(1440,900)):
            update_page.set_viewport_size(dict(width=w,height=h))
            button=screen.locator('#check-update')
            assert button.evaluate('''b=>{
              const r=b.getBoundingClientRect();
              const app=b.closest('.update-card').querySelector('.v2-update-installed').getBoundingClientRect();
              const description=b.closest('.v2-updates-summary').querySelector('.v2-update-description').getBoundingClientRect();
              return [app.bottom<=r.top,r.right<=innerWidth,r.left>=0,r.bottom<=innerHeight,
                r.top>=description.bottom || r.left>=description.right || r.right<=description.left,
                b.contains(document.elementFromPoint(r.left+r.width/2,r.top+r.height/2))].every(Boolean)
            }'''),(w,h)
        for fixture_name in ('newer','failure','unsupported','available'):
            update_page.evaluate('status=>fixture.nextUpdate=status',fixture_name)
            update_page.locator('#check-update').click()
            update_state('unreachable' if fixture_name=='failure' else fixture_name)
            if fixture_name=='failure':
                expect(screen.get_by_role('heading',name='Could not check for updates')).to_be_visible()
                expect(screen.get_by_role('heading',name='Up to date')).to_have_count(0)
                expect(screen.locator('#install-update')).to_be_hidden()
            if fixture_name=='newer':
                expect(screen.get_by_role('heading',name='Newer than public release')).to_be_visible()
                expect(screen.get_by_role('heading',name='Up to date')).to_have_count(0)
                expect(screen.locator('#install-update')).to_be_hidden()
        expect(screen.locator('#update-status')).to_contain_text('This does not establish a trusted publisher signature.')
        update_page.locator('#install-update').click()
        update_page.evaluate("fixture.updateProgress('downloading', 60, 100)")
        update_state('downloading')
        expect(update_page.locator('#update-progress-bar')).to_have_attribute('value','60')
        update_page.evaluate("fixture.updateProgress('verifying',100,100)")
        update_state('verifying')
        update_page.evaluate("fixture.finishInstall({status:'ready',message:'Update verified. Closing the app to install.'})")
        update_state('ready')
        expect(screen.get_by_role('heading',name='Integrity checked')).to_be_visible()
        assert update_page.evaluate("fixture.calls.some(([op])=>op==='close-window')")
        update_page.close()
        if capture_dir := os.environ.get('YWD_V2_SETTINGS_CAPTURE_DIR'):
            out=Path(capture_dir)
            out.mkdir(parents=True,exist_ok=True)
            shots=shell(base,browser,True)
            shots.set_viewport_size({'width':1440,'height':900})
            for name in ('General','Appearance','Downloads','Files','Network'):
                shots.get_by_role('tab',name=name,exact=True).click()
                shots.screenshot(path=str(out/f'settings-{name.lower()}.png'),animations='disabled')
            shots.locator('[data-view="updates"]').first.click()
            expect(shots.get_by_text('Try Design Version 2')).to_have_count(0)
            expect(shots.locator('#updates-screen')).to_be_visible()
            shots.screenshot(path=str(out/'updates.png'),animations='disabled')
            shots.locator('[data-view="settings"]').first.click()
            shots.locator('[data-settings-tab="general"]').click()
            select_native_language_control(shots, 'fa')
            expect(shots.locator('html')).to_have_attribute('dir','rtl')
            shots.screenshot(path=str(out/'settings-general-rtl.png'),animations='disabled')
            shots.close()
        browser.close()


if __name__ == '__main__':
    directory=Path(__file__).resolve().parents[1]/'frontend'/'dist'
    with ThreadingHTTPServer(('127.0.0.1',0),partial(Handler,directory=directory)) as server:
        Thread(target=server.serve_forever,daemon=True).start()
        try:
            run(f'http://127.0.0.1:{server.server_port}/')
            print('PASS: Original picker, active V2 Settings tabs/search/appearance and autosave/proxy')
        finally:
            server.shutdown()
