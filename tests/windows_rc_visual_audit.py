"""Audit packaged Wails/WebView2 in a disposable Windows session; never touches a real profile."""
import argparse
import ctypes as C
from contextlib import contextmanager
from ctypes import wintypes as W
from hashlib import sha256
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time
import winreg
import psutil
from urllib.request import urlopen

from PIL import ImageGrab
from playwright.sync_api import sync_playwright
from pywinauto import Desktop
from windows_typography_review import seed, native_window
from windows_design_v2_qa import wait

U=C.WinDLL('user32',use_last_error=True)
D=C.WinDLL('dwmapi',use_last_error=True)
U.GetDpiForWindow.argtypes=[W.HWND]; U.GetDpiForWindow.restype=W.UINT
U.ShowWindow.argtypes=[W.HWND,C.c_int]
U.IsZoomed.argtypes=[W.HWND];U.IsZoomed.restype=W.BOOL
U.SetWindowPos.argtypes=[W.HWND,W.HWND,C.c_int,C.c_int,C.c_int,C.c_int,W.UINT]
U.SetWindowPos.restype=W.BOOL
D.DwmGetWindowAttribute.argtypes=[W.HWND,W.DWORD,C.c_void_p,W.DWORD]
FIXED=[(1024,768),(1280,800),(1440,900),(1920,1080)]
AUDIT={'page':'.page-name,.v2-settings-section-title,.v2-queues-heading h1',
       'section':'.v2-queue-workspace h2,.v2-setting-card h2,#settings-screen .setting-card h2',
       'filename':'.download-row .file-text strong,.v2-queue-member-label>span',
       'metadata':'.download-row .file-text small,.v2-package-meta,.v2-queue-member-domain',
       'navigation':'.v2-rail-shell .nav-btn span,.rail .nav-btn',
       'nav-count':'.v2-rail-shell .nav-number,.rail .nav-number',
       'helper':'.v2-settings-section-subtitle,#settings-screen .setting-card p,.v2-queues-page .queue-note',
       'button':'.v2-page-actions button,#add-url,.v2-queues-page button,.setting-card button',
       'live-speed':'.v2-transfer-speed',
       'status':'.v2-state-pill,.v2-global-status',
       'queue-time':'.scheduler-window-row .select-trigger,.scheduler-choice label',
       'footer':'.v2-global-status,.bottom-row',
       'row-grid':'.download-list .download-row',
       'inspector':'#details',
       'dialog':'dialog[open]',
       'selector-card':'.v2-design-option',
       'review-filename':'.review-name,.native-review-row .file-name',
       'review-footer':'.review-footer',
       'root':'html'}
RESOLVE_VISIBLE=r"""(names)=> {
  const visible=e=>e&&e.getClientRects().length&&getComputedStyle(e).visibility==='visible';
  const rgb=c=>[...c.matchAll(/[.\d]+/g)].map(n=>Number(n[0]));
  const luminance=rgb=>[.2126,.7152,.0722].reduce((v,k,i)=>v+k*((rgb[i]/255)<=.04045?(rgb[i]/255)/12.92:((rgb[i]/255+.055)/1.055)**2.4),0);
  const cssColor=(e)=>{
    const trail=[];for(let p=e;p;p=p.parentElement){const v=getComputedStyle(p);trail.push(v.backgroundColor);}
    let bg=[255,255,255];for(const c of trail.reverse()){let a=rgb(c);if(a.length>=3){const k=a.length>=4?a[3]:1;bg=bg.map((x,i)=>x*(1-k)+a[i]*k);}}
    const col=rgb(getComputedStyle(e).color); return {solidBackgroundApprox:bg,color:col,contrastApprox:col.length>=3?(Math.max(luminance(bg),luminance(col))+.05)/(Math.min(luminance(bg),luminance(col))+.05):null};
  };
  const roles=[];
  for(const [role,sel] of Object.entries(names)){
    const e=[...document.querySelectorAll(sel)].find(visible);if(!e)continue;
    const c=getComputedStyle(e),b=e.getBoundingClientRect();
    const text=(e.innerText||e.getAttribute('aria-label')||'').trim().slice(0,200);
    const range=document.createRange();range.selectNodeContents(e);
    const textBoxes=[...range.getClientRects()].filter(r=>r.width&&r.height).slice(0,6).map(r=>[r.x,r.y,r.width,r.height]);
    e.setAttribute('data-independent-audit-node',role);
    roles.push({role,text,selector:sel,fontFamily:c.fontFamily,fontSize:c.fontSize,fontWeight:c.fontWeight,lineHeight:c.lineHeight,
      letterSpacing:c.letterSpacing,fontVariantNumeric:c.fontVariantNumeric,color:c.color,
      ...cssColor(e),textBoxes,bounds:[b.x,b.y,b.width,b.height],grid:c.gridTemplateColumns,
      scroll:[e.clientWidth,e.scrollWidth,e.clientHeight,e.scrollHeight],clip:c.overflowX});
  }
  return {inner:[innerWidth,innerHeight],outer:[outerWidth,outerHeight],client:[document.documentElement.clientWidth,document.documentElement.clientHeight],
    scroll:[document.documentElement.scrollWidth,document.documentElement.scrollHeight],
    devicePixelRatio,visualViewportScale:window.visualViewport?.scale,screen:[screen.width,screen.height,screen.availWidth,screen.availHeight],
    reducedMotion:matchMedia('(prefers-reduced-motion: reduce)').matches,roles};
}"""

def bounds(r):return [r.left,r.top,r.right,r.bottom]

def physical(win):
    h=win.handle
    work=W.RECT()
    if not U.SystemParametersInfoW(0x0030,0,C.byref(work),0):raise C.WinError(C.get_last_error())
    rect=W.RECT();U.GetWindowRect(h,C.byref(rect))
    frame=W.RECT()
    if D.DwmGetWindowAttribute(h,9,C.byref(frame),C.sizeof(frame))!=0:frame=rect
    client=W.RECT();U.GetClientRect(h,C.byref(client))
    dpi=U.GetDpiForWindow(h)
    return dict(workArea=bounds(work),window=bounds(rect),visibleFrame=bounds(frame),client=bounds(client),
                dpi=dpi,scalePercent=round(100*dpi/96) if dpi else None,isMaximized=bool(U.IsZoomed(h)))

def diagnostics(session,page):
    out=page.evaluate(RESOLVE_VISIBLE,AUDIT)
    root=session.send('DOM.getDocument',{'depth':0})['root']['nodeId']
    for role in out['roles']:
        node=session.send('DOM.querySelector',{'nodeId':root,'selector':f'[data-independent-audit-node="{role["role"]}"]'})['nodeId']
        if not node:continue
        try:
            role['platformFonts']=session.send('CSS.getPlatformFontsForNode',{'nodeId':node})['fonts']
            styles=session.send('CSS.getMatchedStylesForNode',{'nodeId':node})
            role['typographyRules']=[{'selector':x['rule']['selectorList']['text'],'origin':x['rule']['origin'],
                 'styleSheetId':x['rule'].get('styleSheetId'),
                 'activeProperties':{y['name']:y['value'] for y in x['rule']['style']['cssProperties']
                   if y['name'] in ('font','font-size','font-weight','line-height','grid-template-columns','color','letter-spacing','padding')
                   and not y.get('disabled') and y.get('parsedOk',True)}}
                 for x in styles.get('matchedCSSRules',[])
                 if any(y['name'] in ('font','font-size','font-weight','line-height','grid-template-columns') for y in x['rule']['style']['cssProperties'])][-16:]
        except Exception as exc: role['cdpObservationError']=str(exc)
    page.evaluate("document.querySelectorAll('[data-independent-audit-node]').forEach(x=>x.removeAttribute('data-independent-audit-node'))")
    return out

def selector_click(page,sel):
    target=page.locator(sel).filter(visible=True).first
    target.click(timeout=10000)
    page.wait_for_timeout(175)

def capture_view(out,session,page,stage,size,mode,window=None):
    report=diagnostics(session,page)
    height=report['inner'][1]
    report['captureMode']=mode
    report['targetViewport']=size
    if window is not None:report['physical']=physical(window)
    (out/(stage+'.json')).write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
    page.screenshot(path=str(out/(stage+'.png')),animations='disabled',timeout=20000)
    return report

@contextmanager
def local_webview_debugging(exe):
    # Microsoft’s documented per-app WebView2 policy, limited to a clean hosted
    # runner and this exact executable name. Restore any previous value.
    path=r'Software\Policies\Microsoft\Edge\WebView2\AdditionalBrowserArguments'
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER,path,0,winreg.KEY_QUERY_VALUE|winreg.KEY_SET_VALUE) as k:
        try:old=winreg.QueryValueEx(k,exe.name)
        except FileNotFoundError:old=None
        winreg.SetValueEx(k,exe.name,0,winreg.REG_SZ,'--remote-debugging-port=0 --remote-debugging-address=127.0.0.1')
        try:yield
        finally:
            if old:winreg.SetValueEx(k,exe.name,0,old[1],old[0])
            else:winreg.DeleteValue(k,exe.name)


def discover(home,proc):
    for marker in home.rglob('DevToolsActivePort'):
        try:
            n=int(marker.read_text(encoding='ascii').splitlines()[0])
            if 1024<=n<=65535 and any(t.get('type')=='page' for t in (get_targets(n) or [])):
                return n
        except (ValueError,OSError,IndexError):
            continue
    for p in psutil.Process(proc.pid).children(recursive=True):
        try:
            for c in p.net_connections(kind='tcp'):
                if c.status=='LISTEN' and c.laddr.ip=='127.0.0.1':
                    if any(t.get('type')=='page' for t in (get_targets(c.laddr.port) or [])):
                        return c.laddr.port
        except (psutil.Error,OSError):pass
    return None

def get_targets(port):
    try:
        with urlopen(f'http://127.0.0.1:{port}/json/list',timeout=.5) as r:
            return json.load(r)
    except OSError:
        return None

def grab_native(out,win):
    U.ShowWindow(win.handle,3)
    time.sleep(.8)
    info=physical(win)
    bounds_=info['visibleFrame']
    work=info['workArea']
    # Preserve the true visible window and identify taskbar overlap separately.
    visible=[max(bounds_[0],work[0]),max(bounds_[1],work[1]),min(bounds_[2],work[2]),min(bounds_[3],work[3])]
    if visible[2]>visible[0] and visible[3]>visible[1]:
        ImageGrab.grab(tuple(visible),all_screens=True).save(out/'native-maximized-window.png')
    with (out/'native-window-geometry.json').open('w',encoding='utf-8') as f:
        json.dump(info,f,indent=2)
    return info

def mode_run(exe,mode,out,detailed):
    out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='ywd-windows-cascade-',ignore_cleanup_errors=True) as tmp:
        home=Path(tmp);cfg=seed(home)
        if mode=='v2':(cfg/'interface-design').write_text('v2\n',encoding='utf-8')
        env=dict(os.environ,APPDATA=str(cfg.parent),LOCALAPPDATA=str(home/'Local'),USERPROFILE=str(home),
                 WEBVIEW2_USER_DATA_FOLDER=str(home/'IsolatedWebView2'),
                 WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS='--remote-debugging-port=0 --remote-debugging-address=127.0.0.1')
        for k in ('YWD_QA_SCENARIO','YWD_QA_RESULT_DIR'):env.pop(k,None)
        proc=subprocess.Popen([str(exe)],cwd=home,env=env)
        try:
            win=native_window(Desktop(backend='uia'),'You Want Download',lambda:{proc.pid},45)
            geo=grab_native(out,win)
            try:
                port=wait(lambda:discover(home,proc),'No isolated WebView2 CDP page target',20)
            except AssertionError:
                diag=[]
                for p in psutil.Process(proc.pid).children(recursive=True):
                    try:diag.append({'exe':p.name(),'debugArgs':[a for a in p.cmdline() if 'debug' in a.lower()],'ports':[str(x.laddr) for x in p.net_connections('tcp') if x.status=='LISTEN']})
                    except psutil.Error:pass
                (out/'webview-debug-availability.json').write_text(json.dumps(diag,indent=2),encoding='utf-8')
                raise
            with sync_playwright() as pw:
                browser=pw.chromium.connect_over_cdp(f'http://127.0.0.1:{port}',timeout=15000)
                assert len(browser.contexts)==1
                ctx=browser.contexts[0]
                page=next(p for p in ctx.pages if p.evaluate("!!document.querySelector('#downloads-screen')"))
                sess=ctx.new_cdp_session(page)
                sheets={}
                sess.on('CSS.styleSheetAdded',lambda v:sheets.update({v['header']['styleSheetId']:v['header'].get('sourceURL','')}))
                sess.send('DOM.enable');sess.send('CSS.enable')
                page.locator('.download-row').first.wait_for(timeout=15000)
                assert page.evaluate("document.documentElement.dataset.interfaceDesign || 'original'") == mode
                actual=capture_view(out,sess,page,'native-maximized',None,'native actual Windows work area',win)
                if detailed:
                    for w,h in FIXED:
                        # Keep physical Windows DPI distinct. Selected matched sizes
                        # are CSS sizes rendered by real WebView2 if larger than the host.
                        sess.send('Emulation.setDeviceMetricsOverride',dict(width=w,height=h,deviceScaleFactor=actual['devicePixelRatio'],mobile=False))
                        page.wait_for_timeout(180)
                        capture_view(out,sess,page,f'{w}x{h}-downloads',[w,h],'actual packaged WebView2 with controlled CSS viewport',win)
                    for phase,selector in [('queues','#open-named-queues'),('settings','.nav-btn[data-view="settings"]')]:
                        sess.send('Emulation.clearDeviceMetricsOverride')
                        selector_click(page,selector)
                        capture_view(out,sess,page,'native-'+phase,None,'native actual Windows work area',win)
                        for w,h in FIXED:
                            sess.send('Emulation.setDeviceMetricsOverride',dict(width=w,height=h,deviceScaleFactor=actual['devicePixelRatio'],mobile=False))
                            page.wait_for_timeout(175)
                            capture_view(out,sess,page,f'{w}x{h}-{phase}',[w,h],'actual packaged WebView2 with controlled CSS viewport',win)
                    sess.send('Emulation.clearDeviceMetricsOverride')
                (out/'stylesheet-map.json').write_text(json.dumps(sheets,indent=2),encoding='utf-8')
        finally:
            subprocess.run(['taskkill','/pid',str(proc.pid),'/t','/f'],capture_output=True,check=False)

def main():
    if os.name!='nt' or os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted':
        raise RuntimeError('Run only on disposable hosted Windows CI')
    p=argparse.ArgumentParser()
    p.add_argument('exe',type=lambda x:Path(x).resolve(strict=True))
    p.add_argument('--sha256',required=True)
    p.add_argument('--out',type=Path,required=True)
    args=p.parse_args()
    digest=sha256(args.exe.read_bytes()).hexdigest()
    assert digest==args.sha256,'Incorrect audit binary SHA-256'
    args.out.mkdir(parents=True,exist_ok=True)
    (args.out/'build.json').write_text(json.dumps(dict(sha256=digest,physicalDpiClaim=False,
       note='Physical maximized captures and CDP-controlled CSS viewport captures are distinct. Contrast estimates exclude gradients and antialiasing.'),indent=2))
    with local_webview_debugging(args.exe):
        mode_run(args.exe,'original',args.out/'Original',False)
        mode_run(args.exe,'v2',args.out/'V2',True)
if __name__=='__main__':main()
