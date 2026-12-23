'use strict';

(() => {
 const root=document.documentElement;
 window.ywdDesignV2Shell=true;
 window.ywdDesignV2Navigate=(next,onEntered)=>switchView(next,onEntered);
 const directions=new Set(['fa','ar']);
 const strings=(source)=>window.ywdDesignV2LocaleCopy?.[root.lang]?.get(source)||source;
 function ui(tag,cls='',copy=''){
  const node=document.createElement(tag);node.className=cls;
  if(copy)node.textContent=copy;
  return node;
 }
 function labeled(node,label){node.setAttribute('aria-label',label);node.title=label;return node}
 function activation(){
  const controls=document.querySelector('.window-controls');
  const bar=controls?.parentElement, rail=document.querySelector('.rail'), menu=document.querySelector('.app-menu');
  if(!bar||!rail||!menu)return;
  // Retain original command elements and their listeners as the single action source.
  const legacy=[...menu.querySelectorAll('[data-command]')];
  const command=(name)=>legacy.find(button=>button.dataset.command===name)?.click();
  menu.classList.add('v2-legacy-menu');
  menu.setAttribute('aria-hidden','true');
  menu.inert=true;
  const tooltip=ui('span','v2-shell-tooltip');tooltip.id='v2-shell-tooltip';
  tooltip.setAttribute('role','tooltip');tooltip.hidden=true;document.body.append(tooltip);
  let tooltipControl=null,tooltipTimer=0;
  function hideTip(){clearTimeout(tooltipTimer);tooltip.hidden=true;if(tooltipControl?.getAttribute('aria-describedby')===tooltip.id)tooltipControl.removeAttribute('aria-describedby');tooltipControl=null;}
  const tooltipSelector='.v2-rail-shell button,.v2-window-actions button,.v2-command-close,.v2-queue-plus,.row-action,#detail-properties,#close-details,.v2-queue-card-action,.scheduler-queue-button,.v2-queue-overflow summary,.v2-paste-group-expand,.v2-overflow,.download-context button:is([title],[data-v2-native-title]),.select-trigger .select-value';
  function showTip(control,keyboard){
   const label=control.matches('.select-value')?(control.scrollWidth>control.clientWidth?control.textContent:''):(control.title||control.dataset.v2NativeTitle||control.getAttribute('aria-label'));
   if(!label||control.disabled)return;hideTip();tooltipControl=control;
   if(control.title){control.dataset.v2NativeTitle=control.title;control.removeAttribute('title');}
   tooltipTimer=setTimeout(()=>{
    if(tooltipControl!==control||!control.isConnected)return;
    const rect=control.getBoundingClientRect();
    const modal=control.closest('dialog[open]');
    // Tooltips within a top-layer dialog must belong to that dialog.
    (modal||document.body).append(tooltip);
    tooltip.textContent=label;tooltip.hidden=false;
    const bounds=tooltip.getBoundingClientRect();
    const x=Math.max(8,Math.min(innerWidth-bounds.width-8,rect.left+(rect.width-bounds.width)/2));
    const y=rect.bottom+bounds.height+15>innerHeight?rect.top-bounds.height-7:rect.bottom+7;
    tooltip.style.left=x+'px';tooltip.style.top=Math.max(8,y)+'px';
    if(!control.hasAttribute('aria-describedby'))control.setAttribute('aria-describedby',tooltip.id);
   },keyboard?100:430);
  }
  document.addEventListener('pointerover',e=>{const target=e.target.closest?.(tooltipSelector);if(target&&target!==tooltipControl&&(!e.relatedTarget||!target.contains(e.relatedTarget)))showTip(target,false);});
  document.addEventListener('pointerout',e=>{if(tooltipControl?.contains(e.target)&&!tooltipControl.contains(e.relatedTarget))hideTip();});
  document.addEventListener('focusin',e=>{if(e.target.matches?.(tooltipSelector)&&e.target.matches(':focus-visible'))showTip(e.target,true);});
  document.addEventListener('focusout',e=>{if(e.target===tooltipControl)hideTip();});
  document.addEventListener('pointerdown',hideTip,{capture:true});
  document.addEventListener('keydown',e=>{if(e.key==='Escape')hideTip();},true);
  window.addEventListener('resize',hideTip);
  document.addEventListener('scroll',hideTip,{capture:true,passive:true});
  const palette=ui('dialog','v2-palette');
  palette.id='v2-command-palette';
  palette.setAttribute('aria-labelledby','v2-commands-title');
  const head=ui('header','v2-command-head');
  const promptLabel=ui('h2','v2-command-title','Commands');promptLabel.id='v2-commands-title';
  const close=labeled(ui('button','v2-command-close'),'Close');
  close.type='button';close.append(icon('close'));
  const prompt=labeled(ui('input','v2-command-input'),'Search or paste a link');
  prompt.placeholder='Search or paste a link';prompt.autocomplete='off';prompt.dir='auto';
  const list=ui('div','v2-command-list');list.id='v2-command-options';
  list.setAttribute('role','listbox');labeled(list,'Commands');
  prompt.setAttribute('role','combobox');prompt.setAttribute('aria-autocomplete','list');prompt.setAttribute('aria-controls',list.id);prompt.setAttribute('aria-expanded','true');
  const description=ui('footer','v2-command-foot','Use ↑ ↓ to move · Enter to open · Esc to close');
  head.append(promptLabel,close);palette.append(head,prompt,list,description);document.body.append(palette);
  const title=ui('button','v2-title-search');
  title.type='button';title.setAttribute('aria-haspopup','dialog');labeled(title,'Search or paste a link (Ctrl+K)');
  title.append(icon('magnify'),ui('span','','Search or paste a link'),ui('kbd','','Ctrl K'));
  title.classList.add('v2-search-trigger');
  const overflow=labeled(ui('button','v2-overflow'),'App menu');overflow.type='button';overflow.setAttribute('aria-haspopup','dialog');
  // Three-dot icon uses the existing vector icon set.
  overflow.append(icon('more'));
  // Recompose the shell at V2 activation; the existing native buttons keep their listeners.
  const titleActions=ui('div','v2-window-actions');titleActions.append(overflow,controls);
  bar.classList.add('v2-window-bar');bar.append(title,titleActions);
  const addQueue=labeled(ui('button','v2-queue-plus'),'Create queue');addQueue.type='button';addQueue.append(icon('plus'));
  const queue=$('open-named-queues'), unit=ui('div','v2-queue-nav');queue.before(unit);unit.append(queue,addQueue);
  addQueue.addEventListener('click',()=>window.ywdDesignV2Queues?.create());
  const brand=$('app-version'); if(brand)brand.classList.add('v2-title-version');
  const resultsToolbar=document.querySelector('.toolbar-actions');
  if(resultsToolbar)$('downloads-screen').querySelector('.action-strip')?.append(resultsToolbar);
  const identity=bar.querySelector('.window-title');identity?.classList.add('v2-window-identity');if(brand)identity?.append(brand);
  const knownQueues=ui('div','v2-sidebar-queues');
  knownQueues.setAttribute('role','group');knownQueues.setAttribute('aria-label','Queues');
  const queueRegion=ui('section','v2-queue-region');queueRegion.append(unit,knownQueues);
  const primaryNav=rail.querySelector('#navigation'), utilities=rail.querySelector('nav[aria-label="Preferences"]')||rail.querySelector('nav:last-of-type');
  const footer=rail.querySelector('.rail-bottom');
  // Collections organize; queues execute ordered downloads. Give each a
  // distinct semantic glyph that remains recognizable in the compact rail.
  const svgNS='http://www.w3.org/2000/svg',symbols=document.querySelector('svg defs')||document.getElementById('i-layers')?.parentElement;
  function semanticSymbol(id,d){if(!symbols||document.getElementById(id))return;const symbol=document.createElementNS(svgNS,'symbol'),path=document.createElementNS(svgNS,'path');symbol.id=id;symbol.setAttribute('viewBox','0 0 24 24');path.setAttribute('d',d);symbol.append(path);symbols.append(symbol)}
  semanticSymbol('i-v3-collection-folder','M3 6h7l2 3h9v12H3zM15 10v7l2-1.6 2 1.6v-7');
  semanticSymbol('i-v3-queue-clock','M3 5h14M3 10h10M3 15h7M3 20h7M18 12a5 5 0 1 0 0 10 5 5 0 0 0 0-10m0 2v3l2 1');
  queue.querySelector('svg use')?.setAttribute('href','#i-v3-queue-clock');
  const workspaceNav=ui('div','v2-rail-workspace');
  const group=(caption,content)=>{const section=ui('section','next-nav-section');if(caption)section.append(ui('h2','next-nav-caption',caption));section.append(content);return section};
  const collectionButton=primaryNav.querySelector('[data-view="collections"]');
  collectionButton?.querySelector('svg use')?.setAttribute('href','#i-v3-collection-folder');
  const collectionNav=ui('nav');collectionNav.setAttribute('aria-label','Collections');if(collectionButton)collectionNav.append(collectionButton);
  workspaceNav.append(group('Downloads',primaryNav),group('Collections',collectionNav),group('',queueRegion));
  const appNav=ui('div','v2-rail-utilities');appNav.append(group('Tools',utilities),footer);
  rail.classList.add('v2-rail-shell');rail.append(workspaceNav,appNav);
  for(const [key,name] of [['all','v2-grid'],['downloading','download'],['completed','v2-done'],['updates','refresh']]){
   const symbol=rail.querySelector(`button[data-view="${key}"] svg use`);
   if(symbol)symbol.setAttribute('href','#i-'+name);
  }
  const statusBar=ui('footer','v2-global-status');
  const statusMark=ui('span','v2-global-mark');statusMark.append(icon('download'));
  const active=ui('span','v2-global-active'), waiting=ui('span','v2-global-waiting');
  const speed=ui('span','v2-global-speed');speed.dir='ltr';speed.dataset.noTranslate='';active.dataset.noTranslate='';waiting.dataset.noTranslate='';
  const activity=ui('div','v2-global-counts');
  activity.append(statusMark,active,waiting);
  speed.classList.add('v2-technical','v2-metric');
  const historyNote=ui('span','v2-history-note v2-history-indicator');
  historyNote.hidden=true;historyNote.setAttribute('role','status');
  statusBar.append(activity,speed,historyNote);
  document.querySelector('.main').append(statusBar);
  let numberFormat=new Intl.NumberFormat(root.lang||'en'), numberLocale=root.lang;
  const text=(node,value)=>{if(node.textContent!==value)node.textContent=value};
  const knownButtons=new Map();
  let railState='';
  const updateChrome=()=>{
   const jobs=state.items||[], queues=state.queues||[];
   const showHistoryNote=root.dataset.historyState==='paging'&&jobs.length>0;
   historyNote.hidden=!showHistoryNote;
   if(showHistoryNote)text(historyNote,strings('Loading more downloads…'));
   if(root.lang!==numberLocale){
    numberLocale=root.lang;
    numberFormat=new Intl.NumberFormat(numberLocale||'en');
   }
   let running=0,started=0,bytesPerSecond=0;
   const counts=new Map();
   for(const job of jobs){
    if(job.status==='downloading'){running++;bytesPerSecond+=Math.max(0,Number(job.speed)||0);}
    if(job.status==='queued'||job.queueHeld)started++;
    if(job.queueId)counts.set(job.queueId,(counts.get(job.queueId)||0)+1);
   }
   const logical=logicalCounts();
   const unknown=historyTotalsUnknown();
   text(active,unknown?shellPhrase('History incomplete'):shellPhrase('{active} active',{active:logical.downloading}));
   text(waiting,unknown?'':shellPhrase('{waiting} queued · {paused} paused',{waiting:logical.queued,paused:logical.paused}));
   waiting.hidden=unknown;
   text(speed,'↓ '+formatSpeed(bytesPerSecond));
   const signature=JSON.stringify([numberLocale,queues.map(q=>[q.id,q.name,counts.get(q.id)||0])]);
   if(signature!==railState){
    railState=signature;
    const queueIDs=new Set();
    for(const [index,q] of queues.entries()){
     queueIDs.add(q.id);
     let entry=knownButtons.get(q.id);
     if(!entry){
      const item=labeled(ui('button','nav-btn v2-saved-queue'),q.name);item.type='button';item.setAttribute('data-no-translate','');
      const name=ui('span','v2-queue-name',q.name);name.dataset.noTranslate='true';name.dir='auto';
      const count=ui('span','nav-number');
      item.append(icon('folder'),name,count);
      item.addEventListener('click',()=>window.ywdDesignV2Queues?.open(q.id));
      entry={item,name,count};
      knownButtons.set(q.id,entry);
     }
     if(entry.name.textContent!==q.name){
      text(entry.name,q.name);
      entry.item.setAttribute('aria-label',q.name);
      if(entry.item.dataset.v2NativeTitle)entry.item.dataset.v2NativeTitle=q.name;
      else entry.item.title=q.name;
     }
     text(entry.count,numberFormat.format(counts.get(q.id)||0));
     const current=knownQueues.children[index];
     if(current!==entry.item)knownQueues.insertBefore(entry.item,current||null);
    }
    for(const [id,entry] of knownButtons)if(!queueIDs.has(id)){entry.item.remove();knownButtons.delete(id);}
   }
   knownQueues.hidden=!queues.length;
   if(palette.open&&lastAvailability!==availability())showResults(prompt.value);
  };
  window.ywdDesignV2UpdateShell=updateChrome;
  let result=[], at=0, opener=null, initial='', lastAvailability='';
  const availability=()=>legacy.map(button=>button.disabled?'0':'1').join('');
  function normalized(s){return String(s??'').normalize('NFKC').toLocaleLowerCase().trim()}
  function finish(entry){
   // A transfer can finish while the palette is open. Never close the
   // palette or dispatch an action that has become unavailable.
   if(entry.available&&!entry.available()){showResults(prompt.value);return;}
   opener=null;palette.close();entry.run?.();
  }
  function searchFiles(value){const apply=()=>{const field=$('search');field.value=value;field.dispatchEvent(new Event('input',{bubbles:true}));title.focus()};if($('downloads-screen').hidden)switchView('all',apply);else apply()}
  function findURL(value){try{const u=new URL(value);return ['http:','https:'].includes(u.protocol)&&!u.username&&!u.password?u.href:''}catch(_){return ''}}
  function openLink(value){window.ywdOpenExplicitLink?.(value)}
  function showResults(value){
   const key=normalized(value), match=(s)=>normalized(s).includes(key);
   lastAvailability=availability();
   const actions=legacy.filter(b=>!b.disabled).map(b=>{const label=b.querySelector('span')?.textContent||b.textContent.trim();return {label,group:b.closest('details')?.querySelector('summary span')?.textContent||'',available:()=>!b.disabled,run:()=>command(b.dataset.command)}});
   const extra=[['Open queues',()=>switchView('queue-overview')],['Create queue',()=>window.ywdDesignV2Queues?.create()]];
   for(const [label,run] of extra)actions.push({label,run});
   actions.push(...(window.ywdNextCommands?.()||[]));
   result=actions.filter(a=>!key||match(a.label)||match(strings(a.label))||(!a.userData&&match(window.ywdNextLocaleCopy?.[root.lang]?.get(a.label)))||match(a.group));
   if(key){const href=findURL(value.trim());if(href)result.unshift({label:'Open this link',detail:href,run:()=>openLink(href)});else result.push({label:'Match downloads',detail:value.trim(),run:()=>searchFiles(value.trim())});}
   at=0;list.replaceChildren();
   if(!result.length){list.append(ui('div','v2-no-commands','No matching commands'));return}
   result.forEach((entry,index)=>{
    const {label,detail,group}=entry;
    const item=ui('div','v2-command-row');item.id='v2-command-'+index;item.setAttribute('role','option');
    const caption=ui('span','',label);if(entry.userData)caption.setAttribute('data-no-translate','');item.append(caption);
    if(detail||group){const label2=ui('small','',detail||group);if(detail)label2.dir='auto';item.append(label2)}
    item.addEventListener('pointerdown',e=>e.preventDefault());
    item.addEventListener('click',()=>finish(entry));list.append(item);
   });
   paint(false);
  }
  function paint(scroll=true){[...list.children].forEach((el,i)=>el.setAttribute('aria-selected',String(i===at)));const current=list.children[at];if(current){prompt.setAttribute('aria-activedescendant',current.id);if(scroll)current.scrollIntoView({block:'nearest'})}else prompt.removeAttribute('aria-activedescendant')}
  function show(source,value=''){
   if(palette.open)return; opener=source;initial=value;
   palette.showModal();prompt.value=initial;showResults(initial);prompt.focus();
  }
  title.addEventListener('click',()=>show(title,$('search').value));
  overflow.addEventListener('click',()=>show(overflow));
  close.addEventListener('click',()=>palette.close());
  palette.addEventListener('close',()=>opener?.focus({preventScroll:true}));
  palette.addEventListener('click',e=>{if(e.target===palette){const r=palette.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)palette.close()}});
  prompt.addEventListener('input',()=>showResults(prompt.value));
  prompt.addEventListener('keydown',e=>{
   if(e.key==='ArrowDown'||e.key==='ArrowUp'){
    e.preventDefault();if(!result.length)return;at=(at+(e.key==='ArrowDown'?1:-1)+result.length)%result.length;paint();
   }else if(e.key==='Enter'&&result[at]){e.preventDefault();finish(result[at])}
  });
  document.addEventListener('keydown',e=>{
   if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'&&!document.querySelector('dialog[open]:not(.v2-queues-page):not(#v2-command-palette)')){
    e.preventDefault();if(palette.open)palette.close();else show(title,$('search').value);
   }
  });
  const switchRTL=()=>{root.dir=directions.has(root.lang)?'rtl':'ltr'};
  new MutationObserver(switchRTL).observe(root,{attributes:true,attributeFilter:['lang']});switchRTL();
  ['#detail-url','#detail-path','#detail-name','#properties-url','#properties-folder','#properties-name','#settings-download-dir','#settings-programs-dir','#settings-proxy'].forEach(sel=>document.querySelector(sel)?.setAttribute('dir','ltr'));
  const updateLink=document.querySelector('[data-view="updates"]'), updates=$('update-notice');
  if(updateLink&&updates){
   const showDot=()=>{updateLink.classList.toggle('v2-update-available',!updates.hidden)};
   new MutationObserver(showDot).observe(updates,{attributes:true,attributeFilter:['hidden']});showDot();
  }
  root.classList.add('v2-shell-ready');
 }
 window.addEventListener('ywd:design-v2',activation,{once:true});
})();
