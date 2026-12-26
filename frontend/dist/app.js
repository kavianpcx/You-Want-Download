'use strict';
const $ = id => document.getElementById(id);
const params = new URLSearchParams(location.search);
const preview = params.has('preview');
const queueCompanion = window.ywdQueueCompanion;
const propertiesCompanion = window.ywdPropertiesCompanion;
const backend = propertiesCompanion?.api || queueCompanion?.api || window.go?.main?.App || null;
const statuses = { downloading:'Downloading', queued:'Queued', paused:'Paused', completed:'Completed', error:'Failed' };
let state = { items: [], settings:{ concurrency:3,segments:4,downloadDirectory:'C:\\Downloads',programsDirectory:'C:\\Downloads\\Installers',separatePrograms:false,networkMode:'system',interfaces:[],proxyUrl:'',retries:2,autoPaste:true,speedLimitKiB:0 }, version:'0.6.4' };
let view = 'all', query = '', selected = null;
const selectedIds = new Set(), busyRows = new Set();
// selectedIds remains the single action scope. An ordinary row is current
// without checking it. The first checkbox starts a separate bulk scope.
let singleCurrent=null;
// Opt-in bulk mode is UI-only, never persisted and never changes Original.
let v2SelectionMode=false;
function startChecks(){
 if(isV2())v2SelectionMode=true;
 if(singleCurrent!==null)selectedIds.delete(singleCurrent);
 singleCurrent=null;
}
function currentScopeLabel(){
 const lang=document.documentElement.lang;
 return ({en:'Current file',fa:'فایل جاری',ar:'الملف الحالي',de:'Aktuelle Datei',fr:'Fichier actif',es:'Archivo actual',tr:'Geçerli dosya',ja:'現在のファイル',ko:'현재 파일',zh:'当前文件'})[lang.split('-')[0]]||'Current file';
}
function isChecked(id){return id!==singleCurrent&&selectedIds.has(id)}
let selectionAnchor = null, contextRow = null, contextInvoker = null, contextScrollTop = 0;
let detailsID = null, deferredDetailsFor = null, detailsTimer = 0;
let adapters = [], selectedAdapters = new Set(), settingsTab = 'general';
const samples = [
 {id:'demo-1',fileName:'Design-assets.zip',url:'https://example.com/design-assets.zip',status:'downloading',total:912680550,downloaded:593240200,speed:6453451,routes:[{label:'Wi-Fi',bytes:380000},{label:'Ethernet',bytes:890000}],directory:'C:\\Downloads',target:'C:\\Downloads\\Design-assets.zip',parts:[{start:0,end:100}]},
 {id:'demo-2',fileName:'Project-backup.tar',url:'https://example.com/backup.tar',status:'paused',total:3589323450,downloaded:1150744369,speed:0,directory:'C:\\Downloads',target:'C:\\Downloads\\Project-backup.tar',parts:[{start:0,end:100}]},
 {id:'demo-3',fileName:'App-setup.exe',url:'https://example.com/setup.exe',status:'completed',total:56258100,downloaded:56258100,speed:0,directory:'C:\\Downloads',target:'C:\\Downloads\\App-setup.exe',parts:[]},
 {id:'demo-4',fileName:'Archive-2026.7z',url:'https://example.com/archive.7z',status:'queued',total:null,downloaded:0,speed:0,directory:'C:\\Downloads',target:'C:\\Downloads\\Archive-2026.7z',parts:[]}
];
const mock = {
 State:async()=>state,
 Add:async x=>{const id='demo-'+Date.now();state.items.unshift({id,fileName:x.fileName || decodeURIComponent(new URL(x.url).pathname.split('/').at(-1)) || 'download',url:x.url,status:'queued',total:null,downloaded:0,speed:0,directory:x.directory||'Downloads',target:'Downloads',parts:[],sha256:x.sha256});refresh();return id},
 Pause:async id=>{state.items.find(i=>i.id===id).status='paused';refresh()},
 Resume:async id=>{state.items.find(i=>i.id===id).status='queued';refresh()},
 Remove:async id=>{state.items=state.items.filter(i=>i.id!==id);refresh()},
 UpdateSettings:async s=>{state.settings=s;refresh()},
 ChooseDirectory:async()=> 'C:\\Selected Downloads', Clipboard:async()=>'https://example.com/from-clipboard.zip', ShowFile:async()=>{},
 NetworkInterfaces:async()=>[{id:'Wi-Fi',label:'Wi-Fi · 192.168.1.100',address:'192.168.1.100',index:5},{id:'Ethernet',label:'Ethernet · 192.168.2.120',address:'192.168.2.120',index:10}],
 PauseAll:async()=>{state.items.filter(i=>['queued','downloading'].includes(i.status)).forEach(i=>i.status='paused');refresh()},
 ResumeAll:async()=>{state.items.filter(i=>i.status==='paused').forEach(i=>i.status='queued');refresh()},
 ClearCompleted:async()=>{state.items=state.items.filter(i=>i.status!=='completed');refresh()}, OpenDownloadDirectory:async()=>{},
 CheckUpdate:async()=>({status:'error',message:'Preview only. Update checks require the installed application.',version:'0.6.4'}),WindowMinimise:async()=>{},WindowToggleMaximise:async()=>{mock.maximized=!mock.maximized},WindowIsMaximised:async()=>!!mock.maximized,WindowClose:async()=>{},OpenReleases:async()=>{},OpenRepository:async()=>{}
};
const api = preview ? mock : backend;
let updateController = null;
const customSelects = new Map();
const themedSelectSelector='select:not([data-native-select]),select[data-v2-enhanced-select]';
let customSelectDismissBound=false;
let selectCounter = 0;
let openV2Select = null;
function updateWindowControls(maximized) {
 const button=document.querySelector('[data-window="maximize"]');
 if(!button)return;
 button.setAttribute('aria-label',maximized?'Restore':'Maximize');
 button.title=maximized?'Restore':'Maximize';
 button.querySelector('use').setAttribute('href',maximized?'#i-window-restore':'#i-window-maximize');
}
function closeSelect(control,restoreFocus=false) {
 if(openV2Select===control)openV2Select=null;
 control.classList.remove('is-open','opens-up');
 const trigger=control.querySelector('.select-trigger');
 const popup=control._selectPopup;
 trigger.setAttribute('aria-expanded','false');
 popup.hidden=true;
 popup.classList.remove('opens-up');
 popup.style.removeProperty('position');
 popup.style.removeProperty('left');
 popup.style.removeProperty('top');
 popup.style.removeProperty('width');
 popup.style.removeProperty('max-height');
 control.append(popup);
 trigger.removeAttribute('aria-activedescendant');
 for(const option of popup.querySelectorAll('[role="option"]'))option.classList.remove('is-active');
 if(restoreFocus)trigger.focus();
}
function updateSelectBrand(select, control, item) {
 if(select.id!=='browser-setup-browser')return;
 const trigger=control.querySelector('.select-trigger');
 trigger.dataset.browserBrand=item?.dataset.browserBrand||'';
}
function selectOption(select, option, emit=true) {
 select.value=option.dataset.value;
 const control=customSelects.get(select);
 control.querySelector('.select-value').textContent=option.textContent;
 updateSelectBrand(select,control,option);
 // The open listbox is portaled to the dialog or body, not kept under the control.
 for(const item of control._selectPopup.querySelectorAll('[role="option"]')){
   item.setAttribute('aria-selected',String(item===option));
 }
 closeSelect(control,true);
 if(emit){
   select.dispatchEvent(new Event('input',{bubbles:true}));
   select.dispatchEvent(new Event('change',{bubbles:true}));
 }
 if(select.isConnected)syncCustomSelect(select);
}
function syncCustomSelect(select) {
 const control=customSelects.get(select);
 if(!control)return;
 control.hidden=select.hidden;
 control._syncOptions();
 const options=[...control._selectPopup.querySelectorAll('[role="option"]')];
 const selected=options.find(option=>option.dataset.value===select.value)||options[0];
 control.querySelector('.select-value').textContent=selected?.textContent||'';
 updateSelectBrand(select,control,selected);
 for(const option of options)option.setAttribute('aria-selected',String(option===selected));
 const trigger=control.querySelector('.select-trigger');
 trigger.disabled=select.disabled||!options.some(option=>option.getAttribute('aria-disabled')!=='true');
 if((trigger.disabled||control.hidden)&&control.classList.contains('is-open'))closeSelect(control);
}
function enhanceSelects(root=document) {
 for(const [select,control] of customSelects){
   if(!select.isConnected){closeSelect(control);customSelects.delete(select);}
 }
 const candidates=root.matches?.(themedSelectSelector)?[root]:root.querySelectorAll(themedSelectSelector);
 for(const select of candidates){
   if(customSelects.has(select))continue;
   const control=document.createElement('div');
   control.className='select-control';
   const trigger=document.createElement('button');
   trigger.type='button';
   trigger.className='select-trigger';
   trigger.setAttribute('role','combobox');
   trigger.setAttribute('aria-haspopup','listbox');
   trigger.setAttribute('aria-expanded','false');
   const label=select.labels?.[0]?.cloneNode(true);
   label?.querySelectorAll('select,input').forEach(control=>control.remove());
   trigger.setAttribute('aria-label',select.getAttribute('aria-label')||label?.textContent.trim()||'Choose an option');
   const popup=document.createElement('div');
   popup.className='select-options';
   popup.hidden=true;
   control._selectPopup=popup;
   popup.id='select-list-'+(++selectCounter);
   popup.setAttribute('role','listbox');
   popup.setAttribute('aria-label',trigger.getAttribute('aria-label'));
   trigger.setAttribute('aria-controls',popup.id);
   const value=document.createElement('span');
   value.className='select-value';
   const arrow=document.createElement('span');
   arrow.className='select-arrow';
   arrow.setAttribute('aria-hidden','true');
   trigger.append(value,arrow);
   select.before(control);
   control.append(trigger,popup,select);
   select.style.display='none';
   control.dataset.themedSelect=select.id;
   let options=[], signature='';
   control._syncOptions=()=>{
     const native=[...select.options].filter(option=>!option.hidden);
     const next=JSON.stringify(native.map(option=>[option.value,option.textContent,option.disabled]));
     if(next===signature)return;
     signature=next;
     if(control.classList.contains('is-open'))closeSelect(control);
     popup.replaceChildren();
     options=native.map((option,i)=>{
       const item=document.createElement('div');
       item.className='select-option';
       item.setAttribute('role','option');
       item.setAttribute('aria-disabled',String(option.disabled));
       item.dataset.value=option.value;
       if(select.id==='browser-setup-browser')item.dataset.browserBrand=option.value;
       if(option.hasAttribute('data-no-translate'))item.dataset.noTranslate='';
       item.textContent=option.textContent;
       item.id=popup.id+'-option-'+i;
       item.addEventListener('pointerdown',event=>event.preventDefault());
       item.addEventListener('click',event=>{event.preventDefault();event.stopPropagation();if(!option.disabled)selectOption(select,item)});
       popup.append(item);
       return item;
     });
   };
   const enabledOptions=()=>options.filter(option=>option.getAttribute('aria-disabled')!=='true');
   customSelects.set(select,control);
   select.addEventListener('change',()=>syncCustomSelect(select));
   select.addEventListener('ywd:select-refresh',()=>syncCustomSelect(select));
   syncCustomSelect(select);
   const activate=option=>{
     trigger.setAttribute('aria-activedescendant',option.id);
     for(const item of options)item.classList.toggle('is-active',item===option);
     const rect=option.getBoundingClientRect(), viewport=popup.getBoundingClientRect();
     if(rect.bottom>viewport.bottom)popup.scrollTop+=rect.bottom-viewport.bottom;
     else if(rect.top<viewport.top)popup.scrollTop-=viewport.top-rect.top;
   };
   const moveActive=delta=>{
     const activeOptions=enabledOptions();
     if(!activeOptions.length)return;
     let index=activeOptions.findIndex(option=>option.id===trigger.getAttribute('aria-activedescendant'));
     index=Math.max(0,Math.min(activeOptions.length-1,index+delta));
     activate(activeOptions[index]);
   };
   // Portaling escapes clipping, but a scrolled-away trigger must not leave
   // an orphaned listbox floating above the next setting.
   const visibleV2Anchor=(rect,host,bounds)=>{
     let {left,right,top,bottom}=bounds;
     for(let frame=control.parentElement;frame&&frame!==host;frame=frame.parentElement){
       const style=getComputedStyle(frame);
       if(style.overflowX==='visible'&&style.overflowY==='visible')continue;
       const box=frame.getBoundingClientRect();
       if(style.overflowX!=='visible'){
         left=Math.max(left,box.left);right=Math.min(right,box.right);
       }
       if(style.overflowY!=='visible'){
         top=Math.max(top,box.top);bottom=Math.min(bottom,box.bottom);
       }
     }
     return rect.right>left&&rect.left<right&&rect.bottom>top&&rect.top<bottom;
   };
   const placeV2Popup=(rect,host,bounds)=>{
     const gutter=8,gap=5;
     const below=bounds.bottom-rect.bottom-gutter-gap;
     const above=rect.top-bounds.top-gutter-gap;
     const available=Math.max(above,below);
     if(available<44||!visibleV2Anchor(rect,host,bounds)){closeSelect(control);return false;}
     if(popup.parentNode!==host)host.append(popup);
     popup.hidden=false;
     popup.style.position='fixed';
     // Use actual option width: a minute picker should not have the same
     // footprint as a language menu. CSS allows unbroken values to wrap.
     const maxWidth=Math.min(bounds.right-bounds.left-2*gutter,Math.max(288,rect.width));
     popup.style.setProperty('--v2-listbox-min',Math.min(rect.width,maxWidth)+'px');
     popup.style.setProperty('--v2-listbox-max',maxWidth+'px');
     const width=popup.offsetWidth;
     const preferredLeft=getComputedStyle(control).direction==='rtl'?rect.right-width:rect.left;
     popup.style.left=Math.max(bounds.left+gutter,Math.min(preferredLeft,bounds.right-width-gutter))+'px';
     const height=Math.min(332,available);
     popup.style.maxHeight=height+'px';
     const desired=Math.min(height,popup.scrollHeight+2);
     const up=below<desired&&above>below;
     popup.style.maxHeight=Math.min(height,up?above:below)+'px';
     popup.classList.toggle('opens-up',up);
     popup.style.top=(up?rect.top-popup.offsetHeight-gap:rect.bottom+gap)+'px';
     return true;
   };
   const placePopup=()=>{
     const rect=trigger.getBoundingClientRect();
     const host=control.closest('dialog')||document.body;
     const hostRect=host===document.body?{top:0,bottom:innerHeight,left:0,right:innerWidth}:host.getBoundingClientRect();
     const bounds={top:Math.max(0,hostRect.top),left:Math.max(0,hostRect.left),right:Math.min(innerWidth,hostRect.right),bottom:Math.min(innerHeight,hostRect.bottom)};
     if(!rect.width||rect.bottom<=bounds.top||rect.top>=bounds.bottom){
       if(control.classList.contains('is-open'))closeSelect(control);
       return false;
     }
     if(isV2())return placeV2Popup(rect,host,{top:Math.max(0,bounds.top),left:Math.max(0,bounds.left),right:Math.min(innerWidth,bounds.right),bottom:Math.min(innerHeight,bounds.bottom)});
     const gutter=6,gap=5;
     const below=bounds.bottom-rect.bottom-gutter-gap,above=rect.top-bounds.top-gutter-gap;
     if(Math.max(below,above)<35||!visibleV2Anchor(rect,host,bounds)){closeSelect(control);return false;}
     if(popup.parentNode!==host)host.append(popup);
     popup.hidden=false;
     popup.style.position='fixed';
     const width=Math.min(rect.width,bounds.right-bounds.left-2*gutter);
     const left=getComputedStyle(control).direction==='rtl'?rect.right-width:rect.left;
     popup.style.width=width+'px';
     popup.style.left=Math.max(bounds.left+gutter,Math.min(left,bounds.right-width-gutter))+'px';
     const desired=Math.min(230,innerHeight*.45,popup.scrollHeight+2);
     const up=below<desired&&above>below;
     popup.style.maxHeight=Math.min(desired,up?above:below)+'px';
     popup.classList.toggle('opens-up',up);
     popup.style.top=(up?rect.top-popup.offsetHeight-gap:rect.bottom+gap)+'px';
     return true;
   };
   control._placePopup=placePopup;
   const open=()=>{
     syncCustomSelect(select);
     if(trigger.disabled)return;
     const v2=isV2();
     if(v2){
       if(openV2Select&&openV2Select!==control)closeSelect(openV2Select);
     }else{
       for(const other of customSelects.values())if(other!==control&&other.classList.contains('is-open'))closeSelect(other);
     }
     if(!placePopup())return;
     if(v2)openV2Select=control;
     control.classList.add('is-open');
     trigger.setAttribute('aria-expanded','true');
     const activeOptions=enabledOptions();
     const selected=activeOptions.find(option=>option.dataset.value===select.value)||activeOptions[0];
     if(selected)activate(selected);
   };
   trigger.addEventListener('click',()=>control.classList.contains('is-open')?closeSelect(control):open());
   trigger.addEventListener('keydown',event=>{
     if(event.key==='ArrowDown'||event.key==='ArrowUp'){
       event.preventDefault();
       if(!control.classList.contains('is-open'))open();
       else moveActive(event.key==='ArrowDown'?1:-1);
     }else if(event.key==='Home'||event.key==='End'){
       if(control.classList.contains('is-open')){
         event.preventDefault();
         const activeOptions=enabledOptions();
         const option=event.key==='Home'?activeOptions[0]:activeOptions.at(-1);
         if(option)activate(option);
       }
     }else if(event.key==='Enter'||event.key===' '){
       event.preventDefault();
       if(!control.classList.contains('is-open'))open();
       else{
         const option=enabledOptions().find(item=>item.id===trigger.getAttribute('aria-activedescendant'));
         if(option)selectOption(select,option);
       }
     }else if(event.key==='Escape'&&control.classList.contains('is-open')){
       event.preventDefault();
       event.stopPropagation();
       closeSelect(control);
     }else if(event.key.length===1&&!event.ctrlKey&&!event.metaKey&&!event.altKey){
       event.preventDefault();
       if(!control.classList.contains('is-open'))open();
       const activeOptions=enabledOptions();
       const start=activeOptions.findIndex(option=>option.id===trigger.getAttribute('aria-activedescendant'));
       for(let offset=1;offset<=activeOptions.length;offset++){
         const index=(start+offset)%activeOptions.length;
         if(activeOptions[index].textContent.toLowerCase().startsWith(event.key.toLowerCase())){
           activate(activeOptions[index]);
           break;
         }
       }
     }
   });
   trigger.addEventListener('blur',()=>{if(control.classList.contains('is-open'))closeSelect(control);});
   popup.addEventListener('keydown',event=>{
     const activeOptions=enabledOptions();
     if(event.key==='ArrowDown'||event.key==='ArrowUp'){
       event.preventDefault();moveActive(event.key==='ArrowDown'?1:-1);
     }else if(event.key==='Home'||event.key==='End'){
       event.preventDefault();
       const option=event.key==='Home'?activeOptions[0]:activeOptions.at(-1);
       if(option)activate(option);
     }else if(event.key==='Enter'||event.key===' '){
       event.preventDefault();
       const option=enabledOptions().find(item=>item.id===trigger.getAttribute('aria-activedescendant'));
       if(option)selectOption(select,option);
     }else if(event.key==='Escape'){
       event.preventDefault();event.stopPropagation();closeSelect(control,true);
     }else if(event.key.length===1){
       const start=activeOptions.findIndex(item=>item.id===trigger.getAttribute('aria-activedescendant'));
       for(let offset=1;offset<=activeOptions.length;offset++){
         const index=(start+offset)%activeOptions.length;
         if(activeOptions[index].textContent.toLowerCase().startsWith(event.key.toLowerCase())){
           activate(activeOptions[index]);
           break;
         }
       }
     }
   });
 }
 if(customSelectDismissBound)return;
 customSelectDismissBound=true;
 window.addEventListener('resize',()=>{
   if(isV2())openV2Select?._placePopup();
   else for(const control of customSelects.values())if(control.classList.contains('is-open'))control._placePopup();
 },{passive:true});
 document.addEventListener('pointerdown',event=>{
   if(isV2()){
     const control=openV2Select;
     if(control&&!control.contains(event.target)&&!control._selectPopup.contains(event.target))closeSelect(control);
     return;
   }
   for(const control of customSelects.values()){
     if(control.classList.contains('is-open')&&!control.contains(event.target)&&!control._selectPopup.contains(event.target))closeSelect(control);
   }
 });
 document.addEventListener('scroll',event=>{
   if(isV2()){
     const control=openV2Select;
     if(control&&event.target!==control._selectPopup&&event.target.contains?.(control))control._placePopup();
     return;
   }
   for(const control of customSelects.values()){
     if(control.classList.contains('is-open')&&event.target!==control._selectPopup&&event.target.contains?.(control))control._placePopup();
   }
 },true);
}
// Dialogs and media panels populate their selects after initial navigation.
const selectChanges = new MutationObserver(records=>{
 const changed=new Set();
 for(const record of records){
   const select=record.target.parentElement?.closest('select');
   if(select)changed.add(select);
   if(record.target.matches?.('select'))changed.add(record.target);
   for(const node of record.addedNodes){
     if(node.nodeType!==1)continue;
     if(node.matches('select'))changed.add(node);
     for(const child of node.querySelectorAll('select'))changed.add(child);
   }
 }
 for(const select of changed){
   if(!select.isConnected||!select.matches(themedSelectSelector))continue;
   enhanceSelects(select);
   syncCustomSelect(select);
 }
});
selectChanges.observe(document.body,{subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:['disabled','hidden','selected','label','aria-label']});
function themeSelect(select) {
 delete select.dataset.nativeSelect;
 enhanceSelects(select);
 syncCustomSelect(select);
 return customSelects.get(select)?.querySelector('.select-trigger')||select;
}
function el(tag, cls='', txt='') {const e=document.createElement(tag);if(cls)e.className=cls;if(txt!==undefined&&txt!==null)e.textContent=txt;return e}
function icon(name){const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.setAttribute('aria-hidden','true');const use=document.createElementNS('http://www.w3.org/2000/svg','use');use.setAttribute('href','#i-'+name);svg.append(use);return svg}
function formatSize(n){if(n===null||n===undefined||!Number.isFinite(n))return '—';if(n<1024)return `${n} B`;let index=0;const units=['B','KB','MB','GB','TB'];while(n>=1024&&index<4){n/=1024;index++};return `${n.toFixed(n>=10?1:2)} ${units[index]}`}
function formatSpeed(n){return `${formatSize(Math.max(0,n||0))}/s`}
function formatETA(item) {
 if(item.status!=='downloading'||!item.speed||item.total==null)return '—';
 const seconds=Math.ceil(Math.max(0,item.total-item.downloaded)/item.speed);
 if(seconds===0)return 'Finishing…';
 if(seconds<60)return seconds+' s';
 if(seconds<3600)return Math.ceil(seconds/60)+' min';
 return Math.floor(seconds/3600)+' h '+Math.floor(seconds%3600/60)+' min';
}
function percent(i){return i.status==='completed'?100:i.total>0?Math.min(100,Math.round(100*i.downloaded/i.total)):0}
function alignNoticeStack(){
 const stack=document.querySelector('.notice-stack');
 if(!stack)return;
 // Measure actual visible footers rather than guess a pixel offset at
 // different window sizes, language directions or wrapping layouts.
 const reserved=[...document.querySelectorAll('#queue-footer,#queue-schedule-actions,#settings-screen .setting-savebar')].reduce((space,footer)=>{
  const bounds=footer.getBoundingClientRect();
  if(!bounds.width||!bounds.height||bounds.bottom<=0||bounds.top>=innerHeight)return space;
  return Math.max(space,innerHeight-bounds.top+8);
 },0);
 stack.style.insetBlockEnd=reserved?reserved+'px':'';
 // On wide queue pages keep notifications in the list-side lane, away from
 // the schedule's timeline, inline validation and saved summary as well.
 const panel=$('queue-schedule-panel')?.getBoundingClientRect();
 const main=document.querySelector('.main')?.getBoundingClientRect();
 const width=stack.getBoundingClientRect().width,rtl=document.documentElement.dir==='rtl';
 const room=panel&&main&&(rtl?main.right-panel.right:panel.left-main.left);
 stack.style.insetInlineEnd=panel?.width&&panel?.height&&room>=width+24
   ?(rtl?panel.right:innerWidth-panel.left)+12+'px':'';
}
function report(msg,tone='info'){
 const div=$('toast'),live=$('toast-status'),text=String(msg);
 alignNoticeStack();
 if(!div.hidden&&div.dataset.tone===tone&&$('toast-copy').textContent===text)return;
 div.dataset.tone=tone;
 $('toast-icon').setAttribute('href',tone==='error'?'#i-alert':tone==='success'?'#i-check':'#i-info');
 $('toast-copy').textContent=text;div.hidden=false;
 live.textContent=text;
 clearTimeout(report.timer);report.timer=setTimeout(()=>{div.hidden=true},tone==='error'?7000:2800);
}
async function task(method,...args){if(!api||!api[method]){report('This action is available in the installed Windows app.');return undefined};try{const result=await api[method](...args);return result===undefined?null:result}catch(e){report(e?.message||e,'error');return undefined}}
function isQueued(i){return Boolean(i.queueHeld||i.status==='queued')}
function logicalDownloads(){const raw=state.items.filter(i=>!window.ywdMediaParentSuppressChild?.(i));return raw.concat(window.ywdMediaLogicalItems?.()||[])}
const fileTypes = {
 archives:/\.(?:zip|rar|7z|tar|gz|bz2|xz|zst|tgz|tbz2|txz)$/,
 documents:/\.(?:pdf|txt|docx?|xlsx?|pptx?|csv|rtf|epub|odt|ods|md)$/,
 images:/\.(?:jpe?g|png|gif|webp|svg|avif|bmp|tiff?|ico|heic)$/,
 music:/\.(?:mp3|wav|flac|m4a|aac|ogg|oga|opus|wma)$/,
 programs:/\.(?:exe|msi|msix|appx|deb|rpm|appimage|dmg|pkg)$/,
 video:/\.(?:mp4|m4v|mkv|avi|mov|webm|ogv|wmv|mpg|mpeg|ts)$/,
};
function fileType(name){
 const filename=String(name||'').trim().toLowerCase();
 return Object.keys(fileTypes).find(type=>fileTypes[type].test(filename))||'other';
}
function matches(i){
 const byView=view==='all'||(view==='queued'?isQueued(i):view==='paused'?i.status==='paused'&&!i.queueHeld:i.status===view);
 const filter=$('file-type-filter').value;
 return byView&&(view!=='all'||!window.ywdNextCollectionMatches||window.ywdNextCollectionMatches(i))&&(filter==='all'||fileType(i.fileName)===filter)&&(String(i.fileName||'').toLowerCase().includes(query));
}
function count(s){return logicalDownloads().filter(i=>s==='all'||(s==='queued'?isQueued(i):s==='paused'?i.status==='paused'&&!i.queueHeld:i.status===s)).length}
// Compute every logical scope from the same raw snapshot, preserving the
// deliberate overlap between queued, paused and queue-held item statuses.
function logicalCounts(){
 const result={all:0,downloading:0,queued:0,completed:0,error:0,paused:0};
 for(const i of logicalDownloads()){
  result.all++;if(isQueued(i))result.queued++;
  if(i.status==='downloading'||i.status==='completed'||i.status==='error'||(i.status==='paused'&&!i.queueHeld))result[i.status]++;
 }

 return result;
}
function switchView(next, onEntered){
 if(next==='media')return switchView('all',()=>openAdd());
 const navigate=()=>{renderView(next);onEntered?.();};
 if(view==='settings'&&next!=='settings')return leaveSettings(navigate);
 if(view==='queues'&&next!=='queues'&&window.ywdQueueRequestLeave?.(navigate))return;
 navigate();
}
function renderView(next){
 closeDownloadMenu();
 const previous=view;
 view=next;
 for(const button of document.querySelectorAll('.nav-btn[data-view]')){
  const current=button.dataset.view===view;
  button.classList.toggle('selected',current);
  if(current)button.setAttribute('aria-current','page');else button.removeAttribute('aria-current');
 }
 const labels={all:'All downloads',downloading:'Downloading',queued:'Waiting',paused:'Paused',
  completed:'Completed',error:'Failed'};
 const isLibrary=view!=='settings'&&view!=='updates'&&view!=='queues'&&view!=='queue-overview'&&view!=='media'&&view!=='collections';
 $('page-title').textContent=labels[view]||'Downloads';
 $('page-title').closest('.toolbar').hidden=!isLibrary;
 for(const sec of ['downloads','settings','updates','queue-overview']){
  const pane=$(sec+'-screen');
  const active=sec==='downloads'?isLibrary:sec===view;
  pane.hidden=!active;pane.classList.toggle('active-screen',active);
 }
 if(view==='settings'&&previous!=='settings'){
  hydrateSettings();$('settings-scroll').scrollTop=0;if(!isV2()||['proxy','connection'].includes(settingsTab))void loadAdapters();if(settingsTab==='general')void showWindowsStartupSetting();
 }
 if(next==='queue-overview')window.ywdQueueOverview?.render();
 if(window.ywdNextNavigate)window.ywdNextNavigate(next);
 if(document.documentElement.dataset.interfaceDesign==='v2'){
  document.documentElement.dataset.v2View=next;
  const queueBtn=$('open-named-queues');
  queueBtn.classList.toggle('selected',next==='queues'||next==='queue-overview');
  if(next==='queues'){
   queueBtn.setAttribute('aria-current','page');
   window.ywdDesignV2Queues?.open(window.ywdDesignV2QueueTarget||'',{routed:true});
   window.ywdDesignV2QueueTarget='';
  }else {window.ywdDesignV2Queues?.close({routed:true});if(next==='queue-overview'){queueBtn.classList.add('selected');queueBtn.setAttribute('aria-current','page');}else queueBtn.removeAttribute('aria-current');}
 }
 if(!isV2()){
  const queueBtn=$('open-named-queues');
  queueBtn.classList.toggle('selected',next==='queues'||next==='queue-overview');
  if(next==='queues'||next==='queue-overview')queueBtn.setAttribute('aria-current','page');else queueBtn.removeAttribute('aria-current');
  if(next!=='queues')window.ywdOriginalQueuePage?.close();
 }
 renderList();
}
function syncBulkTransferAvailability(){
 const known=!historyTotalsUnknown();
 const pause=document.querySelector('[data-command="pause-all"]'),resume=document.querySelector('[data-command="resume-all"]');
 pause.disabled=!known||!state.items.some(i=>!i.queueHeld&&['queued','downloading'].includes(i.status));
 resume.disabled=!known||!state.items.some(i=>!i.queueHeld&&i.status==='paused');
}
// Complete status phrases share the existing locale catalog, never independently
// translated English noun fragments. Use direct localization for changing counters.
function shellPhrase(key,values={}){
 const lang=document.documentElement.lang||'en',map=window.ywdNextLocaleCopy?.[lang];
 const number=new Intl.NumberFormat(lang);
 let phrase=map?.get(key)||key;
 for(const [name,value] of Object.entries(values))phrase=phrase.replace('{'+name+'}',()=>number.format(value));
 return phrase;
}
function renderCounts(){
 window.ywdMiniUpdate?.(state.items,!historyTotalsUnknown());window.ywdNextRefreshCollections?.();syncBulkTransferAvailability();
 const counts=logicalCounts(),number=new Intl.NumberFormat(document.documentElement.lang||'en');
 for(const s of ['all','downloading','queued','paused','completed','error'])if($('cnt-'+s))$('cnt-'+s).textContent=historyTotalsUnknown()?'—':number.format(counts[s]);
 const speed=$('global-speed');speed.dir='ltr';speed.dataset.noTranslate='';speed.textContent='↓ '+formatSpeed(state.items.reduce((n,i)=>n+(i.status==='downloading'?(i.speed||0):0),0));
 const summary=$('summary');summary.dataset.noTranslate='';summary.dir=['fa','ar'].includes(document.documentElement.lang)?'rtl':'ltr';
 summary.textContent=shellPhrase('{total} downloads · {active} active · {waiting} waiting · {paused} paused',{total:counts.all,active:counts.downloading,waiting:counts.queued,paused:counts.paused});
 return counts;
}
// An explicit inspection is transient. A single click is only eligible to
// dock when both the user's preference and the available space allow it.
let dockCandidate=null, dockAllowed=false, explicitInspection=false;
const dockKey=()=>isV2()?'auto-details-v2':'auto-details-original';
function autoDetails(){try{return localStorage.getItem(dockKey())!=='off'}catch{return true}}
function preferDetails(on){try{localStorage.setItem(dockKey(),on?'on':'off')}catch{}}
function roomForDock(){
 const panel=$('downloads-screen'), margin=dockAllowed?0:16;
 return isV2()?innerWidth>=1280+margin&&innerHeight>=740+margin&&panel.clientWidth>=940+margin&&panel.clientHeight>=600+margin:
   panel.clientWidth>=675+margin&&panel.clientHeight>=625+margin;
}
function syncDock(){
 if($('downloads-screen').hidden)return;
 const previous=dockAllowed;dockAllowed=roomForDock();
 if(previous===dockAllowed)return;
 if(!dockAllowed&&detailsID){
   const restore=$('details').contains(document.activeElement);
   const candidate=dockCandidate;
   if(restore)closeDetailsAndRestore();else{closeDetails();renderSelected()}
   dockCandidate=candidate;
 }else if(dockAllowed&&dockCandidate&&autoDetails()&&selectedIds.size===1&&selectedIds.has(dockCandidate)&&!$('download-properties').open){
   detailsID=dockCandidate;renderSelected();
 }
}
new ResizeObserver(syncDock).observe($('downloads-screen'));
function closeDetails(){
 dockCandidate=null;explicitInspection=false;
 clearTimeout(detailsTimer);
 detailsID=deferredDetailsFor=null;
}
// Explicit inspector closure restores the exact download identity, not a row
// index which may have changed during sorting or transfer updates.
function closeDetailsAndRestore(manual=false){
 if(manual&&dockAllowed&&!explicitInspection)preferDetails(false);
 const id=detailsID;
 closeDetails();renderSelected();
 if(!id||$('downloads-screen').hidden)return;
 const list=$('download-list');
 let row=[...list.children].find(r=>r.dataset.id===id);
 if(!row){
  const pos=listRows.findIndex(i=>i.id===id);
  if(pos>=0)focusDownloadIndex(pos);
  row=[...list.children].find(r=>r.dataset.id===id);
 }
 (row||list).focus({preventScroll:true});
 // A keyboard- or UIA-scrolled inspector must not leave the document itself
 // offset beneath the native title bar; only the list owns its scroll offset.
 if(document.scrollingElement?.scrollTop||document.scrollingElement?.scrollLeft)window.scrollTo(0,0);
}
function detailFolder(item){
 const directory=String(item.directory||'');
 if(directory)return directory;
 // Old records may contain only an absolute target, not a folder field.
 // Never present a full filename as a folder or strip a Windows root.
 const target=String(item.target||'');
 let end=Math.max(target.lastIndexOf('/'),target.lastIndexOf('\\'));
 if(end<0)return '';
 if(end===0||end===2&&/^[A-Za-z]:/.test(target))end++;
 return target.slice(0,end);
}
function selectOnly(id){
 closeDetails();if(isV2())v2SelectionMode=false;singleCurrent=id??null;
 selectedIds.clear();
 if(id)selectedIds.add(id);
 selected=selectionAnchor=id;
}
const sortColumns={
 name:i=>i.fileName||'', size:i=>i.total, progress:i=>i.total==null&&i.status!=='completed'?null:percent(i),
 status:i=>i.queueHeld?'held':i.status||'', speed:i=>i.speed||0,
 downloaded:i=>i.downloaded??null,eta:i=>i.status==='downloading'&&i.speed>0&&i.total>0?Math.max(0,i.total-i.downloaded)/i.speed:null,
 priority:i=>({high:3,normal:2,low:1}[i.priority||'normal']||null),queue:i=>state.queues?.find(q=>q.id===i.queueId)?.name||null,
 source:i=>{try{return new URL(i.mirrorUrl||i.url).hostname}catch{return null}},
 created:i=>Number.isFinite(Date.parse(i.createdAt))?Date.parse(i.createdAt):null,completed:i=>i.status==='completed'&&Number.isFinite(Date.parse(i.completedAt))?Date.parse(i.completedAt):null
};
const sortCollator=new Intl.Collator(undefined,{numeric:true,sensitivity:'base'});
let sortKey='',sortDir=1;
function visibleDownloads(){
 const rows=logicalDownloads().filter(matches), value=sortColumns[sortKey];
 if(!value)return rows;
 return rows.sort((a,b)=>{
  const left=value(a),right=value(b);
  // Unknown sizes remain at the bottom, regardless of sort direction.
  if(left==null||right==null)return left==null?(right==null?0:1):-1;
  return sortDir*(typeof left==='number'&&typeof right==='number'?left-right:sortCollator.compare(left,right));
 });
}
function renderSortHeads(){
 document.querySelectorAll('[data-sort]').forEach(button=>{
  const active=button.dataset.sort===sortKey, header=button.closest('[role=columnheader]');
  if(active)header.setAttribute('aria-sort',sortDir===1?'ascending':'descending');
  else header.removeAttribute('aria-sort');
  button.querySelector('.sort-indicator').textContent=active?(sortDir===1?'▴':'▾'):'';
 });
}
function initDownloadSorting(){
 try{
  const saved=JSON.parse((document.documentElement.dataset.interfaceDesign==='v2'?localStorage.getItem('download-sort'):localStorage.getItem('download-sort-original')??localStorage.getItem('download-sort'))||'null');
  if(saved&&Object.hasOwn(sortColumns,saved.key)&&[1,-1].includes(saved.dir)&&(document.documentElement.dataset.interfaceDesign!=='v2'||['name','size','progress','status','speed'].includes(saved.key))){
   sortKey=saved.key;sortDir=saved.dir;
  }
 }catch{}
 renderSortHeads();
 document.querySelector('#downloads-screen .table-header').addEventListener('click',event=>{
  const button=event.target.closest('button[data-sort]');if(!button||!Object.hasOwn(sortColumns,button.dataset.sort))return;
  const key=button.dataset.sort;
  if(sortKey!==key){sortKey=key;sortDir=1}
  else if(sortDir===1)sortDir=-1;
  else{sortKey='';sortDir=1}
  try{localStorage.setItem(document.documentElement.dataset.interfaceDesign==='v2'?'download-sort':'download-sort-original',JSON.stringify({key:sortKey,dir:sortDir}))}catch{}
  closeDownloadMenu();renderSortHeads();renderList();
 });
}
function selectedItems(visible=null){
 if(!selectedIds.size)return [];
 return (visible||visibleDownloads()).filter(i=>selectedIds.has(i.id));
}
const canPause=i=>!i.mediaOutput&&!i.queueHeld&&!busyRows.has(i.id)&&['queued','downloading'].includes(i.status);
const canResume=i=>!i.mediaOutput&&!i.queueHeld&&!busyRows.has(i.id)&&['paused','error'].includes(i.status);
const canResumePaused=i=>canResume(i)&&i.status==='paused';
const canRetry=i=>canResume(i)&&i.status==='error';
const canStartHeld=i=>!i.mediaOutput&&i.queueHeld&&!i.queueId&&!busyRows.has(i.id);
function actionCaption(verb,count,total){
 const lang=document.documentElement.lang;
 const copy=key=>window.ywdNextLocaleCopy?.[lang]?.get(key)||window.ywdDesignV2LocaleCopy?.[lang]?.get(key)||window.ywdLocaleCopy?.[lang]?.get(key);
 const translated=copy(verb)||verb;
 return count===total?translated:(copy('{action} {count} of {total}')||'{action} {count} of {total}').replace('{action}',translated).replace('{count}',new Intl.NumberFormat(lang).format(count)).replace('{total}',new Intl.NumberFormat(lang).format(total));
}
async function startHeldItems(items){
 const ids=items.filter(canStartHeld).map(i=>i.id);
 if(!ids.length)return;
 ids.forEach(id=>busyRows.add(id));renderList();
 try{for(const id of ids)await task('StartDownloadFirst',id,false)}
 finally{ids.forEach(id=>busyRows.delete(id));renderList()}
}

function syncDownloadRowMark(r){
 const scope=r._packageSelectionIds;
 const picked=scope?scope.reduce((n,id)=>n+Number(isChecked(id)),0):0;
 const mediaPicked=r.querySelector('.media-group-picked');if(mediaPicked){mediaPicked.textContent=picked?' · '+shellPhrase('{n} selected',{n:picked}):'';r.querySelector('.media-group-meta').title=r.querySelector('.media-group-meta').textContent;}
 const checked=scope?scope.length>0&&picked===scope.length:selectedIds.has(r.dataset.id);
 r.classList.toggle('active',checked);r.classList.toggle('current-download',r.dataset.id===selected);
 r.setAttribute('aria-selected',String(checked));
 const mark=r.querySelector('.row-select');
 if(mark){
  mark.checked=checked&&singleCurrent===null;
  mark.indeterminate=Boolean(scope&&picked>0&&!checked);
  if(scope)mark.disabled=historyTotalsUnknown();
 }
}
function syncRowSelection(updateDetails=true){
 const list=$('download-list');
 for(const r of list.querySelectorAll('.download-row'))syncDownloadRowMark(r);
 if(updateDetails)renderSelected();
}
function selectRow(id,{toggle=false,range=false,openDetails=false,detailsNow=true,passive=false}={}){
 closeDetails();
 const visible=visibleDownloads().map(i=>i.id);
 const start=visible.indexOf(selectionAnchor),end=visible.indexOf(id);
 if(toggle||range){singleCurrent=null;if(isV2())v2SelectionMode=true;}
 if(range&&start>=0&&end>=0){
  if(!toggle)selectedIds.clear();
  visible.slice(Math.min(start,end),Math.max(start,end)+1).forEach(item=>selectedIds.add(item));
  selected=id;
 }else if(toggle){
  if(selectedIds.has(id))selectedIds.delete(id);else selectedIds.add(id);
  selected=selectedIds.has(id)?id:(selectedItems().at(-1)?.id??null);
  selectionAnchor=id;
 }else selectOnly(id);
 // Do not move the click target before a second click on a completed row.
 if(openDetails&&!toggle&&!range&&!$('download-properties').open){
  dockAllowed=roomForDock();
  if(passive)dockCandidate=id;
  explicitInspection=!passive;
  if(!passive||dockAllowed&&autoDetails())detailsID=id;
 }
 if(detailsID===id&&!detailsNow){
   deferredDetailsFor=id;
   detailsTimer=setTimeout(()=>{deferredDetailsFor=null;renderSelected()},500);
 }
 syncRowSelection();
}
function selectVisible(on){
 if(historyPending())return;
 startChecks();
 closeDetails();
 const ids=visibleDownloads().map(i=>i.id);
 ids.forEach(id=>on?selectedIds.add(id):selectedIds.delete(id));
 if(on&&ids.length){selected=selectionAnchor=ids[0]}else if(!selectedIds.has(selected)){selected=selectionAnchor=null}
 syncRowSelection();
}
async function runRows(method,items){
 const eligible=method==='Pause'?canPause:method==='Resume'?canResume:i=>!busyRows.has(i.id);
 const ids=items.filter(i=>!i.mediaOutput&&eligible(i)).map(i=>i.id);
 if(!ids.length)return;
 ids.forEach(id=>busyRows.add(id));renderList();
 try{
  for(const id of ids){
   const result=await task(method,id);
   if(method==='Remove'&&result!==undefined){selectedIds.delete(id);if(selected===id)selected=null}
  }
 }finally{ids.forEach(id=>busyRows.delete(id));renderList()}
}
function closeDownloadMenu(restore=false){
 const menu=$('download-context');
 if(menu.hidden)return;
 menu.hidden=true;
 menu._positionV2=null;
 if(restore){
  const row=[...$('download-list').children].find(r=>r.dataset.id===contextRow);
  ((contextInvoker?.isConnected&&contextInvoker)||row||$('download-list')).focus({preventScroll:true});
 }
 contextRow=null;contextInvoker=null;
}
const removeDialog=$('remove-download-dialog');
let removeAction=null;
function confirmDownloadRemoval(title,message,button,action){
 if(document.querySelector('dialog[open]:not(.v2-queues-page)'))return;
 $('remove-download-title').textContent=title;
 $('remove-download-message').textContent=message;
 $('remove-download-label').textContent=button;
 removeAction=action;
 removeDialog.showModal();
 $('remove-download-cancel').focus();
}
removeDialog.addEventListener('cancel',e=>{e.preventDefault();removeAction=null;removeDialog.close()});
$('remove-download-cancel').addEventListener('click',()=>{removeAction=null;removeDialog.close()});
$('remove-download-accept').addEventListener('click',()=>{
 const action=removeAction;removeAction=null;removeDialog.close();
 action?.();
});
async function copyPropertyValue(value){
 if(!value)return;
 try{
  if(window.runtime?.ClipboardSetText){
   if(await window.runtime.ClipboardSetText(value)===false)throw Error();
  }else await navigator.clipboard.writeText(value);
 }catch(_){report('Could not copy to clipboard.','error')}
}
async function openCompletedRow(item){
 if(busyRows.has(item.id))return;
 busyRows.add(item.id);
 try{
  // Resolve only the requested item. No per-row filesystem polling or
  // synchronous disk reads while scrolling a large completed history.
  if(api?.CompletedFileActions){
   const flags=await api.CompletedFileActions(item.id);
   if(!flags?.fileExists){
    // False means missing OR not safely accessible (e.g. substituted file).
    // Never open an unverified target; let the user find it in its recorded folder.
    if(document.querySelector('dialog[open]:not(.v2-queues-page)'))return;
    const dialog=el('dialog');dialog.id='missing-file-dialog';dialog.setAttribute('aria-labelledby','missing-file-title');
    const content=el('div','dialog-content'),head=el('header','dialog-head'),title=el('h2','','File is unavailable');
    title.id='missing-file-title';head.append(title);
    const copy=el('p','','The saved file cannot be opened. Open its containing folder to locate it.');
    const footer=el('div','dialog-buttons'),close=el('button','secondary-btn','Close'),locate=el('button','primary-btn','Show containing folder');
    footer.append(close,locate);content.append(head,copy,footer);dialog.append(content);document.body.append(dialog);
    close.onclick=()=>dialog.close();locate.onclick=()=>{dialog.close();void task('ShowFile',item.id)};
    dialog.addEventListener('close',()=>{dialog.remove();document.querySelector('[data-id="'+CSS.escape(item.id)+'"] .row-transfer')?.focus({preventScroll:true})},{once:true});
    dialog.showModal();close.focus();
    return;
   }
  }
  await task('OpenFile',item.id);
 }catch(e){report(e?.message||String(e),'error')}
 finally{busyRows.delete(item.id);renderList()}
}
function enableCompletedFileActions({windows,open},item,current,onShow){
 for(const button of [windows,open])if(button){button.hidden=true;button.disabled=true;}
 if(preview||item?.status!=='completed'||!api?.CompletedFileActions||(!windows&&!open))return;
 Promise.resolve().then(()=>api.CompletedFileActions(item.id)).then(result=>{
  if(!current())return;
  let changed=false;
  for(const [button,enabled] of [[windows,result?.windowsProperties],[open,result?.fileExists]]){
   if(enabled!==true||!button?.isConnected)continue;
   button.hidden=false;button.disabled=false;changed=true;
  }
  if(changed)onShow?.();
 }).catch(()=>{});
}
function showDownloadMenu(i,x,y,invoker=null,packageIds=null){
 if(i.mediaOutput)return window.ywdMediaJobDetails?.(i);
 const packageScope=packageIds?new Set(packageIds):null;
 const mediaScope=Boolean(i.mediaGroup);
 if(!packageScope&&!selectedIds.has(i.id))selectRow(i.id);
 // A package is a presentation group, not a transfer. Resolve its real parts
 // again when an action is chosen, without replacing the user's selection.
 const selectedNow=()=>packageScope?state.items.filter(item=>packageScope.has(item.id)):selectedItems().filter(j=>!j.mediaOutput);
 const group=selectedNow();
 if(!group.length)return;
 const menu=$('download-context');
 contextRow=i.id;contextInvoker=isV2()?invoker:null;
 contextScrollTop=$('download-list').scrollTop;
 menu.replaceChildren();
 const add=(name,glyph,action,enabled=true,hint='',submenu=false)=>{
  const b=el('button');
  b.append(icon(glyph),el('span','',name));
  b.type='button';b.setAttribute('role','menuitem');b.disabled=!enabled;
  if(hint)b.title=hint;
  if(submenu){b.setAttribute('aria-haspopup','dialog');b.append(icon('chevron'))}
  b.addEventListener('click',()=>{
   const jobs=selectedNow();
   if(submenu){
    if(jobs.length)action(jobs,menu.getBoundingClientRect(),b);
   }else{
    closeDownloadMenu(true);
    if(jobs.length)action(jobs);
   }
  });
  menu.append(b);
  return b;
 };
 const section=()=>{
  if(!isV2())return;
  const line=el('div');line.setAttribute('role','separator');menu.append(line);
 };
 const suffix=packageScope||group.length>1?' selected':'';
 for(const [caption,glyph,eligibility,execute] of [['Pause','pause',canPause,jobs=>runRows('Pause',jobs)],['Resume','play',canResumePaused,jobs=>runRows('Resume',jobs)],['Retry','refresh',canRetry,jobs=>runRows('Resume',jobs)],['Start','play',canStartHeld,startHeldItems]]){
  const count=group.filter(eligibility).length;
  if(count)add(mediaScope&&caption==='Retry'?'Retry failed':count===group.length&&group.length>1?caption+' selected':actionCaption(caption,count,group.length),glyph,jobs=>execute(jobs.filter(eligibility)));
 }
 if(!packageScope&&group.length===1&&group[0].status!=='completed')add('Show details','info',jobs=>selectRow(jobs[0].id,{openDetails:true}));
 if(!packageScope&&group.length===1){
  const fa=document.documentElement.lang==='fa';
  const toggle=add(fa?'جزئیات خودکار در پنجرهٔ بزرگ':'Automatic details in wide windows','info',jobs=>{
    const on=!autoDetails();preferDetails(on);
    selectRow(jobs[0].id,{openDetails:on,passive:true});
  });
  toggle.setAttribute('aria-pressed',String(autoDetails()));
  toggle.append(el('kbd','',autoDetails()?(fa?'روشن':'On'):(fa?'خاموش':'Off')));
 }
 if(!packageScope&&group.length===1&&group[0].queueHeld&&group[0].queueId){
  add('Open containing queue','queue',jobs=>{const id=jobs[0].queueId;if(isV2())window.ywdDesignV2Queues?.open(id);else switchView('queues',()=>window.ywdOriginalQueuePage?.open(id));});
 }
 if(!packageScope&&group.length===1&&api?.StartDownloadFirst&&!group[0].queueHeld&&['queued','paused','error'].includes(group[0].status))add('Download first…','play',jobs=>window.ywdNextPriority?.(jobs),true,'Open the priority and explicit schedule override controls.');
 if(!packageScope&&group.length===1&&group[0].status==='error'){
  if(api?.ResumePlain) add('Retry with one connection','play',jobs=>task('ResumePlain',jobs[0].id),canResume(group[0])&&!group[0].mirrorUrl&&!group[0].directRefresh);
  if(api?.OpenDownloadInBrowser) add('Open link in browser','link',jobs=>task('OpenDownloadInBrowser',jobs[0].id),true);
 }
 section();
 if(!packageScope)add('Open folder','folder',jobs=>task('ShowFile',jobs[0].id),group.length===1&&group[0].status==='completed');
 add('Add to queue…','queue',(jobs,anchor,button)=>window.openYwdQueueAssignment?.(
    jobs.map(j=>j.id),button,anchor,()=>closeDownloadMenu(true)),
   group.every(j=>!busyRows.has(j.id)&&j.status!=='completed'&&(!mediaScope||!j.publicMedia)),
   'Choose a destination. Running files pause without losing progress.',true);
 if(api?.SetDownloadPriority)add('Set priority…','sliders',jobs=>window.ywdNextPriority?.(jobs),group.every(j=>j.status!=='completed'));
 if(window.ywdNextManualCollection?.())add('Remove from collection','close',jobs=>void window.ywdNextRemoveCollectionItems?.(jobs));
 if(api?.SetDownloadTags)add('Add tags…','layers',jobs=>window.ywdNextEditTags?.(jobs));
 if(api?.ListCollections)add('Add to collection…','layers',jobs=>void window.ywdNextAssignCollection?.(jobs));
 if(!packageScope){
  const propertiesAction=add(isV2()?'Download properties…':'Properties…',isV2()?'file':'info',()=>openPropertiesSurface(i.id),true);
  if(isV2()&&group.length===1){
   const key=el('kbd','v2-menu-shortcut','Alt+Enter');
   key.setAttribute('aria-hidden','true');
   key.dir='ltr';
   propertiesAction.setAttribute('aria-keyshortcuts','Alt+Enter');
   propertiesAction.append(key);
  }
 }
 if(!packageScope&&group.length===1){
  const job=group[0];
  if(job.target)add('Copy destination path','clipboard',jobs=>{if(jobs.length===1)void copyPropertyValue(jobs[0].target)});
  if(job.status==='completed'){
   const windows=api?.ShowWindowsProperties?add('Windows Properties…',isV2()?'windows':'info',jobs=>{if(jobs.length===1)void task('ShowWindowsProperties',jobs[0].id)},false):null;
   const open=api?.OpenFile?add('Open file','file',jobs=>{if(jobs.length===1)void task('OpenFile',jobs[0].id)},false):null;
   enableCompletedFileActions({windows,open},job,
    ()=>!menu.hidden&&contextRow===i.id&&selectedNow().length===1&&selectedNow()[0].id===job.id,positionMenu);
  }
 }
 if(group.some(j=>j.queueId))add('Remove from queue','close',async jobs=>{
  const result=await task('RemoveFromQueue',jobs.map(j=>j.id));
  if(result!==undefined)report('Removed from the queue. Files and progress kept.');
 },!!api?.RemoveFromQueue&&group.every(j=>j.queueId&&!busyRows.has(j.id)&&j.status!=='downloading'),'Keep the download and any saved bytes');

 const remove=jobs=>{
  const active=jobs.some(j=>j.status==='downloading');
  const msg=jobs.length===1?`Remove "${jobs[0].fileName}" from the list?`:`Remove ${jobs.length} downloads from the list?`;
  confirmDownloadRemoval(active?'Cancel and remove from list?':'Remove from list?',active?msg+' Active downloads will be canceled.':msg,active?'Cancel downloads and remove':'Remove',()=>runRows('Remove',jobs));
 };
 section();
 add(group.length===1&&group[0].status==='downloading'?'Cancel and remove…':'Remove'+suffix+'…','trash',remove,group.every(j=>!busyRows.has(j.id)),'This removes history entries and stops active transfers; downloaded files are not deleted.');
 menu.hidden=false;
 const anchor=invoker&&invoker!==invoker.closest('[data-id]')?invoker.getBoundingClientRect():null;
 const relativeAnchor=anchor?{x:x-anchor.left,y:y-anchor.top}:null;
 function positionMenu(){
  if(menu.hidden)return;
  const bounds=menu.getBoundingClientRect();
  if(isV2()){
   const edge=8,rtl=getComputedStyle(menu).direction==='rtl';
   const next=relativeAnchor&&invoker.isConnected?invoker.getBoundingClientRect():null;
   const originX=next?.width?next.left+relativeAnchor.x:x;
   const originY=next?.height?next.top+relativeAnchor.y:y;
   const preferred=rtl?originX-bounds.width:originX;
   const top=originY+bounds.height+edge>innerHeight&&originY-bounds.height>=edge?originY-bounds.height:originY;
   menu.style.left=Math.max(edge,Math.min(preferred,innerWidth-bounds.width-edge))+'px';
   menu.style.top=Math.max(edge,Math.min(top,innerHeight-bounds.height-edge))+'px';
   return;
  }
  menu.style.left=Math.max(4,Math.min(x,innerWidth-bounds.width-4))+'px';
  menu.style.top=Math.max(4,Math.min(y,innerHeight-bounds.height-4))+'px';
 }
 if(isV2())menu._positionV2=positionMenu;
 positionMenu();
 menu.querySelector('button:not(:disabled)')?.focus({preventScroll:true});
}
function renderFileTypeIcon(node,name,type){
 node.dataset.fileType=type;
 node.setAttribute('aria-hidden','true');
 const fallback=()=>icon(type==='other'?'file':type==='pages'?'file-documents':'file-'+type);
 const known=type!=='other'||/\.(?:html?|iso|cab)$/i.test(String(name||'').trim());
 if(window.ywdFileIcons&&known)window.ywdFileIcons.render(node,name,type,fallback);
 else node.replaceChildren(fallback());
}
// Keep the differentiating volume number visible when the common prefix
// is clipped. This is purely presentational: textContent remains the exact name.
function filenameLabel(tag, classes, filename){
 const node=el(tag,classes);
 node.title=filename;
 const numberedVolume=/[. _-]part[. _-]?[0-9٠-٩۰-۹]{1,6}(?:[. _-]?of[. _-]?[0-9٠-٩۰-۹]{1,6})?(?:\.[a-z][a-z0-9]{0,8}){0,2}$/i.exec(filename);
 const numberedArchive=/\.[a-z][a-z0-9]{0,8}\.[0-9]{3,4}$/i.exec(filename);
 const extension=/\.[a-z0-9]{1,12}$/i.exec(filename),tail=numberedVolume||numberedArchive||extension;
 node.dir='ltr';node.setAttribute('aria-label',filename);
 if(!tail||tail.index===0){node.textContent=filename;return node;}
 node.classList.add('multipart-name');
 const prefix=el('span','multipart-prefix',filename.slice(0,tail.index));prefix.dir='auto';
 const suffix=el('bdi','multipart-suffix',tail[0]);
 suffix.dir='ltr';
 node.append(prefix,suffix);
 return node;
}
function row(i){
 const r=el('div','download-row');
 r.dataset.id=i.id;r.setAttribute('role','row');r.tabIndex=0;if(i.mediaChild){r.classList.add('media-group-child');r.dataset.mediaPosition=String(i.mediaGroupIndex);}
 const activeURL=i.mirrorUrl||i.url;
 const checked=selectedIds.has(i.id);
 r.setAttribute('aria-selected',String(checked));r.classList.toggle('active',checked);r.classList.toggle('current-download',r.dataset.id===selected);r.title=i.fileName;
 const file=el('div','file-cell'),fileIcon=el('div','file-icon'),fileText=el('div','file-text');
 const mark=el('input','row-select');mark.type='checkbox';mark.checked=checked&&singleCurrent===null;mark.dataset.part='select';mark.setAttribute('aria-label','Select '+i.fileName);
 mark.addEventListener('click',e=>{e.stopPropagation();if(!e.shiftKey)startChecks();selectRow(i.id,{toggle:true,range:e.shiftKey})});
 const type=fileType(i.fileName);renderFileTypeIcon(fileIcon,i.fileName,type);const name=filenameLabel('strong','',i.fileName);const host=el('small','');host.dir='ltr';
 try{host.textContent=new URL(activeURL).hostname}catch{host.textContent='—'}
 if(i.mediaChild){host.prepend('Item '+i.mediaGroupIndex+' · ');}fileText.append(name,host);file.append(mark,fileIcon,fileText);
 const size=el('div','size-cell',formatSize(i.total));const progress=el('div','progress-wrapper'),track=el('div','bar-track'),fill=el('div','bar-fill');
 track.append(fill);const detail=el('div','progress-description');
 detail.append(el('span'),el('span'));progress.append(track,detail);
 const status=el('div','status-cell');const mirrorActive=i.status==='downloading'&&!!i.mirrorUrl;const pill=el('span','status-chip '+i.status,i.mediaPhase|| (i.deferredMedia&&i.error?.startsWith('Needs review')?'Needs review':i.queueHeld?(i.queueId?'Waiting to start':'Ready to start'):i.status==='queued'&&i.queueRetryAt?'Retry pending':mirrorActive?'Checking file':(statuses[i.status]||i.status)));if(i.error||mirrorActive)pill.title=i.error||'Downloading missing bytes from the alternate server and verifying the complete file.';
 // Original status columns may be narrow because of the viewport or a saved
 // column width. Use the same short waiting caption as V2 when the actual
 // status cell cannot fit the full phrase; keep the exact full reason for
 // assistive technology and Details. Only queued-and-held rows qualify.
 if(document.documentElement.dataset.interfaceDesign!=='v2'&&i.queueHeld&&i.queueId&&!i.mediaPhase&&!(i.deferredMedia&&i.error?.startsWith('Needs review'))){
   pill.classList.add('original-queue-waiting');
   pill.setAttribute('aria-label','Waiting to start');pill.title=i.error||'Waiting to start';
   pill.replaceChildren(el('span','original-status-full','Waiting to start'),el('span','original-status-short','Waiting'));
 }
 status.append(pill);
 if(!isV2()){const compactMetric=el('small','original-compact-transfer');compactMetric.dir='ltr';compactMetric.dataset.noTranslate='';status.append(compactMetric);}
 const speed=el('div','speed-cell',i.status==='downloading'?formatSpeed(i.speed):'—');
 for(const cell of [size,speed]){cell.title=cell.textContent;cell.dir='ltr';cell.dataset.noTranslate='';}progress.dir='ltr';
 const controls=el('div','row-controls');
 const method=i.mediaOutput?(i.status==='completed'?'OpenMediaJobOutput':i.mediaCanRetry?'RetryMediaJob':i.mediaCanCancel?'CancelMediaJob':null):i.queueHeld&&!i.queueId?'Resume':['queued','downloading'].includes(i.status)?'Pause':['paused','error'].includes(i.status)?'Resume':i.status==='completed'&&api?.OpenFile?'OpenFile':null;
 const actionLabel=i.mediaOutput?({OpenMediaJobOutput:'Open output',RetryMediaJob:'Continue processing',CancelMediaJob:'Cancel job'}[method]):i.queueHeld&&!i.queueId?'Start':i.status==='error'?'Retry':method==='OpenFile'?'Open file':method;
 const toggle=el('button','row-action row-transfer');toggle.type='button';toggle.dataset.part='transfer';
 toggle.append(icon(method==='Pause'?'pause':method==='OpenFile'||method==='OpenMediaJobOutput'?'file':method==='CancelMediaJob'?'close':i.status==='error'||method==='RetryMediaJob'?'refresh':'play'));
 toggle.hidden=!method||(i.queueHeld&&!!i.queueId);toggle.disabled=busyRows.has(i.id)||!method;
 toggle.title=actionLabel||'';toggle.setAttribute('aria-label',(actionLabel||'Transfer')+' '+i.fileName);
 toggle.addEventListener('click',e=>{e.stopPropagation();if(method){if(i.mediaOutput)window.ywdMediaJobAction?.(i,method);else if(i.queueHeld&&!i.queueId)startHeldItems([i]);else if(method==='OpenFile')openCompletedRow(i);else runRows(method,[i])}});
 const more=el('button','row-action row-more');more.type='button';more.dataset.part='more';more.title='More actions';
 more.setAttribute('aria-haspopup','menu');more.setAttribute('aria-label','More actions for '+i.fileName);more.append(icon('more'));
 const openFromButton=(anchor,invoker)=>{const b=anchor.getBoundingClientRect();showDownloadMenu(i,b.right-180,b.bottom+4,invoker)};
 more.addEventListener('click',e=>{e.stopPropagation();openFromButton(more,more)});
 controls.append(toggle,more);
 for(const cell of [file,size,progress,status,speed,controls]){cell.setAttribute('role','gridcell');r.append(cell)}
 patchOriginalRowSample(r,i);
 r.addEventListener('click',e=>selectRow(i.id,{toggle:e.ctrlKey||e.metaKey||(isV2()&&v2SelectionMode&&!e.shiftKey),range:e.shiftKey,openDetails:!i.mediaOutput,passive:true,detailsNow:i.status!=='completed'}));
 r.addEventListener('dblclick',e=>{if((!isV2()||!v2SelectionMode)&&!e.target.closest('button,input')&&!e.ctrlKey&&!e.metaKey&&!e.shiftKey&&i.status==='completed'){clearTimeout(detailsTimer);deferredDetailsFor=null;renderSelected();if(i.mediaOutput)window.ywdMediaJobAction?.(i,'OpenMediaJobOutput');else task('ShowFile',i.id)}});
 r.addEventListener('contextmenu',e=>{e.preventDefault();if(e.clientX||e.clientY)showDownloadMenu(i,e.clientX,e.clientY);else openFromButton(more)});
 r.addEventListener('keydown',e=>{
  if(e.key==='ContextMenu'||(e.shiftKey&&e.key==='F10')){e.preventDefault();openFromButton(more);return}
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='a'){e.preventDefault();selectVisible(true);return}
  if(e.target!==r)return;
  if(e.altKey&&e.key==='Enter'){e.preventDefault();e.stopPropagation();if(i.mediaOutput)window.ywdMediaJobDetails?.(i);else openPropertiesSurface(i.id);return}
  if(e.key==='Enter'&&i.mediaOutput){e.preventDefault();window.ywdMediaJobDetails?.(i);return}
  if(e.key==='Enter'||e.key===' '){e.preventDefault();if(e.key===' '&&!e.shiftKey)startChecks();selectRow(i.id,{toggle:e.key===' '||e.ctrlKey||e.metaKey,range:e.shiftKey,openDetails:e.key==='Enter'});return}
  if(r.dataset.listIndex!==undefined&&['ArrowDown','ArrowUp','Home','End'].includes(e.key)){
   const current=Number(r.dataset.listIndex), last=listRows.length-1;
   const index=e.key==='Home'?0:e.key==='End'?last:current+(e.key==='ArrowDown'?1:-1);
   if(index>=0&&index<=last){
    e.preventDefault();
    if(e.shiftKey&&!listRows[index].v2Group&&!listRows[index].v2GroupMore&&!listRows[index].mediaGroup)selectRow(listRows[index].id,{range:true});
    focusDownloadIndex(index);
   }
  }else if(e.key==='ArrowDown'||e.key==='ArrowUp'){
   const next=e.key==='ArrowDown'?r.nextElementSibling:r.previousElementSibling;
   if(next?.dataset.id){e.preventDefault();if(e.shiftKey&&!next.classList.contains('v2-package-more')&&!next.classList.contains('media-group-row'))selectRow(next.dataset.id,{range:true});next.focus()}
  }
 });
 return r;
}
// A media collection is presentation metadata, not one concatenated file.
// Its stable group identity is persisted by the engine; never derive it from
// file titles or current filtered positions.
const expandedMediaGroups=new Set();
function groupMediaItems(shown){
 const catalog=new Map(), visible=new Set(shown.map(j=>j.id));
 for(const item of state.items){
  if(!item.publicMedia||!item.mediaGroupId)continue;
  const key=item.mediaGroupId;
  if(!catalog.has(key))catalog.set(key,[]);
  catalog.get(key).push(item);
 }
 const done=new Set(),out=[];
 for(const item of shown){
  const key=item.mediaGroupId,all=catalog.get(key);
  if(!all){out.push(item);continue;}
  if(done.has(key))continue;
  done.add(key);
  all.sort((a,b)=>a.mediaGroupIndex-b.mediaGroupIndex);
  const items=all.filter(j=>visible.has(j.id));
  const group={id:'media-group:'+key,mediaGroup:{key,name:item.mediaGroupName,total:item.mediaGroupTotal,items,all}};
  group.v2Signature=JSON.stringify([expandedMediaGroups.has(key),items.map(j=>j.id),all.map(j=>[j.id,j.status,j.mediaPhase,j.mediaCanRetry,j.mediaCanCancel,j.total,j.downloaded,j.speed])]);
  out.push(group);
  if(expandedMediaGroups.has(key))out.push(...items.map(j=>({...j,mediaChild:true})));
 }
 return out;
}
function mediaGroupShape(item){
 const g=item.mediaGroup;
 return JSON.stringify([g.key,g.name,g.total,expandedMediaGroups.has(g.key),g.items.map(j=>j.id)]);
}
function mediaGroupStats(g){
 let size=0,bytes=0,speed=0,unknown=false,completed=0,active=0,failed=0;
 for(const j of g.all){
  const known=Number(j.total)>0,b=Math.max(0,Number(j.downloaded)||0);
  unknown||=!known;size+=known?Number(j.total):0;bytes+=known?Math.min(b,Number(j.total)):b;
  if(j.status==='completed')completed++;
  if(j.status==='error')failed++;
  if(j.status==='downloading'&&!j.queueHeld){active++;speed+=Math.max(0,Number(j.speed)||0);}
 }
 return {size,bytes,speed,unknown,completed,active,failed,ratio:!unknown&&size>0?Math.min(100,Math.floor(bytes/size*100)):null};
}
function patchMediaGroupRow(node,item){
 const g=item.mediaGroup,a=mediaGroupStats(g);
 const put=(sel,v)=>{const n=node.querySelector(sel);if(n&&n.textContent!==v)n.textContent=v};
 const incomplete=historyTotalsUnknown(),done=!incomplete&&a.completed===g.all.length&&g.all.length>0;
 const parts=[];
 if(g.items.length!==g.all.length)parts.push(shellPhrase('{shown} of {total} shown',{shown:g.items.length,total:g.all.length}));
 if(done)parts.push(shellPhrase('{done} of {total} downloaded',{done:a.completed,total:g.all.length}));
 else{
  if(a.completed)parts.push(shellPhrase('{n} completed',{n:a.completed}));
  if(a.active)parts.push(shellPhrase('{n} active',{n:a.active}));
  if(a.failed)parts.push(shellPhrase('{n} failed',{n:a.failed}));
  const waiting=g.all.length-a.completed-a.active-a.failed;
  if(waiting)parts.push(shellPhrase('{n} waiting / paused',{n:waiting}));
 }
 put('.media-group-summary',parts.join(' · '));
 put('.media-group-size',a.unknown?'Unknown':formatSize(a.size));
 put('.media-group-percent',a.active?(a.ratio===null?'Unknown':a.ratio+'%'):'');
 put('.media-group-speed',a.active?formatSpeed(a.speed):'');
 put('.media-group-state',a.active?'Downloading':a.failed?'Failed items':done?'Completed':incomplete?'History incomplete':'Waiting / paused');
 node.dataset.mediaGroupActivity=a.active?'active':done?'complete':a.failed?'failed':'waiting';
 const marker=node.querySelector('.media-group-completion');if(marker)marker.hidden=!done;
 const compact=node.querySelector('.original-compact-transfer');
 if(compact){compact.textContent=a.active&&a.ratio!==null?a.ratio+'% · '+formatSpeed(a.speed):'';compact.hidden=!compact.textContent;}
 const track=node.querySelector('.media-group-progress');
 if(a.ratio===null)track.removeAttribute('value');else track.value=a.ratio;
 track.hidden=!a.active;
 if(!isV2())window.ywdOriginalColumns?.applyRow(node);
 syncDownloadRowMark(node);
}
function mediaGroupRow(item){
 const g=item.mediaGroup,scope=g.items.map(j=>j.id),v2=isV2();
 const node=el('div','download-row media-group-row'+(v2?' v2-package-row':''));node.dataset.id=item.id;node.dataset.mediaGroupShape=mediaGroupShape(item);node._packageSelectionIds=scope;
 node.setAttribute('role','row');node.tabIndex=0;
 const name=el('div',v2?'v2-package-name':'file-cell');
 const mark=el('input','row-select');mark.type='checkbox';mark.dataset.part='package-selection';mark.setAttribute('aria-label','Select visible items in '+g.name);
 mark.addEventListener('click',e=>{e.stopPropagation();if(mark.disabled)return;startChecks();closeDetails();for(const id of scope)mark.checked?selectedIds.add(id):selectedIds.delete(id);if(mark.checked)selected=selectionAnchor=scope[0];else if(!selectedIds.has(selected))selected=selectionAnchor=selectedItems().at(-1)?.id??null;syncRowSelection();});
 const toggle=el('button','media-group-toggle');toggle.type='button';toggle.dataset.part='package';toggle.append(icon('chevron'),el('span','',g.name));toggle.title=g.name;toggle.setAttribute('aria-expanded',String(expandedMediaGroups.has(g.key)));toggle.setAttribute('aria-label','Media collection: '+g.name);
 toggle.addEventListener('click',()=>{if(!expandedMediaGroups.delete(g.key))expandedMediaGroups.add(g.key);renderList();[...$('download-list').children].find(r=>r.dataset.id===item.id)?.querySelector('.media-group-toggle')?.focus({preventScroll:true});});
 const text=el('div',v2?'v2-package-title':'file-text');
 const meta=el('small','media-group-meta');meta.dataset.noTranslate='';meta.dir=['fa','ar'].includes(document.documentElement.lang)?'rtl':'ltr';meta.append(el('span','media-group-summary'),el('span','media-group-picked'));
 text.append(toggle,meta);name.append(mark,text);
 const size=el('div','size-cell media-group-size');
 const stats=el('div','v2-row-stats');stats.dir='ltr';stats.append(el('strong','media-group-percent'),el('small','media-group-speed'));
 const transfer=el('div','media-group-transfer'+(v2?' v2-card-transfer':' progress-wrapper'));
 const progress=el('progress','media-group-progress');progress.max=100;progress.setAttribute('aria-label','Media collection aggregate progress');transfer.append(progress);
 if(!v2){const p=el('div','progress-description');p.append(el('span','media-group-percent'));transfer.append(p);}
 const status=el('div','status-cell'),indicator=el('span','media-group-completion');
 indicator.append(icon('check'));indicator.hidden=true;indicator.setAttribute('aria-hidden','true');
 const stateLabel=el('span','media-group-state');status.append(indicator,stateLabel);
 if(!v2){const compact=el('small','original-compact-transfer');compact.dir='ltr';compact.dataset.noTranslate='';status.append(compact);}
 const speed=el('div','speed-cell media-group-speed');speed.dir='ltr';size.dir='ltr';
 const actions=el('div','row-controls'),more=el('button','row-action row-more');more.type='button';more.dataset.part='more';more.title='More actions for visible collection items';more.setAttribute('aria-label',more.title);more.append(icon('more'));
 const open=()=>{const r=more.getBoundingClientRect();showDownloadMenu(item,r.right-180,r.bottom+4,more,scope);};
 more.addEventListener('click',open);actions.append(more);
 node.addEventListener('contextmenu',e=>{e.preventDefault();open();});
 node.addEventListener('keydown',e=>{if(e.key==='ContextMenu'||e.shiftKey&&e.key==='F10'){e.preventDefault();open();return;}if(e.target!==node)return;if(e.key==='Enter'||e.key===' '){e.preventDefault();toggle.click();}else if(['ArrowDown','ArrowUp'].includes(e.key)){const n=listRows.findIndex(x=>x.id===item.id)+(e.key==='ArrowDown'?1:-1);if(n>=0&&n<listRows.length){e.preventDefault();focusDownloadIndex(n);}}});
 const cells=v2?[name,stats,transfer,status,actions]:[name,size,transfer,status,speed,actions];
 for(const cell of cells){cell.setAttribute('role','gridcell');node.append(cell);}
 patchMediaGroupRow(node,item);return node;
}
// Stable Original progress nodes: only replace a row when its action or
// content structure changes, not for individual byte/speed samples.
function originalRowShape(i){
 return JSON.stringify([i.id,i.fileName,i.url,i.mirrorUrl,i.status,i.mediaPhase,i.mediaCanRetry,i.mediaCanCancel,i.error,i.queueHeld,i.queueId,i.queueRetryAt,i.mediaChild,i.mediaGroupIndex,busyRows.has(i.id)]);
}
function patchOriginalRowSample(r,i){
 r.dataset.originalRowShape=originalRowShape(i);
 const active=i.status==='downloading'&&!i.queueHeld, known=i.total>0;
 const retained=known&&i.downloaded>0&&i.status!=='completed'&&!active;
 const kind=active?(known?'active':'indeterminate'):retained?'retained':'none';
 r.dataset.originalProgress=kind;
 const track=r.querySelector('.bar-track'),fill=track.firstElementChild,detail=r.querySelector('.progress-description');
 const value=known?percent(i):null;
 if(kind==='indeterminate')fill.style.width='';
 else fill.style.width=(value??0)+'%';
 const hidden=String(kind==='none');
 if(track.getAttribute('aria-hidden')!==hidden)track.setAttribute('aria-hidden',hidden);
 if(!track.hasAttribute('role'))track.setAttribute('role','progressbar');
 if(!track.hasAttribute('aria-label'))track.setAttribute('aria-label','Progress');
 if(value===null||kind==='none')track.removeAttribute('aria-valuenow');
 else track.setAttribute('aria-valuenow',String(value));
 const put=(n,v)=>{if(n.textContent!==v)n.textContent=v};
 put(detail.children[0],value===null?'—':value+'%');put(detail.children[1],formatSize(i.downloaded||0));
 const compact=r.querySelector('.original-compact-transfer');
 if(compact){put(compact,kind!=='none'&&value!==null?value+'%'+(active?' · '+formatSpeed(i.speed):''):'');compact.hidden=!compact.textContent;}
 for(const [selector,caption] of [['.size-cell',formatSize(i.total)],['.speed-cell',active?formatSpeed(i.speed):'—']]){
  const cell=r.querySelector(selector);put(cell,caption);cell.title=caption;
 }
 if(document.documentElement.dataset.interfaceDesign!=='v2')window.ywdOriginalColumns?.applyRow(r,i);
}
function patchOriginalWindow(list,show,first,stop,length,windowed){
 const cards=[...list.children].filter(x=>x.classList.contains('download-row'));
 const gaps=[...list.children].filter(x=>x.classList.contains('download-list-spacer'));
 // Start from a mounted Original list, not the initial empty-state card.
 if(!cards.length||cards.length+gaps.length!==list.children.length)return false;
 const byId=new Map(cards.map(x=>[x.dataset.id,x])), wanted=new Set(show.map(i=>i.id));
 const focus=document.activeElement, focused=focus?.closest('.download-row');
 const offset=list.scrollTop;
 const oldHead=list.firstElementChild?.classList.contains('download-list-spacer')?list.firstElementChild:null;
 const oldTail=list.lastElementChild?.classList.contains('download-list-spacer')?list.lastElementChild:null;
 for(const node of cards)if(!wanted.has(node.dataset.id))node.remove();
 const head=first?(oldHead||spacer(offsetForRow(first))):null;
 const tail=stop<length?(oldTail||spacer(offsetForRow(length)-offsetForRow(stop))):null;
 for(const gap of gaps)if(gap!==head&&gap!==tail)gap.remove();
 if(tail){
  tail.style.height=(offsetForRow(length)-offsetForRow(stop))+'px';
  if(tail.parentElement!==list||list.lastElementChild!==tail)list.append(tail);
 }
 let anchor=tail;
 for(let idx=show.length-1;idx>=0;idx--){
  const item=show[idx];let node=byId.get(item.id);
  if(item.mediaGroup){
   if(!node||node.dataset.mediaGroupShape!==mediaGroupShape(item)){const next=mediaGroupRow(item);if(node)node.replaceWith(next);node=next;}
   else patchMediaGroupRow(node,item);
  }else if(!node)node=row(item);
  else if(node.dataset.originalRowShape!==originalRowShape(item)){
   const next=row(item);node.replaceWith(next);node=next;
  }else patchOriginalRowSample(node,item);
  if(windowed){node.dataset.listIndex=String(first+idx);node.setAttribute('aria-rowindex',String(first+idx+2))}
  else{delete node.dataset.listIndex;node.removeAttribute('aria-rowindex')}
  if(node.parentElement!==list||node.nextElementSibling!==anchor){
   if(node.parentElement===list&&typeof list.moveBefore==='function')list.moveBefore(node,anchor);else list.insertBefore(node,anchor);
  }
  anchor=node;
 }
 if(head){head.style.height=offsetForRow(first)+'px';if(head.parentElement!==list||list.firstElementChild!==head)list.prepend(head)}
 if(list.scrollTop!==offset)list.scrollTop=offset;
 if(focused&&list.contains(focused)&&document.activeElement!==focus)focus.focus({preventScroll:true});
 if(focused&&!list.contains(focused)){
  const next=[...list.children].find(r=>r.dataset.id===focused.dataset.id);
  const control=focus.dataset.part?next?.querySelector('[data-part="'+focus.dataset.part+'"]'):null;
  ((control&&!control.disabled&&!control.hidden)?control:next)?.focus({preventScroll:true});
 }
 return true;
}
const windowingThreshold=120, rowOverscan=8;
// The two interface row contracts match their scoped CSS dimensions.
const originalRowHeight=42, premiumRowHeight=58, premiumChildRowHeight=40;
function virtualThreshold(list){
 return window.ywdV2Downloads?Math.max(24,Math.ceil((list.clientHeight||720)/premiumRowHeight)+rowOverscan+3):windowingThreshold;
}
let windowedRowHeight=originalRowHeight;
let listSignature=null, listFilter=null, listRows=[], listFrame=0, listOffsets=null;
const offsetForRow=i=>listOffsets?.[i]??i*windowedRowHeight;
function rowAtOffset(top){
 if(!listOffsets)return Math.floor(top/windowedRowHeight);
 let lo=0,hi=listRows.length;
 while(lo<hi){const mid=(lo+hi+1)>>1;if(listOffsets[mid]<=top)lo=mid;else hi=mid-1}
 return lo;
}
function focusDownloadIndex(index){
 const list=$('download-list');
 const top=offsetForRow(index), bottom=offsetForRow(index+1);
 if(top<list.scrollTop)list.scrollTop=top;
 else if(bottom>list.scrollTop+list.clientHeight)list.scrollTop=bottom-list.clientHeight;
 paintDownloadWindow();
 list.querySelector(`[data-list-index="${index}"]`)?.focus({preventScroll:true});
}
function scheduleDownloadWindow(){
 if(listRows.length<=virtualThreshold($('download-list'))||listFrame)return;
 listFrame=requestAnimationFrame(()=>{listFrame=0;paintDownloadWindow()});
}
function renderList(){
 window.ywdPositionPendingFeedback?.();
 window.ywdMediaParentsUpdate?.();
 renderCounts();
 const list=$('download-list');
 const live=new Set(logicalDownloads().map(i=>i.id));
 for(const id of selectedIds)if(!live.has(id))selectedIds.delete(id);
 if(selected&&!live.has(selected))selected=null;
 if(detailsID&&!live.has(detailsID))closeDetails();
 const fileType=$('file-type-filter').value;
 const nextFilter=JSON.stringify([view,query,fileType,sortKey,sortDir,window.ywdNextCollectionName?.()||'']);
 if(listFilter!==null&&nextFilter!==listFilter)list.scrollTop=0;
 listFilter=nextFilter;
 for(const item of state.items)if(window.ywdMediaParentSuppressChild?.(item)){
  selectedIds.delete(item.id);if(selected===item.id)selected=null;if(detailsID===item.id)closeDetails();
 }
 const shown=visibleDownloads();
 window.ywdNextSyncCollectionView?.(shown);
 const grouped=groupMediaItems(shown);
 listRows=window.ywdV2Downloads?.group(grouped)||grouped;
 if(window.ywdV2Downloads){
  listOffsets=[0];
  for(const item of listRows)listOffsets.push(listOffsets.at(-1)+(item.v2Child?premiumChildRowHeight:windowedRowHeight));
 }
 paintDownloadWindow();
 renderSelected(shown);
}
function spacer(height){
 const gap=el('div','download-list-spacer');
 gap.setAttribute('role','presentation');gap.setAttribute('aria-hidden','true');
 gap.style.height=height+'px';
 return gap;
}
function paintDownloadWindow(){
 const list=$('download-list'), focused=document.activeElement?.closest('.download-row');
 const focusedID=focused?.parentElement===list?focused.dataset.id:null;
 const focusedPart=document.activeElement?.dataset.part;
 const length=listRows.length, windowed=length>virtualThreshold(list);
 const overscan=rowOverscan;
 const grid=list.parentElement;
 if(windowed)grid.setAttribute('aria-rowcount',String(length+1));
 else grid.removeAttribute('aria-rowcount');
 list.classList.toggle('is-windowed',windowed);
 const first=windowed?Math.max(0,Math.min(length-1,rowAtOffset(list.scrollTop))-overscan):0;
 const stop=windowed?Math.min(length,rowAtOffset(list.scrollTop+(list.clientHeight||720))+overscan+2):length;
 const show=listRows.slice(first,stop);
 // Progress ticks outside the mounted window do not replace the visible DOM.
 const pendingOnly=length===0&&Boolean(window.ywdInlineRequestVisible?.());
 const signature=JSON.stringify([pendingOnly,listFilter,isV2()?historyBoot.phase:'original',Boolean(state.items.length),window.ywdMediaParentCount?.()||0,length,first,stop,state.settings.segments,
  show.map(j=>[j.id,j.fileName,j.url,j.mirrorUrl,j.status,j.mediaPhase,j.mediaCanRetry,j.mediaCanCancel,j.total,j.downloaded,j.speed,j.error,j.queueHeld,j.queueRetryAt,j.priority,j.queueId,j.createdAt,j.completedAt,busyRows.has(j.id),j.v2Signature,j.v2Child]),
  window.ywdOriginalColumns?.hasCustomColumns?.()?state.queues?.map(q=>[q.id,q.name]):null]);
 if(signature===listSignature){syncRowSelection(false);return}
 listSignature=signature;
 if(length===0&&historyPending()){
   list.replaceChildren(historyPlaceholder(list));
 }else if(length===0&&isV2()&&historyBoot.phase==='error'){
   list.replaceChildren(historyErrorCard());
 }else if(pendingOnly){
   list.replaceChildren();
 }else if(length===0){
   const emptyRow=el('div');emptyRow.setAttribute('role','row');
   const empty=el('div','empty');empty.setAttribute('role','gridcell');empty.setAttribute('aria-colspan','7');emptyRow.append(empty);
   const filtersOn=query||$('file-type-filter').value!=='all';
   const collection=window.ywdNextCollectionKind?.();
   const v2Empty=window.ywdV2Downloads&&state.items.length&&!filtersOn&&{
    downloading:['download','No active downloads'],completed:['v2-done','No completed downloads'],
    error:['alert','No failed downloads'],queued:['clock','No waiting downloads']
   }[view];
   const collectionTitle=filtersOn?'No matching downloads':collection==='manual'?'This collection is empty':'No downloads match this collection';
   // A real heading exposes the empty reason separately from the table's
   // grid-cell name. WebView2/UIA may flatten an unlabelled strong element
   // into its enclosing cell, obscuring why a collection has no matches.
   const libraryCount=logicalDownloads().length;
   const pageTitle={downloading:'No active downloads',completed:'No completed downloads',error:'No failed downloads',queued:'No waiting downloads',paused:'No paused downloads'}[view];
   const emptyHeading=el('strong','',collection?collectionTitle:filtersOn?'No matching downloads':pageTitle||(libraryCount?'No matching downloads':'No downloads yet'));
   emptyHeading.setAttribute('role','heading');emptyHeading.setAttribute('aria-level','2');
   empty.append(icon(!v2Empty || v2Empty[0]==='download' ? 'nova-empty' : v2Empty[0]),emptyHeading);
   if(collection&&!filtersOn)empty.append(el('span','',collection==='manual'?'Select existing downloads in the library and add them to this collection.':'Downloads appear here when they match the collection conditions.'));
   else if(filtersOn)empty.append(el('span','','Try a different filter or search.'));
   else if(!pageTitle)empty.append(el('span','',libraryCount?'Try a different filter or search.':'Paste a link to get started.'));
   const btn=el('button','secondary-btn',filtersOn?($('file-type-filter').value==='all'?'Clear search':'Clear search and file type'):collection||pageTitle?'All downloads':'Add URL');
   btn.addEventListener('click',filtersOn?()=>{query='';$('search').value='';$('file-type-filter').value='all';syncCustomSelect($('file-type-filter'));renderList();$('search').focus()}:collection||pageTitle?()=>{window.ywdNextClearCollection?.();switchView('all')}:openAdd);
   empty.append(btn);list.replaceChildren(emptyRow);
 }else{
   // Reuse mounted cards for streaming history as well as transfer ticks.
   // The patch validates item identity and structure, then resizes the spacers.
   // A skeleton/error or an actually changed viewport still needs replacement.
   if(!list.querySelector('.v2-history-placeholder,.v2-history-error')&&historyBoot.phase!=='error'&&window.ywdV2Downloads?.patchWindow?.(list,show,first,stop,length,windowed)){
     syncRowSelection(false);
     return;
   }
   if(!isV2()&&patchOriginalWindow(list,show,first,stop,length,windowed)){syncRowSelection(false);return;}
   const cells=document.createDocumentFragment(), offset=list.scrollTop;
   if(first)cells.append(spacer(offsetForRow(first)));
   for(const [j,item] of show.entries()){
    const entry=item.mediaGroup?mediaGroupRow(item):item.v2Group?window.ywdV2Downloads.groupRow(item):item.v2GroupMore?window.ywdV2Downloads.moreRow(item):row(item);
    if(window.ywdV2Downloads?.rowShape)entry.dataset.v2RowShape=window.ywdV2Downloads.rowShape(item);
    if(windowed){
     entry.dataset.listIndex=String(first+j);
     entry.setAttribute('aria-rowindex',String(first+j+2));
    }
    cells.append(entry);
   }
   if(stop<length)cells.append(spacer(offsetForRow(length)-offsetForRow(stop)));
   if(isV2()&&historyBoot.phase==='error')cells.append(historyErrorCard());

   list.replaceChildren(cells);
   if(windowed)list.scrollTop=offset;
 }
 // Live snapshots replace progress rows; keep keyboard focus on the same job.
 if(focusedID&&!$('downloads-screen').hidden){
   const sameRow=[...list.children].find(item=>item.dataset.id===focusedID);
   const control=focusedPart?sameRow?.querySelector(`[data-part="${focusedPart}"]`):null;
   ((control&&!control.disabled&&!control.hidden)?control:(sameRow||list)).focus({preventScroll:true});
 }
}
function renderSelected(visible=visibleDownloads()){
 const jobs=selectedItems(visible);
 const i=jobs.length===1?jobs[0]:null;
 const showDetails=i&&!i.mediaOutput&&i.id===detailsID&&i.id!==deferredDetailsFor;
 $('details').hidden=!showDetails;
 const hiddenSelected=Math.max(0,selectedIds.size-jobs.length);
 const labels=window.ywdDesignV2LocaleCopy?.[document.documentElement.lang], number=new Intl.NumberFormat(document.documentElement.lang);
 const selectionText=singleCurrent!==null&&jobs.length===1?currentScopeLabel():selectedIds.size?(labels?.get('{total} selected')||'{total} selected').replace('{total}',number.format(jobs.length))+(hiddenSelected?' · '+number.format(hiddenSelected)+' '+(labels?.get('hidden by filters')||'hidden by filters'):''):'';
 const clear=$('next-clear-selection');if(clear)clear.hidden=!selectedIds.size;
 const resume=$('action-resume'),pause=$('action-pause');
 function extraAction(id,which,fn){
  let b=$(id);if(!b){b=el('button','tool-btn');b.id=id;b.type='button';b.append(icon(which),el('span'));resume.parentElement.append(b);b.onclick=fn}
  return b;
 }
 const start=extraAction('action-start-held','play',()=>startHeldItems(selectedItems()));
 const retry=extraAction('action-retry','refresh',()=>runRows('Resume',selectedItems().filter(canRetry)));
 const resumables=jobs.filter(canResumePaused).length,retries=jobs.filter(canRetry).length,pauses=jobs.filter(canPause).length,held=jobs.filter(canStartHeld).length;
 function setAction(button,verb,count){
  const caption=actionCaption(verb,count,jobs.length);
  button.disabled=button.hidden=!count;button.dataset.partialScope=String(count>0&&count<jobs.length);
  button.title=caption;button.setAttribute('aria-label',caption);
  const label=button.querySelector('span');if(label&&label.textContent!==caption)label.textContent=caption;
 }
 resume.dataset.retryOnly=String(!resumables&&!!retries);
 // Keep the historical resume action ID when a failed-only list is selected;
 // its displayed verb and actual predicate still say Retry.
 setAction(resume,resume.dataset.retryOnly==='true'?'Retry':'Resume',resumables||retries);
 resume.querySelector('use')?.setAttribute('href',resume.dataset.retryOnly==='true'?'#i-refresh':'#i-play');
 setAction(retry,'Retry',resumables?retries:0);
 setAction(pause,'Pause',pauses);
 setAction(start,'Start',held);
 if($('selection-count').textContent!==selectionText)$('selection-count').textContent=selectionText;
 const all=$('select-visible');
 all.disabled=!visible.length;all.checked=singleCurrent===null&&!!visible.length&&jobs.length===visible.length;
 all.indeterminate=singleCurrent===null&&jobs.length>0&&jobs.length<visible.length;
 if(isV2()){
  const source=all.checked?'Deselect all visible downloads':'Select all visible downloads';
  const label=window.ywdDesignV2LocaleCopy?.[document.documentElement.lang]?.get(source)||source;
  if(all.title!==label)all.title=label;
  if(all.getAttribute('aria-label')!==label)all.setAttribute('aria-label',label);
  const target=all.closest('.v2-list-selection');
  if(target&&target.title!==label)target.title=label;
 }
 if(!showDetails)return;
 $('details-title').textContent=i.fileName;$('detail-name').textContent=i.fileName;$('detail-size').textContent=`${formatSize(i.downloaded)} / ${formatSize(i.total)}`;$('detail-path').textContent=detailFolder(i)||'—';$('detail-path').title=detailFolder(i);$('detail-url').textContent=i.mirrorUrl||i.url;$('detail-url').title=i.mirrorUrl||i.url;
 $('detail-eta').textContent=formatETA(i);
 $('detail-checksum').textContent=i.verificationState?({match:'Expected SHA-256 matched',mismatch:'Expected SHA-256 did not match',verifying:'Verifying SHA-256',unavailable:'Verification unavailable',not_requested:i.actualSha256?'SHA-256 calculated (not compared)':'No expected SHA-256'})[i.verificationState]||'—':i.verified?'SHA-256 verified':i.sha256?'SHA-256 supplied':'—';
 $('detail-error-row').hidden=!i.error;$('detail-error').textContent=i.error||'';
 const routes=(i.routes||[]).filter(route=>route.bytes>0);
 $('detail-routes-row').hidden=!routes.length;
 const routeList=$('detail-routes');
 const routeText=route=>route.label+' · '+formatSize(route.bytes);
 if(isV2()&&routeList.children.length===routes.length){
  // Route rates are another live numeric sample; do not rebuild the inspector list.
  for(const [index,route] of routes.entries()){
   const value=routeText(route), row=routeList.children[index];
   if(row.textContent!==value)row.textContent=value;
  }
 }else routeList.replaceChildren(...routes.map(route=>el('li','',routeText(route))));
}
function refresh(){
 renderList();propertiesUpdate();window.ywdDesignV2UpdateShell?.();
 const selectAll=$('select-visible');
 if(isV2()&&selectAll&&historyPending())selectAll.disabled=true;
}
function syncInstallerDirectory(){
 const disabled=!$('settings-separate-programs').checked;
 $('settings-programs-dir').disabled=disabled;
 $('choose-programs-dir').disabled=disabled;
}
function hydrateSettings(){
 const s=state.settings;
 $('settings-concurrency').value=String(s.concurrency||3);
 $('settings-segments').value=String(s.segments||4);
 $('settings-segments-auto').checked=!!s.segmentsAuto;
 $('settings-retries').value=String(s.retries??2);
 $('settings-speed-limit').value=String(s.speedLimitKiB??0);
 selectedAdapters=new Set(s.interfaces||[]);
 $('settings-download-dir').value=s.downloadDirectory||'';
 $('settings-programs-dir').value=s.programsDirectory||'';
 $('settings-separate-programs').checked=!!s.separatePrograms;
 syncInstallerDirectory();
 $('settings-autopaste').checked=s.autoPaste!==false;
 $('settings-network-mode').value=s.networkMode||'system';
 $('settings-proxy').value=s.proxyUrl||'';
 for(const select of customSelects.keys())syncCustomSelect(select);
 $('network-controls').hidden=$('settings-network-mode').value!=='combine';
 renderAdapters();
 settingsBaseline=JSON.stringify(settingsValues());
 showSettingsDraft();
}
let signInBusy=false, signInEnabled=false, signInKnown=false;
let settingsBaseline='', settingsSaving=false, settingsDestination=null, settingsLeaveFocus=null;
const settingsLeave=$('settings-leave-dialog');
const settingsForm=$('settings-form');
const settingsHint=$('settings-saved-hint');
const settingsScroll=$('settings-scroll');
function settingsValues(){
 return {
  concurrency:Number($('settings-concurrency').value),segments:Number($('settings-segments').value),segmentsAuto:$('settings-segments-auto').checked,retries:Number($('settings-retries').value),speedLimitKiB:Number($('settings-speed-limit').value),
  downloadDirectory:$('settings-download-dir').value.trim(),programsDirectory:$('settings-programs-dir').value.trim(),separatePrograms:$('settings-separate-programs').checked,
  autoPaste:$('settings-autopaste').checked,networkMode:$('settings-network-mode').value,
  interfaces:[...selectedAdapters],proxyUrl:$('settings-proxy').value.trim()
 };
}
const startupDraft=()=>signInKnown&&!$('start-on-sign-in-card').hidden&&$('start-on-sign-in').checked!==signInEnabled;
// Traffic profiles and timed ceilings have independent Apply actions. Their
// draft validation must never block saving, or count as a pending preferences edit.
const isTrafficDraftControl=element=>Boolean(element?.closest('.next-traffic-profiles'));
const invalidPreferenceControl=()=>[...settingsForm.querySelectorAll('input:invalid, select:invalid, textarea:invalid')].find(element=>!isTrafficDraftControl(element));
function hasSettingsDraft(){
 return Boolean(invalidPreferenceControl())||JSON.stringify(settingsValues())!==settingsBaseline||startupDraft()||Boolean(window.ywdAppearance?.dirty());
}
function showSettingsDraft(){
 if(view!=='settings'||settingsSaving)return;
 settingsHint.classList.remove('has-error');
 const dirty=hasSettingsDraft();
 settingsHint.textContent=dirty?'Unsaved changes.':'';
 settingsForm.querySelector('button[type=submit]').disabled=!dirty;
}
function leaveSettings(continueTo){
 if(settingsSaving)return;
 if(view!=='settings'||!hasSettingsDraft()){continueTo();return}
 if(settingsLeave.open||document.querySelector('dialog[open]:not(.v2-queues-page)'))return;
 settingsDestination=continueTo;
 settingsLeaveFocus=document.activeElement;
 $('settings-leave-error').hidden=true;
 settingsLeave.showModal();
}
function dismissSettingsLeave(){
 settingsDestination=null;
 settingsLeave.close();
 if(settingsLeaveFocus?.isConnected)settingsLeaveFocus.focus();
}
function finishSettingsLeave(){
 const next=settingsDestination;
 settingsDestination=null;
 settingsLeave.close();
 next?.();
}
function discardSettings(){
 window.ywdAppearance?.discard();
 $('start-on-sign-in').checked=signInEnabled;
 $('start-on-sign-in-feedback').textContent='';
 hydrateSettings();
}
async function saveSettings(scope='all'){
 if(settingsSaving)return false;
 if(!hasSettingsDraft())return true;
 const save=$('settings-form').querySelector('button[type=submit]');
 const buttons=[save,$('settings-stay'),$('settings-discard'),$('settings-leave-save')];
 const modalError=$('settings-leave-error');
 modalError.hidden=true;
 settingsHint.classList.remove('has-error');
 settingsSaving=true;
 settingsScroll.inert=true;
 buttons.forEach(b=>b.disabled=true);
 settingsHint.textContent='Saving settings…';
 let savedPart=false;
 try{
  const savePreferences=scope==='all'||scope==='preferences';
  const invalid=savePreferences&&invalidPreferenceControl();
  if(invalid)throw new Error(invalid.validationMessage||'Review the highlighted setting.');
  const s=settingsValues(),fingerprint=JSON.stringify(s);
  if(savePreferences&&fingerprint!==settingsBaseline){
   if(!api?.UpdateSettings)throw new Error('Open the desktop app to save settings.');
   if(isV2()&&!preview&&!historyBoot.settingsReady)throw new Error('Settings are still loading.');
   await api.UpdateSettings(s);
   state.settings=s;
   void window.ywdRefreshTrafficState?.();
   settingsBaseline=fingerprint;
   savedPart=true;
  }
  if(savePreferences&&startupDraft()){
   const enabled=$('start-on-sign-in').checked;
   signInEnabled=!!(await api.SetWindowsStartup(enabled));
   if(signInEnabled!==enabled)throw new Error('Windows did not apply the startup preference.');
   $('start-on-sign-in-feedback').textContent=enabled?'Enabled for your Windows account.':'Removed from Windows Startup apps.';
   window.dispatchEvent(new Event('ywd-startup-choice'));
   savedPart=true;
  }
  if(scope!=='preferences'){
   const appearanceChanged=window.ywdAppearance?.dirty();
   window.ywdAppearance?.commit(scope);
   if(appearanceChanged)savedPart=true;
   await window.ywdAppearance?.syncNative(api);
  }
  settingsHint.textContent='Settings saved.';
  // The actual save footer already announces success; no duplicate overlay toast.
  return true;
 }catch(error){
  const message=(savedPart?'Some changes were saved. Remaining changes not saved: ':'Settings not saved: ')+(error?.message||String(error));
  settingsHint.classList.add('has-error');
  settingsHint.textContent=message;
  if(settingsLeave.open){modalError.textContent=message;modalError.hidden=false;}
  return false;
 }finally{
  settingsScroll.inert=false;
  settingsSaving=false;
  buttons.forEach(b=>b.disabled=false);
  save.disabled=!hasSettingsDraft();
 }
}

async function showWindowsStartupSetting(){
 if(signInBusy||settingsSaving||startupDraft()||preview||!api?.WindowsStartupState||!api?.SetWindowsStartup)return;
 const card=$('start-on-sign-in-card'), checkbox=$('start-on-sign-in');
 signInBusy=true;checkbox.disabled=true;
 try {
  const info=await api.WindowsStartupState();
  card.hidden=!info?.supported;
  if(info?.supported){
   signInKnown=true;signInEnabled=!!info.enabled;checkbox.checked=signInEnabled;checkbox.disabled=false;
   const description=$('start-on-sign-in-description');
   if(description){
    description.textContent=info.tray===false
     ? 'Open minimized at sign-in. The notification area is unavailable in this session, so closing exits normally.'
     : 'Open minimized at sign-in. Closing the window keeps the app in the notification area; use Exit from its tray menu to quit. Windows can override this in Startup apps.';
   }
  }
  $('start-on-sign-in-feedback').textContent='';
 }catch(e){card.hidden=false;$('start-on-sign-in-feedback').textContent=e?.message||'Could not read Windows Startup apps.';}
 finally{signInBusy=false}
}
function showSettingsTab(tab){if(settingsTab!==tab)settingsScroll.scrollTop=0;settingsTab=tab;if(tab==='general'&&view==='settings')void showWindowsStartupSetting();if(isV2()&&view==='settings'&&(tab==='proxy'||tab==='connection'))void loadAdapters();document.querySelectorAll('[data-settings-tab]').forEach(b=>{b.classList.toggle('selected',b.dataset.settingsTab===tab);b.setAttribute('aria-selected',String(b.dataset.settingsTab===tab))});document.querySelectorAll('[data-setting-group]').forEach(g=>g.hidden=g.dataset.settingGroup!==tab)}
const maxNetworkAdapters=32;
function updateAdapterSummary(){
 const count=selectedAdapters.size;
 $('network-adapter-summary').textContent=count?count+' of '+maxNetworkAdapters+' selected':'Auto · up to '+maxNetworkAdapters+' active adapters';
 $('auto-adapters').disabled=!count;
}
function renderAdapters(){
 updateAdapterSummary();
 const container=$('network-adapters');container.replaceChildren();
 if(!adapters.length)container.append(el('span','adapter-empty','No active IPv4 adapters detected.'));
 const visible=[...adapters,...[...selectedAdapters]
   .filter(id=>!adapters.some(adapter=>adapter.id===id))
   .map(id=>({id,label:id+' · unavailable'}))];
 for(const adapter of visible){
   const label=el('label','adapter-item'),input=el('input');
   input.type='checkbox';input.value=adapter.id;input.checked=selectedAdapters.has(adapter.id);
   input.addEventListener('change',()=>{
     if(input.checked&&selectedAdapters.size>=maxNetworkAdapters){input.checked=false;report('Choose up to '+maxNetworkAdapters+' adapters.');return}
     if(input.checked)selectedAdapters.add(adapter.id);
     else selectedAdapters.delete(adapter.id);
     updateAdapterSummary();
   });
   label.append(input,el('span','',adapter.label));container.append(label);
 }
}
let pendingAdapters=null;
async function loadAdapters(){
 if(pendingAdapters)return pendingAdapters;
 pendingAdapters=(async()=>{const found=await task('NetworkInterfaces');if(Array.isArray(found)){adapters=found;renderAdapters()}})();
 try{return await pendingAdapters}finally{pendingAdapters=null;}
}
function openAdd(forceClipboard=false){return window.openPastedDownloads?.(forceClipboard)}
function bindClicks(){
 initDownloadSorting();
 document.querySelectorAll('[data-window]').forEach(button=>button.addEventListener('click',async()=>{
   const action=button.dataset.window;
   if(action==='close'){leaveSettings(()=>void task('WindowClose'));return}
   await task(action==='minimize'?'WindowMinimise':action==='maximize'?'WindowToggleMaximise':'WindowClose');
   if(action==='maximize')updateWindowControls(await task('WindowIsMaximised'));
 }));
 document.querySelector('.window-chrome').addEventListener('dblclick',async event=>{
   if(event.target.closest('.window-controls'))return;
   await task('WindowToggleMaximise');updateWindowControls(await task('WindowIsMaximised'));
 });
 document.querySelectorAll('[data-view]').forEach(b=>b.addEventListener('click',()=>switchView(b.dataset.view)));$('new-download').addEventListener('click',()=>openAdd());
 document.querySelectorAll('[data-settings-tab]').forEach(b=>b.addEventListener('click',()=>showSettingsTab(b.dataset.settingsTab)));
 $('start-on-sign-in').addEventListener('change',()=>$('start-on-sign-in-feedback').textContent='');
 $('settings-network-mode').addEventListener('change',e=>{$('network-controls').hidden=e.target.value!=='combine'});
 $('refresh-adapters').addEventListener('click',loadAdapters);
 $('auto-adapters').addEventListener('click',()=>{selectedAdapters.clear();renderAdapters();showSettingsDraft();$('refresh-adapters').focus();});
 $('choose-download-dir').addEventListener('click',async()=>{const folder=await task('ChooseDirectory');if(folder&&view==='settings'){$('settings-download-dir').value=folder;showSettingsDraft()}});
 $('choose-programs-dir').addEventListener('click',async()=>{const folder=await task('ChooseDirectory');if(folder&&view==='settings'){$('settings-programs-dir').value=folder;showSettingsDraft()}});
 const commands={add:()=>openAdd(),clipboard:()=>openAdd(true),folder:()=>task('OpenDownloadDirectory'),
 'pause-all':()=>task('PauseAll'),'resume-all':()=>task('ResumeAll'),'clear-completed':()=>confirmDownloadRemoval('Clear completed downloads?','Completed downloads will be removed from the list.','Clear completed',()=>task('ClearCompleted')),
 all:()=>switchView('all'),queued:()=>switchView('queued'),completed:()=>switchView('completed'),search:()=>{
  const focus=()=>{if(isV2())document.querySelector('.v2-title-search')?.click();else {$('search').focus();$('search').select()}};
  if($('downloads-screen').hidden)switchView('all',focus);else focus();
 },
 mini:()=>window.ywdMiniOpen?.(),media:()=>switchView('media'),collections:()=>switchView('collections'),settings:()=>switchView('settings'),connection:()=>{switchView('settings');showSettingsTab('connection')},updates:()=>switchView('updates'),repository:()=>task('OpenRepository'),releases:()=>task('OpenReleases')};
 document.querySelectorAll('[data-command]').forEach(btn=>btn.addEventListener('click',()=>{document.querySelectorAll('.menu[open]').forEach(m=>m.open=false);commands[btn.dataset.command]?.()}));
 document.querySelectorAll('.menu').forEach(m=>m.addEventListener('toggle',()=>{if(m.open)document.querySelectorAll('.menu').forEach(other=>{if(other!==m)other.open=false})}));
 document.addEventListener('pointerdown',e=>{if(!e.target.closest('.app-menu'))document.querySelectorAll('.menu[open]').forEach(m=>m.open=false)});
 let searchFrame=0;
 $('search').addEventListener('input',e=>{
  query=e.target.value.toLowerCase().trim();
  if(!isV2()||state.items.length<500){renderList();return;}
  if(!searchFrame)searchFrame=requestAnimationFrame(()=>{searchFrame=0;renderList()});
 });
 $('file-type-filter').addEventListener('change',renderList);
 $('action-resume').addEventListener('click',()=>runRows('Resume',selectedItems().filter($('action-resume').dataset.retryOnly==='true'?canRetry:canResumePaused)));
 $('action-pause').addEventListener('click',()=>runRows('Pause',selectedItems()));
 $('select-visible').addEventListener('change',e=>selectVisible(e.target.checked));
 $('download-context').addEventListener('keydown',e=>{
   if(e.key==='Escape'){e.preventDefault();e.stopPropagation();closeDownloadMenu(true);return}
   if(e.key==='Tab'){closeDownloadMenu(true);return}
   if(e.key===(isV2()&&getComputedStyle(e.currentTarget).direction==='rtl'?'ArrowLeft':'ArrowRight')&&document.activeElement?.matches('button[aria-haspopup]')){e.preventDefault();document.activeElement.click();return}
   const buttons=[...$('download-context').querySelectorAll('button:not(:disabled)')];
   if(!buttons.length)return;
   const index=buttons.indexOf(document.activeElement);
   const target=e.key==='ArrowDown'?(index+1)%buttons.length:e.key==='ArrowUp'?(index+buttons.length-1)%buttons.length:e.key==='Home'?0:e.key==='End'?buttons.length-1:null;
   if(target!==null){e.preventDefault();buttons[target].focus()}
 });
 document.addEventListener('pointerdown',e=>{if(!e.target.closest('.queue-context-assignment')&&!$('download-context').contains(e.target))closeDownloadMenu()});
 $('download-list').addEventListener('scroll',e=>{if(e.currentTarget.scrollTop!==contextScrollTop)closeDownloadMenu();scheduleDownloadWindow()});
 $('download-list').addEventListener('keydown',e=>{
   if(e.target!==e.currentTarget||listRows.length<=virtualThreshold(e.currentTarget))return;
   if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='a'){e.preventDefault();selectVisible(true);return}
   if(!['ArrowDown','ArrowUp','Home','End'].includes(e.key))return;
   e.preventDefault();
   const pos=Math.floor(e.currentTarget.scrollTop/windowedRowHeight);
   focusDownloadIndex(e.key==='Home'?0:e.key==='End'?listRows.length-1:Math.min(listRows.length-1,pos));
 });
 window.addEventListener('resize',scheduleDownloadWindow);
 if(typeof ResizeObserver==='function'){
  const noticeObserver=new ResizeObserver(alignNoticeStack);
  for(const footer of document.querySelectorAll('#queue-footer,#queue-schedule-actions,#settings-screen .setting-savebar'))noticeObserver.observe(footer);
 }
 window.addEventListener('resize',alignNoticeStack);
 window.addEventListener('resize',()=>{
  const menu=$('download-context');
  if(isV2()){menu._positionV2?.();return;}
  if(!menu.querySelector('[aria-expanded=true]'))closeDownloadMenu();
 });
 $('detail-properties').addEventListener('click',()=>{const items=selectedItems();if(items.length===1)openPropertiesSurface(items[0].id)});
 $('close-details').addEventListener('click',()=>closeDetailsAndRestore(true));
 $('details').addEventListener('keydown',e=>{if(e.key==='Escape'&&!e.defaultPrevented){e.preventDefault();e.stopPropagation();closeDetailsAndRestore(true)}});
 $('settings-separate-programs').addEventListener('change',syncInstallerDirectory);
 settingsForm.addEventListener('input',e=>{if(!isTrafficDraftControl(e.target))showSettingsDraft()});
 settingsForm.addEventListener('change',e=>{if(!isTrafficDraftControl(e.target))showSettingsDraft()});
 window.addEventListener('ywd-settings-draft',showSettingsDraft);
 settingsForm.addEventListener('keydown',e=>{
  if(e.key!=='Enter'||e.isComposing||!isTrafficDraftControl(e.target)||!e.target.matches('input:not([type=checkbox]),select'))return;
  e.preventDefault();
  const action=e.target.closest('#next-traffic-schedule')?$('next-traffic-schedule-apply'):$('next-traffic-apply');
  if(action&&!action.disabled)action.click();
 });
 settingsForm.addEventListener('submit',e=>{e.preventDefault();void saveSettings();});
 $('settings-stay').addEventListener('click',dismissSettingsLeave);
 $('settings-discard').addEventListener('click',()=>{discardSettings();finishSettingsLeave();});
 $('settings-leave-save').addEventListener('click',async()=>{if(await saveSettings())finishSettingsLeave();});
 settingsLeave.addEventListener('cancel',e=>{e.preventDefault();if(!settingsSaving)dismissSettingsLeave();});
 updateController=window.createUpdateControls({api,preview,task,getVersion:()=>state.version});
 $('browser-ext-setup').addEventListener('click',()=>window.openYwdBrowserSetup());
 document.addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='n'){e.preventDefault();if(!$('add-dialog').open)openAdd()};if((e.ctrlKey||e.metaKey)&&e.shiftKey&&e.key.toLowerCase()==='v'){e.preventDefault();openAdd(true)};if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='f'){e.preventDefault();commands.search()};if(e.key==='Escape'&&!document.querySelector('dialog[open]:not(.v2-queues-page)')){document.querySelectorAll('.menu[open]').forEach(m=>m.open=false);if((selectedIds.size||isV2()&&v2SelectionMode)&&!$('add-dialog').open){selectOnly(null);if(isV2())syncRowSelection();else refresh()}}});
}
const downloadFailures = new Map();
let previousDownloadStatuses = null;
let visibleFailure = null;

function downloadFailureReason(error){
 const value=String(error||'');
 if(/HTTP (?:401|403)\b|access refused|unauthorized/i.test(value))return 'The server denied access. Check whether the link still works.';
 if(/HTTP (?:404|410)\b|no longer available/i.test(value))return 'The file is no longer available from this link.';
 if(/no space|disk full|ENOSPC/i.test(value))return 'There is not enough space in the download folder.';
 if(/permission denied|access is denied|read.only file system/i.test(value))return 'The app could not write to the download folder.';
 if(/checksum|sha-256|validator changed|content.range|corrupt|byte.boundary|file changed/i.test(value))return 'The file could not be verified. No completed file was saved.';
 if(/timed out|timeout|connection|network route|no such host|HTTP (?:408|429|500|502|503|504)\b/i.test(value))return 'The server or connection did not respond. You can try again.';
 return 'The download stopped. Open the file details for more information.';
}
function renderDownloadFailure(){
 const notice=$('download-failure-notice');
 let job;
 for(const failure of downloadFailures.values())job=failure;
 if(!job){notice.hidden=true;visibleFailure=null;return;}
 const title=downloadFailures.size>1?'Downloads need attention':'A download needs attention';
 const reason=downloadFailureReason(job.error);
 const name=String(job.fileName||'');
 // Metadata may come from an untrusted source; do not display a URL,
 // query string or a token accidentally supplied as the filename.
 const safeName=/^[^\x00-\x1f\x7f:/\\?&#=]{1,100}$/.test(name)?name:'';
 if(visibleFailure?.id!==job.id||visibleFailure?.title!==title||visibleFailure?.reason!==reason||visibleFailure?.name!==safeName){
  $('download-failure-heading').textContent=title;
  $('download-failure-reason').textContent=reason;
  $('download-failure-file').textContent=safeName;
  $('download-failure-file').hidden=!safeName;
  $('download-failure-live').textContent=title;
  visibleFailure={id:job.id,title,reason,name:safeName};
 }
 notice.hidden=false;
}
function watchDownloadFailures(items){
 const next=new Map();
 for(const job of items){
  next.set(job.id,job.status);
  const terminal=job.status==='error'&&!job.queueRetryAt&&!job.queueHeld;
  if(!terminal){downloadFailures.delete(job.id);continue;}
  if(previousDownloadStatuses&&previousDownloadStatuses.get(job.id)!=='error'){
   downloadFailures.set(job.id,job);
   if(downloadFailures.size>32)downloadFailures.delete(downloadFailures.keys().next().value);
  }
 }
 for(const id of downloadFailures.keys())if(!next.has(id))downloadFailures.delete(id);
 previousDownloadStatuses=next;
 renderDownloadFailure();
}
$('download-failure-ack').addEventListener('click',()=>{downloadFailures.clear();renderDownloadFailure();});
$('download-failure-details').addEventListener('click',()=>{
 const id=visibleFailure?.id;
 if(!id)return;
 switchView('all',()=>{
  if(!state.items.some(job=>job.id===id))return;
  $('search').value='';query='';
  const filter=$('file-type-filter');filter.value='all';syncCustomSelect(filter);
  selectRow(id,{openDetails:true});renderList();
  const row=[...$('download-list').children].find(item=>item.dataset.id===id);
  row?.scrollIntoView({block:'nearest'});
  row?.focus({preventScroll:true});
 });
});

const resumedLinks=new Map();
function watchResumedLinks(items){
 for(const [id,watch] of resumedLinks){
  const job=items.find(item=>item.id===id);
  if(!job||job.status==='completed'||(watch.started&&job.status==='paused')){resumedLinks.delete(id);continue}
  if(job.status==='queued'||job.status==='downloading')watch.started=true;
  if(job.status==='error'&&(watch.started||job.error!==watch.previousError)){
   resumedLinks.delete(id);
   if(!downloadFailures.has(id))report('Resume failed. Select the file to see the error.','error');
  }
 }
}
function historyErrorCard(){
 const box=el('div','v2-history-error');box.setAttribute('role','status');
 const button=el('button','secondary-btn','Retry');
 button.type='button';button.addEventListener('click',()=>void loadV2History());
 box.append(icon('alert'),el('span','','Could not load download history.'),button);return box;
}
function historyPlaceholder(list){
 const outer=el('div','v2-history-placeholder');
 const label=el('div','v2-history-note','Loading download history…');label.setAttribute('role','status');outer.append(label);
 const rows=el('div','v2-history-rows');rows.setAttribute('aria-hidden','true');
 const count=Math.max(2,Math.min(12,Math.ceil((list.clientHeight||464)/premiumRowHeight)));
 for(let i=0;i<count;i++){
  const row=el('div','v2-history-skeleton-row');
  for(const slot of ['identity','stats','progress','status','actions']){
   const group=el('span','v2-sk-slot v2-sk-'+slot);
   if(slot==='identity')group.append(el('i'),el('b'),el('small'));
   else if(slot==='progress'||slot==='stats')group.append(el('b'),el('small'));
   else group.append(el('b'));
   row.append(group);
  }
  rows.append(row);
 }
 outer.append(rows);return outer;
}
const historyBoot={phase:'idle',epoch:0,versionSeen:false,token:'',first:false,settingsReady:false};
const isV2=()=>document.documentElement.dataset.interfaceDesign==='v2';
const historyPending=()=>isV2()&&['waiting','paging'].includes(historyBoot.phase);
const historyTotalsUnknown=()=>isV2()&&['waiting','paging','error'].includes(historyBoot.phase);
function setHistoryPhase(next){
 historyBoot.phase=next;
 document.documentElement.dataset.historyState=next;
 const list=$('download-list');
 list?.setAttribute('aria-busy',String(historyPending()));
}
function historyMark(name){if(!performance.getEntriesByName(name).length)performance.mark(name);}
function closeHistoryToken(token){
 if(token&&api?.CloseHistory)Promise.resolve(api.CloseHistory(token)).catch(()=>{});
}
function syncStartupState(next, mode){
 state={...state,...next,items:Array.isArray(next.items)?next.items:state.items};
 if(next.version){
  $('app-version').textContent='v'+next.version;
  $('update-current').textContent='v'+next.version;
  if(!historyBoot.versionSeen){
   historyBoot.versionSeen=true;
   updateController?.startAuto(next.installedUpdateNotifications);
  }
 }
 if(!historyBoot.settingsReady&&next.settings){
  historyBoot.settingsReady=true;
  hydrateSettings();
  window.dispatchEvent(new Event('ywd:startup-settings'));
 }
 if(mode==='complete'||mode==='event'){
  watchDownloadFailures(state.items);
  watchResumedLinks(state.items);
 }
 window.syncNamedQueueState?.(state);
 refresh();
 if(!historyBoot.first){
  historyBoot.first=true;
  historyMark('ywd-history-first-window');
 }
}
function completeHistory(){
 setHistoryPhase('ready');
 historyMark('ywd-history-complete');
 historyMark('ywd-history-ready');
}
function applyHistoryEvent(next){
 if(!isV2()){
  state.items=next.items||[];watchDownloadFailures(state.items);watchResumedLinks(state.items);
  state.settings=next.settings||state.settings;
  window.syncNamedQueueState?.(next);refresh();return;
 }
 if(historyPending()||historyBoot.phase==='error'){
  ++historyBoot.epoch;
  const token=historyBoot.token;
  historyBoot.token='';
  completeHistory();
  closeHistoryToken(token);
 }
 syncStartupState(next,'event');
}
function deadline(work, timeout=18000){
 return new Promise((resolve,reject)=>{
  const timer=setTimeout(()=>reject(new Error('History request timed out.')),timeout);
  Promise.resolve(work).then(value=>{clearTimeout(timer);resolve(value)},error=>{clearTimeout(timer);reject(error)});
 });
}
function idleFrame(){
 return new Promise(resolve=>{
  // rAF is throttled when the window is minimized. Don't wait for paint there.
  if(document.hidden)return resolve();
  const fallback=setTimeout(resolve,35);
  requestAnimationFrame(()=>{clearTimeout(fallback);resolve()});
 });
}
async function loadV2History(){
 const preserveRows=historyBoot.phase==='error'&&state.items.length>0;
 const epoch=++historyBoot.epoch;
 setHistoryPhase('waiting');refresh();
 let token='';
 try{
  if(!api?.OpenHistory||!api?.HistoryPage){
   const next=await deadline(api.State());
   if(epoch!==historyBoot.epoch)return;
   completeHistory();syncStartupState(next,'complete');return;
  }
  const opening=api.OpenHistory();
  // A timed-out or superseded seed must not strand the server-side lease.
  Promise.resolve(opening).then(seed=>{
   if(epoch!==historyBoot.epoch&&(!historyPending()||historyBoot.token&&historyBoot.token!==seed?.token))closeHistoryToken(seed?.token);
  },()=>{});
  const seed=await deadline(opening);
  token=seed?.token||'';
  if(epoch!==historyBoot.epoch)return;
  historyBoot.token=token;
  const initial=Array.isArray(seed?.items)?seed.items:[];
  let offset=initial.length;
  const total=Number(seed?.total);
  if(!Number.isSafeInteger(total)||total<offset||(!token&&offset<total))throw new Error('Invalid history response.');
  if(offset>=total){completeHistory();syncStartupState(seed,'complete');return;}
  const ids=new Set(initial.map(item=>item.id));
  setHistoryPhase('paging');
  let staged=initial;
  syncStartupState(preserveRows?{...seed,items:state.items}:seed,'first');
  let limit=Math.max(32,Math.min(256,Math.ceil(($('download-list').clientHeight||640)/premiumRowHeight)*5));
  while(offset<total){
   await idleFrame();
   if(epoch!==historyBoot.epoch)return;
   const page=await deadline(api.HistoryPage(token,offset,limit));
   if(epoch!==historyBoot.epoch)return;
   const entries=page?.items;
   if(!Array.isArray(entries)||!entries.length||offset+entries.length>total)throw new Error('Incomplete history response.');
   offset+=entries.length;
   const unique=entries.filter(item=>{if(ids.has(item.id))return false;ids.add(item.id);return true});
   if(offset===total)completeHistory();
   const renderStart=performance.now();
   if(preserveRows)staged=staged.concat(unique);
   if(!preserveRows||offset===total)syncStartupState({items:preserveRows?staged:state.items.concat(unique)},offset===total?'complete':'page');
   const cost=performance.now()-renderStart;
   limit=cost>16?Math.max(32,Math.floor(limit/2)):Math.min(256,limit+32);
  }
 }catch(error){
  if(epoch!==historyBoot.epoch)return;
  ++historyBoot.epoch;
  setHistoryPhase('error');historyMark('ywd-history-error');
  refresh();
 }finally{
  if(historyBoot.token===token)historyBoot.token='';
  closeHistoryToken(token);
 }
}
async function startup(){
 enhanceSelects();bindClicks();updateWindowControls(false);
 if(preview){
  state.items=samples.map(i=>({...i}));
  const tag=el('div','preview-tag','UI PREVIEW · SAMPLE DOWNLOADS');
  tag.style.cssText='position:fixed;bottom:8px;right:9px;font-size:9px;color:#c6d5ee;background:#27394b;padding:5px 9px;border:1px solid #3a546a;border-radius:4px;pointer-events:none;z-index:10';
  document.body.append(tag);
 }else if(api&&window.runtime?.EventsOn){
  window.runtime.EventsOn('downloads:show-failed',()=>switchView('error',()=>{
   $('search').value='';query='';
   const filter=$('file-type-filter');filter.value='all';syncCustomSelect(filter);refresh();
   $('search').focus();
  }));
  window.runtime.EventsOn('downloads:changed',applyHistoryEvent);
 }
 if(api&&!preview&&isV2()){
  setHistoryPhase('waiting');
  hydrateSettings();showSettingsTab('general');switchView('all');
  historyMark('ywd-shell-usable');
  Promise.resolve(window.ywdAppearance?.syncNative(api)).catch(()=>{});
  void task('WindowIsMaximised').then(updateWindowControls);
  // Let the already bound shell paint while the native bridge opens history.
  void loadV2History();
  return true;
 }
 let initialized=true;
 if(api&&!preview){
  try{
   await window.ywdAppearance?.syncNative(api);
   syncStartupState(await api.State(),'complete');
  }catch(e){initialized=false;report('Could not initialize: '+(e.message||e))}
 }else if(!api)report('Open the desktop app for working downloads. This browser view is static.');
 refresh();hydrateSettings();showSettingsTab('general');switchView('all');
 historyMark('ywd-shell-usable');historyMark('ywd-history-complete');historyMark('ywd-history-ready');
 if(api&&!preview)updateWindowControls(await task('WindowIsMaximised'));
 return initialized;
}
const props=$('download-properties');
const propFields=[$('properties-url'),$('properties-folder'),$('properties-name')];
const propRestart=$('properties-restart'), propSave=$('properties-save'), propPause=$('properties-pause');
let propID='', propInitial=[], propBusy=false, propNeedsRestart=false, propNativeKey='', propConfigured=0, propQueueName='';
const propWindows=$('properties-windows'), propCopyPath=$('properties-copy-path'), propCopyLink=$('properties-copy-link'), propCopyName=$('properties-copy-name');
const propJob=()=>state.items.find(i=>i.id===propID);
function propertyEditPlan(item){
 const [url,folder,fileName]=propFields.map(f=>f.value.trim());
 const urlChanged=url!==propInitial[0],folderChanged=folder!==propInitial[1];
 const fileChanged=fileName!==propInitial[2];
 const hasPartial=!!(item?.downloaded>0||propNeedsRestart||item?.mirrorUrl);
 let otherServer=false;
 try{otherServer=new URL(url).origin!==new URL(item.url).origin}catch{}
 const keepPartial=hasPartial&&urlChanged&&!folderChanged;
 const restore=keepPartial&&!!item?.mirrorUrl&&url===item.url;
 const resume=!!api?.Resume&&!!item&&['paused','error'].includes(item.status)&&!item.queueHeld&&
   urlChanged&&!folderChanged&&!fileChanged&&!restore;
 return {keepPartial,resume,otherServer,blocked:keepPartial&&otherServer&&!item?.sha256,
         restore,restart:hasPartial&&folderChanged};
}
function propertiesUpdate(){
 if(!props.open)return;
 const item=propJob();
 const editable=!!api?.EditDownload&&!!item&&['held','paused','error'].includes(item.status);
 const plan=propertyEditPlan(item);
 const restart=editable&&plan.restart;
 const keep=editable&&plan.keepPartial;
 $('properties-status').textContent=item?(item.deferredMedia&&item.error?.startsWith('Needs review')?'Needs review':item.queueHeld?(item.queueId?'Waiting to start':'Ready to start'):(statuses[item.status]||item.status)):'Download no longer exists';
 const lastError=$('properties-last-error');
 lastError.hidden=!item?.error;
 const rawError=$('properties-error-text');
 if(rawError.textContent!==(item?.error||''))rawError.textContent=item?.error||'';
 propCopyPath.hidden=!item?.target;
 propCopyName.hidden=!item?.fileName;
 const technical=$('properties-technical');
 technical.hidden=!(item?.target||item?.sha256);
 for(const [key,value] of [['path',item?.target],['checksum',item?.sha256]]){
  const node=$('properties-technical-'+key);
  node.parentElement.hidden=!value;
  if(node.textContent!==(value||''))node.textContent=value||'';
 }
 propCopyLink.hidden=!(item?.mirrorUrl||item?.url);
 const availability=JSON.stringify([item?.id,item?.status,item?.target]);
 if(availability!==propNativeKey){
  propNativeKey=availability;
  enableCompletedFileActions({windows:api?.ShowWindowsProperties?propWindows:null},item,()=>props.open&&availability===propNativeKey);
 }
 const summary=$('properties-transfer');
 const added=item?.createdAt?new Date(item.createdAt):null;
 const configured=propertiesCompanion?propConfigured:state.settings?.segments;
 const extension=item?.fileName?.match(/[^\s./\\]([.][a-z0-9]{1,12})$/i)?.[1]?.toUpperCase()||'';
 const queueName=item?.queueId?(propertiesCompanion?propQueueName:state.queues?.find(q=>q.id===item.queueId)?.name)||'':'';
 const facts=item?[
  ['File type',extension||'Unknown type',!!extension],
  ['Queue',queueName||'—',true],
  ...(added&&!isNaN(added)?[['Date added',added.toLocaleString(document.documentElement.lang||undefined)]]:[])
 ]:[];
 const transfer=item?[
  ['Downloaded',formatSize(item.downloaded)+' / '+formatSize(item.total)],
  ...(item.total!=null?[['Remaining',formatSize(Math.max(0,item.total-(item.downloaded||0)))]]:[]),
  ...(item.status==='downloading'?[['Live speed',formatSpeed(item.speed)],['Time remaining',formatETA(item)]]:[])
 ]:[];
 const diagnostics=item?[
  ...(Number.isInteger(configured)&&configured>0?[['Configured default connections',String(configured)]]:[]),
  ...(item.singleConnection?[['Transfer mode','Single stream']]:item.parts?.length?[['Planned ranges',String(item.parts.length)]]:[]),
  ['Integrity check',item.verified?'SHA-256 verified':item.sha256?'SHA-256 supplied':'—']
 ]:[];
 const info=$('properties-facts'), advanced=$('properties-diagnostics');
 if(info&&advanced){
  renderPropertyValues(summary,transfer);
  renderPropertyValues(info,facts);
  renderPropertyValues(advanced,diagnostics);
  technical.hidden=!(item?.target||item?.sha256||diagnostics.length);
  const progress=$('properties-progress'), total=Number(item?.total);
  progress.hidden=!(total>0&&Number.isFinite(total)&&item.downloaded>=0);
  if(!progress.hidden){
   const value=Math.min(1,item.downloaded/total);
   if(progress.value!==value)progress.value=value;
  }
 }else renderPropertyValues(summary,[...facts,...transfer,...diagnostics]);
 function renderPropertyValues(list, values){
  const summaryShape=JSON.stringify(values.map(([label])=>label));
  if(list.dataset.shape!==summaryShape){
   list.dataset.shape=summaryShape;list.hidden=!values.length;
   list.replaceChildren(...values.map(([label])=>{
    const term=el('dt','',label), data=el('dd');
    const wrapper=el('div');wrapper.append(term,data);return wrapper;
   }));
  }
  values.forEach(([label,value,literalValue],index)=>{
   const data=list.children[index].lastElementChild;
   const literal=/^[\d—]/u.test(value);
   if(literal)data.dir='ltr';else data.removeAttribute('dir');
   if(label==='Queue'&&queueName)data.dir='auto';
   else if(literalValue)data.dir='ltr';
   data.toggleAttribute('data-no-translate',literal||!!literalValue);
   if(label==='Queue'&&queueName)data.title=queueName;
   else data.removeAttribute('title');
   if(data.textContent!==value)data.textContent=value;
  });
 }
 let help=editable?'Changing only the name keeps saved data. Paused downloads resume only when you choose to.':item?.status==='completed'?'Completed downloads are read-only.':'Pause this download before editing.';
 if(editable&&item?.mirrorUrl)help='A replacement server is selected. Resume checks the finished file against the original SHA-256. Paste the original URL again to switch back.';
 if(keep){
  const next=plan.resume?' If the check passes, the new link resumes. Otherwise the app tries the original link once.':item?.queueHeld?' The file stays in its queue until the queue runs.':' The file stays paused.';
  if(plan.blocked)help='A link from another server needs the trusted SHA-256 saved with the original download. Your partial file is unchanged.';
  else if(plan.restore)help='This removes the replacement link without changing the saved bytes.';
  else if(plan.otherServer)help='The app checks the new server first and verifies the whole file against the original SHA-256 before saving it.'+next;
  else help='Use a refreshed link for the same file. If it can’t be verified, your saved progress stays unchanged.'+next;
 }
 $('properties-help').textContent=help;
 propSave.querySelector('span').textContent=propBusy?(keep?'Verifying link…':'Saving…'):
  plan.restore?'Use original link':keep?(plan.resume?'Verify and resume':'Verify and save link'):plan.resume?'Save link and download':'Save changes';
 for(const [index,field] of propFields.entries())field.readOnly=!editable||propBusy||(index>0&&!!item?.mirrorUrl);
 $('properties-browse').disabled=!editable||propBusy||!!item?.mirrorUrl||!api?.ChooseDirectory;
 propPause.hidden=!item||!['queued','downloading'].includes(item.status)||item.queueHeld||!api?.Pause;
 propPause.disabled=propBusy;
 $('properties-restart-row').hidden=!restart;
 if(!restart)propRestart.checked=false;
 propSave.hidden=!editable;
 propSave.disabled=propBusy||(editable&&plan.blocked)||(restart&&!propRestart.checked)||!propFields.some((f,i)=>f.value.trim()!==propInitial[i]);
}
let propertiesOpening=false;
async function openPropertiesSurface(id, url=''){
 if(propertiesOpening||props.open)return;
 closeDetails();renderSelected();
 const anchor=[...$('download-list').children].find(r=>r.dataset.id===id);
 anchor?.focus({preventScroll:true});
 propertiesOpening=true;
 try{
  if(api?.OpenPropertiesWindow && !propertiesCompanion){
   try{
    if(await api.OpenPropertiesWindow(id,url,document.documentElement.dataset.theme||'classic',document.documentElement.lang||'en'))return;
   }catch(_){}
  }
  openDownloadProperties(id,url);
 }finally{propertiesOpening=false}
}
// Keep Original markup/scroll behavior intact; only the V2 form separates
// the editable body from the draggable title and the action footer.
function prepareV2Properties() {
 const root=document.documentElement;
 if(root.dataset.interfaceDesign!=='v2'&&root.dataset.propertiesDesign!=='v2')return;
 const form=$('properties-form');
 if(form.querySelector('.properties-body'))return;
 const head=form.querySelector('.dialog-head'), footer=form.querySelector('.properties-footer');
 const body=el('div','properties-body'), fields=el('section','properties-fields');
 const summary=el('section','properties-summary');
 const info=el('section','properties-facts');
 const facts=el('dl','properties-transfer');facts.id='properties-facts';
 info.append(el('h3','','File information'),facts);
 const progress=document.createElement('progress');progress.id='properties-progress';
 progress.max=1;progress.hidden=true;progress.setAttribute('aria-hidden','true');
 summary.append(el('h3','','Transfer'),progress,$('properties-transfer'));
 const identity=form.querySelector('.properties-identity');
 body.append(identity,summary,info);
 fields.append(el('h3','','Location and source'));
 const advanced=$('properties-technical');
 advanced.querySelector('summary').textContent='Advanced';
 const diagnostics=el('dl','properties-transfer');diagnostics.id='properties-diagnostics';
 advanced.children[0].after(diagnostics);
 const bindCopy=(field,button)=>{
  const label=button.textContent;
  button.replaceChildren(icon('clipboard'),el('span','properties-copy-label',label));
  button.title=label;
  const control=el('div','properties-field-action');
  const fieldLabel=field.closest('label');
  fieldLabel.before(control);control.append(fieldLabel,button);
 };
 bindCopy($('properties-url'),propCopyLink);
 bindCopy($('properties-folder'),propCopyPath);
 bindCopy($('properties-name'),propCopyName);
 propWindows.prepend(icon('windows'));
 for(const node of [...form.children])if(node!==head&&node!==footer)fields.append(node);
 body.append(fields);head.after(body);
}
function openDownloadProperties(id,replacementURL){
 if(document.querySelector('dialog[open]:not(.v2-queues-page)'))return;
 const item=state.items.find(i=>i.id===id);
 if(!item)return;
 prepareV2Properties();
 propID=id;propNeedsRestart=false;propNativeKey='';propWindows.hidden=true;
 $('properties-technical').open=false;
 const identity=$('properties-identity-name'), source=$('properties-identity-source'), glyph=$('properties-file-icon');
 identity.textContent=item.fileName||'—';identity.title=item.fileName||'';
 try{source.textContent=new URL(item.mirrorUrl||item.url).hostname}catch(_){source.textContent=''}
 if(window.ywdFileIcons?.render)window.ywdFileIcons.render(glyph,item.fileName,fileType(item.fileName));
 else{glyph.replaceChildren(icon('file'))}

 propInitial=[item.mirrorUrl||item.url||'',item.directory||'',item.fileName||''];
 propFields.forEach((f,i)=>{f.value=propInitial[i]});
 if(replacementURL&&['paused','queued','error'].includes(item.status)&&!item.queueHeld)propFields[0].value=replacementURL;
 propRestart.checked=false;
 propFields[0].removeAttribute('aria-invalid');
 $('properties-feedback').textContent='';
 props.show();propertiesUpdate();(propFields[0].readOnly?$('properties-cancel'):propFields[0]).focus();
}
const closePropertyView=()=>{props.close();if(propertiesCompanion)propertiesCompanion.close()};
const propsClose=()=>{
 if(propBusy)return;
 if(propFields.some((field,i)=>field.value.trim()!==propInitial[i])){
  const fa=document.documentElement.lang==='fa';
  const prompt=el('dialog','queue-dialog property-discard'),box=el('div','dialog-content');
  const heading=fa?'تغییرات ذخیره‌نشده کنار گذاشته شود؟':'Discard unsaved download changes?';
  prompt.setAttribute('aria-label',heading);
  const actions=el('div','dialog-buttons');
  const keep=el('button','secondary-btn',fa?'ادامهٔ ویرایش':'Continue editing');
  const discard=el('button','primary-btn',fa?'حذف تغییرات':'Discard changes');
  keep.onclick=()=>prompt.close();discard.onclick=()=>{prompt.close();closePropertyView()};
  actions.append(keep,discard);box.append(el('strong','',heading),actions);
  prompt.append(box);props.append(prompt);prompt.onclose=()=>prompt.remove();prompt.showModal();keep.focus();return;
 }
 closePropertyView();
};
props.addEventListener('keydown',e=>{if(e.key==='Escape'&&!e.target.closest('.property-discard')){e.preventDefault();e.stopPropagation();propsClose()}});
 $('properties-close').onclick=propsClose;
 $('properties-cancel').onclick=propsClose;
 propCopyPath.onclick=()=>void copyPropertyValue(propJob()?.target);
 propCopyName.onclick=()=>void copyPropertyValue(propJob()?.fileName);
 propCopyLink.onclick=()=>void copyPropertyValue(propJob()?.mirrorUrl||propJob()?.url);
 propWindows.onclick=()=>void propsRun(async()=>{await api.ShowWindowsProperties(propID)});
 props.addEventListener('cancel',e=>{if(propBusy)e.preventDefault()});
 props.addEventListener('close',()=>[...$('download-list').children].find(r=>r.dataset.id===propID)?.focus({preventScroll:true}));
 $('properties-form').addEventListener('input',()=>{
  propFields[0].removeAttribute('aria-invalid');
  $('properties-feedback').textContent='';
  propertiesUpdate();
 });
 async function propsRun(fn){
  if(propBusy)return;
  propBusy=true;$('properties-feedback').textContent='';propertiesUpdate();
  try{await fn()}catch(err){
   const msg=err?.message||String(err);
   if(msg.includes('confirm the restart'))propNeedsRestart=true;
   $('properties-feedback').textContent=msg;
  }finally{propBusy=false;propertiesUpdate()}
 }
 async function propsRefresh(){
  const next=await api.State();
  state.items=next.items||[];if(propertiesCompanion){propConfigured=next.configuredConnections||0;propQueueName=next.queueName||'';}if(document.documentElement.dataset.interfaceDesign==='v2'&&Array.isArray(next.queues))state.queues=next.queues;window.syncNamedQueueState?.(next);refresh();
 }
 propPause.onclick=()=>propsRun(async()=>{await api.Pause(propID);await propsRefresh();});
 $('properties-browse').onclick=()=>propsRun(async()=>{const folder=await api.ChooseDirectory();if(folder)propFields[1].value=folder;});
 $('properties-form').onsubmit=e=>{
  e.preventDefault();
  if(propSave.disabled||propSave.hidden)return;
  void propsRun(async()=>{
   const [url,directory,fileName]=propFields.map(f=>f.value.trim());
   const plan=propertyEditPlan(propJob());
   const edit={url,directory,fileName,restart:propRestart.checked};
   if(plan.keepPartial)edit.keepPartial=true;
   const previous=propJob();
   let id;
   try{id=await api.EditDownload(propID,edit)}
   catch(error){
    if(plan.keepPartial)propFields[0].setAttribute('aria-invalid','true');
    if(plan.keepPartial&&plan.resume&&previous&&typeof api.ResumeOriginalLink==='function'){
     const reason=error?.message||String(error);
     resumedLinks.set(propID,{started:false,previousError:previous.error||''});
     try{await api.ResumeOriginalLink(propID,previous.url,previous.mirrorUrl||'')}
     catch(fallbackError){
      resumedLinks.delete(propID);
      throw new Error(reason+' · The original link could not be restarted: '+(fallbackError?.message||String(fallbackError)));
     }
     $('properties-feedback').textContent=reason+' · Trying the original link.';
     try{await propsRefresh()}catch(_){}
     return;
    }
    throw error;
   }
   const wasSelected=selectedIds.delete(propID);
   if(wasSelected)selectedIds.add(id);if(singleCurrent===propID)singleCurrent=id;
   if(selected===propID)selected=id;
   if(selectionAnchor===propID)selectionAnchor=id;
   if(plan.resume){
    propID=id;
    propInitial=[url,directory,fileName];
    resumedLinks.set(id,{started:false,previousError:propJob()?.error||''});
    try{await api.Resume(id)}
    catch(error){
     resumedLinks.delete(id);
     try{await propsRefresh()}catch(_){}
     throw new Error('Link saved, but the download did not start: '+(error?.message||String(error)));
    }
   }
   closePropertyView();
   if(propertiesCompanion)return;
   try{await propsRefresh()}catch(_){}
   report(plan.resume?(plan.keepPartial?'Resume requested. Saved data kept.':'Download requested.'):
    plan.restore?'Original link restored.':plan.keepPartial?'Link verified and saved.':'Download properties saved.');
  });
 };
async function startupPropertiesWindow(){
 try {
  const {id,url}=await propertiesCompanion.startup();
  const next=await api.State();
  propConfigured=next.configuredConnections||0;
  propQueueName=next.queueName||'';
  state.items=next.items||[];
  if(!state.items.length){propertiesCompanion.close();return}
  openDownloadProperties(id,url);
  let reading=false;
  setInterval(async()=>{
   if(reading||propBusy||!props.open)return;
   reading=true;
   try{const next=await api.State();state.items=next.items||[];propConfigured=next.configuredConnections||0;propQueueName=next.queueName||'';propertiesUpdate()}catch(_){}
   finally{reading=false}
  },650);
 } catch(_){propertiesCompanion.close()}
}
async function bootInterface(){
 if(!api?.InterfaceDesign)return startup();
 let choice='original';
 try {if(await api.InterfaceDesign()==='v2')choice='v2'}catch(_){}
 if(document.readyState==='loading')await new Promise(resolve=>document.addEventListener('DOMContentLoaded',resolve,{once:true}));
 const root=document.documentElement;
 const initialized = {design:choice,api};
 if(choice==='v2'){
  if(!window.ywdDesignV2Shell)return; // Native watchdog reopens Original.
  root.dataset.interfaceDesign='v2';
  const event=new Event('ywd:design-v2');
  window.dispatchEvent(event);
  if(!root.classList.contains('v2-shell-ready')||!window.ywdV2Downloads||!window.ywdDesignV2Queues||!document.querySelector('.v2-settings-nav'))return;
  window.ywdSetLanguage?.(root.lang);
 }
 window.dispatchEvent(new CustomEvent('ywd:interface-ready',{detail:initialized}));
 if(await startup()&&choice==='v2')await api.ConfirmInterfaceDesignReady?.();
}
new MutationObserver(()=>{
 if(propertiesCompanion||queueCompanion||!$('download-list'))return;
 renderCounts();window.ywdDesignV2UpdateShell?.();
 for(const node of $('download-list').querySelectorAll('.media-group-row')){
  const item=listRows.find(j=>j.id===node.dataset.id);
  if(item?.mediaGroup){node.querySelector('.media-group-meta').dir=['fa','ar'].includes(document.documentElement.lang)?'rtl':'ltr';patchMediaGroupRow(node,item);}
 }
}).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
window.ywdStartupReady=propertiesCompanion ? startupPropertiesWindow() : queueCompanion ? (enhanceSelects(),Promise.resolve()) : bootInterface();
