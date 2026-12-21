from functools import partial
from http.server import ThreadingHTTPServer
import os
import re
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright, expect
from everyday_ui_smoke import QuietHandler
ROOT=Path(__file__).resolve().parents[1]
fixture=(ROOT/'tests/queues_ui_smoke.py').read_text().split('page.add_init_script(r"""',1)[1].split('""")',1)[0]+'''\ntest.queues=[{id:'q',name:'Night transfers',concurrency:2}];test.items.slice(0,3).forEach((item,i)=>Object.assign(item,{queueId:'q',queuePosition:i+1,queueHeld:true,status:'held'}));\nwindow.go.main.App.InterfaceDesign=async()=>'v2';window.go.main.App.ConfirmInterfaceDesignReady=async()=>{window.designReady=true};'''
with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=ROOT/'frontend/dist')) as server:
 Thread(target=server.serve_forever,daemon=True).start()
 with sync_playwright() as pw:
  b=pw.chromium.launch(headless=True,executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),args=['--no-sandbox'])
  p=b.new_page(viewport={'width':1440,'height':900})
  p.add_init_script(fixture+"""
    test.items.push({id:'missing-link',fileName:'Missing.pdf',url:'https://fixture.example/missing.pdf',status:'error',error:'HTTP 404'});
  """)
  p.goto(f'http://127.0.0.1:{server.server_port}/?existing')
  p.wait_for_function('window.designReady')
  # Audit the rendered dynamic summary, not just the static phrase table.
  # Use an independently verified fixture count and locale digits.
  totals=p.evaluate("""() => [test.items.length,
    test.items.filter(j=>j.status==='downloading').length,
    test.items.filter(j=>j.status==='queued'||j.queueHeld).length]""")
  summary_prefixes={
    'en':(' downloads',' active',' queued'),
    'fa':(' دانلود',' فعال',' در صف'),
    'tr':(' indirme',' etkin',' kuyrukta'),
    'ja':('ダウンロード ','実行中 ','待機中 '),
    'ko':('다운로드 ','진행 중 ','대기 중 '),
    'zh-Hans':('下载 ','进行中 ','排队中 '),
    'ar':('التنزيلات: ','النشطة: ','في الانتظار: '),
    'es':('Descargas: ','Activas: ','En cola: '),
    'de':('Downloads: ','Aktiv: ','Wartend: '),
    'fr':('Téléchargements : ','Actifs : ','En attente : ')
  }
  def check_summary(lang):
   digits=p.evaluate("([lang,totals])=>totals.map(n=>new Intl.NumberFormat(lang).format(n))",[lang,totals])
   prefix=summary_prefixes[lang]
   if lang in ('en','fa','tr'):parts=[str(n)+label for n,label in zip(digits,prefix)]
   else:
    unit={'ja':' 件','ko':'개','zh-Hans':' 项'}.get(lang,'')
    parts=[label+str(n)+unit for n,label in zip(digits,prefix)]
   overview=p.locator('.v2-download-summary')
   expect(overview).to_have_text(parts[0])
   assert overview.evaluate('e=>getComputedStyle(e).direction')==('rtl' if lang in ('fa','ar') else 'ltr')
   if lang in ('fa','ar'):
    p.set_viewport_size({'width':800,'height':560})
    # Ensure compact layout renders the same complete phrase.
    expect(overview).to_be_in_viewport()
    assert overview.evaluate('e=>e.scrollWidth<=e.clientWidth+1')
    p.set_viewport_size({'width':1440,'height':900})
  for lang in ['fa','ar','en']:
   p.evaluate('l=>window.ywdSetLanguage(l)',lang)
   assert p.locator('html').get_attribute('dir')==('ltr' if lang=='en' else 'rtl')
   check_summary(lang)
   status=p.locator('.v2-global-waiting').inner_text()
   assert ('queued' in status) == (lang=='en'), (lang,status)
   assert p.locator('.file-text strong').filter(has_text='One.zip').first.text_content()=='One.zip'
   assert p.locator('.file-text strong').filter(has_text='One.zip').first.evaluate("e=>getComputedStyle(e).direction")=='ltr'
   expect(p.locator('.v2-list-selection input')).to_have_accessible_name({'en':'Select all visible downloads','fa':'انتخاب همهٔ دانلودهای قابل مشاهده','ar':'تحديد كل التنزيلات الظاهرة'}[lang])
   expect(p.locator('[data-id="missing-link"] .v2-row-error')).to_have_text({
     'en':'The file is no longer available from this link.',
     'fa':'فایل دیگر از این لینک در دسترس نیست.',
     'ar':'لم يعد الملف متاحًا على هذا الرابط.'}[lang])
   p.evaluate("report('Settings saved.','success')")
   expect(p.locator('#toast-copy')).to_have_text({'en':'Settings saved.','fa':'تنظیمات ذخیره شد.','ar':'حُفظت الإعدادات.'}[lang])
   p.locator('#open-named-queues').click()
   p.locator(".queue-overview-card-open").first.click()
   p.locator('#queues-dialog[open]').wait_for()
   expect(p.locator('#queue-selected-name')).to_have_text('Night transfers')
   expect(p.locator('#queue-list')).to_be_hidden()
   expect(p.locator('#queue-summary')).not_to_be_empty()
   expect(p.locator('.v2-queue-overflow summary').first).to_have_attribute('aria-label',re.compile({'en':'Queue actions','fa':'عملیات صف','ar':'إجراءات قائمة الانتظار'}[lang]))
   p.evaluate("switchView('all')")
   p.keyboard.press('Control+n')
   p.locator('#add-dialog[open]').wait_for()
   assert p.locator('#add-url').evaluate("e=>getComputedStyle(e).direction")=='ltr'
   p.keyboard.press('Escape')
   p.evaluate("switchView('settings')")
   p.evaluate("showSettingsTab('proxy')")
   proxy=p.locator('#settings-proxy-url')
   if proxy.count():
    assert proxy.evaluate("e=>getComputedStyle(e).direction")=='ltr'
   p.evaluate("switchView('all')")
  for lang in ['de','es','fr','ja','ko','tr','zh-Hans']:
   p.evaluate('l=>window.ywdSetLanguage(l)',lang)
   assert p.locator('html').get_attribute('lang')==lang
   check_summary(lang)
   expect(p.locator('.v2-list-selection input')).not_to_have_accessible_name('Select all visible downloads')
   p.evaluate("report('Settings saved.','success')")
   expect(p.locator('#toast-copy')).not_to_have_text('Settings saved.')
  print('PASS: V2 10-language switch; detailed English, Persian and Arabic queue, toast and bidi checks')
