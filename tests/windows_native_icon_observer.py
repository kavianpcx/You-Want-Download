"""Install a temporary DOM observation bridge in a disposable Windows QA checkout."""
from pathlib import Path
import sys
root=Path(sys.argv[1]).resolve(strict=True)
p=root/'main.go'
s=p.read_text(encoding='utf-8')
marker='WindowStartState: windowState,'
assert s.count(marker)==1
p.write_text(s.replace(marker,marker+'\n        OnDomReady: ywdIconQAOnDOM,'),encoding='utf-8')
p=root/'app_native_review_windows.go'
s=p.read_text(encoding='utf-8')
marker='OnDomReady: func(ctx context.Context) {'
assert s.count(marker)==1
p.write_text(s.replace(marker,marker+'\n            ywdIconQAOnDOM(ctx)'),encoding='utf-8')
p=root/'app_native_scheduler_windows.go'
s=p.read_text(encoding='utf-8')
marker='OnStartup: func(ctx context.Context) {'
assert s.count(marker)==1
p.write_text(s.replace(marker,'OnDomReady: ywdIconQAOnDOM,\n        '+marker),encoding='utf-8')
(root/'ywd_file_icon_qa_windows.go').write_text('''//go:build windows
package main
import(
 "context"
 _ "embed"
 "encoding/json"
 "os"
 "path/filepath"
 rt "github.com/wailsapp/wails/v2/pkg/runtime"
)
//go:embed ywd_file_icon_qa.js
var iconQAScript string
func ywdIconQAOnDOM(ctx context.Context) {
 dir:=os.Getenv("YWD_NATIVE_ICON_QA_DIR")
 if dir=="" || os.Getenv("RUNNER_ENVIRONMENT")!="github-hosted" { return }
 name:="main.json"
 for _,arg:=range os.Args[1:] {if arg=="--ywd-private-browser-review" {name="review.json"};if arg=="--ywd-private-queue-scheduler" {name="companion.json"}}
 rt.EventsOn(ctx,"ywd-native-icons-qa-observe",func(data ...interface{}) {
   if len(data)!=1 {return}
   if raw,ok:=data[0].(string);ok&&len(raw)<256*1024&&json.Valid([]byte(raw)){ _=os.WriteFile(filepath.Join(dir,name),[]byte(raw),0600) }
 })
 rt.WindowExecJS(ctx,iconQAScript)
}
''',encoding='utf-8')
(root/'ywd_file_icon_qa.js').write_text('''(function(){
 let hi=0, hiStarted=false;
 function fingerprint(s){let hash=2166136261;for(let i=0;i<s.length;i++){hash=Math.imul(hash^s.charCodeAt(i),16777619)>>>0;}return hash.toString(16);}
 const scope=e=>{
   if(e.closest('#properties-file-icon'))return 'Properties';
   if(e.closest('#details'))return 'Details';
   if(e.closest('#queue-jobs'))return 'Queues';
   if(e.closest('#add-dialog'))return 'Add';
   if(e.closest('#files'))return 'Native Import';
   return 'Downloads';
 };
 const visible=e=>e&&e.getClientRects().length&&getComputedStyle(e).visibility==='visible';
 setInterval(()=>{
   if(!window.runtime?.EventsEmit)return;
   if(!hiStarted && window.go?.main?.App?.DownloadTypeIconAt){
     hiStarted=true;window.go.main.App.DownloadTypeIconAt('rar',64,false).then(data=>{
       const i=new Image();i.onload=()=>{hi=i.naturalWidth};i.src=data;
     }).catch(()=>{});
   }
   const images=[...document.querySelectorAll('img.windows-file-icon')].filter(e=>e.complete&&e.naturalWidth&&visible(e)).map(e=>({
     surface:scope(e),ext:e.parentElement.dataset.nativeFileIcon,hash:fingerprint(e.currentSrc),size:e.naturalWidth,member:e.closest('.v2-package-child')?.querySelector('.file-text strong[data-v2-tip]')?.dataset.v2Tip||''
   }));
   const sampleRows=[...document.querySelectorAll('#files tr')].filter(row=>visible(row)&&row.querySelector('.file-name')).map(row=>{
     const name=row.querySelector('.file-name').textContent.trim();
     const raster=row.querySelector('img.windows-file-icon');
     return {name,raster:!!(raster?.complete&&raster?.naturalWidth),visible:row.getBoundingClientRect().bottom<=row.closest('.files-scroll')?.getBoundingClientRect().bottom,metadata:row.cells?.[3]?.textContent?.trim()||'',glyph:!!row.querySelector('.filename-label svg')};
   });
   window.runtime.EventsEmit('ywd-native-icons-qa-observe',JSON.stringify({images,sampleRows,hi,dpr:devicePixelRatio,view:[innerWidth,innerHeight],foreground:document.hasFocus()}));
 },350);
})()
''',encoding='utf-8')
