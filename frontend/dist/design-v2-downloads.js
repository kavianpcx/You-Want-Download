(() => {
 'use strict';
 function activate(){
 const root=document.documentElement;
 if(window.ywdV2Downloads||root.dataset.interfaceDesign!=='v2'||!document.getElementById('downloads-screen'))return;
 const originalRenderCounts=renderCounts, originalRenderSelected=renderSelected, originalRow=row, originalFilename=filenameLabel;
 const expanded=new Set(), membership=new Map();
 let scopedGroups=new Map(), samples=[], lastSample=0;
 const num=x=>Math.max(0,Number(x)||0), speedOf=i=>i.status==='downloading'?num(i.speed):0;
 const statusGlyph={downloading:'arrow-down',queued:'clock',paused:'pause',completed:'check',error:'alert'};
 function statusBadge(status,label){
  const pill=el('span','status-chip v2-state-pill '+status);
  pill.append(icon(statusGlyph[status]||'queue'),el('span','',label));
  return pill;
 }
 const totals=items=>items.reduce((a,i)=>({
    size:a.size+num(i.total), unknown:a.unknown||!(i.total>0) && i.status!=='completed',
    bytes:a.bytes+num(i.downloaded),speed:a.speed+speedOf(i),remaining:a.remaining+(i.status==='completed'?0:Math.max(0,num(i.total)-num(i.downloaded)))
 }),{size:0,unknown:false,bytes:0,speed:0,remaining:0});
 function command(label,glyph,fn){
  const b=el('button','v2-download-action');b.type='button';b.append(icon(glyph),el('span','',label));b.addEventListener('click',fn);return b;
 }
 const locale=()=>document.documentElement.lang;
 const t=s=>window.ywdDesignV2LocaleCopy?.[locale()]?.get(s)||s;
 const localNumber=n=>new Intl.NumberFormat(locale()).format(n);
 const partCount=n=>t('{n} parts').replace('{n}',localNumber(n));
 const pane=$('downloads-screen'), toolbar=pane.querySelector('.action-strip');
 const hero=el('section','v2-transfer-hero');
 const chart=document.createElementNS('http://www.w3.org/2000/svg','svg');
 chart.setAttribute('viewBox','0 0 280 60');chart.setAttribute('preserveAspectRatio','none');chart.setAttribute('aria-hidden','true');
 const line=document.createElementNS(chart.namespaceURI,'polyline');
 const area=document.createElementNS(chart.namespaceURI,'polygon');area.setAttribute('class','v2-hero-graph-fill');
 const point=document.createElementNS(chart.namespaceURI,'circle');point.setAttribute('r','3');point.setAttribute('visibility','hidden');
 chart.append(area,line,point);
 const chartBox=el('div','v2-hero-chart');
 const chartState=el('span','v2-chart-state','Waiting for an active download');
 chartBox.append(chart,chartState);
 const speed=el('strong','v2-transfer-speed','—'), summary=el('span','v2-transfer-size','—'), eta=el('span','v2-transfer-eta','—');
 for(const metric of [speed,summary,eta])metric.dir='ltr';
 const flux=el('div','v2-transfer-metric');flux.append(el('span','v2-transfer-label','Total speed'),speed);
 const bar=document.createElement('progress');bar.max=100;bar.setAttribute('aria-label','Overall progress');
 const progressMetric=el('div','v2-transfer-progress');
 const progressHeading=el('div','v2-progress-heading');
 const progressText=el('strong','v2-transfer-percent','—');
 progressHeading.append(el('span','','Overall progress'),progressText);
 const figures=el('div','v2-transfer-figures');figures.append(summary,eta);
 progressMetric.append(progressHeading,bar,figures);
 const actions=el('div','v2-transfer-actions');
 actions.append($('new-download'),command('Pause all','pause',()=>document.querySelector('[data-command="pause-all"]').click()),command('Resume all','play',()=>document.querySelector('[data-command="resume-all"]').click()));
 const top=el('div','v2-download-top');hero.append(flux,chartBox,progressMetric);top.append(hero,actions);pane.prepend(top);
 const sort=document.createElement('select');sort.setAttribute('aria-label','Sort downloads');
 for(const [key,label] of [['','Sort downloads'],['name','Name'],['size','Size'],['progress','Progress'],['status','Status'],['speed','Speed']]){
  const option=el('option','',label);option.value=key;sort.append(option);
 }
 sort.addEventListener('change',()=>{
   sortKey=sort.value;sortDir=1;
   try{localStorage.setItem('download-sort',JSON.stringify({key:sortKey,dir:sortDir}));}catch{}
   renderSortHeads();renderList();
 });
 const direction=command('Ascending','chevron',()=>{
   if(!sortKey)return;
   sortDir*=-1;
   try{localStorage.setItem('download-sort',JSON.stringify({key:sortKey,dir:sortDir}));}catch{}
   renderSortHeads();renderList();
 });
 const sortTools=el('div','v2-sort-tools');sortTools.append(sort,direction);
 const chips=el('div','v2-download-filters');chips.setAttribute('role','group');chips.setAttribute('aria-label','Filter downloads');
 const filters=[['all','All'],['downloading','Downloading'],['paused','Paused'],['completed','Completed'],['error','Failed']];
 for(const [key,label] of filters){
  const b=el('button','v2-filter');b.type='button';b.dataset.filter=key;
  b.append(el('span','',label),el('span','v2-filter-count','0'));
  b.addEventListener('click',()=>switchView(key));chips.append(b);
 }
 const tools=el('div','v2-list-tools'), selectionTool=el('label','v2-list-selection');
 selectionTool.append($('select-visible'),el('span','','Select all'));
 const contextual=el('div','v2-contextual-list-actions');
 contextual.append(toolbar.querySelector('.transfer-actions'),$('selection-count'));
 tools.append(selectionTool,sortTools);
 toolbar.prepend(chips);toolbar.append(tools,contextual);
 const listHeading=pane.querySelector('.table-header');
 listHeading.classList.add('v2-legacy-table-heading');

 windowedRowHeight=64;
 // Group only clear numbered archive parts sharing the same stem, format and source.
 function part(i){
  const match=/^(.*?)[._ -]part[._ -]?(\d{1,6})\.(rar|zip|7z)$/i.exec(i.fileName||'');
  if(!match)return null;
  try{
   const url=new URL(i.url);
   return {id:JSON.stringify([i.directory||'',url.origin,url.pathname.split('/').slice(0,-1).join('/'),match[1].toLowerCase(),match[3].toLowerCase()]),name:match[1],number:Number(match[2])};
  }catch{return null;}
 }
 function group(items){
  membership.clear();scopedGroups=new Map();
  for(const item of items){
   const p=part(item);
   if(!p)continue;
   if(!scopedGroups.has(p.id))scopedGroups.set(p.id,{entries:[],key:p.id,name:p.name});
   scopedGroups.get(p.id).entries.push({item,number:p.number});
  }
  for(const [key,g] of scopedGroups){
   const seen=new Set(g.entries.map(e=>e.number));
   if(g.entries.length<2||seen.size!==g.entries.length){scopedGroups.delete(key);continue;}
   g.entries.sort((a,b)=>a.number-b.number);
   g.entries.forEach(e=>membership.set(e.item.id,g));
  }
  const done=new Set(), out=[];
  for(const item of items){
   const g=membership.get(item.id);
   if(!g){out.push(item);continue;}
   if(done.has(g.key))continue;
   done.add(g.key);
   const v2Signature=JSON.stringify([expanded.has(g.key),g.entries.map(({item:j})=>[j.id,j.status,j.speed,j.total,j.downloaded])]);
   out.push({id:'group:'+g.entries[0].item.id,v2Group:g,v2Signature});
   if(expanded.has(g.key))out.push(...g.entries.map((e,idx)=>({...e.item,v2Child:true,v2LastChild:idx===g.entries.length-1})));
  }
  return out;
 }
 function groupRow({id,v2Group:g}){
  const items=g.entries.map(e=>e.item), a=totals(items), row=el('div','download-row v2-package-row');
  row.dataset.id=id;row.dataset.expanded=String(expanded.has(g.key));row.setAttribute('role','row');row.tabIndex=0;
  const toggle=command(g.name,'chevron',()=>{
   expanded.has(g.key)?expanded.delete(g.key):expanded.add(g.key);
   renderList();
   [...$('download-list').children].find(r=>r.dataset.id===id)?.querySelector('button')?.focus({preventScroll:true});
  });
  toggle.setAttribute('aria-expanded',String(expanded.has(g.key)));toggle.dataset.part='package';toggle.title=g.name;
  const name=el('div','v2-package-name');
 const packageIcon=el('span','v2-package-icon');packageIcon.append(icon('queue'));
 const groupTitle=el('div','v2-package-title');
 const groupMeta=el('small','v2-package-meta');groupMeta.append(el('span','',partCount(g.entries.length)));
 try{const source=el('span','',new URL(items[0].url).hostname);source.dir='ltr';groupMeta.append(source);}catch{}
 groupTitle.append(toggle,groupMeta);name.append(packageIcon,groupTitle);
  const progress=el('div','v2-package-parts');
  for(const {item} of g.entries){
   const part=document.createElement('progress');
   part.max=100;part.value=percent(item);part.dataset.status=item.status;part.title=item.fileName;part.setAttribute('aria-label',item.fileName+' '+percent(item)+'%');progress.append(part);
  }

  progress.setAttribute('aria-label',a.unknown?'Unknown total size':Math.round(100*a.bytes/Math.max(1,a.size))+'%');
  const visibleState=items.some(i=>i.status==='error')?'error':items.every(i=>i.status==='completed')?'completed':
    items.some(i=>i.status==='downloading')?'downloading':items.some(i=>i.status==='paused')?'paused':'queued';
  const status=el('div','status-cell');status.append(statusBadge(visibleState,statuses[visibleState]||visibleState));
  const stats=el('div','v2-row-stats');
  stats.append(el('strong','',a.unknown?'—':formatSize(a.size)),
     el('small','',a.speed?formatSpeed(a.speed):'—'));
  const eta=a.speed&&!a.unknown?formatETA({total:a.size,downloaded:a.bytes,speed:a.speed,status:'downloading'}):'—';
  const transfer=el('div','v2-card-transfer'), progressText=el('div','v2-card-progress-text');
  progressText.append(el('span','',a.unknown?'—':Math.round(100*a.bytes/Math.max(1,a.size))+'%'),
   el('span','',formatSize(a.bytes)),el('span','v2-card-eta',eta));
  transfer.append(progress,progressText);
  for(const cell of [name,transfer,status,stats,el('div','row-controls')]){
   cell.setAttribute('role','gridcell');row.append(cell);
  }
  row.addEventListener('keydown',e=>{
   if(e.target!==row)return;
   if(['Enter',' '].includes(e.key)){e.preventDefault();toggle.click();}
   else if(['ArrowDown','ArrowUp'].includes(e.key)){
    e.preventDefault();const n=listRows.findIndex(x=>x.id===id)+(e.key==='ArrowDown'?1:-1);
    if(n>=0&&n<listRows.length)focusDownloadIndex(n);
   }
  });
  return row;
 }
 window.ywdV2Downloads={group,groupRow};
 filenameLabel=function(tag,classes,name){
  if(!name||name.length<20)return originalFilename(tag,classes,name);
  const old=originalFilename(tag,classes,name);
  if(old.classList.contains('multipart-name'))return old;
  const match=/(\.[a-z][a-z0-9]{0,8})$/i.exec(name);
  if(!match||match.index<5)return old;
  const node=el(tag,classes);node.title=name;node.classList.add('multipart-name');
  const suffix=el('bdi','multipart-suffix',match[0]);suffix.dir='ltr';
  node.append(el('span','multipart-prefix',name.slice(0,match.index)),suffix);return node;
 };
 row=function(item){
  const node=originalRow(item);node.removeAttribute('title');
  if(membership.has(item.id))node.classList.add('v2-package-child');
  if(item.v2LastChild)node.classList.add('v2-package-last-child');
  const file=node.querySelector('.file-text');
  const filename=file?.querySelector('strong');
  if(filename){filename.setAttribute('dir','ltr');filename.removeAttribute('title');filename.dataset.v2Tip=item.fileName;}
  file?.querySelector('small')?.setAttribute('dir','ltr');
  const progress=node.querySelector('.progress-wrapper');
  progress.classList.add('v2-card-transfer');
  const speedCell=node.querySelector('.speed-cell'), sizeCell=node.querySelector('.size-cell');
  const stats=el('div','v2-row-stats');stats.setAttribute('role','gridcell');
  stats.append(el('strong','',sizeCell.textContent),el('small','',speedCell.textContent));
  const eta=formatETA(item);if(eta!=='—')progress.querySelector('.progress-description').append(el('span','v2-card-eta',eta));
  const pill=node.querySelector('.status-chip');
  pill.classList.add('v2-state-pill');
  pill.prepend(icon(statusGlyph[item.status]||'queue'));
  pill.removeAttribute('title');
  node.replaceChildren(node.querySelector('.file-cell'),progress,node.querySelector('.status-cell'),stats,node.querySelector('.row-controls'));
  if(item.status==='error'){
   const retry=node.querySelector('.row-transfer');if(retry){retry.title='Retry';retry.setAttribute('aria-label','Retry');
      retry.append(el('span','v2-retry-label','Retry'));}
   const status=node.querySelector('.status-cell');status?.append(el('small','v2-row-error',downloadFailureReason(item.error||'')));
  }
  return node;
 };
 const panel=$('details'), fields=panel.querySelector('.details-grid'), section=el('div','v2-details-parts');
 const nav=el('div','v2-details-tabs');nav.setAttribute('role','group');nav.setAttribute('aria-label','Download details');
 const modes=['Details','Parts'];let mode='Details';
 for(const key of modes)nav.append(command(key,key==='Details'?'info':'queue',()=>{
   mode=key;renderSelected();
 }));
 const detailsHead=panel.querySelector('.details-head');
 const detailsIdentity=el('div','v2-details-identity'), detailsGlyph=el('span','v2-details-glyph');
 const detailsName=el('div','v2-inspector-name'),detailsMeta=el('div','v2-inspector-meta');
 detailsHead.classList.add('v2-inspector-heading');
 detailsName.append($('details-title'),detailsMeta);detailsIdentity.append(detailsGlyph,detailsName);detailsHead.prepend(detailsIdentity);
 detailsHead.after(nav);fields.after(section);
 const metrics=el('div','v2-details-metrics');fields.prepend(metrics);
 const controls=el('div','v2-details-actions');panel.append(controls);
 const live=el('section','v2-details-live'), liveTop=el('div','v2-details-live-top'), liveValue=el('strong','','—');
 liveTop.append(el('span','','Live speed'),liveValue);live.append(liveTop);
 const liveSvg=document.createElementNS(chart.namespaceURI,'svg');
 const liveState=el('span','v2-chart-state');
 liveSvg.setAttribute('viewBox','0 0 280 60');liveSvg.setAttribute('preserveAspectRatio','none');liveSvg.setAttribute('aria-hidden','true');
 const liveLine=document.createElementNS(chart.namespaceURI,'polyline'),liveDot=document.createElementNS(chart.namespaceURI,'circle');
 liveDot.setAttribute('r','3');liveSvg.append(liveLine,liveDot);live.append(liveSvg,liveState);nav.after(live);
 let liveKey='',liveSamples=[],liveSince=0;
 function plotDetail(item,g){
  const key=g?.key||item.id;
  if(key!==liveKey){liveKey=key;liveSamples=[];liveSince=0;}
  const values=g?g.entries.map(x=>x.item):[item];
  const rate=values.reduce((n,j)=>n+(j.status==='downloading'?Math.max(0,Number(j.speed)||0):0),0);
  live.hidden=mode!=='Details';
  liveValue.textContent=formatSpeed(rate);
  if(Date.now()-liveSince<900)return;
  liveSince=Date.now();if(rate||liveSamples.length)liveSamples.push(rate);
  if(liveSamples.length>24)liveSamples.shift();
  const status=liveSamples.length<2?(rate?'Collecting speed…':'Waiting for an active download'):'';
  liveState.textContent=status;
  liveSvg.hidden=!liveSamples.length;
  if(!liveSamples.length)return;
  const max=Math.max(1,...liveSamples);
  const pts=liveSamples.map((v,i)=>[liveSamples.length===1?8:280*i/(liveSamples.length-1),54-(v/max)*48]);
  liveLine.setAttribute('points',pts.map(x=>x.join(',')).join(' '));
  liveDot.setAttribute('cx',String(pts.at(-1)[0]));liveDot.setAttribute('cy',String(pts.at(-1)[1]));
 }

 const kv=(k,v)=>{const box=el('div');box.append(el('label','',k),el('span','',v));return box;};
 function copy(str){
  if(!str)return;
  if(window.runtime?.ClipboardSetText)Promise.resolve(window.runtime.ClipboardSetText(str)).catch(()=>report('Could not copy to clipboard.','error'));
  else if(navigator.clipboard)navigator.clipboard.writeText(str).catch(()=>report('Could not copy to clipboard.','error'));
 }
 function showDetailsV2(){
  if(panel.hidden)return;
  const item=selectedItems()[0];if(!item)return;
  const g=membership.get(item.id);
  const identityKey=item.id+'|'+item.fileName;
  if(detailsGlyph.dataset.identity!==identityKey){
   detailsGlyph.dataset.identity=identityKey;
   const kind=fileType(item.fileName);
   detailsGlyph.replaceChildren(icon(g?'queue':kind==='archives'?'file-archives':kind==='other'?'file':'file-'+kind));
   $('details-title').title='';
  }
  const statusKey=item.queueHeld?'paused':item.status;
  const statusText=item.queueHeld?'Held':item.status==='downloading'&&item.mirrorUrl?'Checking file':(statuses[statusKey]||statusKey);
  if(detailsMeta.dataset.status!==statusText){
   detailsMeta.dataset.status=statusText;detailsMeta.replaceChildren(statusBadge(statusKey,statusText));
  }
  plotDetail(item,g);
  for(const [idx,b] of [...nav.children].entries())b.setAttribute('aria-pressed',String(modes[idx]===mode));
  fields.classList.toggle('v2-details-hidden',mode==='Parts');section.hidden=mode!=='Parts';
  const values=[
   [item.singleConnection?'Transfer mode':'Planned ranges',item.singleConnection?'Single stream':String(item.parts?.length||'—')],
   ['Queue',state.queues?.find(q=>q.id===item.queueId)?.name||'—'],
   ['Remaining',item.total!=null?formatSize(Math.max(0,item.total-item.downloaded)):'—']
  ];
  if(item.startedAt){const start=new Date(item.startedAt);if(!isNaN(start))values.push(['Started',start.toLocaleString()]);}
  const cache=JSON.stringify([item.id,values,item.error,mode,g?.entries.map(x=>[x.item.id,x.item.status,x.item.downloaded])]);
  if(panel.dataset.detailsSignature===cache)return;
  panel.dataset.detailsSignature=cache;
  metrics.replaceChildren(...values.map(([k,v])=>kv(k,v)));
  const label=el('span','v2-details-note',g?partCount(g.entries.length):item.parts?.length?'Transfer byte ranges':'No matching archive parts.');
  section.replaceChildren(label);
  if(g)for(const {item:p} of g.entries) {
    const button=command(p.fileName,'chevron',()=>selectRow(p.id,{openDetails:true}));
    button.title=p.fileName;button.dir='ltr';section.append(button);
  }
  if(!g)for(const [idx,p] of (item.parts||[]).entries())section.append(kv(t('Part')+' '+localNumber(idx+1),formatSize(p.start)+' – '+formatSize(p.end)));
  const more=[command('Copy link','link',()=>copy(item.mirrorUrl||item.url))];
  if(api?.OpenDownloadInBrowser)more.push(command('Open link','link',()=>task('OpenDownloadInBrowser',item.id)));
  if(item.status==='error')more.push(command('Retry','play',()=>runRows('Resume',[item])),command('Copy error details','clipboard',()=>copy(item.error)));
  if(item.status==='completed'&&api?.ShowFile)more.push(command('Open folder','folder',()=>task('ShowFile',item.id)));
  if(item.status==='completed'&&api?.OpenFile)more.push(command('Open file','download',()=>task('OpenFile',item.id)));
  controls.replaceChildren(...more);
 }
 const tip=el('div','v2-name-tip');tip.setAttribute('role','tooltip');tip.hidden=true;document.body.append(tip);
 let hoveredName=null;
 function hideTip(){tip.hidden=true;hoveredName=null;}
 const list=$('download-list');
 pane.addEventListener('pointerover',e=>{
   const target=e.target.closest('[data-v2-tip]');
   if(!target||target===hoveredName)return;
   hoveredName=target;tip.textContent=target.dataset.v2Tip;tip.hidden=false;
   const box=target.getBoundingClientRect(),width=tip.offsetWidth,height=tip.offsetHeight;
   tip.style.left=Math.max(8,Math.min(box.left,innerWidth-width-8))+'px';
   tip.style.top=Math.max(8,Math.min(box.bottom+6,innerHeight-height-8))+'px';
 });
 pane.addEventListener('pointerout',e=>{if(hoveredName&&!hoveredName.contains(e.relatedTarget))hideTip();});
 list.addEventListener('scroll',hideTip,{passive:true});
 renderSelected=function(){
  originalRenderSelected();
  const items=selectedItems();
  const showActions=items.length>0&&items.some(i=>canPause(i)||canResume(i));
  toolbar.querySelector('.transfer-actions').hidden=!showActions;
  contextual.hidden=!showActions&&items.length<2;
  if(!panel.hidden){
    const filename=$('details-title'), item=items[0];
    if(item)filename.dataset.v2Tip=item.fileName;
    for(const id of ['detail-url','detail-path']){const field=$(id); field.removeAttribute('title');if(field.textContent)field.dataset.v2Tip=field.textContent;}
  }
  showDetailsV2();
 };
 renderCounts=function(){
   originalRenderCounts();
   const counts={all:state.items.length};
  for(const item of state.items)counts[item.status]=(counts[item.status]||0)+1;
  for(const b of chips.children){
   b.setAttribute('aria-pressed',String(b.dataset.filter===view));
   const label=b.querySelector('.v2-filter-count'), next=localNumber(counts[b.dataset.filter]||0);
   if(label.textContent!==next)label.textContent=next;
  }
  if(sort.value!==sortKey){sort.value=sortKey;syncCustomSelect(sort);}
  direction.disabled=!sortKey;
  const dirText=sortDir<0?'Descending':'Ascending';
  if(direction.dataset.direction!==dirText){
   direction.dataset.direction=dirText;
   direction.querySelector('span').textContent=dirText;
   direction.title=dirText;
   direction.setAttribute('aria-label',dirText);
  }
   const a=totals(state.items.filter(x=>x.status!=='completed'));
   if(!$('downloads-screen').hidden)speed.textContent=formatSpeed(a.speed);
   summary.textContent=formatSize(a.bytes)+' / '+(a.unknown?'—':formatSize(a.size));
   eta.textContent=a.speed&&!a.unknown?formatETA({status:'downloading',total:a.size,downloaded:a.bytes,speed:a.speed}):'—';
   if(a.size&&!a.unknown)bar.value=Math.min(100,a.bytes/a.size*100);else if(a.speed)bar.removeAttribute('value');else bar.value=0;
   progressText.textContent=a.size&&!a.unknown?new Intl.NumberFormat(locale(),{style:'percent',maximumFractionDigits:0}).format(bar.value/100):'—';
   if(Date.now()-lastSample>=900){
    const value=a.speed;
    if(samples.length||value){samples=[...samples,value].slice(-60);const max=Math.max(1,...samples);
    const dots=samples.map((v,i)=>[samples.length===1?8:280*i/(samples.length-1),58-(v/max)*52]);
    line.setAttribute('points',dots.map(x=>x.join(',')).join(' '));
    area.setAttribute('points',dots.length>1?[[dots[0][0],60],...dots,[dots.at(-1)[0],60]].map(x=>x.join(',')).join(' '):'');
    point.setAttribute('cx',String(dots.at(-1)[0]));point.setAttribute('cy',String(dots.at(-1)[1]));point.setAttribute('visibility','visible');}
    lastSample=Date.now();
    const status=samples.length<2?(value?'Collecting speed…':'Waiting for an active download'):'';
    if(chartState.textContent!==status)chartState.textContent=status;
    chart.hidden=!samples.length;
   }
 };
 }
 window.addEventListener('ywd:design-v2',activate,{once:true});
})();
