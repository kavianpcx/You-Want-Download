(() => {
 'use strict';
 function activate(){
 const root=document.documentElement;
 if(window.ywdV2Downloads||root.dataset.interfaceDesign!=='v2'||!document.getElementById('downloads-screen'))return;
 const originalRenderCounts=renderCounts, originalRenderSelected=renderSelected, originalRow=row, originalFilename=filenameLabel;
 const expanded=new Set(), expandedAll=new Set(), membership=new Map();
 const previewParts=6;
 const svgNS='http://www.w3.org/2000/svg';
 const paths={
  zip:['M5 3h10l4 4v14H5z','M14 3v5h5','M9 5h2m-2 2h2m-2 2h2m-2 2h2m-2 2h2m-2 2h2m0 0v3H9v-3z'],
  rar:['M5 5h14v4H5zm0 5h14v4H5zm0 5h14v4H5z','M8 7h3m-3 5h3m-3 5h3m5-9v10'],
  '7z':['M4 5h16v14H4z','M8 9h4l-3 6m5-4h3l-3 4h3'],
  package:['M3 7l9-4 9 4m0 0v11l-9 4-9-4V7l9 4 9-4M12 11v11m-5-17 10 5v4'],
  part:['M4 6h13v13H4zM7 3h13v13m-11-8v2m0 2v2m0 2v1'],
  exe:['M4 5h16v14H4zM4 9h16m-12 3 2 2-2 2m4 0h4'],
  iso:['M12 3a9 9 0 1 1 0 18 9 9 0 0 1 0-18z','M12 9a3 3 0 1 1 0 6 3 3 0 0 1 0-6zM7 8l2 2m6 5 2 2'],
  pdf:['M5 3h9l5 5v13H5zM14 3v5h5','M8 16c3-1 5-6 4-6s-1 5 3 5 1-2-2-1c-4 1-6 3-5 2z'],
  text:['M5 3h9l5 5v13H5zM14 3v5h5m-10 3h6m-6 3h6m-6 3h4'],
  image:['M4 5h16v14H4zM4 16l5-5 4 4 3-3 4 4m-5-7h1'],
  video:['M3 5h18v14H3zM7 5v14m10-14v14M3 10h4m-4 4h4m10-4h4m-4 4h4m-11-4 4 2-4 2z'],
  audio:['M4 12h3l2-5 3 10 3-13 2 10h3'],
  unknown:['M5 3h9l5 5v13H5zM14 3v5h5M8 13h8m-8 3h6']
 };
 const sprite=document.createElementNS(svgNS,'svg');sprite.classList.add('symbols');sprite.setAttribute('aria-hidden','true');
 for(const [name,strokes] of Object.entries(paths)){
  const symbol=document.createElementNS(svgNS,'symbol');
  symbol.id='i-v2-file-'+name;symbol.setAttribute('viewBox','0 0 24 24');
  for(const d of strokes){const p=document.createElementNS(svgNS,'path');p.setAttribute('d',d);symbol.append(p);}
  sprite.append(symbol);
 }
 document.body.prepend(sprite);
 function styleForFile(name,type=fileType(name)){
  const ext=String(name||'').trim().match(/\.([a-z0-9]{1,10})$/i)?.[1]?.toLowerCase();
  if(/\.part[ ._-]?[0-9٠-٩۰-۹]+\.(rar|zip|7z)$/i.test(name))return 'part';
  if(['zip','rar','7z','iso','pdf'].includes(ext))return ext;
  return {archives:'package',programs:'exe',documents:'text',pages:'text',images:'image',video:'video',music:'audio'}[type]||'unknown';
 }
 function putFileGlyph(node,kind){
  node.dataset.v2FileGlyph=kind;node.replaceChildren(icon('v2-file-'+kind));
 }
 function renderV2FileGlyph(node,name,type=fileType(name)){
  const kind=styleForFile(name,type);
  node.dataset.fileType=type;node.dataset.v2FileGlyph=kind;node.setAttribute('aria-hidden','true');
  if(window.ywdFileIcons)window.ywdFileIcons.render(node,name,type,()=>icon('v2-file-'+kind));
  else putFileGlyph(node,kind);
 }
 renderFileTypeIcon=renderV2FileGlyph;
 let scopedGroups=new Map();
 const num=x=>Math.max(0,Number(x)||0), speedOf=i=>i.status==='downloading'&&!i.queueHeld?num(i.speed):0;
 const statusGlyph={downloading:'download',queued:'clock',held:'clock',paused:'pause',completed:'v2-done',error:'alert'};
 function statusBadge(status,label){
  const pill=el('span','status-chip v2-state-pill '+status);
  pill.append(icon(statusGlyph[status]||'queue'),el('span','',label));
  return pill;
 }
 const blankTotals=()=>({size:0,unknown:false,bytes:0,speed:0});
 function accumulate(a,i){
  a.size+=num(i.total);
  a.bytes+=num(i.downloaded);
  a.speed+=speedOf(i);
  a.unknown ||= !(i.total>0)&&i.status!=='completed';
  return a;
 }
 const totals=items=>items.reduce(accumulate,blankTotals());
 function command(label,glyph,fn){
  const b=el('button','v2-download-action');b.type='button';b.title=label;b.setAttribute('aria-label',label);b.append(icon(glyph),el('span','',label));b.addEventListener('click',fn);return b;
 }
 const locale=()=>document.documentElement.lang;
 const t=s=>window.ywdDesignV2LocaleCopy?.[locale()]?.get(s)||window.ywdNextLocaleCopy?.[locale()]?.get(s)||s;
 let numberLocale, integers, percentages, seconds;
 function refreshFormatters(){
  const current=locale();if(current===numberLocale)return;
  numberLocale=current;integers=new Intl.NumberFormat(current);
  percentages=new Intl.NumberFormat(current,{style:'percent',maximumFractionDigits:0});
  seconds=new Intl.NumberFormat(current,{style:'unit',unit:'second',unitDisplay:'short',maximumFractionDigits:1});
 }
 const localNumber=n=>{refreshFormatters();return integers.format(n);};
 const partCount=n=>t('{n} parts').replace('{n}',localNumber(n));
 // No percentage when the length is unknown. A retained paused/queued
 // prefix is only useful as a track when both sides of the fraction are known.
 const activeTransfer=item=>item.status==='downloading'&&!item.queueHeld;
 const progressMode=item=>{
  if(activeTransfer(item))return item.total>0?'active':'indeterminate';
  if(item.total>0&&item.downloaded>0&&
     (item.queueHeld||['paused','queued','waiting','held','error'].includes(item.status))&&
     item.status!=='completed')return 'retained';
  return 'none';
 };
 const packageStatus=items=>items.some(i=>i.status==='error')?'error':items.every(i=>i.status==='completed')?'completed':
  items.some(activeTransfer)?'downloading':items.some(i=>i.status==='paused')?'paused':'queued';
 function updatePackageProgress(node,members){
  const kind=members.some(item=>progressMode(item)!=='none')?'package':'none';
  if(node.dataset.v2Progress!==kind)node.dataset.v2Progress=kind;
  const tracks=node.querySelector('.v2-package-parts');
  for(const [index,track] of [...tracks.children].entries()){
   const item=members[index], mode=item.status==='completed'?'complete':progressMode(item);
   if(track.dataset.kind!==mode)track.dataset.kind=mode;
   if(track.dataset.status!==item.status)track.dataset.status=item.status;
   const value=item.status==='completed'?100:item.total>0?percent(item):null;
   if(value===null){if(track.hasAttribute('value'))track.removeAttribute('value');}
   else if(!track.hasAttribute('value')||track.value!==value)track.value=value;
   const label=value===null?item.fileName:item.fileName+' '+value+'%';
   if(track.getAttribute('aria-label')!==label)track.setAttribute('aria-label',label);
  }
 }
 const pane=$('downloads-screen'), toolbar=pane.querySelector('.action-strip');
 const hero=el('section','v2-transfer-hero');
 // The graph maps real, bounded samples into a fixed recent-time window.
 // A single sample is described in text, never extrapolated across the chart.
 function speedChart(id) {
  const svg=(tag)=>document.createElementNS('http://www.w3.org/2000/svg',tag);
  const chart=svg('svg');
  chart.setAttribute('viewBox','0 0 280 60');chart.setAttribute('preserveAspectRatio','none');chart.setAttribute('role','img');
  const chartTitle=svg('title');
  const gradient=svg('linearGradient');gradient.id=id;
  gradient.setAttribute('x1','0');gradient.setAttribute('x2','0');gradient.setAttribute('y1','0');gradient.setAttribute('y2','60');
  gradient.setAttribute('gradientUnits','userSpaceOnUse');
  for(const [offset,opacity] of [['0','0.28'],['1','0']]){
   const stop=svg('stop');stop.setAttribute('offset',offset);stop.setAttribute('stop-opacity',opacity);
   stop.setAttribute('stop-color','var(--v2-graph)');gradient.append(stop);
  }
  const defs=svg('defs');defs.append(gradient);
  const guides=svg('path');guides.setAttribute('class','v2-chart-guides');guides.setAttribute('d',id==='v2-chart-overall-fill'?'M0 57H280':'M0 20H280 M0 40H280 M0 57H280');
  const area=svg('polygon');area.setAttribute('class','v2-hero-graph-fill');area.setAttribute('fill','url(#'+id+')');
  const line=svg('path');line.setAttribute('class','v2-chart-line');
  chart.append(chartTitle,defs,guides,area,line);
  const stateLabel=el('span','v2-chart-state'),scale=el('span','v2-chart-scale');
  scale.hidden=true;scale.setAttribute('aria-hidden','true');
  let samples=[], peakBuckets=[], last=0, wasActive=false, wasCollecting=false,axisMaximum=0;
  const duration=48000;
  function setRate(rate,key,loading=false,collecting=rate>0){
   const now=performance.now();
   if(key!==setRate.key){setRate.key=key;samples=[];peakBuckets=[];axisMaximum=0;last=-Infinity;}
   const active=rate>0;
   const sampling=active||collecting;
   // Record only actual observed rates in bounded one-second peak buckets.
   // The plotted trace still uses the existing 950ms sampling cadence.
   const aggregate=key==='overall';
   const bucket=Math.floor(now/1000);
   if(!sampling)peakBuckets=[];
   else if(aggregate){
    const value=Math.max(0,rate),tail=peakBuckets.at(-1);
    if(tail?.[0]===bucket)tail[1]=Math.max(tail[1],value);else peakBuckets.push([bucket,value]);
    peakBuckets=peakBuckets.filter(([second])=>second*1000>=now-duration-1000);
   }
   const observedPeak=()=>Math.max(0,...peakBuckets.map(([,value])=>value));
   if(now-last<950&&active===wasActive&&sampling===wasCollecting){
    if(aggregate&&!scale.hidden)textValue(scale,t('Peak')+' '+formatSpeed(observedPeak())+' · '+seconds.format(duration/1000));
    return;
   }
   last=now;wasActive=active;wasCollecting=sampling;
   // Completion and pause now arrive as final explicit snapshots. Do not rely
   // on repeated idle snapshots to age out a graph with no live transfer.
   if(!sampling){samples=[];axisMaximum=0;}
   if(sampling){samples.push([now,Math.max(0,rate)]);samples=samples.filter(([time])=>now-time<=duration);if(!samples.some(([,value])=>value>0))samples=[];}
   const status=loading?'Loading download history…':samples.length<2?(collecting?'Collecting speed…':'Waiting for an active download'):'';
   if(stateLabel.dataset.source!==status){stateLabel.dataset.source=status;textValue(stateLabel,t(status));}
   chart.toggleAttribute('hidden',samples.length<2);
   const peak=Math.max(0,...samples.map(([,value])=>value));
   // Scale upward on bucket crossings, downward only beyond a full octave.
   // A changing last sample no longer rescales every existing point.
   if(!axisMaximum||peak>axisMaximum||peak<axisMaximum/4)axisMaximum=Math.max(1024,2**Math.ceil(Math.log2(Math.max(1,peak))));
   const max=axisMaximum;
   // No artificial history or axes: describe the actual graph bounds
   // using the same speed units and its real horizontal time scale.
   refreshFormatters();
   const interval=seconds.format(duration/1000);
   const displayPeak=aggregate?observedPeak():peak;
   const rangeLabel=t('Current')+' '+formatSpeed(rate)+' · '+t('Peak')+' '+formatSpeed(displayPeak)+' · '+interval;
   const description=t('Live speed')+' · '+rangeLabel;
   scale.hidden=samples.length<2;
   textValue(scale,aggregate?t('Peak')+' '+formatSpeed(displayPeak)+' · '+interval:rangeLabel);
   if(chart.getAttribute('aria-label')!==description){
     chart.setAttribute('aria-label',description);chartTitle.textContent=description;
   }
   const segments=[];let previous=-Infinity;
   for(const [time,value] of samples){if(time-previous>4000)segments.push([]);segments.at(-1).push([275-(now-time)/duration*270,56-value/max*46]);previous=time}
   const paths=segments.filter(points=>points.length>1);
   const coord=list=>list.map(([x,y])=>x.toFixed(1)+','+y.toFixed(1)).join(' ');
   line.setAttribute('d',paths.map(points=>'M'+coord(points)).join(' '));
   area.setAttribute('points',paths.length===1?coord([[paths[0][0][0],57],...paths[0],[paths[0].at(-1)[0],57]]):'');
   chart.toggleAttribute('hidden',!paths.length&&!aggregate);
   if(aggregate){
     chart.parentElement.dataset.idle=String(!paths.length);
     stateLabel.hidden=true;
   }
   scale.hidden=!paths.length;
  }
  return {chart,stateLabel,scale,setRate};
 }
 const overallChart=speedChart('v2-chart-overall-fill',5000);
 const chartBox=el('div','v2-hero-chart');
 chartBox.append(overallChart.chart,overallChart.stateLabel,overallChart.scale);
 const speed=el('strong','v2-transfer-speed','—'), summary=el('span','v2-transfer-size','—'), eta=el('span','v2-transfer-eta','—');
 for(const metric of [speed,summary,eta])metric.dir='ltr';
 const flux=el('div','v2-transfer-metric');flux.append(el('span','v2-transfer-label','Total speed'),speed);
 const speedMark=el('span','v2-speed-emblem');speedMark.setAttribute('aria-hidden','true');speedMark.append(icon('download'));
 const bar=document.createElement('progress');bar.max=100;bar.setAttribute('aria-label','Active download progress');
 const progressMetric=el('div','v2-transfer-progress');
 const progressHeading=el('div','v2-progress-heading');
 const progressText=el('strong','v2-transfer-percent','—'), progressLabel=el('span','','Active download progress');
 progressHeading.append(progressLabel,progressText);
 const figures=el('div','v2-transfer-figures'), etaMetric=el('div','v2-transfer-remaining');
 etaMetric.append(el('span','v2-transfer-label','Time left'),eta);
 figures.append(summary,etaMetric);
 progressMetric.append(progressHeading,bar,figures);
 const actions=el('div','v2-transfer-actions');
 const sourcePause=document.querySelector('[data-command="pause-all"]'),sourceResume=document.querySelector('[data-command="resume-all"]');
 const pauseAll=command('Pause all','pause',()=>sourcePause.click()),resumeAll=command('Resume paused','play',()=>sourceResume.click());
 pauseAll.disabled=resumeAll.disabled=true;
 actions.append($('new-download'),pauseAll,resumeAll);
 const top=el('div','v2-download-top');
 const heading=el('header','v2-download-heading');
 const workspaceSummary=el('p','v2-download-summary','');
 workspaceSummary.setAttribute('aria-live','off');workspaceSummary.dataset.noTranslate='';
 // This is a complete localized phrase, not independently translated nouns
 // around numbers. Refresh it on a language change even if no transfer ticks.
 let headlineTotal=0, headlineLoading=false, headlineFiltered=false;
 const workspaceTitle=el('h1','','All downloads');
 function renderWorkspaceSummary(){
  const labels={all:'All downloads',downloading:'Downloading',completed:'Completed',error:'Failed',paused:'Paused',queued:'Waiting'};
  const collection=window.ywdNextCollectionName?.();workspaceTitle.toggleAttribute('data-no-translate',Boolean(collection));textValue(workspaceTitle,collection||t(labels[view]||'Downloads'));
  const message=headlineLoading?t('Loading download history…'):t(headlineFiltered?(headlineTotal===1?'{total} matching file':'{total} matching files'):(headlineTotal===1?'{total} file':'{total} files')).replace('{total}',localNumber(headlineTotal));
  textValue(workspaceSummary,message);
 }
 new MutationObserver(renderWorkspaceSummary).observe(root,{attributes:true,attributeFilter:['lang']});
 heading.append(workspaceTitle,workspaceSummary);
 const heroLane=el('div','v2-download-hero-lane');
 hero.append(speedMark,flux,progressMetric);heroLane.append(hero,actions);
 chartBox.classList.add('daily-rate');
 const rateText=el('div','daily-rate-values');
 rateText.append(speed,overallChart.scale);
 chartBox.append(rateText);
 top.append(heading,chartBox,heroLane);pane.prepend(top);
 const sortChoices=el('div','v2-filter-choices');
 const choiceLabels=[];
 function localChoice(label){
  const key='Filter choice: '+label, value=t(key);return value===key?label:value;
 }
 function choiceButton(key,label,apply){
  const button=el('button','v2-filter-choice');button.type='button';button.dataset.value=key;
  const name=el('span','',localChoice(label));
  name.dataset.noTranslate='';choiceLabels.push([name,label]);
  button.append(name,icon('check'));
  button.addEventListener('click',()=>apply(key));
  return button;
 }
 function saveSort(){
  try{localStorage.setItem('download-sort',JSON.stringify({key:sortKey,dir:sortDir}));}catch{}
  renderSortHeads();renderList();
 }
 for(const [key,label] of [['','Default'],['name','Name'],['size','Size'],['progress','Progress'],['status','Status'],['speed','Speed']]){
  sortChoices.append(choiceButton(key,label,()=>{
   if(key===sortKey)return;
   sortKey=key;sortDir=1;saveSort();
  }));
 }
 const direction=command('Ascending','chevron',()=>{
   if(!sortKey)return;
   sortDir*=-1;saveSort();
 });
 const sortTools=el('div','v2-sort-tools');sortTools.append(sortChoices,direction);
 const chips=el('div','v2-download-filters');chips.setAttribute('role','group');chips.setAttribute('aria-label','Filter downloads');
 const filters=[['all','All'],['downloading','Downloading'],['queued','Waiting'],['paused','Paused'],['completed','Completed'],['error','Failed']];
 for(const [key,label] of filters){
  const b=el('button','v2-filter');b.type='button';b.dataset.filter=key;
  b.append(el('span','',label),el('span','v2-filter-count','0'));
  b.addEventListener('click',()=>{setFilterPanel(false,true);switchView(key);});chips.append(b);
 }
 const tools=el('div','v2-list-tools'), selectionTool=el('label','v2-list-selection');
 const selectVisibleControl=$('select-visible');
 selectionTool.append(selectVisibleControl);
 const selectionModeButton=command('Select files','check',()=>{
  if(v2SelectionMode){selectOnly(null);}else{closeDetails();singleCurrent=null;v2SelectionMode=true;}
  syncRowSelection();selectionModeButton.focus({preventScroll:true});
 });
 selectionModeButton.classList.add('v2-selection-mode-toggle');selectionModeButton.setAttribute('aria-pressed','false');
 // Local filename filtering has its own field. Ctrl+K remains the command launcher.
 const searchBox=toolbar.querySelector('.searchbox');
 const searchScope=el('div','v2-local-search');
 const queryReset=command('Clear search','close',()=>{
  const field=$('search');
  field.value='';
  field.dispatchEvent(new Event('input',{bubbles:true}));
  field.focus();
 });
 queryReset.hidden=true;
 if(searchBox){
  searchScope.append(searchBox,queryReset);
  tools.append(searchScope);
 }
 const contextual=el('div','v2-contextual-list-actions');
 const clearSelection=command('Clear selection','close',()=>{selectOnly(null);syncRowSelection();selectionModeButton.focus({preventScroll:true})});
 contextual.append($('selection-count'),clearSelection,toolbar.querySelector('.transfer-actions'));
 const filterPanel=el('div','v2-secondary-filters');filterPanel.id='v2-secondary-filters';
 const filterToggle=command('Filter and sort','sliders',()=>setFilterPanel(filterToggle.getAttribute('aria-expanded')!=='true'));
 filterToggle.classList.add('v2-secondary-trigger');
 filterToggle.setAttribute('aria-controls',filterPanel.id);
 filterToggle.setAttribute('aria-expanded','false');
 const filterGroup=el('div','v2-secondary-tools');
 const fileFilter=toolbar.querySelector('.file-type-control');
 const typeFilter=$('file-type-filter'), typeChoices=el('div','v2-filter-choices');
 // Keep the existing filter state and change handler used by search and native
 // commands, but don't enhance its hidden backing select into a second menu.
 fileFilter.hidden=true;
 typeFilter.dataset.nativeSelect='';
 const typeNames={all:'All types',archives:'Archives',documents:'Documents',images:'Images',
   music:'Music',programs:'Programs',video:'Video',other:'Other'};
 for(const option of typeFilter.options){
  typeChoices.append(choiceButton(option.value,typeNames[option.value]||option.textContent,key=>{
   if(typeFilter.value===key)return;
   typeFilter.value=key;
   typeFilter.dispatchEvent(new Event('change',{bubbles:true}));
  }));
 }
 function filterSection(key,label,controls){
  const section=el('section','v2-filter-section');
  section.dataset.filterSection=key;
  const title=el('h2','v2-filter-heading',label);title.id='v2-filter-'+key;
  section.setAttribute('role','group');section.setAttribute('aria-labelledby',title.id);
  section.append(title,controls);return section;
 }
 filterPanel.hidden=true;
 filterPanel.append(filterSection('status','Status',chips),filterSection('type','File type',typeChoices),
    filterSection('sort','Sort by',sortTools));
 filterGroup.append(filterToggle,filterPanel);
 tools.prepend(selectionTool,selectionModeButton,filterGroup);
 toolbar.prepend(tools);toolbar.append(contextual);
 function setFilterPanel(open,restoreFocus=false){
  filterToggle.setAttribute('aria-expanded',String(open));
  filterPanel.hidden=!open;
  if(open){markChoices(typeChoices,typeFilter.value);markChoices(sortChoices,sortKey);}
  if(!open&&restoreFocus&&filterToggle.isConnected)filterToggle.focus();
 }
 let lastFilterCounts=null;
 function updateStatusCounts(counts,waiting){
  for(const b of chips.children){
   const pressed=String(b.dataset.filter===view);
   if(b.getAttribute('aria-pressed')!==pressed)b.setAttribute('aria-pressed',pressed);
   textValue(b.querySelector('.v2-filter-count'),waiting?'—':localNumber(counts[b.dataset.filter]||0));
  }
 }
 new MutationObserver(()=>{
  for(const [name,label] of choiceLabels)textValue(name,localChoice(label));
  if(lastFilterCounts)updateStatusCounts(lastFilterCounts,headlineLoading);
 }).observe(root,{attributes:true,attributeFilter:['lang']});
 function markChoices(container,selected){
  for(const button of container.children){
   const pressed=String(button.dataset.value===selected);
   if(button.getAttribute('aria-pressed')!==pressed)button.setAttribute('aria-pressed',pressed);
  }
 }
 document.addEventListener('pointerdown',event=>{
  if(!filterPanel.hidden&&!filterGroup.contains(event.target))setFilterPanel(false);
 },{capture:true});
 filterGroup.addEventListener('focusout',event=>{
  if(event.relatedTarget&&!filterGroup.contains(event.relatedTarget))setFilterPanel(false);
 });
 filterGroup.addEventListener('keydown',event=>{
  if(event.defaultPrevented)return;
  if(event.key==='Escape'&&!filterPanel.hidden){
   event.preventDefault();event.stopPropagation();setFilterPanel(false,true);return;
  }
  if(event.target===filterToggle&&event.key==='ArrowDown'){
   event.preventDefault();setFilterPanel(true);
   (chips.querySelector('[aria-pressed=true]')||chips.firstElementChild)?.focus();
  }
 });
 const listHeading=pane.querySelector('.table-header');
 listHeading.classList.add('v2-legacy-table-heading');

 windowedRowHeight=premiumRowHeight;
 // Group only clear numbered archive parts sharing the same stem, format and source.
 function part(i){
  if(i.mediaOutput||i.mediaGroupId||i.mediaGroup)return null;
  const match=/^(.*?)[._ -]part[._ -]?([0-9٠-٩۰-۹]{1,6})\.(rar|zip|7z)$/i.exec(i.fileName||'');
  if(!match)return null;
  try{
   const url=new URL(i.url);
   return {id:JSON.stringify([i.directory||'',url.origin,url.pathname.split('/').slice(0,-1).join('/'),match[1].toLowerCase(),match[3].toLowerCase()]),name:match[1],number:Number(match[2].replace(/[٠-٩۰-۹]/g,c=>String(c.charCodeAt(0)%16)))};
  }catch{return null;}
 }
 // The presentation scope and the archive membership are different.
 // Build the complete catalog once; restrict only expansion and actions
 // to the current visible IDs. Duplicate part numbers are ambiguous even
 // when a filter happens to hide one duplicate.
 function group(items){
  membership.clear();scopedGroups=new Map();
  const catalog=new Map(), visibleIds=new Set(items.map(item=>item.id));
  const candidates=items.length===state.items.length?items:state.items;
  for(const item of candidates){
   const p=part(item);
   if(!p)continue;
   if(!catalog.has(p.id))catalog.set(p.id,{entries:[],key:p.id,name:p.name});
   catalog.get(p.id).entries.push({item,number:p.number});
  }
  for(const [key,whole] of catalog){
   const seen=new Set(whole.entries.map(e=>e.number));
   if(whole.entries.length<2||seen.size!==whole.entries.length)continue;
   whole.entries.sort((a,b)=>a.number-b.number);
   const entries=whole.entries.filter(e=>visibleIds.has(e.item.id));
   if(entries.length<2)continue;
   const g={key,name:whole.name,entries,allEntries:whole.entries};
   scopedGroups.set(key,g);
   entries.forEach(e=>membership.set(e.item.id,g));
  }
  const done=new Set(), out=[];
  for(const item of items){
   const g=membership.get(item.id);
   if(!g){out.push(item);continue;}
   if(done.has(g.key))continue;
   done.add(g.key);
   const v2Signature=JSON.stringify([expanded.has(g.key),g.entries.map(({item:j})=>j.id),g.allEntries.map(({item:j})=>[j.id,j.status,j.queueHeld,j.speed,j.total,j.downloaded])]);
   out.push({id:'group:'+g.entries[0].item.id,v2Group:g,v2Signature});
   if(expanded.has(g.key)){
    const more=g.entries.length>previewParts, full=expandedAll.has(g.key);
    const shown=more&&!full?g.entries.slice(0,previewParts):g.entries;
    out.push(...shown.map(e=>({...e.item,v2Child:true,v2LastChild:!more&&e===shown.at(-1)})));
    if(more)out.push({id:'group-more:'+g.entries[0].item.id,v2GroupMore:g,v2Child:true,
      v2Signature:JSON.stringify([full,g.entries.length,locale()])});
   }
  }
  return out;
 }
 function packageScopeLabel(g){
  return g.entries.length===g.allEntries.length?partCount(g.allEntries.length):
   t('{shown} of {total} parts shown').replace('{shown}',localNumber(g.entries.length)).replace('{total}',localNumber(g.allEntries.length));
 }
 function packageCompletionLabel(g){
  return t(g.entries.length===g.allEntries.length?'{total} completed':'{total} completed overall').replace('{total}',localNumber(g.allEntries.filter(e=>e.item.status==='completed').length));
 }
 function groupRow({id,v2Group:g}){
  const items=g.entries.map(e=>e.item), allItems=g.allEntries.map(e=>e.item), a=totals(allItems), row=el('div','download-row v2-package-row');
  // The group is computed from the current filtered list. Never put
  // its synthetic group ID in the selection or affect outside rows.
  const scope=items.map(item=>item.id);row._packageSelectionIds=scope;
  row.dataset.id=id;row.dataset.transferState='package';row.dataset.expanded=String(expanded.has(g.key));row.setAttribute('role','row');row.tabIndex=0;
  const toggle=command(g.name,'chevron',()=>{
   if(expanded.delete(g.key))expandedAll.delete(g.key);else expanded.add(g.key);
   renderList();
   [...$('download-list').children].find(r=>r.dataset.id===id)?.querySelector('button')?.focus({preventScroll:true});
  });
  toggle.setAttribute('aria-expanded',String(expanded.has(g.key)));toggle.dataset.part='package';toggle.title=g.name;
  const name=el('div','v2-package-name');
  const mark=el('input','row-select');mark.type='checkbox';mark.dataset.part='package-selection';
  const scopeLabel=t('Select')+' '+g.name+' · '+partCount(scope.length);
  mark.setAttribute('aria-label',scopeLabel);mark.title=scopeLabel;
  mark.addEventListener('click',e=>{
   e.stopPropagation();if(mark.disabled)return;
   closeDetails();
   startChecks();const on=mark.checked;
   for(const id of scope)on?selectedIds.add(id):selectedIds.delete(id);
   if(on)selected=selectionAnchor=scope[0];
   else if(!selectedIds.has(selected))selected=selectionAnchor=selectedItems().at(-1)?.id??null;
   syncRowSelection();
  });
 const packageIcon=el('span','v2-package-icon');putFileGlyph(packageIcon,'package');
 const groupTitle=el('div','v2-package-title');
 const groupMeta=el('small','v2-package-meta');groupMeta.append(el('span','v2-package-scope',packageScopeLabel(g)),el('span','v2-package-completion',packageCompletionLabel(g)));
 groupMeta.title=packageScopeLabel(g)+' · '+packageCompletionLabel(g);
 const packageSize=el('bdi','v2-file-size',a.unknown?'—':formatSize(a.size));packageSize.dir='ltr';groupMeta.append(packageSize);
 try{const source=el('span','',new URL(items[0].url).hostname);source.dir='ltr';groupMeta.append(source);}catch{}
 groupTitle.append(toggle,groupMeta);name.append(mark,packageIcon,groupTitle);
  const progress=el('div','v2-package-parts');
  for(const {item} of g.allEntries){
   const part=document.createElement('progress');
   part.max=100;part.dataset.status=item.status;part.title=item.fileName;progress.append(part);
  }

  progress.setAttribute('aria-label',a.unknown?'Unknown total size':Math.min(100,Math.round(100*a.bytes/Math.max(1,a.size)))+'%');
  const visibleState=packageStatus(allItems);
  const status=el('div','status-cell');status.dataset.status=visibleState;
  status.append(statusBadge(visibleState,statuses[visibleState]||visibleState));
  const stats=el('div','v2-row-stats');
  stats.dir='ltr';stats.append(el('strong','',a.unknown?'—':Math.min(100,Math.round(100*a.bytes/Math.max(1,a.size)))+'%'),
     el('small','',a.speed?formatSpeed(a.speed):'—'));
  const eta=a.speed&&!a.unknown?formatETA({total:a.size,downloaded:a.bytes,speed:a.speed,status:'downloading'}):'—';
  const transfer=el('div','v2-card-transfer'), progressText=el('div','v2-card-progress-text');
  progressText.dir='ltr';progressText.append(el('span','',a.unknown?'—':Math.min(100,Math.round(100*a.bytes/Math.max(1,a.size)))+'%'),
   el('span','',formatSize(a.bytes)),el('span','v2-card-eta',eta));
  transfer.append(progress,progressText);
  const actions=el('div','row-controls');
  const more=el('button','row-action row-more');
  more.type='button';more.title=t('More actions');
  more.setAttribute('aria-haspopup','menu');more.setAttribute('aria-label','More actions for '+g.name);
  more.append(icon('more'));actions.append(more);
  function openMenu(x,y,invoker){
   showDownloadMenu({id},x,y,invoker,scope);
  }
  function openFromButton(){
   const b=more.getBoundingClientRect();
   openMenu(b.right-180,b.bottom+4,more);
  }
  more.addEventListener('click',openFromButton);
  row.addEventListener('contextmenu',e=>{
   e.preventDefault();
   if(e.clientX||e.clientY){
    openMenu(e.clientX,e.clientY,row);
   }else openFromButton();
  });
  for(const cell of [name,stats,transfer,status,actions]){
   cell.setAttribute('role','gridcell');row.append(cell);
  }
  syncDownloadRowMark(row);
  updatePackageProgress(row,allItems);
  row.addEventListener('keydown',e=>{
   if(e.key==='ContextMenu'||(e.shiftKey&&e.key==='F10')){e.preventDefault();openFromButton();return}
   if(e.target!==row)return;
   if(['Enter',' '].includes(e.key)){e.preventDefault();toggle.click();}
   else if(['ArrowDown','ArrowUp'].includes(e.key)){
    e.preventDefault();const n=listRows.findIndex(x=>x.id===id)+(e.key==='ArrowDown'?1:-1);
    if(n>=0&&n<listRows.length)focusDownloadIndex(n);
   }
  });
  return row;
 }
 function moreRow({id,v2GroupMore:g}){
  const full=expandedAll.has(g.key);
  const row=el('div','download-row v2-package-child v2-package-last-child v2-package-more');
  row.dataset.id=id;row.setAttribute('role','row');row.tabIndex=0;
  const cell=el('div');cell.setAttribute('role','gridcell');cell.setAttribute('aria-colspan','5');
  const label=full?t('Show fewer parts'):t('Show {n} more parts').replace('{n}',localNumber(g.entries.length-previewParts));
  const toggle=command(label,'chevron',()=>{
   const revealed=g.entries[previewParts]?.item.id;
   if(full)expandedAll.delete(g.key);else expandedAll.add(g.key);
   renderList();
   const target=full?id:revealed,index=listRows.findIndex(x=>x.id===target);
   if(index>=0){
    focusDownloadIndex(index);
    const mounted=[...$('download-list').children].find(r=>r.dataset.id===target);
    (full?mounted?.querySelector('button'):mounted)?.focus({preventScroll:true});
   }
  });
  toggle.dataset.part='package-more';toggle.setAttribute('aria-expanded',String(full));
  row.addEventListener('keydown',e=>{
   if(e.target!==row)return;
   if(['Enter',' '].includes(e.key)){e.preventDefault();toggle.click();}
   else if(['ArrowDown','ArrowUp'].includes(e.key)){
    const n=listRows.findIndex(x=>x.id===id)+(e.key==='ArrowDown'?1:-1);
    if(n>=0&&n<listRows.length){e.preventDefault();focusDownloadIndex(n);}
   }
  });
  cell.append(toggle);row.append(cell);return row;
 }
 const rowShape=i=>i.mediaGroup?mediaGroupShape(i):JSON.stringify(i.v2GroupMore?[i.id,i.v2Signature]:i.v2Group
  ?[i.id,i.v2Group.key,expanded.has(i.v2Group.key),i.v2Group.entries.map(({item:j})=>[j.id,j.fileName]),i.v2Group.allEntries.map(({item:j})=>[j.id,j.fileName])]
  :[i.id,i.fileName,i.url,i.mirrorUrl,i.status,i.mediaPhase,i.mediaCanRetry,i.mediaCanCancel,i.error,i.queueHeld,i.queueId,i.queueRetryAt,i.v2Child,i.v2LastChild,i.mediaChild,i.mediaGroupIndex,busyRows.has(i.id)]);
 function updateRowProgress(node,item){
  const kind=progressMode(item), track=node.querySelector('.bar-track'), fill=track.firstElementChild;
  if(node.dataset.v2Progress!==kind)node.dataset.v2Progress=kind;
  const width=kind==='indeterminate'?'':item.total>0?
    (+Math.max(0,Math.min(100,(Number(item.downloaded)||0)/item.total*100)).toFixed(4))+'%':percent(item)+'%';
  if(fill.style.width!==width)fill.style.width=width;
  if(kind==='none'){
   if(!track.hasAttribute('aria-hidden'))track.setAttribute('aria-hidden','true');
   return;
  }
  if(track.hasAttribute('aria-hidden'))track.removeAttribute('aria-hidden');
  if(!track.hasAttribute('role')){track.setAttribute('role','progressbar');track.setAttribute('aria-label',t('Progress'));}
  const value=kind==='indeterminate'?null:String(percent(item));
  if(value===null){if(track.hasAttribute('aria-valuenow'))track.removeAttribute('aria-valuenow');}
  else if(track.getAttribute('aria-valuenow')!==value)track.setAttribute('aria-valuenow',value);
 }
 function textValue(node,value){if(node&&node.textContent!==value)node.textContent=value;}
 const rowSamples=new WeakMap();
 function changedRowSample(node,item,currentLocale){
  const before=rowSamples.get(node);
  if(before&&before.total===item.total&&before.downloaded===item.downloaded&&before.speed===item.speed&&before.locale===currentLocale)return false;
  rowSamples.set(node,{total:item.total,downloaded:item.downloaded,speed:item.speed,locale:currentLocale});
  return true;
 }
 function patchWindow(list,items,first,stop,length,windowed){
  let cards=[...list.children].filter(x=>x.classList.contains('download-row'));
  if(cards.length!==items.length)return false;
  const spacers=[...list.children].filter(x=>x.classList.contains('download-list-spacer'));
  if(spacers.length!==Number(Boolean(first))+Number(stop<length))return false;
  const focused=document.activeElement, focusedCard=focused?.closest('.download-row');
  if(cards.some((node,index)=>node.dataset.id!==items[index].id)){
   // Live sorting by speed/progress can reorder the same mounted set.
   // Preserve the actual progress nodes rather than reconstructing them.
   const byId=new Map(cards.map(node=>[node.dataset.id,node]));
   const next=items.map(item=>byId.get(item.id));
   if(next.some(node=>!node))return false;
   const offset=list.scrollTop, tail=stop<length?spacers.at(-1):null;
   let anchor=tail;
   for(let index=next.length-1;index>=0;index--){
    if(next[index].nextElementSibling!==anchor){
     if(typeof list.moveBefore==='function')list.moveBefore(next[index],anchor);
     else list.insertBefore(next[index],anchor);
    }
    anchor=next[index];
   }
   if(list.scrollTop!==offset)list.scrollTop=offset;
   if(focusedCard?.parentElement===list&&document.activeElement!==focused)focused.focus({preventScroll:true});
   cards=next;
  }
  // Patch genuine numeric samples; only structurally changed rows need replacement.
  if(first)spacers[0].style.height=offsetForRow(first)+'px';
  if(stop<length)spacers.at(-1).style.height=(offsetForRow(length)-offsetForRow(stop))+'px';
  const currentLocale=locale();
  for(const [index,i] of items.entries()){
   let node=cards[index];
   const shape=rowShape(i);
   if(node.dataset.v2RowShape!==shape){
    // A neighbor starting, pausing, failing or finishing must not remount
    // the progress rails of downloads that are still active.
    const next=i.mediaGroup?mediaGroupRow(i):i.v2Group?groupRow(i):i.v2GroupMore?moreRow(i):row(i);
    next.dataset.v2RowShape=shape;
    node.replaceWith(next);
    if(node===focusedCard){
     const replacement=focused?.dataset.part?[...next.querySelectorAll('[data-part]')]
       .find(el=>el.dataset.part===focused.dataset.part&&!el.hidden&&!el.disabled):null;
     (replacement||next).focus({preventScroll:true});
    }
    node=next;
   }
   if(windowed){
    node.dataset.listIndex=String(first+index);
    node.setAttribute('aria-rowindex',String(first+index+2));
   }else{delete node.dataset.listIndex;node.removeAttribute('aria-rowindex');}
   if(i.mediaGroup){patchMediaGroupRow(node,i);continue;}
   if(i.v2GroupMore||(!i.v2Group&&!changedRowSample(node,i,currentLocale)))continue;
   const statistics=node.querySelector('.v2-row-stats');
   if(i.v2Group){
    const members=i.v2Group.allEntries.map(e=>e.item), a=totals(members);
    const segments=node.querySelector('.v2-package-parts');
    const ratio=a.unknown?'—':Math.min(100,Math.round(100*a.bytes/Math.max(1,a.size)))+'%';
    segments.setAttribute('aria-label',a.unknown?'Unknown total size':ratio);
    updatePackageProgress(node,members);
    const status=node.querySelector('.status-cell'), visibleState=packageStatus(members);
    if(status.dataset.status!==visibleState){
     status.dataset.status=visibleState;
     status.replaceChildren(statusBadge(visibleState,statuses[visibleState]||visibleState));
    }
    const progress=node.querySelector('.v2-card-progress-text');
    textValue(progress.children[0],ratio);textValue(progress.children[1],formatSize(a.bytes));
    textValue(progress.children[2],a.speed&&!a.unknown?formatETA({total:a.size,downloaded:a.bytes,speed:a.speed,status:'downloading'}):'—');
    textValue(node.querySelector('.v2-file-size'),a.unknown?'—':formatSize(a.size));
    textValue(node.querySelector('.v2-package-scope'),packageScopeLabel(i.v2Group));
    textValue(node.querySelector('.v2-package-completion'),packageCompletionLabel(i.v2Group));
    const groupMeta=node.querySelector('.v2-package-meta'), groupTip=packageScopeLabel(i.v2Group)+' · '+packageCompletionLabel(i.v2Group);
    if(groupMeta.title!==groupTip)groupMeta.title=groupTip;
    textValue(statistics?.firstElementChild,ratio);textValue(statistics?.lastElementChild,a.speed?formatSpeed(a.speed):'—');
   }else{
    const detail=node.querySelector('.progress-description');
    updateRowProgress(node,i);
    const value=i.total>0?percent(i)+'%':'—';
    textValue(detail.children[0],value);textValue(detail.children[1],formatSize(i.downloaded||0));
    const eta=formatETA(i);let etaLabel=detail.querySelector('.v2-card-eta');
    if(eta!=='—'&&!etaLabel){etaLabel=el('span','v2-card-eta');detail.append(etaLabel);}
    if(etaLabel){etaLabel.hidden=eta==='—';textValue(etaLabel,eta);}
    const etaCopy=node.querySelector('.v2-inline-eta');
    if(etaCopy){etaCopy.hidden=eta==='—';textValue(etaCopy,eta);}
    textValue(node.querySelector('.v2-file-size'),formatSize(i.total));
    textValue(statistics?.firstElementChild,i.total>0?value:'—');
    textValue(statistics?.lastElementChild,activeTransfer(i)?formatSpeed(i.speed):'—');
   }
  }
  return true;
 }
 window.ywdV2Downloads={group,groupRow,moreRow,rowShape,patchWindow};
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
  const node=originalRow(item);node.removeAttribute('title');node.dataset.transferState=item.status;
  changedRowSample(node,item,locale());
  if(membership.has(item.id))node.classList.add('v2-package-child');
  if(item.v2LastChild)node.classList.add('v2-package-last-child');
  const file=node.querySelector('.file-text');
  const filename=file?.querySelector('strong');
  if(filename){filename.setAttribute('dir','ltr');filename.removeAttribute('title');filename.dataset.v2Tip=item.fileName;}
  file?.querySelector('small')?.setAttribute('dir','ltr');
  const sourceMeta=file?.querySelector('small');
  const metadata=el('div','v2-file-context');
  const bytes=el('bdi','v2-file-size',formatSize(item.total));bytes.dir='ltr';
  if(sourceMeta){sourceMeta.before(metadata);metadata.append(bytes,sourceMeta);}
  const progress=node.querySelector('.progress-wrapper');
  updateRowProgress(node,item);
  progress.classList.add('v2-card-transfer');
  progress.querySelector('.progress-description').dir='ltr';
  const speedCell=node.querySelector('.speed-cell');
  const stats=el('div','v2-row-stats');stats.setAttribute('role','gridcell');
  stats.dir='ltr';stats.append(el('strong','',item.total>0?percent(item)+'%':'—'),el('small','',speedCell.textContent));
  const eta=formatETA(item);if(eta!=='—')progress.querySelector('.progress-description').append(el('span','v2-card-eta',eta));
  const etaCopy=el('small','v2-inline-eta',eta);etaCopy.dir='ltr';etaCopy.hidden=eta==='—';metadata.append(etaCopy);
  const pill=node.querySelector('.status-chip');
  pill.classList.add('v2-state-pill');
  const currentLabel=pill.textContent;
  pill.replaceChildren(icon(statusGlyph[item.status]||'queue'),el('span','',currentLabel));
  if(item.queueHeld){
   const label=item.deferredMedia&&item.error?.startsWith('Needs review')?'Needs review':item.queueId?'Waiting to start':'Ready to start';
   pill.title=item.error||t(label);pill.classList.remove(item.status);pill.classList.add('held');
   pill.replaceChildren(icon('clock'),el('span','v2-status-full',label));
   if(label==='Waiting to start'){
    pill.setAttribute('aria-label',label);
    pill.classList.add('v2-queue-waiting');
    pill.append(el('span','v2-status-short','Waiting'));
   }
  }else if(item.error){pill.title=item.error;}
  node.replaceChildren(node.querySelector('.file-cell'),stats,progress,node.querySelector('.status-cell'),node.querySelector('.row-controls'));
  if(item.status==='error'&&!item.mediaOutput){
   const retry=node.querySelector('.row-transfer');if(retry){retry.title='Retry';retry.setAttribute('aria-label','Retry');
      retry.replaceChildren(icon('v2-retry'),el('span','v2-retry-label','Retry'));}
   const reason=downloadFailureReason(item.error||'');
   // The explanation belongs to Details or its tooltip; the fixed row
   // gets a complete localized sentence without redundant recovery advice.
   const message=t(reason);
   const compact=message.match(/^.+?[.!?؟。！？](?=\s|$|[^\x00-\xff])/u)?.[0]||message;
   const context=el('small','v2-row-error',compact);context.dataset.v2Tip=item.error||message;
   context.setAttribute('data-no-translate','');
   if(sourceMeta)metadata.append(context);
  }
  return node;
 };
 const panel=$('details'), fields=panel.querySelector('.details-grid'), section=el('div','v2-details-parts');
 const nav=el('div','v2-details-tabs');nav.setAttribute('role','group');nav.setAttribute('aria-label','Download details');
 const modes=['Details','Parts','Advanced'];let mode='Details', previousInspectorItem='', previousInspectorGroup='';
 for(const key of modes)nav.append(command(key,key==='Details'?'info':key==='Parts'?'queue':'sliders',()=>{
   mode=key;renderSelected();
 }));
 const detailsHead=panel.querySelector('.details-head');
 const detailsIdentity=el('div','v2-details-identity'), detailsGlyph=el('span','v2-details-glyph');
 const inspectorTitle=el('h2','v2-inspector-title','Download details');
 inspectorTitle.id='v2-inspector-title';
 // This is a persistent inspector landmark, not an anonymous layout group.
 // Its accessible name follows the actual selected filename through both the
 // docked and full-width presentation, including resize and live updates.
 panel.setAttribute('role','region');panel.setAttribute('aria-labelledby','v2-inspector-title details-title');
 $('details-title').setAttribute('data-no-translate','');
 detailsHead.prepend(inspectorTitle);
 const detailsName=el('div','v2-inspector-name'),detailsMeta=el('div','v2-inspector-meta');
 detailsHead.classList.add('v2-inspector-heading');
 const properties=$('detail-properties');
 if(properties){
   const label=properties.textContent.trim();
   properties.setAttribute('aria-label',label);
   properties.title=label;
   properties.className='v2-icon-button';
   properties.replaceChildren(icon('sliders'));
 }
 const nameActions=el('div','v2-details-actions v2-inline-actions');
 const fileTitle=el('div','v2-inspector-file-title');
 fileTitle.append($('details-title'),nameActions);
 detailsName.append(fileTitle,detailsMeta);detailsIdentity.append(detailsGlyph,detailsName);detailsHead.append(detailsIdentity);
 detailsHead.after(nav);fields.after(section);
 const propertyGroup=(title,glyph)=>{
   const box=el('section','v2-inspector-group');
   const head=el('h3');head.append(icon(glyph),el('span','',title));
   box.append(head);return box;
 };
 const info=propertyGroup('File information','file'), location=propertyGroup('Location and source','folder');
 const liveHeading=el('h3','v2-transfer-section-heading','Transfer');
 const advanced=propertyGroup('Advanced','sliders');section.after(advanced);
 const metrics=el('div','v2-details-metrics'), diagnostics=el('div','v2-details-metrics');
 info.append($('detail-size').parentElement,$('detail-eta').parentElement,metrics);
 const sourceActions=el('div','v2-inline-actions'), folderActions=el('div','v2-inline-actions');
 for(const [id,actions] of [['detail-path',folderActions],['detail-url',sourceActions]]){
  const field=$(id), row=field.parentElement, line=el('div','v2-property-value');
  field.tabIndex=0;
  row.classList.add('v2-property-location');
  row.append(line);line.append(field,actions);
  location.append(row);
 }
 const errorActions=el('div','v2-inline-actions'), errorRow=$('detail-error-row');
 errorRow.append(errorActions);
 advanced.append(diagnostics,$('detail-checksum').parentElement,$('detail-routes-row'));
 info.append($('detail-error-row'));
 fields.append(info,location);
 const progress=el('progress','v2-inspector-progress');progress.max=100;
 progress.setAttribute('aria-label',t('Progress'));

 const controls=el('div','v2-inspector-extra');panel.append(controls);
 const live=el('section','v2-details-live'), liveTop=el('div','v2-details-live-top'), liveValue=el('strong','','—'), liveLabel=el('span','','Live speed');
 const liveMetric=el('div','v2-details-speed-metric'), liveProgress=el('div','v2-inspector-progress-row'), livePercent=el('span','v2-inspector-live-percent');
 liveMetric.append(liveLabel,liveValue);liveTop.append(liveMetric);live.append(liveHeading,liveTop);
 const inspectorChart=speedChart('v2-chart-inspector-fill');
 liveValue.dir='ltr';
 livePercent.dir='ltr';
 liveProgress.append(progress,livePercent);
 live.append(inspectorChart.chart,inspectorChart.stateLabel,inspectorChart.scale,liveProgress);nav.after(live);fields.after(controls);
 function plotDetail(item){
  const idle=!activeTransfer(item);
  live.hidden=mode!=='Details'||progressMode(item)==='none';
  if(live.dataset.idle!==String(idle))live.dataset.idle=String(idle);
  const next=Number(item.total)>0?Math.max(0,Math.min(100,(Number(item.downloaded)||0)/Number(item.total)*100)):null;
  if(next===null)progress.removeAttribute('value');
  else if(progress.getAttribute('value')!==String(next))progress.value=next;
  progress.hidden=idle&&next===null;
  // The heading and progress describe the selected transfer, not the group.
  textValue(liveLabel,t(idle?'Progress':'Live speed'));
  refreshFormatters();
  textValue(liveValue,idle?(next===null?'—':percentages.format(next/100)):formatSpeed(Math.max(0,Number(item.speed)||0)));
  textValue(livePercent,idle||next===null?'':percentages.format(next/100));
  inspectorChart.setRate(idle?0:Math.max(0,Number(item.speed)||0),item.id,false,!idle);
 }

 // JS numbers safely represent byte offsets through 2^53−1. For larger
 // offsets, never claim that a rounded JSON number is exact.
 const exactBytes=new Intl.NumberFormat('en');
 function offsetTitle(value){
  return Number.isSafeInteger(value)&&value>=0?exactBytes.format(value)+' B':'';
 }
 function renderSegments(item){
  const summary=el('div','v2-segment-summary');
  summary.append(kv('File size',formatSize(item.total)),kv('Planned ranges',localNumber(item.parts.length)));
  const heading=el('div','v2-transfer-segment v2-segment-column-head');
  heading.setAttribute('aria-hidden','true');
  heading.append(el('span','','Segment'),el('span','','Byte range'),el('span','v2-segment-size','Length'));
  const list=el('ol','v2-transfer-segments');list.setAttribute('aria-label',t('Transfer byte ranges'));
  for(const [index,part] of item.parts.entries()){
   const entry=el('li','v2-transfer-segment');
   const sequence=el('span','v2-segment-id',t('Segment')+' '+localNumber(index+1));
   const range=el('span','v2-segment-range');range.dir='ltr';
   const offset=(value,kind)=>{
    const label=el('bdi','v2-segment-offset',formatSize(value));
    label.title=offsetTitle(value);label.setAttribute('aria-label',t(kind)+': '+(label.title||label.textContent));
    return label;
   };
   const separator=el('span','v2-segment-separator','–');separator.setAttribute('aria-hidden','true');
   range.append(offset(part.start,'Start offset'),separator,offset(part.end,'End offset'));
   const known=Number.isSafeInteger(part.start)&&Number.isSafeInteger(part.end)&&part.start>=0&&part.end>=part.start;
   const size=el('bdi','v2-segment-size',known?formatSize(part.end-part.start+1):'—');size.dir='ltr';
   if(known)size.title=offsetTitle(part.end-part.start+1);
   size.setAttribute('aria-label',t('Segment length')+': '+(size.title||size.textContent));
   entry.append(sequence,range,size);list.append(entry);
  }
  section.append(summary,heading,list);
 }
 const propertyIcons={
  'Transfer mode':'sliders','Planned ranges':'sliders','Queue':'queue','Remaining':'clock','Started':'calendar',
  'File name':'file','Downloaded':'download','Save location':'folder','Source URL':'link',
  'Time remaining':'clock','Integrity check':'check','Data received by route in this run':'active','Transfer error':'alert'
 };
 const propertyLabel=label=>{
   const title=label.textContent, glyph=propertyIcons[title];
   if(!glyph)return label;
   label.classList.add('v2-property-label');
   label.replaceChildren(icon(glyph),el('span','',title));
   return label;
 };
 for(const label of fields.querySelectorAll('label'))propertyLabel(label);
 const kv=(k,v)=>{
  const box=el('div'), value=el('span','',v);
  value.dir=k==='Queue'||k==='Transfer mode'||k==='Started'?'auto':'ltr';
  if(k==='Queue')value.setAttribute('data-no-translate','');
  if(k==='Remaining')box.className='v2-metric-remaining';
  box.append(propertyLabel(el('label','',k)),value);return box;
 };
 function copy(str){
  if(!str)return;
  if(window.runtime?.ClipboardSetText)Promise.resolve(window.runtime.ClipboardSetText(str)).catch(()=>report('Could not copy to clipboard.','error'));
  else if(navigator.clipboard)navigator.clipboard.writeText(str).catch(()=>report('Could not copy to clipboard.','error'));
 }
 function showDetailsV2(){
  if(panel.hidden)return;
  const item=selectedItems()[0];if(!item)return;
  // The location shown and copied must be the same actual path, with
  // a folder fallback for older records that lack a full target.
  const destination=detailFolder(item);
  const destinationField=$('detail-path');
  textValue(destinationField,destination||'—');
  destinationField.dataset.v2Tip=destination;
  const g=membership.get(item.id);
  const key=g?.key||'';
  const hasParts=Boolean(g||item.parts?.length);
  if(mode==='Parts'&&!hasParts)mode='Details';
  nav.children[1].hidden=!hasParts;
  const partsTab=nav.children[1], partLabel=g?'Parts':'Segments';
  if(partsTab.dataset.label!==partLabel){
   partsTab.dataset.label=partLabel;
   partsTab.setAttribute('aria-label',t(partLabel));
   partsTab.title=t(partLabel);
   textValue(partsTab.querySelector('span'),partLabel);
  }
  if(item.id!==previousInspectorItem){
   if(!key||key!==previousInspectorGroup||item.status==='error')mode='Details';
   previousInspectorItem=item.id;previousInspectorGroup=key;
  }
  const identityKey=item.id+'|'+item.fileName;
  if(detailsGlyph.dataset.identity!==identityKey){
   detailsGlyph.dataset.identity=identityKey;
   renderV2FileGlyph(detailsGlyph,item.fileName);
   $('details-title').title='';
  }
  const statusKey=item.queueHeld?'held':item.status;
  const statusText=item.deferredMedia&&item.error?.startsWith('Needs review')?'Needs review':item.queueHeld?(item.queueId?'Waiting to start':'Ready to start'):item.status==='downloading'&&item.mirrorUrl?'Checking file':(statuses[statusKey]||statusKey);
  if(detailsMeta.dataset.status!==statusText){
   detailsMeta.dataset.status=statusText;detailsMeta.replaceChildren(statusBadge(statusKey,statusText));
  }
  plotDetail(item);
  for(const [idx,b] of [...nav.children].entries()){
   const pressed=String(modes[idx]===mode);
   if(b.getAttribute('aria-pressed')!==pressed)b.setAttribute('aria-pressed',pressed);
  }
  fields.classList.toggle('v2-details-hidden',mode!=='Details');section.hidden=mode!=='Parts';advanced.hidden=mode!=='Advanced';controls.hidden=mode!=='Details';
  const queueName=state.queues?.find(q=>q.id===item.queueId)?.name;
  const completed=item.status==='completed';
  $('detail-eta').parentElement.hidden=completed||formatETA(item)==='—';
  textValue($('detail-size').parentElement.querySelector('label'),completed?t('File size'):t('Downloaded'));
  if(completed)textValue($('detail-size'),formatSize(item.total));
  const values=[];
  if(queueName)values.push(['Queue',queueName]);
  if(!completed&&item.total>0)values.push(['Remaining',formatSize(Math.max(0,item.total-item.downloaded))]);
  if(item.startedAt){const start=new Date(item.startedAt);if(!isNaN(start))values.push(['Started',start.toLocaleString()]);}
  const diagnosticValues=[];
  const transfer=item.transferDiagnostics;
  if(transfer&&Number.isInteger(transfer.configuredMax)) {
   diagnosticValues.push(['Configured maximum',localNumber(transfer.configuredMax)],
     ['Active HTTP requests',localNumber(transfer.activeHttpRequests)],
     ['Peak HTTP requests',localNumber(transfer.peakHttpRequests)],
     ['HTTP body read (this attempt)',formatSize(transfer.bodyBytesRead)],
     ['Retry body read (this attempt)',formatSize(transfer.retryBodyBytesRead)]);
  } else if(Number.isInteger(state.settings?.segments)&&state.settings.segments>0)diagnosticValues.push(['Configured default connections',String(state.settings.segments)]);
  if(item.cleanupPending)diagnosticValues.push(['Temporary files','Cleanup pending']);
  if(item.actualSha256&&/^[a-f0-9]{64}$/i.test(item.actualSha256))diagnosticValues.push(['Calculated SHA-256',item.actualSha256]);
  if(item.sha256&&/^[a-f0-9]{64}$/i.test(item.sha256))diagnosticValues.push(['Expected SHA-256',item.sha256]);
  if(item.singleConnection)diagnosticValues.push(['Transfer mode','Single stream']);
  else if(item.parts?.length)diagnosticValues.push(['Planned ranges',String(item.parts.length)]);
  const diagnosticShape=JSON.stringify([diagnosticValues.map(([key])=>key),locale()]);
  if(diagnostics.dataset.shape!==diagnosticShape){
   diagnostics.dataset.shape=diagnosticShape;diagnostics.replaceChildren(...diagnosticValues.map(([k,v])=>kv(k,v)));
  }else diagnosticValues.forEach(([,value],i)=>textValue(diagnostics.children[i].lastChild,value));
  const shape=JSON.stringify(values.map(([key])=>key));
  if(metrics.dataset.shape!==shape){
   metrics.dataset.shape=shape;
   metrics.replaceChildren(...values.map(([k,v])=>kv(k,v)));
  }else values.forEach(([,value],i)=>textValue(metrics.children[i].lastChild,value));
  if(mode==='Parts'){
   const partsShape=JSON.stringify([item.id,g?.entries.map(x=>[x.item.id,x.item.fileName]),g?.allEntries.length,item.total,item.parts?.map(p=>[p.start,p.end]),locale()]);
   if(section.dataset.shape!==partsShape){
    section.dataset.shape=partsShape;
    const label=el('span','v2-details-note',g?t('Archive package')+' · '+g.name+' · '+packageScopeLabel(g):item.parts?.length?'Transfer byte ranges':'No matching archive parts.');
    section.replaceChildren(label);
    if(g)for(const {item:p} of g.entries) {
      const button=command(p.fileName,'chevron',()=>selectRow(p.id,{openDetails:true}));
      button.title=p.fileName;button.dir='ltr';section.append(button);
    }
    // The archive list is distinct from this selected file's HTTP ranges.
    // The engine exposes planned offsets, not per-range live state.
    if(item.parts?.length){
     if(g)section.append(el('span','v2-details-note v2-segment-heading','Transfer byte ranges'));
     renderSegments(item);
    }
   }
  }
  const actionShape=JSON.stringify([item.id,item.fileName,item.status,item.error,item.url,item.mirrorUrl,item.actualSha256,item.sha256,destination]);
  if(controls.dataset.shape===actionShape)return;
  controls.dataset.shape=actionShape;
  nameActions.replaceChildren(command('Copy filename','clipboard',()=>void copyPropertyValue(item.fileName)));
  const source=[];
  if(item.mirrorUrl||item.url)source.push(command('Copy source URL','clipboard',()=>void copyPropertyValue(item.mirrorUrl||item.url)));
  if(api?.OpenDownloadInBrowser&&(item.url||item.mirrorUrl))source.push(command('Open link','external',()=>task('OpenDownloadInBrowser',item.id)));
  sourceActions.replaceChildren(...source);
  const folder=[];
  if(destination)folder.push(command('Copy folder path','clipboard',()=>void copyPropertyValue(destination)));
  if(item.status==='completed'&&api?.ShowFile)folder.push(command('Open folder','folder',()=>task('ShowFile',item.id)));
  folderActions.replaceChildren(...folder);
  errorActions.replaceChildren(...(item.status==='error'?[
    command('Copy error details','clipboard',()=>copy(item.error)),
    command('Retry','v2-retry',()=>runRows('Resume',[item]))
  ]:[]));
  const more=[];
  if(item.actualSha256&&/^[a-f0-9]{64}$/i.test(item.actualSha256))more.push(command('Copy calculated SHA-256','clipboard',()=>void copyPropertyValue(item.actualSha256)));
  if(item.sha256&&/^[a-f0-9]{64}$/i.test(item.sha256))more.push(command('Copy expected SHA-256','clipboard',()=>void copyPropertyValue(item.sha256)));
  let windows,open;
  if(item.status==='completed'&&api?.OpenFile){open=command('Open file','file',()=>task('OpenFile',item.id));more.push(open);}
  if(item.status==='completed'&&api?.ShowWindowsProperties){
   windows=command('Windows Properties…','file',()=>task('ShowWindowsProperties',item.id));more.push(windows);
  }
  controls.replaceChildren(...more);
  if(windows||open)enableCompletedFileActions({windows,open},item,()=>panel.isConnected&&controls.dataset.shape===actionShape);
 }
 const tip=el('div','v2-name-tip');tip.setAttribute('role','tooltip');tip.hidden=true;document.body.append(tip);
 let hoveredName=null;
 function hideTip(){tip.hidden=true;hoveredName=null;}
 const list=$('download-list');
 // The track follows the translated label widths at the current CSS font size.
 // Measure once per locale/theme font and after fonts settle; the chosen width
 // applies to every row, not whichever job most recently updated.
 let statusMetricsKey='';
 function measureCompactStatus(force=false){
  const sample=list.querySelector('.v2-state-pill');
  const css=getComputedStyle(sample||pane);
  const family=sample?css.fontFamily:css.getPropertyValue('--v2-font').trim()||css.fontFamily;
  const size=sample?css.fontSize:css.getPropertyValue('--v2-caption').trim()||'13px';
  const font='400 '+size+' '+family, key=locale()+'|'+font;
  if(!force&&key===statusMetricsKey)return;
  statusMetricsKey=key;
  const ctx=document.createElement('canvas').getContext('2d');if(!ctx)return;
  ctx.font=font;
  const longest=Math.max(...[...Object.values(statuses),'Waiting','Ready to start','Needs review','Retry pending','Checking file'].map(label=>ctx.measureText(t(label)).width));
  pane.style.setProperty('--v2-compact-status-width',Math.ceil(longest+14+7+4)+'px');
 }
 document.fonts?.ready?.then(()=>measureCompactStatus(true));
 window.addEventListener('resize',()=>measureCompactStatus());
 new MutationObserver(()=>measureCompactStatus(true)).observe(document.documentElement,{attributes:true,attributeFilter:['lang','data-theme']});
 const compactInspector=matchMedia('(max-width:1279px), (max-height:739px)');
 let compactOpen=false,compactRowID='';
 const syncCompactInspector=()=>{
   const next=compactInspector.matches&&!pane.hidden&&!panel.hidden;
   pane.classList.toggle('v2-compact-inspector-open',next);
   for(const node of [pane.querySelector('.v2-download-top'),toolbar,pane.querySelector('.table-wrap')])if(node)node.inert=next;
   if(next&&!compactOpen){compactRowID=detailsID||selectedItems()[0]?.id||'';$('close-details').focus({preventScroll:true});}
   if(!next&&compactOpen&&panel.hidden&&!pane.hidden){const row=[...list.querySelectorAll('.download-row')].find(r=>r.dataset.id===compactRowID);(row||list).focus({preventScroll:true});}
   compactOpen=next;
 };
 compactInspector.addEventListener('change',()=>{syncDock();syncCompactInspector()});
 pane.addEventListener('keydown',e=>{if(compactOpen&&e.key==='Escape'){e.preventDefault();e.stopPropagation();closeDetailsAndRestore();}},true);
 pane.addEventListener('pointerover',e=>{
   const target=e.target.closest('[data-v2-tip]');
   if(!target||target===hoveredName||!$('download-context')?.hidden)return;
   const errorContext=target.classList.contains('v2-row-error');
   hoveredName=target;tip.toggleAttribute('data-no-translate',!errorContext);
   tip.textContent=target.dataset.v2Tip;
   tip.dir=errorContext?document.documentElement.dir:'ltr';tip.hidden=false;
   const box=target.getBoundingClientRect(),width=tip.offsetWidth,height=tip.offsetHeight;
   tip.style.left=Math.max(8,Math.min(box.left,innerWidth-width-8))+'px';
   tip.style.top=Math.max(8,Math.min(box.bottom+6,innerHeight-height-8))+'px';
 });
 pane.addEventListener('pointerout',e=>{if(hoveredName&&!hoveredName.contains(e.relatedTarget))hideTip();});
 list.addEventListener('scroll',hideTip,{passive:true});
 panel.addEventListener('scroll',hideTip,{passive:true});
 // A long-name tooltip must never sit behind or over the file context menu.
 pane.addEventListener('contextmenu',hideTip,true);
 pane.addEventListener('pointerdown',hideTip,true);
 renderSelected=function(visible=visibleDownloads()){
  originalRenderSelected(visible);
  const items=selectedItems(visible);
  const bulk=v2SelectionMode&&singleCurrent===null;
  pane.classList.toggle('v2-bulk-select-mode',bulk);
  selectionModeButton.setAttribute('aria-pressed',String(bulk));
  const label=t('Select files');textValue(selectionModeButton.querySelector('span'),label);selectionModeButton.setAttribute('aria-label',label);selectionModeButton.title=label;
  pauseAll.hidden=resumeAll.hidden=bulk&&selectedIds.size>0;
  const showActions=bulk&&items.length>0&&items.some(i=>canPause(i)||canResume(i)||canStartHeld(i));
  toolbar.querySelector('.transfer-actions').hidden=!showActions;
  const hiddenSelected=Math.max(0,selectedIds.size-items.length);
  contextual.hidden=!bulk||!selectedIds.size;
  clearSelection.hidden=!(bulk&&(selectedIds.size>1||hiddenSelected>0));
  const selectedLabel=t('{total} selected').replace('{total}',localNumber(items.length));
  const hiddenLabel=' · '+localNumber(hiddenSelected)+' '+t('hidden by filters');
  textValue($('selection-count'),bulk&&selectedIds.size?selectedLabel+(hiddenSelected?hiddenLabel:''):'');$('selection-count').title=$('selection-count').textContent;
  headlineTotal=visible.length;
  headlineFiltered=Boolean(query||typeFilter.value!=='all');queryReset.hidden=!query;
  renderWorkspaceSummary();
  if(!panel.hidden){
    const filename=$('details-title'), item=items[0];
    if(item)filename.dataset.v2Tip=item.fileName;
    for(const id of ['detail-url','detail-path']){const field=$(id); field.removeAttribute('title');if(field.textContent)field.dataset.v2Tip=field.textContent;}
  }
  showDetailsV2();syncCompactInspector();
 };
 renderCounts=function(){
   const counts=originalRenderCounts();
   measureCompactStatus();
   pauseAll.hidden=resumeAll.hidden=v2SelectionMode&&singleCurrent===null&&selectedIds.size>0;pauseAll.disabled=sourcePause.disabled;
   resumeAll.disabled=sourceResume.disabled;
   const waiting=typeof historyPending==='function'&&historyPending();
   const active=blankTotals();let activeCount=0;
  for(const item of state.items){
   if(activeTransfer(item)){activeCount++;accumulate(active,item);}
  }
  lastFilterCounts=counts;
  updateStatusCounts(counts,waiting);
  if(!filterPanel.hidden){markChoices(typeChoices,typeFilter.value);markChoices(sortChoices,sortKey);}
  direction.disabled=!sortKey;
  const dirText=sortDir<0?'Descending':'Ascending';
  if(direction.dataset.direction!==dirText){
   direction.dataset.direction=dirText;
   direction.querySelector('span').textContent=dirText;
   direction.title=dirText;
   direction.setAttribute('aria-label',dirText);
  }
   if(!$('downloads-screen').hidden)textValue(speed,waiting?'—':formatSpeed(active.speed));
   headlineLoading=waiting;
   const workerLabel=state.items.some(i=>activeTransfer(i)&&window.ywdMediaParentSuppressChild?.(i))?'Active file and source transfer progress':'Active download progress';
   textValue(progressLabel,t(workerLabel));bar.setAttribute('aria-label',t(workerLabel));
   const known=!waiting&&active.size&&!active.unknown;
   bar.hidden=!waiting&&!activeCount;
   hero.classList.toggle('v2-idle-transfer',!waiting&&!activeCount);
   progressMetric.removeAttribute('aria-hidden');
   hero.classList.toggle('v2-no-progress-total',!known);
   textValue(summary,!waiting&&!activeCount?t('No active downloads'):waiting?'—':formatSize(active.bytes)+' / '+(active.unknown?'—':formatSize(active.size)));
   const remaining=!waiting&&!active.unknown&&active.size&&active.speed
    ?formatETA({status:'downloading',total:active.size,downloaded:active.bytes,speed:active.speed}):'—';
   if(etaMetric.hidden!==(remaining==='—'))etaMetric.hidden=remaining==='—';
   textValue(eta,remaining);
   if(known){
    const percent=Math.min(100,active.bytes/active.size*100);
    if(bar.value!==percent||!bar.hasAttribute('value'))bar.value=percent;
   }else if(waiting||activeCount){
    if(bar.hasAttribute('value'))bar.removeAttribute('value');
   }else if(bar.value!==0||!bar.hasAttribute('value'))bar.value=0;
   refreshFormatters();
   textValue(progressText,known?percentages.format(bar.value/100):'—');
   overallChart.setRate(waiting?0:active.speed,waiting?'loading':'overall',waiting,activeCount>0);
 };
 }
 window.addEventListener('ywd:design-v2',activate,{once:true});
})();
