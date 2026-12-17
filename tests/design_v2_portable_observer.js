/* Read-only native WebView observer. Called externally by disposable QA; never embedded. */
() => {
 // Chromium emits several computed color forms, including color(srgb ...).
 // Normalize into the luminance function's 0..255 contract once per color.
 const palette=document.createElement('canvas');
 palette.width=palette.height=1;
 const paint=palette.getContext('2d',{willReadFrequently:true,colorSpace:'srgb'});
 const normalized=new Map();
 const rgb=color=>{
  if(!normalized.has(color)){
   paint.clearRect(0,0,1,1);
   paint.fillStyle='#000';
   paint.fillStyle=color;
   paint.fillRect(0,0,1,1);
   const [r,g,b,a]=paint.getImageData(0,0,1,1).data;
   normalized.set(color,[r,g,b,a/255]);
  }
  return normalized.get(color);
 };
 const surfaces=new WeakMap();
 const composite=(fg,bg)=>fg.slice(0,3).map((v,i)=>v*(fg[3]??1)+bg[i]*(1-(fg[3]??1)));
 const surface=node=>{
  if(!node)return [255,255,255];
  if(!surfaces.has(node))surfaces.set(node,composite(rgb(getComputedStyle(node).backgroundColor),surface(node.parentElement)));
  return surfaces.get(node);
 };
 const brightness=rgb=>rgb.map(v=>v/255).map(v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4).reduce((a,v,i)=>a+v*[.2126,.7152,.0722][i],0);
 const contrast=(a,b)=>{const lo=Math.min(brightness(a),brightness(b)),hi=Math.max(brightness(a),brightness(b));return +((hi+.05)/(lo+.05)).toFixed(2);};
 const describe = (selector) => {
  const matches=[...document.querySelectorAll(selector)];
  const node=matches.find(x=>x.checkVisibility?.({visibilityProperty:true})&&x.getClientRects().length)||matches[0];
  if(!node) return null;
  const css=getComputedStyle(node), rect=node.getBoundingClientRect();
  return {rect:{x:rect.x,y:rect.y,width:rect.width,height:rect.height,right:rect.right,bottom:rect.bottom},
   clientWidth:node.clientWidth,scrollWidth:node.scrollWidth,display:css.display,direction:css.direction,
   fontSize:css.fontSize,fontFamily:css.fontFamily,fontWeight:css.fontWeight,lineHeight:css.lineHeight, clipped:node.scrollWidth>node.clientWidth+1&&node.clientWidth>0,color:css.color,background:css.backgroundColor,contrast:contrast(composite(rgb(css.color),surface(node)),surface(node)),
   border:css.borderColor,position:css.position,overflowX:css.overflowX,grid:css.gridTemplateColumns,
   gap:css.columnGap,height:css.height,padding:css.padding,textOverflow:css.textOverflow,whiteSpace:css.whiteSpace,transitionDuration:css.transitionDuration,animationDuration:css.animationDuration,ariaDisabled:node.getAttribute('aria-disabled'),disabled:node.matches(':disabled'),focused:node===document.activeElement,displayed:!!node.getClientRects().length};
 };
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
  sample.geometryNotes=['Contrast uses computed flat colors normalized in an sRGB canvas; gradients, shadows and OS composition are not measured.',
   'CSS client size/DPR and Windows native DPI are separate.'];
  sample.settingsScroll=scroll?{
   top:scroll.scrollTop,fullHeight:scroll.scrollHeight,viewportHeight:scroll.clientHeight,
   rect:scroll.getBoundingClientRect().toJSON(),
   advancedOpen:settingsAdvanced?.open,advancedSummary:settingsAdvanced?.querySelector('summary')?.getBoundingClientRect().toJSON(),
   lastControl:endControl?.getAttribute('aria-label')||endControl?.textContent?.trim()||endControl?.id,
   lastControlAtEnd:!!(endRect&&scrollRect&&inViewport(endControl)&&endRect.bottom<=scrollRect.bottom+1&&endRect.top>=scrollRect.top-1),
   keepInViewport:inViewport([...scroll.querySelectorAll('button')].find(x=>x.textContent.trim()==='Keep'))
  }:null;
 return sample;
}
