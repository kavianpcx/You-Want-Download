/* Windows QA only. The workflow copies this file into a disposable build.
   Production frontend/dist never contains it. No network or installer is used. */
(() => {
 let mode = '';
 let handler = null;
 const api = window.go?.main?.App, runtime = window.runtime;
 if (!api || !runtime) return;
 const stagedFixture=sessionStorage.getItem('ywd.qa.slow-history')==='1';
 if(stagedFixture){
  sessionStorage.removeItem('ywd.qa.slow-history');
  try{const current=JSON.parse(localStorage.getItem('ywd.appearance.v1')||'{}');
   localStorage.setItem('ywd.appearance.v1',JSON.stringify({...current,language:'en'}));
  }catch{}
  document.addEventListener('DOMContentLoaded',()=>window.ywdSetLanguage?.('en'),{once:true});
  const open=api.OpenHistory?.bind(api), page=api.HistoryPage?.bind(api), add=api.AddReviewedDownloads?.bind(api);
  if(open&&page){
   const label=document.createElement('span');label.textContent='QA fixture · delayed local history';
   label.style.cssText='position:fixed;inset-inline-start:18px;inset-block-end:38px;z-index:100;padding:4px 8px;border-radius:6px;background:#372608;color:#ffe4a0;font-size:12px';
   document.body.append(label);
   api.OpenHistory=async (...args)=>{const seed=await open(...args);await new Promise(r=>setTimeout(r,6500));return seed;};
   api.HistoryPage=async (...args)=>{const batch=await page(...args);await new Promise(r=>setTimeout(r,4200));return batch;};
   if(add)api.AddReviewedDownloads=async (...args)=>{await new Promise(r=>setTimeout(r,1900));return add(...args);};
  }
 }
 const confirm=api.ConfirmInterfaceDesignReady?.bind(api);
 api.ConfirmInterfaceDesignReady = (...args) => {
  if(sessionStorage.getItem('ywd.qa.noConfirm')==='1'||localStorage.getItem('ywd.qa.noConfirm')==='1'){
   sessionStorage.removeItem('ywd.qa.noConfirm');localStorage.removeItem('ywd.qa.noConfirm');
   return Promise.resolve(); // deliberately simulate a failed V2 first paint once
  }
  return confirm?.(...args);
 };
 const originalEvent = runtime.EventsOn;
 runtime.EventsOn = (name, f) => {
  if (name === 'update:progress') handler = f;
  return originalEvent(name, f);
 };
 const check = api.CheckUpdate?.bind(api), install = api.InstallUpdate?.bind(api), close = api.WindowClose?.bind(api);
 api.CheckUpdate = async () => {
  if (!mode) return check?.();
  const chosen=mode;
  await new Promise(resolve=>setTimeout(resolve,chosen==='checking'?4500:120));
  if(chosen==='checking'||chosen==='current')return {status:'current',message:'This review fixture is up to date.'};
  if(chosen==='failure')return {status:'error',message:'Review fixture: the update server did not respond.'};
  return {status:'available',version:'9.0.0-test',canInstall:chosen!=='unsupported',message:'Review fixture: an update is available. No package is downloaded.'};
 };
 api.InstallUpdate = async () => {
  if(!mode)return install?.();
  const chosen=mode;
  await new Promise(r=>setTimeout(r,150));
  handler?.({phase:'downloading',downloaded:6291456,total:10485760});
  await new Promise(r=>setTimeout(r,chosen==='downloading'?4300:240));
  handler?.({phase:'verifying',downloaded:10485760,total:10485760});
  await new Promise(r=>setTimeout(r,chosen==='verifying'?4300:240));
  return chosen==='ready'?{status:'ready',message:'Review fixture: verification completed. No installer is launched.'}:{status:'error',message:'Review fixture: installation was not run.'};
 };
 api.WindowClose = () => mode==='ready'?Promise.resolve():close?.();
 const rgb = color => [...color.matchAll(/[\d.]+/g)].map(x=>Number(x[0]));
 const composite=(fg,bg)=>fg.slice(0,3).map((v,i)=>v*(fg[3]??1)+bg[i]*(1-(fg[3]??1)));
 const surface=node=>node?composite(rgb(getComputedStyle(node).backgroundColor),surface(node.parentElement)):[255,255,255];
 const brightness=rgb=>rgb.map(v=>v/255).map(v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4).reduce((a,v,i)=>a+v*[.2126,.7152,.0722][i],0);
 const contrast=(a,b)=>{const lo=Math.min(brightness(a),brightness(b)),hi=Math.max(brightness(a),brightness(b));return +((hi+.05)/(lo+.05)).toFixed(2);};
 const describe = (selector) => {
  const matches=[...document.querySelectorAll(selector)];
  const node=matches.find(x=>x.getClientRects().length)||matches[0];
  if(!node) return null;
  const css=getComputedStyle(node), rect=node.getBoundingClientRect();
  return {rect:{x:rect.x,y:rect.y,width:rect.width,height:rect.height,right:rect.right,bottom:rect.bottom},
   clientWidth:node.clientWidth,scrollWidth:node.scrollWidth,display:css.display,direction:css.direction,
   fontSize:css.fontSize,fontFamily:css.fontFamily,fontWeight:css.fontWeight,lineHeight:css.lineHeight, clipped:node.scrollWidth>node.clientWidth+1&&node.clientWidth>0,color:css.color,background:css.backgroundColor,contrast:contrast(composite(rgb(css.color),surface(node)),surface(node)),
   border:css.borderColor,position:css.position,overflowX:css.overflowX,grid:css.gridTemplateColumns,
   gap:css.columnGap,height:css.height,padding:css.padding,textOverflow:css.textOverflow,whiteSpace:css.whiteSpace,transitionDuration:css.transitionDuration,animationDuration:css.animationDuration,ariaDisabled:node.getAttribute('aria-disabled'),disabled:node.matches(':disabled'),focused:node===document.activeElement,displayed:!!node.getClientRects().length};
 };
 window.addEventListener('keydown',e=>{
  if(!e.ctrlKey||!e.altKey||e.code!=='F8')return;
  e.preventDefault();e.stopImmediatePropagation();
  const selectors=['html','body','.window-chrome','.shell','#downloads-screen','#download-list',
   '.downloads-table','.v2-package-row','.v2-package-child','.v2-package-child[aria-selected="true"]','#details',
   '.v2-details-tabs','#settings-screen','#updates-screen','#queues-dialog','#add-dialog',
   '.v2-package-parts','#new-download','.v2-transfer-hero','.v2-transfer-speed','.v2-transfer-size','.download-row .file-text strong','.download-row .file-text small','.download-row .v2-state-pill','.download-row .bar-track','.v2-overview','.v2-command-bar','.v2-global-status','.rail','.download-row:not(.v2-package-row)','.multipart-prefix','.multipart-suffix','.v2-overview .v2-command','.setting-group:not([hidden])','.setting-group:not([hidden]) .setting-card','.setting-group:not([hidden]) .setting-card input','.setting-group:not([hidden]) .setting-card select','.settings-tab[aria-selected="true"]','#v2-proxy-draft','.v2-proxy-configured:not([hidden])','.scheduler-queue-button','.scheduler-queue-row.is-current','#queue-start-clock','#queue-end-clock','#queue-set','#updates-screen button','.v2-update-status','.v2-update-progress','#download-context:not([hidden])','.v2-name-tip:not([hidden])','.empty','[data-id="qa-long"] .file-text strong','[data-id="qa-long"] .multipart-prefix','[data-id="qa-long"] .multipart-suffix','#details .details-grid','#add-dialog button:disabled','#v2-command-palette'];
  const sample={reducedMotion:matchMedia('(prefers-reduced-motion: reduce)').matches,viewport:{width:innerWidth,height:innerHeight,dpr:devicePixelRatio,visualViewportScale:window.visualViewport?.scale,cssZoom:getComputedStyle(document.documentElement).zoom},queue:{name:document.getElementById('queue-selected-name')?.textContent,repeat:!!document.getElementById('queue-mode-repeat')?.checked,segments:document.querySelectorAll('.v2-timeline-track>span').length},records:Object.fromEntries(selectors.map(x=>[x,describe(x)]))};
  runtime.ClipboardSetText('YWD-QA-LAYOUT:'+JSON.stringify(sample));
 },true);
 window.addEventListener('keydown',e=>{
  if(!e.ctrlKey||!e.altKey)return;
  if(e.code==='F10'){
   e.preventDefault();e.stopImmediatePropagation();
   sessionStorage.setItem('ywd.qa.slow-history','1');location.reload();return;
  }
  const langs={F1:'en',F2:'fa',F3:'ar'};
  if(langs[e.code]){
   e.preventDefault();e.stopImmediatePropagation();
   window.ywdSetLanguage?.(langs[e.code]);
   return;
  }
  if(!/^Digit[0-9]$/.test(e.code))return;
  e.preventDefault();e.stopImmediatePropagation();
  if(e.code==='Digit9'){
   localStorage.setItem('ywd.qa.noConfirm','1');
   const marker=document.createElement('span');marker.textContent='QA fallback armed';
   marker.style.cssText='position:fixed;inset-inline-start:16px;inset-block-end:38px;z-index:100';
   document.body.append(marker);return;
  }
  mode=['','current','checking','available','downloading','verifying','ready','failure','unsupported'][Number(e.code.at(-1))];
  const flag=document.getElementById('qa-updater-mode');
  if(flag)flag.remove();
  if(!mode){window.location.reload();return;}
  const tag=document.createElement('span');
  tag.id='qa-updater-mode';tag.textContent='QA fixture · '+mode+' · no installation';
  Object.assign(tag.style,{position:'fixed',insetInlineStart:'16px',insetBlockEnd:'42px',padding:'5px 8px',borderRadius:'6px',zIndex:'100',background:'#372608',color:'#ffe4a0',fontSize:'12px'});
  document.body.append(tag);
 },true);
})();
