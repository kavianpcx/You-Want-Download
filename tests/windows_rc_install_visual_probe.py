"""Install an observation-only bridge in a temporary QA source checkout; never commit into product."""
from pathlib import Path
import sys
import re
root=Path(sys.argv[1]).resolve(strict=True)
source=root/'main.go'
text=source.read_text()
a='WindowStartState: windowState,'
assert text.count(a)==1 and (root/'wails.json').is_file()
source.write_text(text.replace(a,a+'\n        OnDomReady: ywdVisualProbeOnDomReady,'),encoding='utf-8')
p=Path(__file__).with_name('windows_rc_visual_audit.py').read_text(encoding='utf-8')
js=re.search(r'RESOLVE_VISIBLE=r"""([\s\S]+?)"""',p).group(1)
selectors=re.search(r'AUDIT=(\{[\s\S]*?\})\nRESOLVE_VISIBLE=',p).group(1)
import ast,json
selectors=ast.literal_eval(selectors)
payload="""(function () {
  const selectorMap = %s;
  const collect = %s;
  const keys=['queues-dialog','settings-screen','updates-screen','downloads-screen'];
  const emit = () => {
    if(!window.runtime || !window.runtime.EventsEmit) return;
    const visible = el => el && el.getClientRects().length && getComputedStyle(el).visibility==='visible';
    const stage = keys.find(k=>visible(document.getElementById(k))) || (visible(document.querySelector('.v2-queues-page'))?'queues-screen':'app');
    const result = collect(selectorMap);
    result.stage=stage;
    result.lang=document.documentElement.lang;
    result.dir=document.documentElement.dir;
    result.liveSpeed=document.querySelector('.v2-transfer-speed')?.textContent||'';
    result.chartPoints=document.querySelector('.v2-hero-chart polyline')?.getAttribute('points')||'';
    result.inspectorPoints=document.querySelector('#details polyline')?.getAttribute('points')||'';
    const details=document.querySelector('#details');
    result.detailVisible=!!visible(details);
    const box=e=>{const b=e?.getBoundingClientRect();return b?[b.x,b.y,b.width,b.height]:null};
    result.detailsRect=box(details);
    result.primaryActionRect=box(document.querySelector('.v2-transfer-actions'));
    result.listRect=box(document.querySelector('#download-list'));
    result.friendlyErrors=[...document.querySelectorAll('.v2-row-error')].filter(visible).map(e=>e.textContent?.trim());

    const checked=document.querySelector('#download-list input.row-select:checked');
    if(checked){const b=checked.getBoundingClientRect();result.selectionMarkRect=[b.x,b.y,b.width,b.height];}
    result.scheduleCheckRects=[...document.querySelectorAll('#queue-schedule-settings input[type=checkbox]:checked')].filter(visible).map(input=>{const b=input.getBoundingClientRect();return [input.id,b.x,b.y,b.width,b.height]});

    result.parts=[...document.querySelectorAll('.v2-package-row progress')].length;
    result.visibleArchiveChildren=[...document.querySelectorAll('.v2-package-child:not(.v2-package-more)')].filter(e=>e.getBoundingClientRect().top<document.querySelector('#download-list')?.getBoundingClientRect().bottom).length;
    result.disclosure=document.querySelector('[data-part=package-more]')?.textContent?.trim()||'';
    const listRect=document.querySelector('#download-list')?.getBoundingClientRect();
    result.visibleActiveRows=[...document.querySelectorAll('#download-list .download-row')].filter(e=>listRect&&e.getBoundingClientRect().top>=listRect.top-1&&e.getBoundingClientRect().bottom<=listRect.bottom+1&&e.querySelector('.v2-state-pill.downloading')).map(e=>e.querySelector('.file-text strong,.v2-package-title button')?.textContent?.trim()||'').filter(Boolean);

    result.mode=document.documentElement.dataset.interfaceDesign||'original';
    const forms = [...document.querySelectorAll('button[data-settings-tab][aria-selected="true"]')];
    result.tab=forms.map(e=>e.dataset.settingsTab).join(',');
    result.sheetUrls=[...document.styleSheets].map(x=>(x.href||'').split('/').pop());
    for(const entry of result.roles){
      const el=document.querySelector('[data-independent-audit-node="'+entry.role+'"]');
      const rules=[];const props=['font','font-size','font-weight','line-height','grid-template-columns','color','letter-spacing'];
      const walk=(set,sheet)=>{
        for(const rule of set){
          if(rule.selectorText){
            try{
              if(!el.matches(rule.selectorText))continue;
              const hit=Object.fromEntries(props.map(k=>[k,rule.style.getPropertyValue(k)]).filter(x=>x[1]));
              if(Object.keys(hit).length)rules.push([sheet,rule.selectorText,hit]);
            }catch(_){}
          }else if(rule.cssRules&&(!rule.conditionText||!('media' in rule)||matchMedia(rule.conditionText).matches)){
            walk(rule.cssRules,sheet);
          }
        }
      };
      for(const sh of document.styleSheets){try{walk(sh.cssRules,(sh.href||'').split('/').pop());}catch(_){}}
      entry.matchingRules=rules.slice(-20);
      entry.firstRequestedFontAvailable=document.fonts.check(entry.fontSize+' '+entry.fontFamily.split(',')[0]);
    }
    document.querySelectorAll('[data-independent-audit-node]').forEach(x=>x.removeAttribute('data-independent-audit-node'));
    window.runtime.EventsEmit('ywd-independent-qa-observe', JSON.stringify(result));
  };
  document.fonts.ready.then(()=>{emit();setInterval(emit,1500);});
})();"""%(json.dumps(selectors),js)
code='''//go:build windows
package main
import (
  "context"
  _ "embed"
  "encoding/json"
  "os"
  "path/filepath"
  rt "github.com/wailsapp/wails/v2/pkg/runtime"
)
//go:embed ywd_visual_probe.js
var ywdVisualProbeJS string
func ywdVisualProbeOnDomReady(ctx context.Context) {
  dest := os.Getenv("YWD_INDEPENDENT_VISUAL_DIR")
  if dest == "" || os.Getenv("RUNNER_ENVIRONMENT") != "github-hosted" { return }
  // Proof-only build: one window with an isolated fixture and existing styling.
  rt.EventsOn(ctx,"ywd-independent-qa-observe",func(data ...interface{}) {
    if len(data)!=1 { return }
    payload, ok := data[0].(string)
    if !ok || len(payload)>1024*1024 || !json.Valid([]byte(payload)) { return }
    _=os.WriteFile(filepath.Join(dest,"latest-webview.json"),[]byte(payload),0600)
  })
  rt.WindowExecJS(ctx,ywdVisualProbeJS)
}
'''
(root/'ywd_visual_probe_windows.go').write_text(code,encoding='utf-8')
(root/'ywd_visual_probe.js').write_text(payload,encoding='utf-8')
