"""Measure actual laid-out glyph families in the native Windows WebView; QA only."""
import argparse, base64, ctypes as C, hashlib, json, os, re, shutil, subprocess
import sys, tempfile, time
from pathlib import Path

SOURCE = "9439c8d7cebc61f1917377c7917c29451dc44535"
INTER_SHA = "693b77d4f32ee9b8bfc995589b5fad5e99adf2832738661f5402f9978429a8e3"
LICENSE_SHA = "262481e844521b326f5ecd053e59b98c8b2da78c8ee1bdbb6e8174305e54935a"

EDGE = r'''//go:build windows
package edge

import (
 "encoding/json"
 "fmt"
 "os"
 "path/filepath"
 "strings"
 "unsafe"
 "golang.org/x/sys/windows"
)

type fontQARequest struct {
 ID string
 Method string
 Params json.RawMessage
}
type fontQAVTable struct { _IUnknownVtbl; Invoke ComProc }
type fontQAHandler struct { Vtbl *fontQAVTable }
var fontQACallback = fontQAHandler{Vtbl:&fontQAVTable{
  _IUnknownVtbl{
   NewComProc(func(this, iid, obj uintptr) uintptr {
    if obj == 0 { return 0x80004003 }
    out := (*uintptr)(unsafe.Pointer(obj))
    if iid != 0 {
     guid := *(*windows.GUID)(unsafe.Pointer(iid))
     if guid == (windows.GUID{Data4:[8]byte{0xc0,0,0,0,0,0,0,0x46}}) || guid == fontQACallbackIID {
      *out = this
      return 0
     }
    }
    *out = 0
    return 0x80004002
   }),
   NewComProc(func(this uintptr) uintptr { return 2 }),
   NewComProc(func(this uintptr) uintptr { return 1 }),
  },
  NewComProc(func(this, hr uintptr, value *uint16) uintptr {
   var result string
   if value != nil { result = UTF16PtrToString(value) }
   finishFontQA(hr,result)
   return 0
  }),
}}
var fontQACallbackIID,_ = windows.GUIDFromString("{5C4889F0-5EF6-4C5A-952C-D8F1B92D0574}")
var fontQAPending string // exclusively used on the WebView UI thread.
func finishFontQA(hr uintptr, result string) {
 dst := fontQAPending
 fontQAPending = ""
 if dst == "" { return }
 payload, _ := json.Marshal(map[string]string{"hresult":fmt.Sprintf("0x%08x",uint32(hr)),"result":result})
 _ = os.WriteFile(dst+".tmp",payload,0600)
 _ = os.Rename(dst+".tmp",dst)
}
func (e *Chromium) handleFontQA(script string) bool {
 const prefix = "/*ywd-native-font-audit*/"
 if !strings.HasPrefix(script,prefix) { return false }
 root := os.Getenv("YWD_FONT_QA_DIR")
 if root == "" || os.Getenv("RUNNER_ENVIRONMENT") != "github-hosted" { return true }
 var q fontQARequest
 if len(script)>131072 || json.Unmarshal([]byte(strings.TrimPrefix(script,prefix)),&q)!=nil || len(q.ID)==0 || len(q.ID)>32 || strings.Trim(q.ID,"0123456789")!="" { return true }
 switch q.Method {
 case "Browser.getVersion","Runtime.evaluate","DOM.enable","DOM.getDocument","DOM.querySelectorAll","CSS.enable","CSS.getPlatformFontsForNode": 
 default: return true
 }
 if fontQAPending != "" { return true }
 fontQAPending = filepath.Join(root,"response-"+q.ID+".json")
 name,err := UTF16PtrFromString(q.Method)
 if err != nil { finishFontQA(0x80070057,err.Error()); return true }
 args,err := UTF16PtrFromString(string(q.Params))
 if err != nil { finishFontQA(0x80070057,err.Error()); return true }
 hr,_,_ := e.webview.vtbl.CallDevToolsProtocolMethod.Call(uintptr(unsafe.Pointer(e.webview)),uintptr(unsafe.Pointer(name)),uintptr(unsafe.Pointer(args)),uintptr(unsafe.Pointer(&fontQACallback)))
 if int32(hr)<0 { finishFontQA(hr,"COM CallDevToolsProtocolMethod failed") }
 return true
}
'''
BRIDGE = r'''//go:build windows
package main

import (
 "context"
 "os"
 "path/filepath"
 "time"
 rt "github.com/wailsapp/wails/v2/pkg/runtime"
)
func ywdFontQAOnDomReady(ctx context.Context) {
 root := os.Getenv("YWD_FONT_QA_DIR")
 if root == "" || os.Getenv("RUNNER_ENVIRONMENT") != "github-hosted" { return }
 go func() {
   p := filepath.Join(root,"request.json")
   t := time.NewTicker(60*time.Millisecond)
   defer t.Stop()
   for {
     select {
     case <-ctx.Done(): return
     case <-t.C:
       b,err := os.ReadFile(p)
       if err != nil || len(b)>131000 { continue }
       if os.Remove(p)!=nil { continue }
       rt.WindowExecJS(ctx,"/*ywd-native-font-audit*/"+string(b))
     }
   }
 }()
}
'''

def install(root, font):
    # Keep the application checkout and all dependency changes in the disposable runner workspace.
    dep=json.loads(subprocess.check_output(["go","mod","download","-json","github.com/wailsapp/go-webview2@v1.0.19"],cwd=root,text=True))
    dest=root.parent/"go-webview2-font-audit"
    shutil.copytree(dep["Dir"],dest)
    edge=dest/"pkg"/"edge"
    (edge/"ywd_font_probe_windows.go").write_text(EDGE,encoding="utf-8")
    p=edge/"chromium.go"
    s=p.read_text(encoding="utf-8")
    needle="\terr := e.webview.ExecuteScript(script, nil)"
    assert s.count(needle)==1
    # Go module cache may mark original files read-only, including on Windows.
    p.chmod(0o666)
    p.write_text(s.replace(needle,"\tif e.handleFontQA(script) { return }\n"+needle),encoding="utf-8")
    subprocess.run(["go","mod","edit","-replace","github.com/wailsapp/go-webview2=../go-webview2-font-audit"],check=True,cwd=root)
    (root/"ywd_font_qa_windows.go").write_text(BRIDGE,encoding="utf-8")
    assert hashlib.sha256(font.read_bytes()).hexdigest()==INTER_SHA
    asset=root/"frontend"/"dist"
    shutil.copyfile(font,asset/"ywd-qa-inter.woff2")
    (asset/"ywd-qa-fonts.css").write_text('@font-face{font-family:"YWD QA Inter";font-weight:100 900;font-display:block;src:url(ywd-qa-inter.woff2) format("woff2")}',encoding="utf-8")
    (asset/"index.html").write_text((asset/"index.html").read_text(encoding="utf-8").replace("</head>",'<link rel="stylesheet" href="ywd-qa-fonts.css"></head>'),encoding="utf-8")
    p=root/"main.go"
    s=p.read_text(encoding="utf-8")
    needle="WindowStartState: windowState,"
    assert s.count(needle)==1
    p.write_text(s.replace(needle,needle+"\n  OnDomReady: ywdFontQAOnDomReady,"),encoding="utf-8")

class Protocol:
    def __init__(self, path): self.n=0; self.path=path
    def call(self, method, params=None, limit=14):
        self.n+=1; q=str(self.n)
        tmp=self.path/"request.tmp"; request=self.path/"request.json"; answer=self.path/f"response-{q}.json"
        tmp.write_text(json.dumps(dict(id=q,method=method,params=params or {})),encoding="utf-8"); tmp.replace(request)
        end=time.monotonic()+limit
        while not answer.is_file() and time.monotonic()<end: time.sleep(.04)
        if not answer.is_file(): raise RuntimeError(f"No native protocol response to {method} (consumed={not request.exists()})")
        result=json.loads(answer.read_text())
        if result["hresult"]!="0x00000000": raise RuntimeError(f"{method}: {result}")
        return json.loads(result["result"] or "{}")
    def js(self, s):
        result=self.call("Runtime.evaluate",dict(expression=s,awaitPromise=True,returnByValue=True))
        if "exceptionDetails" in result: raise RuntimeError(result["exceptionDetails"])
        return result["result"].get("value")
    def collect(self, selectors):
        root=self.call("DOM.getDocument",{"depth":0})["root"]["nodeId"]
        out={}
        for name,selector in selectors.items():
            found=self.call("DOM.querySelectorAll",{"nodeId":root,"selector":selector})["nodeIds"][:4]
            out[name]=[]
            for node in found:
                out[name].append(self.call("CSS.getPlatformFontsForNode",{"nodeId":node})["fonts"])
        return out

STACKS={
 "baseline": None,
 "segoe-variable": '\"Segoe UI Variable\",\"Segoe UI Variable Text\",\"Segoe UI Variable Display\",\"Segoe UI\",Tahoma,\"Noto Sans Arabic\",\"Yu Gothic UI\",\"Malgun Gothic\",\"Microsoft YaHei UI\",system-ui,sans-serif',
 "segoe": '\"Segoe UI\",Tahoma,\"Noto Sans Arabic\",\"Yu Gothic UI\",\"Malgun Gothic\",\"Microsoft YaHei UI\",system-ui,sans-serif',
 "inter": '\"YWD QA Inter\",Tahoma,\"Noto Sans Arabic\",\"Segoe UI\",\"Yu Gothic UI\",\"Malgun Gothic\",\"Microsoft YaHei UI\",system-ui,sans-serif',
}
SPECIMENS={
 "en": "Workstation recovery media 31.7 MB/s 84%",
 "fa": "فایل‌های بازیابی ایستگاه کاری ﴿۱۲۳۴۵۶۷۸۹۰﴾",
 "ar": "استيراد الملفات من المتصفح ١٢٣٤٥٦٧٨٩٠",
 "ja": "作業環境の復旧 ダウンロード",
 "ko": "워크스테이션 복구 다운로드",
 "zh-Hans": "工作站恢复 下载",
}
ROLES={
 "page":".page-name,.v2-settings-section-title","file":".download-row .file-text strong",
 "metadata":".download-row .file-text small","rail":".v2-rail-shell .nav-btn span",
 "speed":".v2-transfer-speed","button":".v2-page-actions button",
 "status":".v2-state-pill","persian-filename":".qa-font-fa","arabic-filename":".qa-font-ar",
}
def inspect(exe, out, font, license_file):
    import win32api,win32con
    from PIL import ImageGrab
    from pywinauto import Desktop
    from windows_typography_review import seed,native_window
    from windows_rc_probe_details import U,metrics,current,switch
    assert hashlib.sha256(font.read_bytes()).hexdigest()==INTER_SHA
    assert hashlib.sha256(license_file.read_bytes()).hexdigest()==LICENSE_SHA
    shutil.copyfile(license_file,out/"Inter-OFL.txt")
    out_data={}
    versions={}
    with tempfile.TemporaryDirectory(prefix="ywd-native-fonts-",ignore_cleanup_errors=True) as tmp:
      base=Path(tmp); _,prior=current(); outcome,actual=switch((1440,900))
      desktop=Desktop(backend="uia")
      try:
       for locale in ("en","fa","ar"):
        home=base/locale; cfg=seed(home); port=home/"qa-protocol"; port.mkdir()
        (cfg/"interface-design").write_text("v2\n"); path=cfg/"downloads.json"
        state=json.loads(path.read_text(encoding="utf-8"))
        state["settings"]["language"]=locale
        # Identical fixture records and relative ordering across each font, Unicode filenames left intact.
        for n, fname in ((13,"آموزش نرم‌افزار و بازیابی.pdf"),(14,"ملفات الاسترداد وأدوات العمل.mp4")):
            item=state["items"][n]; item["fileName"]=fname
        path.write_text(json.dumps(state,ensure_ascii=False),encoding="utf-8")
        env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(home/"Local"),USERPROFILE=str(home),
                 WEBVIEW2_USER_DATA_FOLDER=str(home/"WebView2"),YWD_FONT_QA_DIR=str(port))
        env.pop("YWD_QA_SCENARIO",None)
        proc=subprocess.Popen([str(exe)],cwd=home,env=env)
        try:
          win=native_window(desktop,"You Want Download",lambda:{proc.pid},50)
          U.ShowWindow(win.handle,3); time.sleep(.7)
          protocol=Protocol(port)
          versions[locale]=protocol.call("Browser.getVersion")
          protocol.call("DOM.enable"); protocol.call("CSS.enable")
          protocol.js("(()=>{sessionStorage.removeItem('ywd-font-qa');if(document.documentElement.lang!=="+json.dumps(locale)+"){if(typeof window.ywdSetLanguage==='function')window.ywdSetLanguage("+json.dumps(locale)+");}return true})()")
          start=time.monotonic()
          while time.monotonic()-start<20 and not protocol.js("!!document.querySelector('.download-row .file-text strong')"): time.sleep(.20)
          # Put multilingual controlled sample text into visible, separately inspectable nodes on a diagnostic sheet.
          # The product-window screenshot does not include this sheet.
          for label,stack in STACKS.items():
            script="(async()=>{const r=document.documentElement;const stack="+json.dumps(stack)+";"+"""
              if(stack)r.style.setProperty('--v2-font',stack,'important');else r.style.removeProperty('--v2-font');
              await document.fonts.load('500 14px "YWD QA Inter"');await document.fonts.ready;
              await new Promise(a=>requestAnimationFrame(()=>requestAnimationFrame(a)));
              document.querySelectorAll('.download-row .file-text strong').forEach(e=>{
                if(e.textContent.includes('آموزش'))e.classList.add('qa-font-fa');
                if(e.textContent.includes('الاسترداد'))e.classList.add('qa-font-ar');
              });
              return {actualLanguage:r.lang,direction:r.dir,view:[innerWidth,innerHeight],dpr:devicePixelRatio,visualViewportScale:visualViewport.scale,
                font:getComputedStyle(r).fontFamily,fontsStatus:document.fonts.status};})()
            """
            css=protocol.js(script)
            assert css["actualLanguage"]==locale, css
            win.set_focus()
            m=metrics(win,(1440,900),None,outcome,actual)
            work,frame=m["work"],m["frame"]
            rect=(max(work[0],frame[0]),max(work[1],frame[1]),min(work[2],frame[2]),min(work[3],frame[3]))
            stem=f"{locale}-{label}"
            ImageGrab.grab(rect,all_screens=True).save(out/(stem+"-application.png"))
            glyph=protocol.collect(ROLES)
            script="(async()=>{const data="+json.dumps(SPECIMENS,ensure_ascii=False)+";"+"""
              const host=document.createElement('section');host.id='qa-font-specimens';
              host.style.cssText='position:fixed;inset:76px 24px auto 24px;z-index:2147483647;padding:24px;border:1px solid #53627a;border-radius:12px;background:#16181e;color:#f4f5f7;max-width:890px;font-family:var(--v2-font);';
              const h=document.createElement('h1');h.textContent='QA typography specimens';h.style.cssText='margin:0 0 12px;font-size:24px;font-weight:600;line-height:1.4';host.append(h);
              Object.entries(data).forEach(([lang,text])=>{const line=document.createElement('div');line.style.cssText='padding:8px 0;border-top:1px solid #282d37';[400,500,600].forEach(w=>{const s=document.createElement('span');s.lang=lang;s.dir='auto';s.className='qa-specimen';s.dataset.script=lang;s.dataset.weight=w;s.style.cssText='display:block;font-variant-numeric:tabular-nums;font-size:14px;line-height:1.4;font-weight:'+w;s.textContent=text;line.append(s);});host.append(line);});document.body.append(host);
              await document.fonts.ready;await new Promise(a=>requestAnimationFrame(()=>requestAnimationFrame(a)));
              return Object.fromEntries([...host.querySelectorAll('.qa-specimen')].map(e=>{const r=document.createRange();r.selectNodeContents(e);const b=r.getBoundingClientRect();return [e.dataset.script+'-'+e.dataset.weight,{text:e.textContent,width:b.width,height:b.height,fontWeight:getComputedStyle(e).fontWeight}] }));
              })()
            """
            specimen_metrics=protocol.js(script)
            samples=protocol.collect({f"{lang}-{w}":f'.qa-specimen[data-script="{lang}"][data-weight="{w}"]' for lang in SPECIMENS for w in (400,500,600)})
            ImageGrab.grab(rect,all_screens=True).save(out/(stem+"-specimens.png"))
            protocol.js("document.getElementById('qa-font-specimens')?.remove();true")
            out_data[stem]=dict(css=css,nativeWindow=m,glyphs=glyph,specimens=samples,specimenMetrics=specimen_metrics)
            (out/"native-font-attribution.json").write_text(json.dumps(dict(source=SOURCE,webviewVersions=versions,measurements=out_data),ensure_ascii=False,indent=2),encoding="utf-8")
            print(stem,css,{lang:samples[lang+"-500"] for lang in SPECIMENS},flush=True)
        finally:
          subprocess.run(["taskkill","/pid",str(proc.pid),"/t","/f"],capture_output=True,check=False)
      finally:
       win32api.ChangeDisplaySettings(prior,0)
    assert len(out_data)==12
    assert any(f["isCustomFont"] and "Inter" in (f["familyName"]+f["postScriptName"]) for sample in out_data["en-inter"]["specimens"]["en-500"] for f in sample)
    assert any(f["glyphCount"] for sample in out_data["fa-inter"]["specimens"]["fa-500"] for f in sample)
    print("Native WebView glyph family evidence captured. Physical scaling above runner setting unavailable unless native DPI actually changes.",flush=True)

def install_font_in_chunks(protocol, encoded):
    protocol.js("window.ywdQaFontData='';true")
    for start in range(0,len(encoded),50000):
        protocol.js("window.ywdQaFontData+="+json.dumps(encoded[start:start+50000])+";true")
    protocol.js("""(()=>{const s=document.createElement('style');s.textContent='@font-face{font-family:"YWD QA Inter";font-weight:100 900;font-display:block;src:url(data:font/woff2;base64,'+window.ywdQaFontData+') format("woff2")}';document.head.append(s);delete window.ywdQaFontData;return true})()""")

def main():
    if os.name!="nt" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted": raise RuntimeError("Only on disposable Windows QA")
    p=argparse.ArgumentParser()
    p.add_argument("--install",type=Path);p.add_argument("--exe",type=Path)
    p.add_argument("--out",type=Path);p.add_argument("--font",type=Path);p.add_argument("--license",type=Path)
    a=p.parse_args()
    if a.install: install(a.install.resolve(),a.font); return
    a.out.mkdir(parents=True,exist_ok=True)
    inspect(a.exe.resolve(strict=True),a.out,a.font,a.license)
if __name__=="__main__": main()
