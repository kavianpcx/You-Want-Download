/* Original-only table preferences. Native controls, shared immutable job IDs,
   one geometry contract for mounted and virtual rows; no per-tick observer. */
(() => {
 'use strict';
 if(window.ywdOriginalColumns)return;
 const storageKey='ywd-original-columns-v1';
 const columns={name:{label:'Name',header:'.col-name',cell:'.file-cell',min:120,width:300},
  size:{label:'Size',header:'.col-size',cell:'.size-cell',min:55,width:82},
  progress:{label:'Progress',header:'.col-progress',cell:'.progress-wrapper',min:78,width:180},
  status:{label:'Status',header:'.col-status',cell:'.status-cell',min:72,width:112},
  speed:{label:'Speed',header:'.col-speed',cell:'.speed-cell',min:65,width:94},
  downloaded:{label:'Downloaded',header:'.col-downloaded',cell:'.column-downloaded',min:72,width:110,extra:true},
  eta:{label:'Time left',header:'.col-eta',cell:'.column-eta',min:64,width:96,extra:true},
  priority:{label:'Priority',header:'.col-priority',cell:'.column-priority',min:68,width:88,extra:true},
  queue:{label:'Queue',header:'.col-queue',cell:'.column-queue',min:72,width:132,extra:true},
  source:{label:'Source',header:'.col-source',cell:'.column-source',min:90,width:180,extra:true},
  created:{label:'Date added',header:'.col-created',cell:'.column-created',min:92,width:164,extra:true},
  completed:{label:'Date completed',header:'.col-completed',cell:'.column-completed',min:92,width:164,extra:true},
  actions:{label:'Actions',header:'.col-actions',cell:'.row-controls',min:66,width:66}};
 const keys=Object.keys(columns);const optional=keys.slice(1,-1);
 const extras=optional.filter(k=>columns[k].extra);
 const fresh=()=>({order:keys.slice(),hidden:extras.slice(),widths:Object.fromEntries(keys.map(k=>[k,columns[k].width])),customized:false});
 const bound=(key,value)=>Math.min(480,Math.max(columns[key].min,Math.round(Number(value)||columns[key].width)));
 function read(){
  try{
   const value=JSON.parse(localStorage.getItem(storageKey)||'null'),state=fresh();
   if(!value||!value.customized)return state;
   if(Array.isArray(value.order)&&value.order.every(k=>keys.includes(k))&&new Set(value.order).size===value.order.length&&value.order[0]==='name'&&value.order.at(-1)==='actions')state.order=['name',...value.order.slice(1,-1),...optional.filter(k=>!value.order.includes(k)),'actions'];
   state.hidden=optional.filter(k=>(Array.isArray(value.hidden)&&value.hidden.includes(k))||(columns[k].extra&&!value.order?.includes(k)));
   for(const k of optional)state.widths[k]=bound(k,value.widths?.[k]);
   state.customized=true;return state;
  }catch{return fresh()}
 }
 let prefs=read(),table,head,list,dialog,summary,opener,activeColumns=keys.slice(),handleByKey={},lastWidth=-1;
 function save(){try{localStorage.setItem(storageKey,JSON.stringify(prefs));}catch{/* preference is retained for this run */}}
 function normalize(row,selector){
  const cells=new Map(keys.map(k=>[k,row.querySelector(':scope > '+columns[k][selector])]));
  let anchor=null;
  for(const key of [...prefs.order].reverse()){
   const cell=cells.get(key);if(!cell)continue;
   const visible=prefs.customized?activeColumns.includes(key):!columns[key].extra;
   cell.toggleAttribute('data-next-column-hidden',!visible);
   if(prefs.customized&&visible)cell.setAttribute('aria-colindex',String(activeColumns.indexOf(key)+1));else cell.removeAttribute('aria-colindex');
   if(cell.nextElementSibling!==anchor)row.insertBefore(cell,anchor);
   anchor=cell;
  }
 }
 function valueFor(key,item){
  if(!item)return '—';
  const date=value=>{if(typeof value!=='string'||!Number.isFinite(Date.parse(value)))return '—';return new Intl.DateTimeFormat(document.documentElement.lang,{dateStyle:'short',timeStyle:'short'}).format(new Date(value))};
  if(key==='downloaded')return formatSize(Number.isFinite(item.downloaded)?item.downloaded:0);
  if(key==='eta')return formatETA(item);
  if(key==='priority')return {high:'High',normal:'Normal',low:'Low'}[item.priority||'normal']||'—';
  if(key==='queue')return state.queues?.find(q=>q.id===item.queueId)?.name||'—';
  if(key==='source'){try{return new URL(item.mirrorUrl||item.url).hostname}catch{return '—'}}
  if(key==='created')return date(item.createdAt);
  if(key==='completed')return item.status==='completed'?date(item.completedAt):'—';
  return '—';
 }
 function applyRow(row,item=null){
  if(!table||document.documentElement.dataset.interfaceDesign==='v2'||!prefs.customized)return;
  if(!item)item=state.items.find(x=>x.id===row.dataset.id);
  for(const key of extras){
   let cell=row.querySelector(':scope > '+columns[key].cell);
   if(!cell){cell=document.createElement('div');cell.className=columns[key].cell.slice(1)+' next-extra-column';cell.setAttribute('role','gridcell');row.append(cell)}
   if(!activeColumns.includes(key))continue;
   const value=valueFor(key,item);if(cell.textContent!==value)cell.textContent=value;
   if(cell.title!==value)cell.title=value;
  }
  normalize(row,'cell');
 }
 function compute(){
  if(!table||document.documentElement.dataset.interfaceDesign==='v2'||!prefs.customized)return;
  const contentWidth=head.clientWidth||table.clientWidth;
  let visible=prefs.order.filter(k=>!prefs.hidden.includes(k));
  const compact=contentWidth<=650;
  if(compact){visible=visible.filter(k=>k!=='speed'&&(k!=='progress'||!visible.includes('status')));}
  const available=count=>Math.max(0,contentWidth-24-9*(count-1)-10);
  // Keep the 180px usable filename region plus native icon/checkbox in a
  // compact window where feasible. Temporary omissions never edit prefs.
  const minTotal=()=>visible.reduce((sum,k)=>sum+(k==='name'&&compact?Math.min(236,Math.max(120,contentWidth-130)):columns[k].min),0);
  // Width-triggered hiding preserves the explicitly saved preference. Do not
  // squeeze an essential column until it is no longer actionable.
  for(const key of ['completed','created','source','queue','priority','eta','downloaded','speed','size','progress','status'])if(visible.includes(key)&&minTotal()>available(visible.length))visible=visible.filter(k=>k!==key);
  const free=Math.max(0,available(visible.length)-minTotal());
  const requested=visible.filter(k=>optional.includes(k));
  const growth=requested.reduce((sum,k)=>sum+prefs.widths[k]-columns[k].min,0);
  const compression=growth?Math.min(1,free/growth):1;
  // ResizeObserver chooses which optional columns fit before the next paint,
  // but a synchronous layout can occur first. Keep a second CSS width cap
  // proportional to the *current* grid content width, reserving actions,
  // column gaps and the filename region. This prevents a stale pixel template
  // from placing actions outside the window during continuous resizing.
  const reserved=9*(visible.length-1)+10+columns.actions.min;
  const proportionalSpace=Math.max(1,contentWidth-24-reserved);
  const template=visible.map(k=>{
   if(k==='name')return 'minmax(0,1fr)';
   if(k==='actions')return `${columns.actions.min}px`;
   const width=Math.round(columns[k].min+(prefs.widths[k]-columns[k].min)*compression);
   const ratio=(width/proportionalSpace).toFixed(8);
   return `minmax(0,min(${width}px,max(0px,calc((100% - ${reserved}px) * ${ratio}))))`;
  }).join(' ');
  activeColumns=visible;table.style.setProperty('--ywd-column-layout',template);table.dataset.nextCustomized='true';
  table.setAttribute('aria-colcount',String(visible.length));
  normalize(head,'header');
  for(const row of list.querySelectorAll('.download-row'))applyRow(row);
  for(const k of optional){const handle=handleByKey[k];if(handle)handle.setAttribute('aria-valuenow',String(prefs.widths[k]));}
  const omitted=prefs.order.filter(k=>!prefs.hidden.includes(k)&&!visible.includes(k));
  summary.textContent=omitted.length?'Some columns fit only in a wider window.':'';
  opener.title=summary.textContent||'Customize table columns';
  if(handleByKey.name)handleByKey.name.setAttribute('aria-valuenow',String(Math.round(head.querySelector('.col-name').getBoundingClientRect().width)));
 }
 function refresh(){
  if(!table)return;
  if(prefs.customized){compute();return}
  activeColumns=keys.slice();
  delete table.dataset.nextCustomized;table.style.removeProperty('--ywd-column-layout');table.removeAttribute('aria-colcount');
  normalize(head,'header');for(const row of list.querySelectorAll('.download-row'))normalize(row,'cell');summary.textContent='';opener.title='Customize table columns';
 }
 function beginCustomization(){
  if(prefs.customized)return;
  for(const key of optional){const cell=head.querySelector(columns[key].header);const width=cell?.getBoundingClientRect().width;if(width>0)prefs.widths[key]=bound(key,width);}
  prefs.customized=true;compute();
 }
 function resizeKey(key){return key==='name'?activeColumns.find(k=>optional.includes(k)):key;}
 function resize(key,delta,commit=true){
  beginCustomization();
  const target=resizeKey(key);if(!target)return;
  prefs.widths[target]=bound(target,prefs.widths[target]+delta*(key==='name'?-1:1));
  compute();if(commit)save();
 }
 function handle(key){
  const grip=document.createElement('span');grip.tabIndex=0;grip.className='next-column-grip';grip.setAttribute('role','separator');
  grip.setAttribute('aria-orientation','vertical');grip.setAttribute('aria-label','Resize '+columns[key].label+' column');grip.title='Resize '+columns[key].label+' column';
  grip.setAttribute('aria-valuemin',String(columns[key].min));grip.setAttribute('aria-valuemax','480');grip.setAttribute('aria-valuenow',String(prefs.widths[key]));
  let drag=null;
  grip.addEventListener('pointerdown',e=>{
   if(e.button!==0)return;e.preventDefault();e.stopPropagation();
   beginCustomization();
   const target=resizeKey(key);if(!target)return;
   drag={id:e.pointerId,x:e.clientX,original:prefs.widths[target],target};grip.setPointerCapture(e.pointerId);
  });
  grip.addEventListener('pointermove',e=>{
   if(!drag||drag.id!==e.pointerId)return;
   const rtl=getComputedStyle(head).direction==='rtl';
   prefs.widths[drag.target]=bound(drag.target,drag.original+(e.clientX-drag.x)*(rtl?-1:1)*(key==='name'?-1:1));compute();
  });
  grip.addEventListener('pointerup',e=>{if(drag?.id===e.pointerId){drag=null;save()}});
  grip.addEventListener('pointercancel',e=>{if(drag?.id===e.pointerId){prefs.widths[drag.target]=drag.original;drag=null;compute()}});
  grip.addEventListener('lostpointercapture',()=>{if(drag){prefs.widths[drag.target]=drag.original;drag=null;compute()}});
  grip.addEventListener('keydown',e=>{
   if(!['ArrowLeft','ArrowRight','Home'].includes(e.key))return;e.preventDefault();e.stopPropagation();
   if(e.key==='Home'){
    const target=resizeKey(key);if(target){prefs.customized=true;prefs.widths[target]=columns[target].width;compute();save()}
   }else{const rtl=getComputedStyle(head).direction==='rtl';resize(key,(e.key==='ArrowRight'?1:-1)*(rtl?-1:1)*(e.shiftKey?24:8));}
  });
  grip.addEventListener('dblclick',e=>{e.preventDefault();e.stopPropagation();const target=resizeKey(key);if(target){prefs.customized=true;prefs.widths[target]=columns[target].width;compute();save()}});
  return grip;
 }
 function button(text,classes='secondary-btn'){
  const btn=document.createElement('button');btn.type='button';btn.className=classes;btn.textContent=text;return btn;
 }
 function fillDialog(){
  const items=dialog.querySelector('.next-column-settings');items.replaceChildren();
  const listOrder=prefs.order.filter(k=>optional.includes(k));
  const move=(key,delta)=>{
   const from=prefs.order.indexOf(key),to=from+delta;
   if(to<=0||to>=prefs.order.length-1)return;
   [prefs.order[from],prefs.order[to]]=[prefs.order[to],prefs.order[from]];prefs.customized=true;compute();save();fillDialog();items.querySelector(`[data-column="${key}"] [data-move="${delta}"]`)?.focus();
  };
  for(const [index,key] of listOrder.entries()){
   const row=document.createElement('div');row.className='next-column-option';row.dataset.column=key;
   const label=document.createElement('label'),check=document.createElement('input');check.type='checkbox';check.checked=!prefs.hidden.includes(key);label.append(check,columns[key].label);
   if(key==='completed')label.title='Completion dates appear only when recorded by the download engine.';
   check.addEventListener('change',()=>{prefs.customized=true;prefs.hidden=check.checked?prefs.hidden.filter(k=>k!==key):[...prefs.hidden,key];compute();save()});
   const width=document.createElement('input');width.type='number';width.min=String(columns[key].min);width.max='480';width.step='8';width.value=String(prefs.widths[key]);width.setAttribute('aria-label',columns[key].label+' width');
   width.addEventListener('change',()=>{prefs.customized=true;prefs.widths[key]=bound(key,width.value);width.value=String(prefs.widths[key]);compute();save()});
   const up=button('↑'),down=button('↓');up.dataset.move='-1';down.dataset.move='1';
   up.setAttribute('aria-label','Move '+columns[key].label+' earlier');down.setAttribute('aria-label','Move '+columns[key].label+' later');up.disabled=index===0;down.disabled=index===listOrder.length-1;
   up.addEventListener('click',()=>move(key,-1));down.addEventListener('click',()=>move(key,1));
   row.append(label,width,up,down);items.append(row);
  }
 }
 function activate(){
  if(document.documentElement.dataset.interfaceDesign==='v2'||!document.querySelector('#downloads-screen'))return;
  table=document.querySelector('#downloads-screen .table-wrap');head=table.querySelector('.table-header');list=table.querySelector('#download-list');
  const toolbar=document.querySelector('#downloads-screen .action-strip');opener=button('Columns','tool-btn next-columns-open');opener.setAttribute('aria-haspopup','dialog');opener.title='Customize table columns';opener.setAttribute('aria-label','Customize table columns');
  dialog=document.createElement('dialog');dialog.id='next-columns-dialog';dialog.setAttribute('aria-labelledby','next-columns-title');
  // Static trusted strings; never interpolate download names or URLs into HTML.
  dialog.innerHTML='<div class="next-columns-content"><h2 id="next-columns-title">Table columns</h2><p>Choose optional columns, widths and order. Name and actions always stay available. Changes are saved automatically.</p><div class="next-column-option next-columns-labels" aria-hidden="true"><span>Column</span><span>Width (px)</span><span>Order</span></div><div class="next-column-settings"></div><p class="next-column-summary" role="status"></p><div class="next-columns-footer"></div></div>';
  document.body.append(dialog);summary=dialog.querySelector('.next-column-summary');const reset=button('Reset defaults'),done=button('Done','primary-btn');dialog.querySelector('.next-columns-footer').append(reset,done);
  reset.addEventListener('click',()=>{prefs=fresh();save();sortKey='';sortDir=1;try{localStorage.setItem('download-sort-original',JSON.stringify({key:'',dir:1}))}catch{}refresh();renderSortHeads();renderList();fillDialog()});done.addEventListener('click',()=>dialog.close());
  opener.addEventListener('click',()=>{fillDialog();dialog.showModal()});dialog.addEventListener('close',()=>opener.focus());
  toolbar.querySelector('.strip-spacer')?.before(opener);
  const clear=button('Clear selection','tool-btn');clear.id='next-clear-selection';clear.hidden=true;clear.addEventListener('click',()=>{selectOnly(null);syncRowSelection()});toolbar.querySelector('.selection-count')?.after(clear);
  for(const key of extras){
   const column=document.createElement('span');column.className=columns[key].header.slice(1);column.setAttribute('role','columnheader');column.setAttribute('data-next-column-hidden','');
   const sorting=button(columns[key].label,'sort-head');sorting.dataset.sort=key;sorting.setAttribute('aria-label','Sort by '+columns[key].label);
   const indicator=document.createElement('span');indicator.className='sort-indicator';indicator.setAttribute('aria-hidden','true');sorting.append(indicator);column.append(sorting);head.querySelector('.col-actions').before(column);
  }
  for(const key of ['name',...optional]){const cell=head.querySelector(columns[key].header);const grip=handle(key);handleByKey[key]=grip;cell.append(grip)}
  renderSortHeads();if(prefs.customized)compute();
  const observer=new ResizeObserver(()=>{const w=head.clientWidth;if(w!==lastWidth){lastWidth=w;if(prefs.customized)compute()}});observer.observe(head);
 }
 window.ywdOriginalColumns={applyRow,hasCustomColumns:()=>prefs.customized};
 Promise.resolve(window.ywdStartupReady).then(activate);
})();
