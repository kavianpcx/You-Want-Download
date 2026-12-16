(() => {
 'use strict';
 function activate(){
 const root=document.documentElement;
 if(window.ywdV2Downloads||root.dataset.interfaceDesign!=='v2'||!document.getElementById('downloads-screen'))return;
 const originalRenderCounts=renderCounts, originalRenderSelected=renderSelected, originalRow=row, originalFilename=filenameLabel;
 const expanded=new Set(), membership=new Map();
 let scopedGroups=new Map(), samples=[], lastSample=0;
 const num=x=>Math.max(0,Number(x)||0), speedOf=i=>i.status==='downloading'?num(i.speed):0;
 const totals=items=>items.reduce((a,i)=>({
    size:a.size+num(i.total), unknown:a.unknown||!(i.total>0) && i.status!=='completed',
    bytes:a.bytes+num(i.downloaded),speed:a.speed+speedOf(i),remaining:a.remaining+(i.status==='completed'?0:Math.max(0,num(i.total)-num(i.downloaded)))
 }),{size:0,unknown:false,bytes:0,speed:0,remaining:0});
 function command(label,glyph,fn){
  const b=el('button','v2-download-action');b.type='button';b.append(icon(glyph),el('span','',label));b.addEventListener('click',fn);return b;
 }
 const pane=$('downloads-screen'), toolbar=pane.querySelector('.action-strip');
 const hero=el('section','v2-transfer-hero');
 const chart=document.createElementNS('http://www.w3.org/2000/svg','svg');
 chart.setAttribute('viewBox','0 0 280 60');chart.setAttribute('preserveAspectRatio','none');chart.setAttribute('aria-hidden','true');
 const line=document.createElementNS(chart.namespaceURI,'polyline');
 const point=document.createElementNS(chart.namespaceURI,'circle');point.setAttribute('r','3');point.setAttribute('visibility','hidden');
 chart.append(line,point);
 const speed=el('strong','v2-transfer-speed','—'), summary=el('span','v2-transfer-size','—'), eta=el('span','v2-transfer-eta','—');
 const flux=el('div','v2-transfer-metric');flux.append(el('span','v2-transfer-label','Total speed'),speed,summary,eta);
 const bar=document.createElement('progress');bar.max=100;bar.setAttribute('aria-label','Overall progress');
 flux.append(bar);
 const actions=el('div','v2-transfer-actions');
 actions.append($('new-download'),command('Pause all','pause',()=>document.querySelector('[data-command="pause-all"]').click()),command('Resume all','play',()=>document.querySelector('[data-command="resume-all"]').click()));
 hero.append(flux,chart,actions);pane.prepend(hero);
 const chips=el('div','v2-download-filters');chips.setAttribute('role','group');chips.setAttribute('aria-label','Filter downloads');
 const filters=[['all','All'],['downloading','Downloading'],['paused','Paused'],['completed','Completed'],['error','Failed']];
 for(const [key,label] of filters){
  const b=el('button','v2-filter',label);b.type='button';b.dataset.filter=key;b.addEventListener('click',()=>switchView(key));chips.append(b);
 }
 toolbar.prepend(chips);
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
   if(expanded.has(g.key))out.push(...g.entries.map(e=>e.item));
  }
  return out;
 }
 function groupRow({id,v2Group:g}){
  const items=g.entries.map(e=>e.item), a=totals(items), row=el('div','download-row v2-package-row');
  row.dataset.id=id;row.setAttribute('role','row');row.tabIndex=0;
  const toggle=command(g.name,'chevron',()=>{
   expanded.has(g.key)?expanded.delete(g.key):expanded.add(g.key);
   renderList();
   [...$('download-list').children].find(r=>r.dataset.id===id)?.querySelector('button')?.focus({preventScroll:true});
  });
  toggle.setAttribute('aria-expanded',String(expanded.has(g.key)));toggle.dataset.part='package';toggle.title=g.name;
  const name=el('div','v2-package-name');name.append(toggle,el('small','',g.entries.length+' parts'));
  const progress=el('div','v2-package-parts');
  for(const {item,number} of g.entries.slice(0,48)){
   const part=document.createElement('progress');
   part.max=100;part.value=percent(item);part.title=item.fileName;part.setAttribute('aria-label',item.fileName+' '+percent(item)+'%');progress.append(part);
  }
  if(g.entries.length>48)progress.append(el('span','', '+'+(g.entries.length-48)));
  progress.setAttribute('aria-label',a.unknown?'Unknown total size':Math.round(100*a.bytes/Math.max(1,a.size))+'%');
  for(const cell of [name,el('div','size-cell',a.unknown?'—':formatSize(a.size)),progress,el('div','status-cell',items.some(i=>i.status==='error')?'Failed':items.every(i=>i.status==='completed')?'Completed':a.speed?'Downloading':'Package'),el('div','speed-cell',a.speed?formatSpeed(a.speed):'—'),el('div','v2-package-eta',a.speed&&!a.unknown?formatETA({remaining:a.remaining,total:a.size,downloaded:a.bytes,speed:a.speed,status:'downloading'}):'—')]){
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
  const node=originalRow(item);
  if(membership.has(item.id))node.classList.add('v2-package-child');
  const file=node.querySelector('.file-text');
  file?.querySelector('strong')?.setAttribute('dir','ltr');
  file?.querySelector('small')?.setAttribute('dir','ltr');
  const stats=node.querySelector('.speed-cell');
  if(item.status==='downloading'&&stats)stats.append(el('small','v2-row-eta',formatETA(item)));
  if(item.status==='error'){
   const retry=node.querySelector('.row-transfer');if(retry){retry.title='Retry';retry.setAttribute('aria-label','Retry '+item.fileName);}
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
 panel.querySelector('.details-head').after(nav);fields.after(section);
 const metrics=el('div','v2-details-metrics');fields.prepend(metrics);
 const controls=el('div','v2-details-actions');panel.append(controls);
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
  for(const [idx,b] of [...nav.children].entries())b.setAttribute('aria-pressed',String(modes[idx]===mode));
  fields.classList.toggle('v2-details-hidden',mode==='Parts');section.hidden=mode!=='Parts';
  const values=[
   ['Speed',item.status==='downloading'?formatSpeed(item.speed):'—'],['Connections',String(item.connections??(item.singleConnection?1:item.parts?.length||'—'))],
   ['Queue',state.queues?.find(q=>q.id===item.queueId)?.name||'—'],
   ['Remaining',item.total!=null?formatSize(Math.max(0,item.total-item.downloaded)):'—']
  ];
  if(item.startedAt){const start=new Date(item.startedAt);if(!isNaN(start))values.push(['Started',start.toLocaleString()]);}
  const cache=JSON.stringify([item.id,values,item.error,mode,g?.entries.map(x=>[x.item.id,x.item.status,x.item.downloaded])]);
  if(panel.dataset.detailsSignature===cache)return;
  panel.dataset.detailsSignature=cache;
  metrics.replaceChildren(...values.map(([k,v])=>kv(k,v)));
  const label=el('span','v2-details-note',g?g.entries.length+' parts':item.parts?.length?'Transfer byte ranges':'No matching archive parts.');
  section.replaceChildren(label);
  if(g)for(const {item:p} of g.entries) {
    const button=command(p.fileName,'chevron',()=>selectRow(p.id,{openDetails:true}));
    button.title=p.fileName;button.dir='ltr';section.append(button);
  }
  if(!g)for(const [idx,p] of (item.parts||[]).entries())section.append(kv('Part '+(idx+1),formatSize(p.start)+' – '+formatSize(p.end)));
  const more=[command('Copy link','link',()=>copy(item.mirrorUrl||item.url))];
  if(api?.OpenDownloadInBrowser)more.push(command('Open link','link',()=>task('OpenDownloadInBrowser',item.id)));
  if(item.status==='error')more.push(command('Retry','play',()=>runRows('Resume',[item])),command('Copy error details','clipboard',()=>copy(item.error)));
  if(item.status==='completed'&&api?.ShowFile)more.push(command('Open folder','folder',()=>task('ShowFile',item.id)));
  if(item.status==='completed'&&api?.OpenFile)more.push(command('Open file','download',()=>task('OpenFile',item.id)));
  controls.replaceChildren(...more);
 }
 renderSelected=function(){originalRenderSelected();showDetailsV2();};
 renderCounts=function(){
   originalRenderCounts();
   for(const b of chips.children)b.setAttribute('aria-pressed',String(b.dataset.filter===view));
   const a=totals(state.items.filter(x=>x.status!=='completed'));
   if(!$('downloads-screen').hidden)speed.textContent=formatSpeed(a.speed);
   summary.textContent=formatSize(a.bytes)+' / '+(a.unknown?'—':formatSize(a.size));
   eta.textContent=a.speed&&!a.unknown?formatETA({status:'downloading',total:a.size,downloaded:a.bytes,speed:a.speed}):'—';
   if(a.size&&!a.unknown)bar.value=Math.min(100,a.bytes/a.size*100);else if(a.speed)bar.removeAttribute('value');else bar.value=0;
   if(Date.now()-lastSample>=900){
    const value=a.speed;
    if(samples.length||value){samples=[...samples,value].slice(-60);const max=Math.max(1,...samples);
    const dots=samples.map((v,i)=>[samples.length===1?8:280*i/(samples.length-1),58-(v/max)*52]);
    line.setAttribute('points',dots.map(x=>x.join(',')).join(' '));
    point.setAttribute('cx',String(dots.at(-1)[0]));point.setAttribute('cy',String(dots.at(-1)[1]));point.setAttribute('visibility','visible');}
    lastSample=Date.now();
   }
 };
 }
 window.addEventListener('ywd:design-v2',activate,{once:true});
})();
