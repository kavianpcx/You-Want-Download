"""Browser smoke test for the production Add URL dialog and Wails bridge contract."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread
from playwright.sync_api import expect, sync_playwright


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def run(port):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            headless=True, executable_path=os.environ.get("CHROMIUM_EXECUTABLE"), args=["--no-sandbox"]
        )
        page = browser.new_page(viewport={"width":790,"height":580})
        page.set_default_timeout(7000)
        errors, remote = [], []
        base = f"http://127.0.0.1:{port}/"
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("request", lambda request: remote.append(request.url) if not request.url.startswith(base) else None)
        page.add_init_script(r"""
          const handlers = {};
          window.runtime = {EventsOn: (name, fn) => {handlers[name]=fn}};
          window.fixture = {checks:[], downloads:[], singles:[], reviews:[], folderCalls:0, reviewLag:false, clipboardReads:0};
          const clip = 'Readme (https://files.example/one.zip), https://files.example/two.zip\n'
            + 'https://files.example/one.zip    ftp://files.example/unsupported.zip';
          window.go = {main:{App:{
            WindowIsMaximised:async()=>false,
            State:async()=>({version:'test',settings:{segments:8,autoPaste:false,downloadDirectory:'/downloads',separatePrograms:true,programsDirectory:'/installers'},items:[],queues:[]}),
            Clipboard:async()=>{fixture.clipboardReads++;return fixture.clip ?? clip},
            ChooseDirectory:async()=>{fixture.folderCalls++;return '/chosen/downloads'},
            ReviewPastedLinks:async text=>{
              fixture.reviews.push(text);
              if(fixture.reviewLag && text.includes('previous')){
                await new Promise(resolve=>{fixture.releasePreviousReview=resolve});
                fixture.previousReviewReturned=true;
              }
              const links=text.match(/[a-z]+:\/\/[^\s,()]+/gi)||[];
              return links.map((url,i)=>({url,status:!/^https?:/.test(url)?'invalid':links.indexOf(url)<i?'duplicate':'valid'}));
            },
            CheckPastedLinks:async urls=>{
              fixture.checks.push(urls);
              const results = urls.map(url => url.endsWith('one.zip')
                ? {url,status:'available'} : {url,status:'unknown',reason:'The server did not support HEAD.'});
              for(const [index,row] of results.entries()){
                // The UI must genuinely expose the first result and unresolved second
                // result until the test explicitly releases it. A fixed subsecond
                // delay is not guaranteed to be observable on a busy runner.
                if(index>0)await new Promise(resolve=>{fixture.releaseNextCheck=resolve});
                else await new Promise(r=>setTimeout(r,100));
                handlers['downloads:pasted-link-checked']?.({index,row});
              }
              return results;
            },
            Add:async data=>{fixture.singles.push(data);return 'single-test';},
            AddReviewedDownloads:async data=>{fixture.downloads.push(data);return data.urls.map((_,i)=>String(i));}
          }}};
        """)
        page.goto(base)
        page.keyboard.press("Control+n")
        dialog = page.get_by_role("dialog",name="Add links")
        expect(dialog).to_be_visible()
        expect(dialog.get_by_role("textbox",name="Links")).to_be_focused()
        expect(dialog.get_by_role("button",name="Continue")).to_be_disabled()
        expect(dialog.locator("#add-directory")).to_have_value("/downloads")
        expect(dialog.locator("#add-directory")).to_be_hidden()
        expect(dialog.locator("#paste-defaults")).to_have_text("Installers use their saved folder.")
        expect(dialog.locator("#paste-defaults")).to_be_hidden()
        assert page.evaluate("fixture.folderCalls") == 0
        page.keyboard.press("Escape")
        expect(dialog).not_to_be_visible()
        page.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=base)
        search = page.locator("#search")
        search.focus()
        page.evaluate("navigator.clipboard.writeText('ordinary search paste')")
        page.keyboard.press("Control+v")
        expect(search).to_have_value("ordinary search paste")
        expect(dialog).not_to_be_visible()
        assert page.evaluate("fixture.clipboardReads") == 0
        search.fill("")
        page.locator("#new-download").focus()
        page.keyboard.press("Control+v")
        expect(dialog).to_be_visible()
        expect(dialog.get_by_text("2 ready to review · 1 duplicate · 1 unsupported")).to_be_visible()
        expect(dialog.locator('#paste-rows li:visible')).to_have_count(2)
        dialog.locator('#paste-review-toggle').click()
        expect(dialog.get_by_text("2 selected · 1 duplicate · 1 unsupported")).to_be_visible()
        expect(dialog.locator('#add-url')).to_be_hidden()
        expect(dialog.locator("#paste-rows li")).to_have_count(4)
        expect(dialog.get_by_role("checkbox",name="Select link 3")).to_be_disabled()
        expect(dialog.get_by_role("checkbox",name="Select link 4")).to_be_disabled()
        assert not page.evaluate("fixture.checks.length || fixture.downloads.length")
        assert dialog.locator("#add-advanced").is_hidden()
        assert dialog.evaluate("e => e.scrollWidth <= e.clientWidth")
        assert dialog.locator("#add-directory").input_value() == "/downloads"
        dialog.get_by_role("button",name="Check all").click()
        expect(dialog.get_by_text("Server replied")).to_be_visible()
        expect(dialog.get_by_text("Checking…",exact=True)).to_be_visible()
        expect(dialog.get_by_text("The file download has not been tested.",exact=False)).to_be_visible()
        page.wait_for_function("() => typeof fixture.releaseNextCheck==='function'")
        assert page.evaluate("fixture.downloads.length") == 0
        page.evaluate("fixture.releaseNextCheck()")
        expect(dialog.get_by_text("Not confirmed")).to_be_visible()
        assert page.evaluate("fixture.checks.map(x=>x.length)") == [2]
        assert page.evaluate("fixture.downloads.length") == 0
        dialog.get_by_role("button",name="Check link 2").click()
        expect(dialog.get_by_text("Checked 1 link.",exact=False)).to_be_visible()
        assert page.evaluate("fixture.checks.map(x=>x.length)") == [2,1]
        dialog.get_by_role("checkbox",name="Select link 2").press("Space")
        expect(dialog.get_by_text("1 selected · 1 duplicate · 1 unsupported")).to_be_visible()
        dialog.get_by_role("button",name="Change folder").click()
        expect(dialog.get_by_role("textbox",name="Save to")).to_have_value("/chosen/downloads")
        screenshot = os.environ.get("PASTED_LINKS_SCREENSHOT")
        assert dialog.get_by_role("button",name="Download now").evaluate(
            "button => button.getBoundingClientRect().bottom <= innerHeight"
        )
        if screenshot:
            page.set_viewport_size({"width":790,"height":680})
            dialog.screenshot(path=screenshot)
            page.set_viewport_size({"width":790,"height":580})
        dialog.get_by_role("button",name="Download now").click()
        expect(dialog).not_to_be_visible()
        req=page.evaluate("fixture.downloads[0]")
        assert req.pop("operationId") and req=={"urls":["https://files.example/one.zip"],"directory":"/chosen/downloads","hold":False}
        page.locator("#new-download").click()
        field = dialog.get_by_role("textbox",name="Links")
        page.evaluate("fixture.reviewLag=true")
        field.fill("https://files.example/previous.zip")
        page.wait_for_function("() => typeof fixture.releasePreviousReview==='function'")
        field.fill("https://files.example/current.zip")
        expect(dialog.locator('#paste-rows bdi[title="https://files.example/current.zip"]')).to_have_text('https://files.example/current.zip')
        page.evaluate("fixture.releasePreviousReview()")
        page.wait_for_function("() => fixture.previousReviewReturned===true")
        page.evaluate("new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))")
        expect(dialog.locator('#paste-rows bdi[title="https://files.example/current.zip"]')).to_have_text('https://files.example/current.zip')
        expect(dialog.locator('#paste-rows bdi[title="https://files.example/previous.zip"]')).to_have_count(0)
        expect(dialog.locator("#add-advanced summary")).to_be_visible()
        dialog.locator("#add-advanced summary").click()
        expect(dialog.get_by_role("textbox",name="Save to")).to_have_value("/downloads")
        dialog.get_by_role("button",name="Change folder").click()
        dialog.get_by_role("button",name="Use saved download folders").click()
        expect(dialog.get_by_role("textbox",name="Save to")).to_have_value("/downloads")
        field.fill("https://files.example/current.zip https://files.example/tool.exe")
        expect(dialog.get_by_text("2 ready to review")).to_be_visible()
        dialog.get_by_role("button",name="Download 2 now").click()
        expect(dialog).not_to_be_visible()
        req=page.evaluate("fixture.downloads.at(-1)")
        assert req.pop("operationId") and req=={"urls":["https://files.example/current.zip","https://files.example/tool.exe"],"directory":"","hold":False}
        page.keyboard.press("Control+n")
        field.fill("https://files.example/tool.exe")
        expect(dialog.locator('#paste-rows bdi[title="https://files.example/tool.exe"]')).to_have_text('https://files.example/tool.exe')
        expect(dialog.locator('#add-directory')).to_have_value('/installers')
        dialog.locator("#add-advanced summary").click()
        dialog.locator("#add-filename").fill("renamed.exe")
        dialog.get_by_role("button",name="Download now").click()
        expect(dialog).not_to_be_visible()
        req=page.evaluate("fixture.singles[0]")
        assert req.pop("operationId") and req == {
            "url":"https://files.example/tool.exe","fileName":"renamed.exe",
            "directory":"","scheduledAt":"","sha256":"","hold":False
        }
        page.evaluate("fixture.clip=Array.from({length:200}, (_,i)=>'https://files.example/'+i+'.fixtureext').join('\\n')")
        page.locator("#new-download").focus()
        page.keyboard.press("Control+v")
        expect(dialog.locator("#paste-rows li")).to_have_count(200)
        expect(dialog.get_by_text("200 ready to review")).to_be_visible()
        # Pasting into the existing dialog is native; it must not read the app clipboard.
        reads = page.evaluate("fixture.clipboardReads")
        page.evaluate("navigator.clipboard.writeText('https://files.example/replacement.oddextension')")
        field.focus()
        page.keyboard.press("Control+a")
        page.keyboard.press("Control+v")
        expect(dialog.locator('#paste-rows bdi[title="https://files.example/replacement.oddextension"]')).to_have_text('https://files.example/replacement.oddextension')
        assert page.evaluate("fixture.clipboardReads") == reads
        # Submit the 200-row batch with a deliberately excluded URL. No HEAD
        # checks are required and no link outside this explicit selection is added.
        page.keyboard.press("Escape")
        page.locator("#new-download").focus()
        page.keyboard.press("Control+v")
        expect(dialog.locator("#paste-rows li")).to_have_count(200)
        dialog.locator("#paste-review-toggle").click()
        dialog.get_by_role("checkbox", name="Select link 100", exact=True).uncheck()
        expect(dialog.get_by_text("199 selected")).to_be_visible()
        dialog.get_by_role("button", name="Download 199 now").click()
        expect(dialog).not_to_be_visible()
        assert page.evaluate("fixture.downloads.at(-1).urls") == [
            f"https://files.example/{i}.fixtureext" for i in range(200) if i != 99
        ]
        assert page.evaluate("fixture.checks.map(x=>x.length)") == [2,1]
        page.evaluate("fixture.clip='é'.repeat(530000)")
        page.locator("#new-download").focus()
        page.keyboard.press("Control+v")
        expect(dialog.get_by_text("Clipboard text exceeds 1 MiB.", exact=False)).to_be_visible()
        expect(field).to_have_value("")
        assert not errors, errors
        assert not remote, remote
        browser.close()
        print("PASS: Ctrl+N, global Ctrl+V, native editor paste, mixed paste, passive review, progressive explicit checks, folder, stale review, 200-link review/selected submission, unknown extensions, oversized clipboard guard, 790px.")


if __name__ == "__main__":
    directory = Path(__file__).resolve().parents[1] / "frontend" / "dist"
    with ThreadingHTTPServer(("127.0.0.1",0),partial(QuietHandler,directory=directory)) as server:
        Thread(target=server.serve_forever,daemon=True).start()
        try:
            run(server.server_port)
        finally:
            server.shutdown()
