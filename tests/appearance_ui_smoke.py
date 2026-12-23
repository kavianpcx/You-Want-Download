"""Appearance preferences in the actual desktop renderer at 790×500."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def contrast(hex_a, hex_b):
    def luminance(value):
        channels = [int(value[i:i+2],16)/255 for i in [1,3,5]]
        return sum(weight*(c/12.92 if c <= .04045 else ((c+.055)/1.055)**2.4)
                   for weight,c in zip([.2126,.7152,.0722], channels))
    dark, light = sorted([luminance(hex_a),luminance(hex_b)])
    return (light+.05)/(dark+.05)


def semantic_icons(page):
    """Functional controls retain their semantic SVG, rather than decorative masks."""
    mapping = {
        '.nav-btn[data-view=all]':'i-download-library',
        '.nav-btn[data-view=downloading]':'i-active',
        '.nav-btn[data-view=completed]':'i-check',
        '.nav-btn[data-view=error]':'i-alert',
        '.nav-btn[data-view=updates]':'i-update',
        '.nav-btn[data-view=settings]':'i-settings',
        '#new-download':'i-link',
        '#open-named-queues':'i-queue',
        '#queue-start':'i-play',
        '#queue-stop':'i-pause',
        '#action-resume':'i-play',
        '#action-pause':'i-pause',
        '#paste-start':'i-download',
        '#check-update':'i-update-check',
    }
    if page.evaluate("document.documentElement.dataset.interfaceDesign") == 'v2':
        mapping.update({'.nav-btn[data-view=all]':'i-v2-grid',
                        '.nav-btn[data-view=downloading]':'i-download',
                        '.nav-btn[data-view=completed]':'i-v2-done',
                        '.nav-btn[data-view=updates]':'i-refresh',
                        '#open-named-queues':'i-layers'})
    for target, glyph in mapping.items():
        control = page.locator(target)
        assert control.evaluate("el=>getComputedStyle(el,'::before').maskImage") == 'none', target
        expect(control.locator('svg use').first).to_have_attribute('href','#'+glyph)
        assert control.locator('svg').first.evaluate("el=>getComputedStyle(el).display") != 'none', target

def run(page, base):
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(base.rstrip('/') + '/?preview')
    page.locator('.nav-btn[data-view=settings]').click()
    panel = page.locator('#appearance-settings')
    expect(panel).to_be_visible()
    expect(panel.locator('input[value=classic]')).to_be_checked()
    colors, icons = {}, {}
    for theme in ['classic', 'cinema', 'light', 'cute', 'black', 'matrix']:
        panel.locator(f'input[value={theme}]').check()
        colors[theme] = page.evaluate('getComputedStyle(document.documentElement).getPropertyValue("--bg").trim()')
        icons[theme] = page.locator('#i-download-library path').get_attribute('d')
        semantic_icons(page)
        assert page.evaluate('document.documentElement.dataset.theme') == (None if theme == 'classic' else theme)
    panel.locator('input[value=cinema]').check()
    semantic_icons(page)
    panel.locator('input[value=cute]').check()
    pink = page.evaluate("""() => {
      const css=getComputedStyle(document.documentElement);
      return ['--panel','--text','--muted','--theme-action','--theme-on-action','--theme-track','--theme-thumb']
        .map(name=>css.getPropertyValue(name).trim());
    }""")
    surface, text, muted, action, on_action, track, thumb = pink
    assert surface == '#302632' and colors['cute'] == '#211b22'
    assert colors['black'] == colors['cinema'] == '#000'
    expect(page.locator('.nav-btn[data-view=settings] svg use')).to_have_attribute('href','#i-settings')
    assert page.locator('.nav-btn[data-view=settings] svg').evaluate("el=>getComputedStyle(el).display") != 'none'
    cursor = page.locator('.save-settings').evaluate("el=>getComputedStyle(el).cursor")
    assert 'pink-pointer.svg' in cursor and '12 20' in cursor
    asset = page.request.get(base.rstrip('/') + '/pink-pointer.svg')
    assert asset.ok and asset.text().count('<path') == 1, 'Pink pointer must be a single heart shape'
    assert 'pink-pointer.svg' not in page.locator('body').evaluate("el=>getComputedStyle(el).cursor")
    on_action = '#ffffff' if on_action == '#fff' else on_action
    assert contrast(text,surface) >= 7 and contrast(muted,surface) >= 4.5, pink
    assert contrast(action,on_action) >= 4.5 and contrast(track,thumb) >= 3, pink
    semantic_icons(page)
    for target in ['.brand-icon','.window-app-icon']:
        assert page.locator(target).evaluate("el=>getComputedStyle(el,'::after').content") == 'none'
        expect(page.locator(target+' > img')).to_have_attribute('src','application-brand.png')
        assert 'application-brand-pink.svg' in page.locator(target+' > img').evaluate(
            'el=>getComputedStyle(el).content'
        ), target

    for target in ['[data-settings-tab=general]','[data-settings-tab=connection]','[data-settings-tab=save]','[data-settings-tab=downloads]','[data-settings-tab=proxy]']:
        assert page.locator(target).evaluate("el=>getComputedStyle(el,'::before').maskImage") == 'none', target
    assert colors['matrix'] == '#000' and len(set(colors.values())) == 4, colors
    for target in ['#queue-start','#queue-stop','#paste-start','#browse-directory','#action-resume']:
        assert page.locator(target).evaluate("el=>getComputedStyle(el,'::before').maskImage") == 'none', target
        label = page.locator(target+' > span')
        assert label.evaluate("el=>getComputedStyle(el).clipPath === 'none' && getComputedStyle(el).display !== 'none'"), target
    panel.locator('input[value=matrix]').check()
    assert icons['matrix'] not in ['none', icons['cinema'], icons['cute']]
    assert page.evaluate('getComputedStyle(document.documentElement).getPropertyValue("--accent").trim()') == '#80ffa5'
    matrix = page.evaluate('["--theme-action","--theme-on-action"].map(v=>getComputedStyle(document.documentElement).getPropertyValue(v).trim())')
    assert contrast(*matrix) >= 4.5, matrix
    panel.locator('input[value=cute]').check()
    save = page.get_by_role('button', name='Save settings')
    expect(save).to_have_attribute('title','Save settings')
    expect(save.locator("span")).to_have_text("Save settings", ignore_case=True)
    assert save.evaluate("""el=>{
      const label=el.querySelector('span'), rect=label.getBoundingClientRect(), button=el.getBoundingClientRect();
      return getComputedStyle(label).clipPath==='none' && rect.width>0 && rect.height>0 &&
          rect.left>=button.left && rect.right<=button.right;
    }"""), "Pink must retain a visible Save settings label inside its button"
    assert page.locator('#new-download > span').evaluate("""label => {
        const style = getComputedStyle(label);
        return style.clipPath === 'none' && style.display !== 'none';
    }"""), "Pink primary Add URL caption must not be visually hidden"
    assert len(set(icons.values())) == 6, icons
    assert page.evaluate("CSS.supports('scrollbar-width: thin') && [...document.querySelectorAll('.settings-screen, .main, #settings-form')].some(el=>getComputedStyle(el).scrollbarWidth==='thin')")

    heading = panel.locator('h2')
    sidebar = page.locator('.rail')
    main = page.locator('.main')
    x_before = (sidebar.bounding_box()['x'], main.bounding_box()['x'])
    expect(heading).to_have_text('Appearance')
    panel.locator('input[value=fa]').check()
    expect(page.locator('html')).to_have_attribute('lang', 'fa')
    assert page.evaluate("getComputedStyle(document.documentElement).direction") == 'ltr'
    expect(heading).not_to_have_text('Appearance')
    assert (sidebar.bounding_box()['x'], main.bounding_box()['x']) == x_before
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')

    for locale, translated_heading in {
        'es':'Apariencia', 'tr':'Görünüm', 'ar':'المظهر', 'fr':'Apparence',
        'de':'Darstellung', 'ja':'外観', 'ko':'모양', 'zh-Hans':'外观',
    }.items():
        panel.locator(f'input[value="{locale}"]').check()
        expect(page.locator('html')).to_have_attribute('lang',locale)
        expect(heading).to_have_text(translated_heading)
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), locale
        assert (sidebar.bounding_box()['x'], main.bounding_box()['x']) == x_before, locale
        summary=page.locator('#summary')
        # Exercise the actual counter renderer. Composed localized text is
        # deliberately excluded from the generic mutation translator.
        counts=page.evaluate('renderCounts()')
        keyword={'es':'descargas','tr':'indirme','ar':'تنزيلات','fr':'téléchargements',
                 'de':'Downloads','ja':'件','ko':'다운로드','zh-Hans':'个下载'}[locale]
        expect(summary).to_contain_text(keyword)
        expect(summary).not_to_contain_text(' active · ')
        expect(summary).not_to_contain_text(' waiting · ')
        assert summary.evaluate("el=>/[0-9٠-٩۰-۹]/.test(el.textContent)")
        assert counts['all']>=0
        assert page.evaluate("window.ywdLocaleCopy[document.documentElement.lang].size >= 110"), locale
    panel.locator('input[value=fa]').check()

    assert page.evaluate("localStorage.getItem('ywd.appearance.v1')") is None
    page.locator('#settings-form button[type=submit]').click()
    page.reload()
    expect(page.locator('html')).to_have_attribute('data-theme', 'cute')
    expect(page.locator('html')).to_have_attribute('lang', 'fa')
    page.locator('.nav-btn[data-view=settings]').click()
    expect(panel.locator('input[value=cute]')).to_be_checked()
    expect(panel.locator('input[value=fa]')).to_be_checked()
    panel.locator('input[value=ar]').check()
    page.locator('#settings-form button[type=submit]').click()
    page.reload()
    expect(page.locator('html')).to_have_attribute('lang', 'ar')
    expect(page.locator('html')).to_have_attribute('data-theme', 'cute')
    page.locator('.nav-btn[data-view=settings]').click()
    expect(heading).to_have_text('المظهر')
    panel.locator('input[value=en]').check()
    expect(heading).to_have_text('Appearance')
    expect(page.locator('html')).to_have_attribute('lang', 'en')
    panel.locator('input[value=matrix]').check()
    page.locator('#settings-form button[type=submit]').click()
    page.reload()
    expect(page.locator('html')).to_have_attribute('data-theme', 'matrix')
    page.locator('.nav-btn[data-view=all]').click()
    expect(page.get_by_text('Design-assets.zip', exact=True)).to_be_visible()
    for theme in ['matrix', 'cute', 'classic']:
        page.evaluate(
            "(theme) => localStorage.setItem('ywd.appearance.v1', JSON.stringify({theme, language:'en'}))",
            theme,
        )
        page.reload()
        for width in [520, 690, 790, 1080]:
            page.set_viewport_size({'width':width, 'height':540})
            assert page.locator('#navigation').evaluate("""(nav,width)=>{
              const counts=[...nav.querySelectorAll('.nav-number')];
              if(width<=520) return counts.every(el=>getComputedStyle(el).display==='none');
              counts[0].textContent='1538';
              const edge=counts[0].getBoundingClientRect().right;
              return counts.every(el=>{
                const css=getComputedStyle(el), box=el.getBoundingClientRect();
                return css.backgroundColor==='rgba(0, 0, 0, 0)' &&
                  css.borderTopWidth==='0px' && css.fontVariantNumeric==='tabular-nums' &&
                  box.left-el.previousElementSibling.getBoundingClientRect().right>=7 &&
                  Math.abs(box.right-edge)<1 && el.scrollWidth<=el.clientWidth;
              })
            }""",width), (theme,width)
        if theme=='cute':
            assert page.locator('.brand-icon').evaluate("el=>getComputedStyle(el).width==='32px' && getComputedStyle(el).height==='32px'"), 'Pink logo must use the same 32px tile as other themes'
            assert page.locator('.brand-icon').evaluate("el=>getComputedStyle(el,'::after').content==='none'")
            assert 'Segoe UI' in page.locator('body').evaluate("el=>getComputedStyle(el).fontFamily")
            assert page.locator('#new-download').bounding_box()['height'] >= 36
    assert not errors, errors


def pink_workflow_labels(browser, base):
    """The Pink icon family never replaces essential visible workflow captions."""
    for mode in ('original', 'v2'):
        page = browser.new_page(viewport={'width': 1440, 'height': 900}, reduced_motion='reduce')
        page.add_init_script(f"""(() => {{
          localStorage.setItem('ywd.appearance.v1', JSON.stringify({{theme:'cute',language:'en'}}));
          window.go={{main:{{App:{{
            InterfaceDesign:async()=>'{mode}',
            Clipboard:async()=> 'https://example.net/example.zip',
            PreviewPastedLinks:async()=> [{{url:'https://example.net/example.zip',status:'valid'}}],
            StartQueue:async()=>0,StopQueue:async()=>0,
            State:async()=>({{queues:[{{id:'q',name:'Review queue',concurrency:1,scheduledAt:'2035-01-01T10:00:00Z'}}],
              items:[{{id:'job',fileName:'Sample file.zip',url:'https://example.net/example.zip',queueId:'q',queueHeld:true,status:'held',total:100}}],version:'0.5.39',settings:{{concurrency:3,segments:4,interfaces:[],networkMode:'system'}}}})
          }}}}}};
        }})();""")
        page.goto(base.rstrip('/') + '/')
        page.evaluate('window.ywdStartupReady')
        for theme in ('classic','cinema','light','cute','matrix','black'):
            page.evaluate("(theme)=>{document.documentElement.dataset.theme=theme}",theme)
            semantic_icons(page)
        page.evaluate("document.documentElement.dataset.theme='cute'")
        page.locator('#open-named-queues').click()
        page.locator('.queue-overview-card-open').click()

        def visible_label(target, width, language):
            loc = page.locator(target + ' > span')
            expect(loc).to_be_visible()
            assert loc.evaluate("""label=>{
                const style=getComputedStyle(label),r=label.getBoundingClientRect(),
                    b=label.parentElement.getBoundingClientRect();
                return style.clipPath==='none' && style.display!=='none' &&
                    r.width>8 && r.height>8 && r.left>=b.left-.5 && r.right<=b.right+.5 &&
                    r.left>=0 && r.right<=innerWidth+.5 && r.top>=0 && r.bottom<=innerHeight+.5;
            }"""), (mode,width,language,target)
            assert loc.evaluate("label=>getComputedStyle(label.parentElement,'::before').maskImage")=='none', target

        for width in (800,1440,1920):
            page.set_viewport_size({'width':width,'height':720})
            for language in ('en','fa'):
                page.evaluate('(lang)=>window.ywdSetLanguage(lang)', language)
                for target in ('#queue-start','#queue-stop'):
                    visible_label(target,width,language)
                page.locator('#queue-overview-back').click()
                page.locator('.nav-btn[data-view=all]').click()
                page.locator('#new-download').click()
                expect(page.locator('#add-dialog')).to_be_visible()
                for target in ('#paste-start','#browse-directory'):
                    visible_label(target,width,language)
                page.locator('#add-dialog [data-paste-dismiss]').first.click()
                page.locator('#open-named-queues').click()
                page.locator('.queue-overview-card-open').click()
        page.close()
        print(f'PASS: Pink workflow captions, {mode}, English/Persian, 800/1440/1920', flush=True)


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[1] / 'frontend' / 'dist'
    with ThreadingHTTPServer(('127.0.0.1', 0), partial(QuietHandler, directory=root)) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ.get('CHROMIUM') or os.environ.get('CHROMIUM_EXECUTABLE'), args=['--no-sandbox'])
            run(browser.new_page(viewport={'width': 790, 'height': 500}), f'http://127.0.0.1:{server.server_port}')
            pink_workflow_labels(browser, f'http://127.0.0.1:{server.server_port}')
            browser.close()
        server.shutdown()
    print('PASS: theme switching, persistence, Persian with LTR layout, scrollbar styling and original filenames')
