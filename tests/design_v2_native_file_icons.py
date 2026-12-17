"""Common asset tests: request de-duplication, stale tiles, safe image fallback."""
from functools import partial
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from pathlib import Path
from threading import Thread
import os
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1]
with ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory=ROOT/'frontend'/'dist')) as server:
    Thread(target=server.serve_forever,daemon=True).start()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
        page=browser.new_page()
        page.route('**/file-icon-probe',lambda route:route.fulfill(content_type='text/html',body='<html><script defer src="/file-icons.js"></script><body><span id="a"></span><span id="b"></span><span id="c"></span><span id="d"></span></body></html>'))
        page.add_init_script("""window.calls=[];window.finish={};window.go={main:{App:{
          DownloadTypeIcon(suffix){ calls.push(suffix); return new Promise(resolve=>finish[suffix]=resolve) }
        }}};""")
        page.goto(f'http://127.0.0.1:{server.server_port}/file-icon-probe')
        page.evaluate("""() => {
          const f=window.ywdFileIcons.render;
          const by=id=>document.getElementById(id);
          f(by('a'),'work.part01.RAR','archives');
          f(by('b'),'work.part02.rar','archives');
          f(by('c'),'notes.pdf','documents');
          f(by('d'),'workspace.zip','archives');
          f(by('a'),'rename.mp4','video'); // pending RAR callback must not retheme this recycled node
        }""")
        assert page.evaluate('calls')==['rar','pdf','zip'], page.evaluate('calls')
        expect(page.locator('#a svg')).to_have_count(1)
        png='data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGPQyfv/HwAE/AKZA3hCDgAAAABJRU5ErkJggg=='
        page.evaluate("png=>{window.qaPng=png;finish.rar(png);finish.pdf('https://outside.test/forbidden.png');finish.zip('')}",png)
        page.wait_for_function("() => !!finish.mp4")
        expect(page.locator('#b')).to_have_attribute('data-native-file-icon','rar')
        expect(page.locator('#a svg')).to_have_count(1)
        expect(page.locator('#c svg')).to_have_count(1)
        page.evaluate("finish.mp4(qaPng)")
        expect(page.locator('#a')).to_have_attribute('data-native-file-icon','mp4')
        page.evaluate("window.ywdFileIcons.render(document.getElementById('b'),'different.rar','archives')")
        expect(page.locator('#b')).to_have_attribute('data-native-file-icon','rar')
        assert page.evaluate('calls')==['rar','pdf','zip','mp4']
        page.evaluate("""window.ywdFileIcons.render(document.getElementById('d'),'renamed.avi','video')""")
        page.wait_for_function("() => !!finish.avi")
        page.evaluate("finish.avi('data:image/png;base64,aW52YWxpZA==')")
        expect(page.locator('#d svg')).to_have_count(1)
        assert not page.locator('#d').get_attribute('data-native-file-icon')
        hd=browser.new_page(viewport={'width':800,'height':560}, device_scale_factor=2)
        hd.clock.install()
        hd.route('**/file-icon-probe',lambda route:route.fulfill(content_type='text/html',body='<html><script defer src="/file-icons.js"></script><body><span id="icon"></span><span id="second"></span></body></html>'))
        hd.add_init_script("""window.calls=[];window.finish={};window.go={main:{App:{
          DownloadTypeIconAt(suffix,size,refresh){calls.push([suffix,size,refresh]);return new Promise(resolve=>finish[suffix]=resolve)}
        }}};""")
        hd.goto(f'http://127.0.0.1:{server.server_port}/file-icon-probe')
        hd.evaluate("""() => {
            window.ywdFileIcons.render(document.getElementById('icon'),'archive.part01.rar','archives');
            window.ywdFileIcons.render(document.getElementById('second'),'archive.part02.rar','archives');
        }""")
        assert hd.evaluate('calls')==[['rar',64,False]]
        hd.evaluate("png=>finish.rar(png)",png)
        expect(hd.locator('#icon')).to_have_attribute('data-native-file-icon','rar')
        hd.clock.fast_forward(4000)
        hd.evaluate("dispatchEvent(new Event('focus'))")
        expect(hd.locator('#icon img')).to_have_count(1)
        assert hd.evaluate('calls')==[['rar',64,False],['rar',64,True]]
        hd.evaluate("finish.rar('')")
        expect(hd.locator('#icon svg')).to_have_count(1)
        expect(hd.locator('#second svg')).to_have_count(1)
        assert hd.evaluate('calls')==[['rar',64,False],['rar',64,True]]
        browser.close()
    server.shutdown()
print('PASS: shared file icons are bounded, asynchronous, state-safe, and fallback-only for untrusted/invalid responses')
