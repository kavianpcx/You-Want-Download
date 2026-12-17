/* Windows QA only. The workflow copies this file into a disposable build.
   Production frontend/dist never contains it. No network or installer is used. */
(() => {
 let mode = '';
 let handler = null;
 const api = window.go?.main?.App, runtime = window.runtime;
 if (!api || !runtime) return;
 const openHistory=api.OpenHistory?.bind(api), pageHistory=api.HistoryPage?.bind(api), addReviewed=api.AddReviewedDownloads?.bind(api);
 const reviewScenario=api.QAReviewScenario?.().catch(()=>null);
 let staged=false, phase='', result=[], archiveReleased=false, reporting=false;
 const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
 async function gate(command){
  const expires=performance.now()+16500;
  while(performance.now()<expires){
   if(await api.QAPerfCommand?.()===command)return;
   await sleep(100);
  }
  throw new Error('QA gate timed out: '+command);
 }
 function reportReview(){
  if(reporting||!api.QAPerfSample)return;
  reporting=true;
  const visible=(q)=>{const e=document.querySelector(q);return !!e&&e.getClientRects().length>0;};
  const snapshot={
   phase, result, history:document.documentElement.dataset.historyState||'',
   screen:visible('#settings-screen')?'settings':visible('#downloads-screen')?'downloads':'other',
   section:document.querySelector('[data-settings-tab].selected')?.dataset.settingsTab||'',
   query:document.querySelector('#search')?.value||'', addOpen:visible('#add-dialog'),
   pending:visible('.v2-add-request')||visible('.v2-pending-row'),
   archiveReleased, rows:[...document.querySelectorAll('#download-list .download-row[data-id]')].map(e=>e.dataset.id),
  };
  Promise.resolve(api.QAPerfSample('review',JSON.stringify(snapshot))).catch(()=>{}).finally(()=>{reporting=false});
 }
 if(openHistory&&pageHistory&&reviewScenario){
  api.OpenHistory=async (...args)=>{
   staged=(await reviewScenario)==='slow-history';
   if(!staged)return openHistory(...args);
   if(!document.getElementById('qa-history-fixture')){
    const label=document.createElement('span');label.id='qa-history-fixture';label.textContent='QA fixture · delayed local history';
    label.setAttribute('role','status');
    label.style.cssText='position:fixed;left:50%;bottom:3px;transform:translateX(-50%);z-index:100;padding:4px 8px;border-radius:6px;background:#372608;color:#ffe4a0;font-size:12px;pointer-events:none';
    document.body.append(label);
    setInterval(reportReview,150);
   }
   const seed=await openHistory(...args);
   phase='seed-held';reportReview();
   await gate('seed');
   phase='seed-released';
   return seed;
  };
  api.HistoryPage=async (...args)=>{
   const data=await pageHistory(...args);
   if(staged&&!archiveReleased){
    phase='tail-held';reportReview();
    await gate('tail');
    archiveReleased=true;phase='tail-released';reportReview();
   }
   return data;
  };
  if(addReviewed)api.AddReviewedDownloads=async (...args)=>{
   if(!staged)return addReviewed(...args);
   // No competing command consumer: Add is released by elapsed capture time,
   // while the independent tail stays under explicit test control.
   phase='add-pending';reportReview();await sleep(2500);
   result=await addReviewed(...args);
   phase='add-native-confirmed';reportReview();
   return result;
  };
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
  const inViewport=node=>{
   if(!node?.getClientRects().length)return false;
   const box=node.getBoundingClientRect();
   return box.width>0&&box.height>0&&box.left>=-1&&box.top>=-1&&box.right<=innerWidth+1&&box.bottom<=innerHeight+1;
  };
  const tip=document.querySelector('.v2-name-tip:not([hidden])');
  const menu=document.querySelector('#download-context:not([hidden])');
  const dropdown=[...document.querySelectorAll('.select-options:not([hidden])')].find(x=>x.getClientRects().length);
  const target=document.querySelector('[data-id="qa-long"] .file-text strong');
  const scroll=document.getElementById('settings-scroll');
  const details=document.querySelector('#details:not([hidden])');
  const errorCopy=details?.querySelector('button[aria-label="Copy error details"]');
  const errorRect=errorCopy?.getBoundingClientRect(), detailsRect=details?.getBoundingClientRect();
  const errorHit=errorRect?document.elementFromPoint(errorRect.x+errorRect.width/2,errorRect.y+errorRect.height/2):null;

  sample.longFile={
   shownSuffix:target?.querySelector('.multipart-suffix')?.textContent,
   fileName:target?.dataset.v2Tip,
   fallbackName:target?.textContent,
   isHovered:target?.matches(':hover')||false,
   tooltip:tip?.textContent,
   tooltipInViewport:inViewport(tip),
   menuItems:menu?[...menu.querySelectorAll('[role=menuitem]')].filter(x=>x.getClientRects().length).map(x=>(x.querySelector(':scope > span')?.textContent||x.textContent).trim()):[],
   menuInViewport:inViewport(menu),
   detailName:details?.querySelector('#details-title')?.textContent,
   technicalError:details?.querySelector('#detail-error')?.textContent,
   detailsRect:detailsRect?.toJSON(),detailScrollHeight:details?.scrollHeight,detailClientHeight:details?.clientHeight,
   errorCopyRect:errorRect?.toJSON(),
   errorCopyReachable:!!(errorCopy&&detailsRect&&errorRect&&inViewport(errorCopy)&&errorCopy.contains(errorHit)&&errorRect.top>=detailsRect.top&&errorRect.bottom<=detailsRect.bottom),
   emptyText:document.querySelector('#download-list .empty strong')?.textContent,
   mountedLongRow:!!target
  };
  sample.dropdown=dropdown?{
   label:dropdown.getAttribute('aria-label'),inViewport:inViewport(dropdown),
   options:[...dropdown.querySelectorAll('[role=option]')].map(x=>({text:x.textContent,selected:x.getAttribute('aria-selected')==='true'}))
  }:null;
  const filterPanel=document.querySelector('#v2-secondary-filters:not([hidden])');
  sample.filterPanel=filterPanel?{
   inViewport:inViewport(filterPanel),
   height:filterPanel.getBoundingClientRect().height,
   nestedListbox:!!dropdown,
   groups:[...filterPanel.querySelectorAll('[data-filter-section]')].map(section=>({
    key:section.dataset.filterSection,
    options:[...section.querySelectorAll('button')].map(button=>({
     text:button.textContent,selected:button.getAttribute('aria-pressed')==='true',
     inViewport:inViewport(button),enabled:!button.disabled
    }))
   }))
  }:null;
  const saveCue=document.getElementById('settings-saved-hint');
  sample.settingsResult=saveCue?{state:saveCue.dataset.saveResult,text:saveCue.textContent}:null;
  const currentSettingsPanel=document.querySelector('#settings-scroll [data-setting-group]:not([hidden])');
  const settingsAdvanced=currentSettingsPanel?.querySelector('details.v2-settings-advanced');
  const endControls=currentSettingsPanel?[...currentSettingsPanel.querySelectorAll('button,input,textarea,select,summary')].filter(n=>{
   const closed=n.closest('details:not([open])');
   return n.getClientRects().length>0&&(!closed||closed.firstElementChild===n);
  }):[];
  const endControl=endControls.at(-1), endRect=endControl?.getBoundingClientRect(), scrollRect=scroll?.getBoundingClientRect();
  sample.settingsScroll=scroll?{
   top:scroll.scrollTop,fullHeight:scroll.scrollHeight,viewportHeight:scroll.clientHeight,
   rect:scroll.getBoundingClientRect().toJSON(),
   advancedOpen:settingsAdvanced?.open,advancedSummary:settingsAdvanced?.querySelector('summary')?.getBoundingClientRect().toJSON(),
   lastControl:endControl?.getAttribute('aria-label')||endControl?.textContent?.trim()||endControl?.id,
   lastControlAtEnd:!!(endRect&&scrollRect&&inViewport(endControl)&&endRect.bottom<=scrollRect.bottom+1&&endRect.top>=scrollRect.top-1),
   keepInViewport:inViewport([...scroll.querySelectorAll('button')].find(x=>x.textContent.trim()==='Keep'))
  }:null;
  runtime.ClipboardSetText('YWD-QA-LAYOUT:'+JSON.stringify(sample));
 },true);
 window.addEventListener('keydown',e=>{
  if(!e.ctrlKey||!e.altKey)return;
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
