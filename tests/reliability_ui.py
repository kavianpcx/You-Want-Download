"""Controlled Add URL review. No live page, executable download or provider claim."""
from followup_single_media_ui import *
out=Path('../rel-proof')
out.mkdir(exist_ok=True)
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT/'frontend/dist')) as server:
 thread=Thread(target=server.serve_forever);thread.start()
 try:
  with sync_playwright() as pw:
   b=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
   for design in ['original','v2']:
    for lang in ['en','fa']:
     p=b.new_page(viewport=dict(width=800,height=560))
     p.add_init_script(BRIDGE+NEXT_BRIDGE+PHASE2+JOBS+EXTRA+"""
     window.inspections=[];
     Object.assign(window.go.main.App,{
      InterfaceDesign:async()=>'%s',ConfirmInterfaceDesignReady:async()=>{},
      MediaComponents:async()=>[{kind:'yt-dlp',name:'yt-dlp',managed:true,status:'available'}],
      ResolveMedia:async(raw,token)=>{inspections.push(raw);return {token,result:{url:raw,source:'youtube',kind:'video',diagnostic:'missing',status:'partial-support',message:'No verified yt-dlp is active. Review setup, then retry inspection. No download has started.',formats:[]}}}
     });"""%design)
     p.goto(f'http://127.0.0.1:{server.server_port}/?existing');expect(p.locator('[data-id=older]')).to_be_visible()
     p.evaluate("l=>window.ywdSetLanguage(l)",lang)
     open_review(p,VIDEO)
     setup=p.locator('#next-review-setup')
     expect(setup).to_be_enabled()
     for theme in ['classic','light','matrix','black','cinema','cute']:
      p.evaluate("t=>document.documentElement.dataset.theme=t",theme)
      setup.focus();p.keyboard.press('Enter')
      expect(p.locator('#next-source-setup .next-component-card')).to_be_visible()
      assert p.locator('#next-source-setup').evaluate('d=>d.scrollWidth<=d.clientWidth+1')
      if theme=='classic':p.screenshot(path=out/f'{design}-{lang}-setup.png')
      p.keyboard.press('Escape');expect(setup).to_be_focused()
      p.locator('#next-media-retry').click()
      expect(p.locator('#next-review-setup')).to_be_enabled()
      assert p.locator('#next-media-recovery').evaluate('d=>d.scrollWidth<=d.clientWidth+1')
      if theme=='light':p.screenshot(path=out/f'{design}-{lang}-missing.png')
     assert p.evaluate('inspections')==[VIDEO]*7
     p.locator('#next-inline-media-back').click()
     expect(p.locator('#add-url')).to_have_value(VIDEO)
     print('PASS',design,lang,'six themes, setup, focus, retry, preserved draft')
     p.close()
 finally:
  server.shutdown();thread.join()
