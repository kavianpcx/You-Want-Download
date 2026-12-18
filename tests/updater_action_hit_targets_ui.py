"""Real DOM hit targets cannot turn Check/Open releases into install consent."""
from functools import partial
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread
import time

from everyday_ui_smoke import BRIDGE, QuietHandler
from playwright.sync_api import sync_playwright


PORTABLE_UPDATE = """
const beforeState = go.main.App.State;
go.main.App.State = async () => ({...await beforeState(), version:'0.5.37', installedUpdateNotifications:true});
go.main.App.InterfaceDesign = async () => MODE;
const offer = {status:'available', version:'v0.5.38', canInstall:true, message:'A verified update is available to install.'};
fixture.checks = 0;
go.main.App.CheckUpdate = async () => {
    fixture.checks++;
    if (fixture.checks === 1) return new Promise(resolve => fixture.releaseOffer = () => resolve(offer));
    return offer;
};
go.main.App.InstallUpdate = async () => {
    fixture.calls.push(['update-install']);
    return {status:'error', message:'Pause or finish active downloads before installing the update.'};
};
go.main.App.OpenReleases = async () => {fixture.calls.push(['update-releases']);};
"""


def expect_native_state(page, predicate):
    until = time.monotonic() + 8
    while time.monotonic() < until:
        if page.evaluate(predicate):
            return
        time.sleep(.025)
    raise AssertionError(f"DOM and updater fixture never reached {predicate}")


def center(rect):
    assert rect
    return rect['x'] + rect['width']/2, rect['y'] + rect['height']/2


def button_at(page, point):
    return page.evaluate('([x,y])=>document.elementFromPoint(x,y)?.closest("button")?.id', point)


def same_rect(first, second, name):
    assert first and second and all(abs(first[key] - second[key]) <= 1 for key in first), (
        name, first, second
    )


def run_case(browser, url, mode, language, width, height):
    page = browser.new_page(viewport={'width': width, 'height': height}, reduced_motion='reduce')
    try:
        page.add_init_script(BRIDGE + PORTABLE_UPDATE.replace('MODE;', repr(mode) + ';'))
        page.goto(url)
        expect_native_state(page, '()=>typeof fixture.releaseOffer==="function"')
        page.evaluate('language=>window.ywdSetLanguage(language)', language)
        page.locator('.nav-btn[data-view=updates]').click()
        check = page.locator('#check-update')
        install = page.locator('#install-update')
        releases = page.locator('#visit-release')
        reserve = page.locator('.update-install-reserve')
        assert reserve.get_attribute('aria-hidden') == 'true' and not reserve.is_visible()
        assert not install.is_visible() and install.get_attribute('hidden') is not None
        before_check, before_releases = check.bounding_box(), releases.bounding_box()
        old_check, old_releases = center(before_check), center(before_releases)
        assert button_at(page, old_check) == 'check-update'
        assert button_at(page, old_releases) == 'visit-release'
        page.evaluate('()=>fixture.releaseOffer()')
        install.wait_for()
        assert not page.evaluate('()=>fixture.calls.some(c=>c[0]==="update-install")')
        # The background offer must neither slide Install over a prior target
        # nor move the already visible Check/Open Releases controls.
        same_rect(before_check, check.bounding_box(), 'Check/offer')
        assert button_at(page, old_check) == 'check-update'
        assert button_at(page, old_releases) != 'install-update'
        # Dismiss via the actual toast, then click the original physical Check
        # coordinates. The second request proves Check, not Install, was invoked.
        page.locator('#update-notice-no').click()
        page.mouse.click(*old_check)
        expect_native_state(page, '()=>fixture.checks===2')
        install.wait_for()
        assert not page.evaluate('()=>fixture.calls.some(c=>c[0]==="update-install")')
        before_install = install.bounding_box()
        click_install = center(before_install)
        assert button_at(page, click_install) == 'install-update'
        page.mouse.click(*click_install)
        expect_native_state(page, '()=>fixture.calls.filter(c=>c[0]==="update-install").length===1')
        status = page.locator('#updates-screen')
        expect_native_state(page, '()=>document.querySelector("#updates-screen").dataset.updateState==="failure"')
        same_rect(before_install, install.bounding_box(), 'Install/failed')
        same_rect(before_check, check.bounding_box(), 'Check/failed')
        assert status.is_visible()
        print(f"PASS {mode}/{language} {width}x{height}: stable Check and Install targets")
    finally:
        page.close()


def main():
    directory = Path(__file__).resolve().parents[1] / 'frontend' / 'dist'
    handler = partial(QuietHandler, directory=directory)
    with ThreadingHTTPServer(('127.0.0.1', 0), handler) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            url = f'http://127.0.0.1:{server.server_port}/?existing'
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True, executable_path=os.getenv('CHROMIUM_EXECUTABLE'),
                                             args=['--no-sandbox'])
                for mode in ('original', 'v2'):
                    for language in ('en', 'de', 'fa'):
                        for width, height in ((800, 560), (1010, 660), (1440, 900)):
                            run_case(browser, url, mode, language, width, height)
                browser.close()
        finally:
            server.shutdown()


if __name__ == '__main__':
    main()
