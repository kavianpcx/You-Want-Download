'use strict';
const $ = id => document.getElementById(id);
const params = new URLSearchParams(location.search);
const preview = params.has('preview');
const backend = window.go?.main?.App || null;
const statuses = { downloading:'Downloading', queued:'Queued', paused:'Paused', completed:'Completed', error:'Failed' };
let state = { items: [], settings:{ concurrency:3,segments:4,downloadDirectory:'C:\\Downloads',programsDirectory:'C:\\Downloads\\Installers',separatePrograms:false,networkMode:'system',interfaces:[],proxyUrl:'',retries:2,autoPaste:true,speedLimitKiB:0 }, version:'0.4.1' };
let view = 'all', query = '', selected = null, pending = false;
let adapters = [], selectedAdapters = new Set(), settingsTab = 'general';
const samples = [
 {id:'demo-1',fileName:'Design-assets.zip',url:'https://example.com/design-assets.zip',status:'downloading',total:912680550,downloaded:593240200,speed:6453451,connections:8,routes:[{label:'Wi-Fi',bytes:380000},{label:'Ethernet',bytes:890000}],directory:'C:\\Downloads',target:'C:\\Downloads\\Design-assets.zip',parts:[{start:0,end:100}]},
 {id:'demo-2',fileName:'Project-backup.tar',url:'https://example.com/backup.tar',status:'paused',total:3589323450,downloaded:1150744369,speed:0,connections:4,directory:'C:\\Downloads',target:'C:\\Downloads\\Project-backup.tar',parts:[{start:0,end:100}]},
 {id:'demo-3',fileName:'App-setup.exe',url:'https://example.com/setup.exe',status:'completed',total:56258100,downloaded:56258100,speed:0,connections:4,directory:'C:\\Downloads',target:'C:\\Downloads\\App-setup.exe',parts:[]},
 {id:'demo-4',fileName:'Archive-2026.7z',url:'https://example.com/archive.7z',status:'queued',total:null,downloaded:0,speed:0,connections:16,directory:'C:\\Downloads',target:'C:\\Downloads\\Archive-2026.7z',parts:[]}
];
const mock = {
 State:async()=>state,
 Add:async x=>{const id='demo-'+Date.now();state.items.unshift({id,fileName:x.fileName || decodeURIComponent(new URL(x.url).pathname.split('/').at(-1)) || 'download',url:x.url,status:'queued',total:null,downloaded:0,speed:0,connections:x.connections||state.settings.segments,directory:x.directory||'Downloads',target:'Downloads',parts:[],sha256:x.sha256});refresh();return id},
 Pause:async id=>{state.items.find(i=>i.id===id).status='paused';refresh()},
 Resume:async id=>{state.items.find(i=>i.id===id).status='queued';refresh()},
 Remove:async id=>{state.items=state.items.filter(i=>i.id!==id);refresh()},
 UpdateSettings:async s=>{state.settings=s;refresh()},
 SetConnections:async(id,c)=>{state.items.find(i=>i.id===id).connections=c;refresh()},
 ChooseDirectory:async()=> 'C:\\Selected Downloads', Clipboard:async()=>'https://example.com/from-clipboard.zip', ShowFile:async()=>{},
 NetworkInterfaces:async()=>[{id:'Wi-Fi',label:'Wi-Fi · 192.168.1.100',address:'192.168.1.100',index:5},{id:'Ethernet',label:'Ethernet · 192.168.2.120',address:'192.168.2.120',index:10}],
 PauseAll:async()=>{state.items.filter(i=>['queued','downloading'].includes(i.status)).forEach(i=>i.status='paused');refresh()},
 ResumeAll:async()=>{state.items.filter(i=>i.status==='paused').forEach(i=>i.status='queued');refresh()},
 ClearCompleted:async()=>{state.items=state.items.filter(i=>i.status!=='completed');refresh()}, OpenDownloadDirectory:async()=>{},
 CheckUpdate:async()=>({status:'current',message:'Preview only. Update checks require the installed application.',version:'0.4.1'}),WindowMinimise:async()=>{},WindowToggleMaximise:async()=>{mock.maximized=!mock.maximized},WindowIsMaximised:async()=>!!mock.maximized,WindowClose:async()=>{},OpenReleases:async()=>{},OpenRepository:async()=>{}
};
const api = preview ? mock : backend;
const customSelects = new Map();
let selectCounter = 0;
function updateWindowControls(maximized) {
 const button=document.querySelector('[data-window="maximize"]');
 if(!button)return;
 button.setAttribute('aria-label',maximized?'Restore':'Maximize');
 button.title=maximized?'Restore':'Maximize';
 button.querySelector('use').setAttribute('href',maximized?'#i-window-restore':'#i-window-maximize');
}
function closeSelect(control,restoreFocus=false) {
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
function selectOption(select, option, emit=true) {
 select.value=option.dataset.value;
 const control=customSelects.get(select);
 control.querySelector('.select-value').textContent=option.textContent;
 // The open listbox is portaled to the dialog or body, not kept under the control.
 for(const item of control._selectPopup.querySelectorAll('[role="option"]')){
   item.setAttribute('aria-selected',String(item===option));
 }
 if(emit){
   select.dispatchEvent(new Event('input',{bubbles:true}));
   select.dispatchEvent(new Event('change',{bubbles:true}));
 }
 closeSelect(control,true);
}
function syncCustomSelect(select) {
 const control=customSelects.get(select);
 if(!control)return;
 const options=[...control._selectPopup.querySelectorAll('[role="option"]')];
 const selected=options.find(option=>option.dataset.value===select.value)||options[0];
 control.querySelector('.select-value').textContent=selected?.textContent||'';
 for(const option of options)option.setAttribute('aria-selected',String(option===selected));
 const trigger=control.querySelector('.select-trigger');
 trigger.disabled=select.disabled;
}
function enhanceSelects() {
 for(const select of document.querySelectorAll('select:not([data-native-select])')){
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
   select.hidden=true;
   const options=[...select.options].map(option=>{
     const item=document.createElement('div');
     item.className='select-option';
     item.setAttribute('role','option');
     item.dataset.value=option.value;
     item.textContent=option.textContent;
     item.id=popup.id+'-option-'+popup.children.length;
     item.addEventListener('pointerdown',event=>event.preventDefault());
     item.addEventListener('click',event=>{event.preventDefault();event.stopPropagation();selectOption(select,item)});
     popup.append(item);
     return item;
   });
   customSelects.set(select,control);
   select.addEventListener('change',()=>syncCustomSelect(select));
   syncCustomSelect(select);
   const activate=option=>{
     trigger.setAttribute('aria-activedescendant',option.id);
     for(const item of options)item.classList.toggle('is-active',item===option);
     option.scrollIntoView({block:'nearest'});
   };
   const moveActive=delta=>{
     let index=options.findIndex(option=>option.id===trigger.getAttribute('aria-activedescendant'));
     index=Math.max(0,Math.min(options.length-1,index+delta));
     activate(options[index]);
   };
   const open=()=>{
     for(const other of customSelects.values())if(other!==control&&other.classList.contains('is-open'))closeSelect(other);
     const rect=trigger.getBoundingClientRect();
     const host=control.closest('dialog')||document.body;
     const bounds=host===document.body?{top:0,bottom:innerHeight,left:0,right:innerWidth}:host.getBoundingClientRect();
     const maxHeight=Math.min(230,innerHeight*.45,bounds.bottom-bounds.top-12);
     const desiredHeight=Math.min(options.length*35+10,maxHeight);
     const spaceAbove=rect.top-bounds.top-6;
     const spaceBelow=bounds.bottom-rect.bottom-6;
     const opensUp=spaceBelow<desiredHeight&&spaceAbove>spaceBelow;
     const available=opensUp?spaceAbove:spaceBelow;
     const popupHeight=Math.min(desiredHeight,available);
     popup.hidden=false;
     popup.classList.toggle('opens-up',opensUp);
     popup.style.position='fixed';
     popup.style.left=Math.max(bounds.left+6,Math.min(rect.left,bounds.right-rect.width-6))+'px';
     popup.style.width=rect.width+'px';
     popup.style.maxHeight=Math.max(60,popupHeight)+'px';
     popup.style.top=(opensUp?rect.top-popupHeight-5:rect.bottom+5)+'px';
     host.append(popup);
     control.classList.add('is-open');
     trigger.setAttribute('aria-expanded','true');
     const selected=options.find(option=>option.dataset.value===select.value)||options[0];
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
         const option=event.key==='Home'?options[0]:options.at(-1);
         activate(option);
       }
     }else if(event.key==='Enter'||event.key===' '){
       event.preventDefault();
       if(!control.classList.contains('is-open'))open();
       else{
         const option=options.find(item=>item.id===trigger.getAttribute('aria-activedescendant'));
         if(option)selectOption(select,option);
       }
     }else if(event.key==='Escape'&&control.classList.contains('is-open')){
       event.preventDefault();
       event.stopPropagation();
       closeSelect(control);
     }else if(event.key.length===1&&!event.ctrlKey&&!event.metaKey&&!event.altKey){
       event.preventDefault();
       if(!control.classList.contains('is-open'))open();
       const start=options.findIndex(option=>option.id===trigger.getAttribute('aria-activedescendant'));
       for(let offset=1;offset<=options.length;offset++){
         const index=(start+offset)%options.length;
         if(options[index].textContent.toLowerCase().startsWith(event.key.toLowerCase())){
           activate(options[index]);
           break;
         }
       }
     }
   });
   popup.addEventListener('keydown',event=>{
     if(event.key==='ArrowDown'||event.key==='ArrowUp'){
       event.preventDefault();moveActive(event.key==='ArrowDown'?1:-1);
     }else if(event.key==='Home'||event.key==='End'){
       event.preventDefault();
       const option=event.key==='Home'?options[0]:options.at(-1);
       trigger.setAttribute('aria-activedescendant',option.id);
       option.scrollIntoView({block:'nearest'});
     }else if(event.key==='Enter'||event.key===' '){
       event.preventDefault();
       const option=options.find(item=>item.id===trigger.getAttribute('aria-activedescendant'));
       if(option)selectOption(select,option);
     }else if(event.key==='Escape'){
       event.preventDefault();event.stopPropagation();closeSelect(control,true);
     }else if(event.key.length===1){
       const start=options.findIndex(item=>item.id===trigger.getAttribute('aria-activedescendant'));
       for(let offset=1;offset<=options.length;offset++){
         const index=(start+offset)%options.length;
         if(options[index].textContent.toLowerCase().startsWith(event.key.toLowerCase())){
           trigger.setAttribute('aria-activedescendant',options[index].id);
           options[index].scrollIntoView({block:'nearest'});
           break;
         }
       }
     }
   });
 }
 document.addEventListener('pointerdown',event=>{
   for(const control of customSelects.values()){
     if(control.classList.contains('is-open')&&!control.contains(event.target)&&!control._selectPopup.contains(event.target))closeSelect(control);
   }
 });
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
function report(msg){const div=$('toast');div.textContent=String(msg);div.hidden=false;clearTimeout(report.timer);report.timer=setTimeout(()=>div.hidden=true,4600)}
async function task(method,...args){if(!api||!api[method]){report('This action is available in the installed Windows app.');return undefined};try{const result=await api[method](...args);return result===undefined?null:result}catch(e){report(e?.message||e);return undefined}}
function isQueued(i){return i.queueHeld||i.status==='queued'||i.status==='paused'}
function matches(i){const byView=view==='all'||(view==='queued'?isQueued(i):i.status===view);return byView&&(`${i.fileName} ${i.url}`.toLowerCase().includes(query))}
function count(s){return state.items.filter(i=>s==='all'||(s==='queued'?isQueued(i):i.status===s)).length}
function switchView(next){const previous=view;view=next;document.querySelectorAll('.nav-btn[data-view]').forEach(b=>b.classList.toggle('selected',b.dataset.view===view));const labels={all:'All downloads',downloading:'Downloading',queued:'Queue',completed:'Completed',error:'Failed',settings:'Settings',updates:'Updates'};$('page-title').textContent=labels[view]||'Downloads';for(const sec of ['downloads','settings','updates']){const pane=$(sec+'-screen');const active=sec==='downloads'?!['settings','updates'].includes(view):sec===view;pane.hidden=!active;pane.classList.toggle('active-screen',active)}$('search').closest('label').hidden=['settings','updates'].includes(view);if(view==='settings'&&previous!=='settings'){hydrateSettings();loadAdapters()}renderList()}
function renderCounts(){for(const s of ['all','downloading','queued','completed','error'])$('cnt-'+s).textContent=count(s);$('global-speed').textContent='↓ '+formatSpeed(state.items.reduce((n,i)=>n+(i.status==='downloading'?(i.speed||0):0),0));$('summary').textContent=`${state.items.length} download${state.items.length===1?'':'s'} · ${count('downloading')} active · ${count('queued')} queued`}
function row(i){const r=el('div','download-row');r.dataset.id=i.id;r.setAttribute('role','option');r.tabIndex=0;r.setAttribute('aria-selected',String(i.id===selected));if(i.id===selected)r.classList.add('active');r.title=i.url;
 const file=el('div','file-cell'),fileIcon=el('div','file-icon'),fileText=el('div','file-text');fileIcon.append(icon('file'));const name=el('strong','',i.fileName);const host=el('small','');try{host.textContent=new URL(i.url).hostname}catch{host.textContent=i.url}fileText.append(name,host);file.append(fileIcon,fileText);
 const size=el('div','size-cell',formatSize(i.total));const progress=el('div','progress-wrapper'),track=el('div','bar-track'),fill=el('div','bar-fill');fill.style.width=percent(i)+'%';track.append(fill);const detail=el('div','progress-description');detail.append(el('span','',percent(i)+'%'),el('span','',formatSize(i.downloaded||0)));progress.append(track,detail);
 const status=el('div','');const pill=el('span','status-chip '+i.status,i.queueHeld?'Held':(statuses[i.status]||i.status));if(i.error)pill.title=i.error;status.append(pill);
 const speed=el('div','speed-cell',i.status==='downloading'?formatSpeed(i.speed):'—');const connections=el('div','connection-cell',`${i.connections||state.settings.segments} ×`);
 r.append(file,size,progress,status,speed,connections);r.addEventListener('click',()=>{selected=i.id;refresh()});r.addEventListener('dblclick',()=>{if(i.status==='completed')task('ShowFile',i.id)});r.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();selected=i.id;refresh()} });return r}
function renderList(){renderCounts();const list=$('download-list');list.replaceChildren();const show=state.items.filter(matches);if(show.length===0){const empty=el('div','empty');empty.append(icon('download'),el('strong','',state.items.length?'No matching downloads':'No downloads yet'),el('span','',state.items.length?'Try a different filter or search.':'Paste a link to get started.'));const btn=el('button','secondary-btn','Add download');btn.addEventListener('click',openAdd);empty.append(btn);list.append(empty)}else{show.forEach(i=>list.append(row(i)))}renderSelected()}
function renderSelected(){const i=state.items.find(t=>t.id===selected),visible=i&&matches(i);$('details').hidden=!visible;$('action-resume').disabled=!i||i.queueHeld||!['paused','error','queued'].includes(i.status);$('action-pause').disabled=!i||i.queueHeld||!['queued','downloading'].includes(i.status);$('action-remove').disabled=!i;$('action-folder').disabled=!i||i.status!=='completed';if(!visible)return;
 $('details-title').textContent=i.fileName;$('detail-name').textContent=i.fileName;$('detail-size').textContent=`${formatSize(i.downloaded)} / ${formatSize(i.total)}`;$('detail-path').textContent=i.directory||'—';$('detail-path').title=i.directory||'';$('detail-url').textContent=i.url;$('detail-url').title=i.url;
 $('detail-eta').textContent=formatETA(i);
 $('detail-checksum').textContent=i.verified?'SHA-256 verified':i.sha256?'SHA-256 supplied':'—';
 $('detail-error-row').hidden=!i.error;$('detail-error').textContent=i.error||'';
 const routes=(i.routes||[]).filter(route=>route.bytes>0);
 $('detail-routes-row').hidden=!routes.length;
 $('detail-routes').replaceChildren(...routes.map(route=>el('li','',route.label+' · '+formatSize(route.bytes))));
 const select=$('detail-connections');select.value=String(i.connections||state.settings.segments);const canEdit=!['downloading','completed'].includes(i.status)&&!(i.parts?.length>0)&&!(i.downloaded>0);select.disabled=!canEdit;syncCustomSelect(select);$('save-connections').disabled=!canEdit;$('detail-info').textContent=canEdit?'Choose 1–16 connections. The server must support byte ranges to use more than one.':'Connections are locked after a transfer begins. To change them, add the URL again with a new setting.';
}
function refresh(){renderList()}
function hydrateSettings(){
 const s=state.settings;
 $('settings-concurrency').value=String(s.concurrency||3);
 $('settings-segments').value=String(s.segments||4);
 $('settings-retries').value=String(s.retries??2);
 $('settings-speed-limit').value=String(s.speedLimitKiB??0);
 selectedAdapters=new Set(s.interfaces||[]);
 $('settings-download-dir').value=s.downloadDirectory||'';
 $('settings-programs-dir').value=s.programsDirectory||'';
 $('settings-separate-programs').checked=!!s.separatePrograms;
 $('settings-autopaste').checked=s.autoPaste!==false;
 $('settings-network-mode').value=s.networkMode||'system';
 $('settings-proxy').value=s.proxyUrl||'';
 for(const select of customSelects.keys())syncCustomSelect(select);
 $('network-controls').hidden=$('settings-network-mode').value!=='combine';
 renderAdapters();
}
function showSettingsTab(tab){settingsTab=tab;document.querySelectorAll('[data-settings-tab]').forEach(b=>{b.classList.toggle('selected',b.dataset.settingsTab===tab);b.setAttribute('aria-selected',String(b.dataset.settingsTab===tab))});document.querySelectorAll('[data-setting-group]').forEach(g=>g.hidden=g.dataset.settingGroup!==tab)}
function renderAdapters(){
 const container=$('network-adapters');container.replaceChildren();
 if(!adapters.length)container.append(el('span','adapter-empty','No active IPv4 adapters detected.'));
 const visible=[...adapters,...[...selectedAdapters]
   .filter(id=>!adapters.some(adapter=>adapter.id===id))
   .map(id=>({id,label:id+' · unavailable'}))];
 for(const adapter of visible){
   const label=el('label','adapter-item'),input=el('input');
   input.type='checkbox';input.value=adapter.id;input.checked=selectedAdapters.has(adapter.id);
   input.addEventListener('change',()=>{
     if(input.checked&&selectedAdapters.size>=16){input.checked=false;report('Choose up to 16 adapters.');return}
     if(input.checked)selectedAdapters.add(adapter.id);
     else selectedAdapters.delete(adapter.id);
   });
   label.append(input,el('span','',adapter.label));container.append(label);
 }
}
async function loadAdapters(){const found=await task('NetworkInterfaces');if(Array.isArray(found)){adapters=found;renderAdapters()}}
function validLink(value){try{const u=new URL(value.trim());return ['http:','https:'].includes(u.protocol)&&!!u.hostname&&!u.username&&!u.password}catch{return false}}
async function openAdd(forceClipboard=false){
 const dialog=$('add-dialog');if(dialog.open){$('add-url').focus();return}
 $('add-form').reset();$('add-advanced').open=false;$('add-connections').value=String(state.settings.segments||4);
 $('add-defaults-hint').textContent=`Defaults: ${state.settings.segments||4} connections · ${state.settings.downloadDirectory||'Downloads folder'}`;
 dialog.showModal();$('add-url').focus();
 if(forceClipboard||state.settings.autoPaste!==false){const copied=await task('Clipboard');if(dialog.open&&$('add-url').value.trim()===''&&typeof copied==='string'&&validLink(copied)){$('add-url').value=copied.trim();$('add-url').select()}}
}
function closeDialog(){ $('add-dialog').close() }
function bindClicks(){
 document.querySelectorAll('[data-window]').forEach(button=>button.addEventListener('click',async()=>{
   const action=button.dataset.window;
   await task(action==='minimize'?'WindowMinimise':action==='maximize'?'WindowToggleMaximise':'WindowClose');
   if(action==='maximize')updateWindowControls(await task('WindowIsMaximised'));
 }));
 document.querySelector('.window-chrome').addEventListener('dblclick',async event=>{
   if(event.target.closest('.window-controls'))return;
   await task('WindowToggleMaximise');updateWindowControls(await task('WindowIsMaximised'));
 });
 document.querySelectorAll('[data-view]').forEach(b=>b.addEventListener('click',()=>switchView(b.dataset.view)));$('new-download').addEventListener('click',()=>openAdd());
 document.querySelectorAll('[data-settings-tab]').forEach(b=>b.addEventListener('click',()=>showSettingsTab(b.dataset.settingsTab)));
 $('settings-network-mode').addEventListener('change',e=>{$('network-controls').hidden=e.target.value!=='combine'});
 $('refresh-adapters').addEventListener('click',loadAdapters);
 $('choose-download-dir').addEventListener('click',async()=>{const folder=await task('ChooseDirectory');if(folder)$('settings-download-dir').value=folder});
 $('choose-programs-dir').addEventListener('click',async()=>{const folder=await task('ChooseDirectory');if(folder)$('settings-programs-dir').value=folder});
 const commands={add:()=>openAdd(),clipboard:()=>openAdd(true),folder:()=>task('OpenDownloadDirectory'),
 'pause-all':()=>task('PauseAll'),'resume-all':()=>task('ResumeAll'),'clear-completed':async()=>{if(confirm('Clear completed downloads from the list? Downloaded files will be kept.'))await task('ClearCompleted')},
 all:()=>switchView('all'),queued:()=>switchView('queued'),completed:()=>switchView('completed'),search:()=>{$('search').focus();$('search').select()},
 settings:()=>switchView('settings'),connection:()=>{switchView('settings');showSettingsTab('connection')},updates:()=>switchView('updates'),repository:()=>task('OpenRepository'),releases:()=>task('OpenReleases')};
 document.querySelectorAll('[data-command]').forEach(btn=>btn.addEventListener('click',()=>{document.querySelectorAll('.menu[open]').forEach(m=>m.open=false);commands[btn.dataset.command]?.()}));
 document.querySelectorAll('.menu').forEach(m=>m.addEventListener('toggle',()=>{if(m.open)document.querySelectorAll('.menu').forEach(other=>{if(other!==m)other.open=false})}));
 document.addEventListener('pointerdown',e=>{if(!e.target.closest('.app-menu'))document.querySelectorAll('.menu[open]').forEach(m=>m.open=false)});
 $('search').addEventListener('input',e=>{query=e.target.value.toLowerCase().trim();renderList()});$('add-dialog').addEventListener('click',e=>{if(e.target===$('add-dialog'))closeDialog()});document.querySelectorAll('[data-dismiss]').forEach(b=>b.addEventListener('click',closeDialog));
 $('add-form').addEventListener('submit',async e=>{e.preventDefault();if(pending)return;pending=true;const btn=$('add-form').querySelector('[type=submit]');btn.disabled=true;try{const url=$('add-url').value.trim();const when=$('add-schedule').value;const data={url,fileName:$('add-filename').value.trim(),directory:$('add-directory').value.trim(),connections:Number($('add-connections').value),scheduledAt:when?new Date(when).toISOString():'',sha256:$('add-checksum').value.trim()};const id=await task('Add',data);if(id!==undefined){closeDialog();$('add-form').reset();selected=id;switchView('all')}}finally{pending=false;btn.disabled=false}});
 $('browse-directory').addEventListener('click',async()=>{const directory=await task('ChooseDirectory');if(directory)$('add-directory').value=directory});
 $('action-resume').addEventListener('click',()=>selected&&task('Resume',selected).then(refresh));$('action-pause').addEventListener('click',()=>selected&&task('Pause',selected).then(refresh));$('action-folder').addEventListener('click',()=>selected&&task('ShowFile',selected));$('action-remove').addEventListener('click',async()=>{const i=state.items.find(i=>i.id===selected);if(i&&confirm(`Remove "${i.fileName}" from the list?\nDownloaded files will not be deleted.`)){await task('Remove',i.id);selected=null;refresh()}});
 $('close-details').addEventListener('click',()=>{selected=null;refresh()});$('save-connections').addEventListener('click',async()=>{if(!selected)return;const n=Number($('detail-connections').value);const result=await task('SetConnections',selected,n);if(result!==undefined||preview){if(preview)refresh();report('Connections updated')}});
 $('settings-form').addEventListener('submit',async e=>{e.preventDefault();const s={
 concurrency:Number($('settings-concurrency').value),segments:Number($('settings-segments').value),retries:Number($('settings-retries').value),speedLimitKiB:Number($('settings-speed-limit').value),
 downloadDirectory:$('settings-download-dir').value.trim(),programsDirectory:$('settings-programs-dir').value.trim(),separatePrograms:$('settings-separate-programs').checked,
 autoPaste:$('settings-autopaste').checked,networkMode:$('settings-network-mode').value,
 interfaces:[...selectedAdapters],proxyUrl:$('settings-proxy').value.trim()
 };const result=await task('UpdateSettings',s);if(result!==undefined){state.settings=s;report('Settings saved and applied to new downloads')}});
 let updateChoice=null, updateBusy=false;
 const updateState=$('update-status'), checkButton=$('check-update'), installButton=$('install-update');
 const updateControls=()=>{
  checkButton.disabled=updateBusy;
  installButton.hidden=!(updateChoice?.canInstall && updateChoice.status==='available');
  installButton.disabled=updateBusy || installButton.hidden;
 };
 checkButton.addEventListener('click',async()=>{
  if(updateBusy)return;
  updateBusy=true;updateChoice=null;updateControls();
  updateState.textContent='Checking for releases…';
  try{
   const info=await task('CheckUpdate');
   updateChoice=info||null;
   updateState.textContent=info?.message||'Could not check for updates. Try again.';
   $('update-current').textContent=info?.status==='available'?'v'+state.version+' · available '+info.version:'v'+state.version;
   if(info?.status==='available'&&!info.canInstall)updateState.textContent+=(info.message?' ':'')+'Use Open releases for this installation.';
  }finally{updateBusy=false;updateControls()}
 });
 installButton.addEventListener('click',async()=>{
  if(updateBusy||!updateChoice?.canInstall||updateChoice.status!=='available')return;
  updateBusy=true;updateControls();
  updateState.textContent='Downloading and verifying the update…';
  try{
   const info=await task('InstallUpdate');
   updateState.textContent=info?.message||'Could not prepare the update. Your current version was not changed.';
   if(info?.status==='ready'){
    updateChoice=null;
    updateState.textContent=info.message||'Update verified. Closing the app to install.';
    await task('WindowClose');
   }else if(info?.status==='expired'){updateChoice=null}
  }finally{updateBusy=false;updateControls()}
 });
 $('visit-release').addEventListener('click',()=>task('OpenReleases'));
 const dismissBrowserOffer=()=>{try{localStorage.setItem('browser-offer-seen','1')}catch{}$('browser-offer').hidden=true};
 try{if(api&&!preview&&!localStorage.getItem('browser-offer-seen'))$('browser-offer').hidden=false}catch{}
 $('browser-offer-setup').addEventListener('click',async()=>{dismissBrowserOffer();await task('OpenBrowserExtensionGuide')});
 $('browser-offer-dismiss').addEventListener('click',dismissBrowserOffer);
 $('browser-ext-setup').addEventListener('click',()=>task('OpenBrowserExtensionGuide'));
 document.addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='n'){e.preventDefault();if(!$('add-dialog').open)openAdd()};if((e.ctrlKey||e.metaKey)&&e.shiftKey&&e.key.toLowerCase()==='v'){e.preventDefault();openAdd(true)};if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='f'){e.preventDefault();switchView('all');$('search').focus()};if(e.key==='Escape'&&!document.querySelector('.queue-dialog[open]')){document.querySelectorAll('.menu[open]').forEach(m=>m.open=false);if(selected&&!$('add-dialog').open){selected=null;refresh()}}});
}
async function startup(){enhanceSelects();bindClicks();updateWindowControls(false);if(preview){state.items=samples.map(i=>({...i}));const tag=el('div','preview-tag','UI PREVIEW · SAMPLE DOWNLOADS');tag.style.cssText='position:fixed;bottom:8px;right:9px;font-size:9px;color:#c6d5ee;background:#27394b;padding:5px 9px;border:1px solid #3a546a;border-radius:4px;pointer-events:none;z-index:10';document.body.append(tag)}else if(api){try{const live=await api.State();state={...state,...live,items:live.items||[]};$('app-version').textContent='v'+live.version;$('update-current').textContent='v'+live.version}catch(e){report('Could not initialize: '+(e.message||e))}if(window.runtime?.EventsOn){window.runtime.EventsOn('downloads:changed',next=>{state.items=next.items||[];state.settings=next.settings||state.settings;window.syncNamedQueueState?.(next);refresh()})}}else{report('Open the desktop app for working downloads. This browser view is static.')}
 refresh();hydrateSettings();showSettingsTab('general');switchView('all');if(api&&!preview)updateWindowControls(await task('WindowIsMaximised'))}
startup();
