'use strict';
(()=>{
 if(!document.querySelector('.main')||queueCompanion||propertiesCompanion)return;
 const n=(tag,text='')=>{const x=document.createElement(tag);if(text)x.textContent=text;return x};
 const b=(text,action,primary=false)=>{const x=n('button',text);x.type='button';x.className=primary?'next-primary':'next-button';x.onclick=action;return x};
 const field=(title,x)=>{const l=n('label');l.className='next-field';l.append(n('span',title),x);return l};
 const select=(options,value)=>{const s=n('select');s.dataset.nativeSelect='';for(const [v,t] of options)s.append(new Option(t,v));s.value=value??options[0][0];return s};
 const check=(title)=>{const x=n('input');x.type='checkbox';x.setAttribute('aria-label',title);return x};
 const call=async(method,...args)=>{if(!api?.[method])throw Error('Available in the installed application.');return api[method](...args)};
 const err=e=>e?.message||String(e);
 let artObserver=null,artToken='',artGeneration=0,artCache=new Map(),artQueue=new Set(),artActive=new Set();
 let validationTimer=null,validationRevision=0,validationInFlight=null,validationRequested=false,inspectedId='',focusAnchorId='',pendingRetryId='' ,lastChosenId='',planRows=new Map(),inspector,workspace,detailBack,overrideField,scopeLabel,scopeReset,selectionSummary,planStatus,folderLine,excludeUnavailable,validationError='',mediaControls;
 let playlistToolbar,playlistSearchLine,playlistSelectionLine,playlistMore,playlistMoreActions,playlistMoreButton, inspectorScope='item', listAnchor=null, directoryOverrides=new Map(), batchOutputAction,globalOptionsAction,inspectorBack,issueLine,detailDirectory,detailDirectoryInput,inspectorSettings,sharedMediaCount=0,pagerStatus,closeReview,destinationCopy,destinationPreview;
 let mounted=false,receiptShown=false,snapshot=null,poll=null,serial=0,page=0,selected=new Set(),overrides=new Map(),confirmedPreview=null,panel,list,summary,linksInput,search,mode,preference,containerFormat,destination,priority,confirm,previewButton,analyze,cancel,master,prev,next,all,clear,folderMode,folderName,numbering,duplicates,queue,retry,footer,inline=null,starting=false,submitting=false,seedSelection=false,timing='now',timingMenu,nowButton,holdButton,queueButton,timingReason,queueField,timingHelp;
 const busy=()=>starting||submitting||['pending','resolving','cancelling','submitting','analyzing','working'].includes(snapshot?.state);
 const ready=x=>x.status==='ready'&&(x.direct||(x.result?.formats||[]).some(f=>f.downloadable&&!f.processingRequired));
 const size=25,currentPreset=()=>mode.value==='auto'&&preference.value==='recommended'&&containerFormat.value==='original'?{name:'Batch preference',namingTemplate:'{title}.{ext}'}:({name:'Batch preference',mode:mode.value==='auto'?'':mode.value,preference:['up1080','strict1080'].includes(preference.value)?'compatible':preference.value,outputFormat:containerFormat.value,maxHeight:mode.value!=='audio-only'&&['up1080','strict1080'].includes(preference.value)?1080:0,namingTemplate:'{title}.{ext}'});
 // Stable source identities are independent of focus, filtering and row recycling.
 function deriveReview(filtered=matches(),visible=filtered.slice(page*size,(page+1)*size)){
  const items=snapshot?.items||[],intended=items.filter(x=>selected.has(x.id)),eligible=intended.filter(ready);
  const choiceRows=eligible.slice().sort((a,b)=>(a.position||0)-(b.position||0));
  const pending=intended.filter(x=>!ready(x)),blocked=eligible.filter(x=>planRows.get(x.id)?.eligible===false);
  const problems=[...pending,...blocked],problemIDs=new Set(problems.map(x=>x.id)),readyRows=eligible.filter(x=>!problemIDs.has(x.id));
  const unavailable=items.filter(x=>!ready(x)&&!['waiting','resolving'].includes(x.status)),inspecting=items.filter(x=>['waiting','resolving'].includes(x.status));
  const filteredIDs=new Set(filtered.map(x=>x.id)),visibleIDs=new Set(visible.map(x=>x.id)),checkedVisible=visible.filter(x=>ready(x)&&selected.has(x.id)),eligibleVisible=visible.filter(ready);
  return {items,intended,eligible,choiceRows,pending,blocked,problems,readyRows,unavailable,inspecting,filteredIDs,visibleIDs,checkedVisible,eligibleVisible,
    hidden:intended.filter(x=>!filteredIDs.has(x.id)).length,offPage:intended.filter(x=>filteredIDs.has(x.id)&&!visibleIDs.has(x.id)).length,
    choices:choiceRows.map(x=>({id:x.id,formatId:overrides.get(x.id)||'',...(directoryOverrides.get(x.id)?{directory:directoryOverrides.get(x.id)}:{})}))};
 }
 const choiceList=()=>deriveReview().choices;
 const request=choices=>({choices,preset:currentPreset(),exactHeight:preference.value==='strict1080'?1080:0,directory:destination.value.trim(),priority:priority.value,folderMode:folderMode.value,folderName:folderName.value.trim(),numberItems:numbering.checked,duplicateAction:duplicates.value,hold:timing==='list',queueId:timing==='queue'?queue.value:''});
 const retryablePlan=()=>[...planRows.values()].some(r=>!r.eligible&&/expired|inspect again|identify the source again/i.test(r.message||''));
 const selectedItems=()=>deriveReview().eligible;
 const holdEligible=item=>{
  if(item.direct)return true;
  const formats=(item.result?.formats||[]).filter(f=>f.downloadable&&!f.processingRequired),override=overrides.get(item.id);
  if(override)return formats.some(f=>f.id===override&&f.canHold===true);
  // A shared non-original policy may choose a derivative even if Original is available.
  return preference.value==='original'&&formats.some(f=>f.canHold===true&&f.mode===mode.value&&(containerFormat.value==='original'||containerFormat.value===f.extension));
 };
 const timingIssue=(items=selectedItems())=>{
  if(timing==='list'&&items.some(x=>!holdEligible(x)))return 'Choose a verified publisher Original for each selected media item, or Download now. Other delayed media is unavailable.';
  if(timing==='queue'&&(items.some(x=>!x.direct)))return 'Media cannot be safely queued for later. Select only direct files or choose Download now.';
  if(timing==='queue'&&!queue.value)return 'Choose an existing queue.';
  return '';
 };
 const timingCaption=(count)=>timing==='list'?(count===1?'Add to list':'Add '+count+' to list'):timing==='queue'?(queue.value?'Add '+count+' to '+queue.selectedOptions[0].textContent:'Add to queue'):(count===1?'Download now':'Download '+count+' now');
 function updateTiming(items=selectedItems()){
  const holdBlocked=items.some(x=>!holdEligible(x)),queueBlocked=items.some(x=>!x.direct)||queue.options.length<2;
  const alternatives=Boolean(items.length)&&(!holdBlocked||!queueBlocked||timing!=='now');
  timingMenu.hidden=!alternatives;if(!alternatives)timingMenu.open=false;
  nowButton.disabled=busy();holdButton.disabled=busy()||holdBlocked;queueButton.disabled=busy()||queueBlocked;
  holdButton.title=holdBlocked?'Only direct files and explicitly selected verified publisher originals can start later.':'Save selected items for manual start.';
  queueButton.title=queueBlocked?'Only direct files and an existing queue are supported.':'Choose an existing queue.';timingHelp.textContent=[holdBlocked?'Manual start supports direct files and verified publisher originals only.':'',queueBlocked?'Queues support direct files and require an existing queue.':''].filter(Boolean).join(' ');timingHelp.hidden=!timingHelp.textContent;
  for(const [which,button] of [['now',nowButton],['list',holdButton],['queue',queueButton]])button.setAttribute('aria-pressed',String(which===timing));
  queueField.hidden=timing!=='queue';queue.disabled=busy()||queueBlocked;
  const q=(inline?.queues||[]).find(q=>q.id===queue.value);
  const nextStart=q?.scheduledAt||(q?.weeklySchedule?.localTime?q.weeklySchedule.nextAt:'');
  const nextStop=q?.stopAt||(!q?.weeklySchedule?.localTime?q?.weeklySchedule?.nextAt:'');
  const behavior=q?.running?'May start immediately':nextStart?'Next start: '+new Date(nextStart).toLocaleString():'Starts when you start the queue'+(nextStop?' · Next stop: '+new Date(nextStop).toLocaleString():'');
  const issue=timingIssue(items);timingReason.textContent=issue|| (timing==='list'?'Ready to start manually. Nothing starts until you choose Start.':timing==='queue'?'Queue '+(queue.selectedOptions[0]?.textContent||'the selected queue')+' · '+behavior:'');
  if(timing==='now')timingReason.textContent='';
  if(!confirmedPreview)confirm.textContent=items.length?timingCaption(items.length):'Choose items';
  return issue;
 }
 const signature=()=>JSON.stringify([snapshot?.token,request(choiceList())]);
 const safeTitle=x=>{if(x.result?.title)return x.result.title;try{const u=new URL(x.url);return decodeURIComponent(u.pathname.split('/').pop())||u.hostname}catch{return 'Link'}};const matches=()=>{const q=search.value.trim().toLowerCase();return(snapshot?.items||[]).filter(x=>[safeTitle(x),x.message,x.status].join(' ').toLowerCase().includes(q))};
 function resetArtwork(token=''){artObserver?.disconnect();artObserver=null;artToken=token;artGeneration++;artCache.clear();artQueue.clear();artActive=new Set()}
 const placeholderIcon=kind=>{const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('fill','none');svg.setAttribute('stroke','currentColor');svg.setAttribute('stroke-width','1.65');svg.setAttribute('stroke-linecap','round');svg.setAttribute('stroke-linejoin','round');svg.setAttribute('aria-hidden','true');const path=document.createElementNS(svg.namespaceURI,'path');path.setAttribute('d',({file:'M5 3h9l5 5v13H5z M14 3v6h5 M9 13h6 M9 17h6',video:'M3 5h18v14H3z M7 5v14 M17 5v14 M3 10h4 M3 15h4 M17 10h4 M17 15h4',audio:'M9 18V5l10-2v13 M9 18a3 2 0 1 1-3-2h3 M19 16a3 2 0 1 1-3-2h3',folder:'M3 6h7l2 3h9v11H3z'})[kind]||'');svg.append(path);return svg};
 const vettedImage=value=>typeof value==='string'&&value.length<=1500000&&/^data:image\/(?:png|jpeg|webp);base64,[A-Za-z0-9+/=]+$/.test(value);
 const artElement=id=>[...list.querySelectorAll('.next-batch-row')].find(row=>row.dataset.entryId===id)?.querySelector('.next-batch-art');
 function paintArtwork(el,data){if(!el||!vettedImage(data))return;const cover=n('img');cover.loading='lazy';cover.alt='';cover.src=data;cover.onerror=()=>{if(cover.isConnected)el.replaceChildren(placeholderIcon(el.dataset.kind))};el.replaceChildren(cover)}
 function rememberArtwork(id,data){artCache.delete(id);artCache.set(id,vettedImage(data)?data:'');let total=[...artCache.values()].reduce((sum,v)=>sum+v.length,0);while(artCache.size>25||total>12_000_000){const old=artCache.keys().next().value;total-=artCache.get(old).length;artCache.delete(old)}}
 function pumpArtwork(){if(!api?.MediaBatchThumbnail||!snapshot||!['review','resolving'].includes(snapshot.state))return;while(artActive.size<3&&artQueue.size){const id=artQueue.values().next().value;artQueue.delete(id);if(artCache.has(id)||artActive.has(id))continue;const generation=artGeneration,token=artToken,active=artActive;active.add(id);void call('MediaBatchThumbnail',token,id).then(data=>{if(generation===artGeneration&&token===snapshot?.token){rememberArtwork(id,data);paintArtwork(artElement(id),data)}}).catch(()=>{if(generation===artGeneration)rememberArtwork(id,'')}).finally(()=>{active.delete(id);if(generation===artGeneration)pumpArtwork()})}}
 function observeArtwork(){artObserver?.disconnect();artQueue.clear();if(!api?.MediaBatchThumbnail||!window.IntersectionObserver||!snapshot||!['review','resolving'].includes(snapshot.state))return;const generation=artGeneration;artObserver=new IntersectionObserver(entries=>{if(generation!==artGeneration)return;for(const entry of entries){const id=entry.target.dataset.entryId;if(entry.isIntersecting&&id){if(artCache.has(id))paintArtwork(artElement(id),artCache.get(id));else if(!artActive.has(id))artQueue.add(id)}else artQueue.delete(id)}pumpArtwork()},{root:list,rootMargin:`${Math.max(1,list.clientHeight)}px 0px`,threshold:0});for(const row of list.querySelectorAll('.next-batch-row[data-artwork=true]'))artObserver.observe(row)}
 let titleCounts=new Map();const displayTitle=item=>{const title=safeTitle(item);return item?.position&&(snapshot?.collectionName||(titleCounts.get(title)||0)>1)?item.position+'. '+title:title};
 const sourceName=item=>{try{return new URL(item.url).hostname}catch{return item.result?.source||''}};
 const duration=seconds=>{const t=Math.floor(seconds||0);return t?`${t>=3600?Math.floor(t/3600)+':':''}${t>=3600?String(Math.floor(t/60)%60).padStart(2,'0'):Math.floor(t/60)}:${String(t%60).padStart(2,'0')}`:''};
 const renderStats=(stats,item,plan)=>{stats.replaceChildren();const dur=duration(item?.result?.durationSeconds);if(dur){const time=n('bdi',dur);time.dir='ltr';stats.append(time)}if(plan?.sizeBytes){if(dur)stats.append(document.createTextNode(' · '));const metric=n('bdi',formatSize(plan.sizeBytes));metric.dir='ltr';stats.append(metric)}else if(!dur&&item?.direct){stats.append(n('span','Size unknown'))}};
 const directFormats=item=>(item?.result?.formats||[]).filter(f=>f.downloadable&&!f.processingRequired);
 // The item panel is a view over the current filtered/page-visible IDs,
 // not an implicit selection or the last focused row. Retry and preview
 // callbacks only replace their metadata snapshot; they cannot restore an
 // obsolete inspected identity when the user has edited the filter.
 const visibleItems=()=>matches().slice(page*size,(page+1)*size);
 const currentItem=()=>visibleItems().find(i=>i.id===inspectedId);
 const isPlaylist=()=>Boolean(snapshot?.collectionName||inline?.name);
 function reconcileInspection(visible){
  const retained=visible.some(i=>i.id===inspectedId);
  if(!retained){
   inspectedId='';
   if(inspectorScope==='item')workspace.classList.remove('show-item-detail');
  }
  if(inspectorScope==='item'&&visible.length===1)inspectedId=visible[0].id;
  if(focusAnchorId&&!visible.some(i=>i.id===focusAnchorId))focusAnchorId='';
 }
 function invalidate(){previewButton.hidden=true;validationRevision++;clearTimeout(validationTimer);confirmedPreview=null;planRows.clear();validationError='';confirm.disabled=true;panel.querySelector('#next-media-batch-preview')?.remove();
  // The pending plan must not leave the old filename/estimated size visible.
  // Remove only plan-owned display data; keep row/check/focus identity intact.
  if(list){for(const row of list.querySelectorAll('.next-batch-row')){row.querySelectorAll('.next-batch-output,.next-batch-error').forEach(x=>x.remove());const stats=row.querySelector('.next-batch-stats'),item=snapshot?.items?.find(i=>i.id===row.dataset.entryId);if(stats)renderStats(stats,item,null)}}
  inspector?.querySelectorAll('.next-batch-planned-output,.next-batch-plan-error').forEach(x=>x.remove());if(snapshot?.state==='review')schedulePreview();}

 function schedulePreview(){clearTimeout(validationTimer);if(!snapshot||busy()||snapshot.state!=='review'||!choiceList().length||timingIssue())return;const revision=validationRevision;validationTimer=setTimeout(()=>{if(revision===validationRevision)void runPreview()},200);if(planStatus){planStatus.textContent='Checking selections…';excludeUnavailable.hidden=true;}}
 function setMembership(item,checked,range=false,fromCheckbox=false){
  if(!ready(item)||busy())return;freezeReviewHeight();
  const ordered=matches().filter(ready),at=ordered.findIndex(x=>x.id===item.id),from=ordered.findIndex(x=>x.id===lastChosenId);
  if(range&&from>=0&&at>=0)for(const x of ordered.slice(Math.min(at,from),Math.max(at,from)+1))checked?selected.add(x.id):selected.delete(x.id);
  else checked?selected.add(item.id):selected.delete(item.id);
  lastChosenId=item.id;invalidate();updateItems(item.id,fromCheckbox?'checkbox':'row');
 }
 function excludeIntent(id){freezeReviewHeight();selected.delete(id);invalidate();updateItems()}
 function isRetryable(item){return !item.direct&&(['failed','duplicate','unavailable'].includes(item.status)||/expired|inspect again|identify the source again/i.test(planRows.get(item.id)?.message||''))}
 async function retryReview(id=''){
  if(!snapshot||busy())return;
  const method=id&&api.RetryMediaBatchItem?'RetryMediaBatchItem':'RetryMediaBatch';
  if(!api[method]){summary.textContent='Review these links again in a new batch.';return}
  const seq=++serial,token=snapshot.token;pendingRetryId=id||'*';clearTimeout(poll);invalidate();panel.querySelector('#next-media-batch-receipts')?.remove();seedSelection=false;starting=true;updateSummary();
  try{const response=await call(method,token,...(method==='RetryMediaBatchItem'?[id]:[]));
   if(serial!==seq){await call('CancelMediaBatch',response.token).catch(()=>{});return}
   // Do not automatically select newly recovered items or discard an already
   // chosen identity that is now unavailable. The new review must resolve it.
   starting=false;applySnapshot(response)
  }catch(e){if(serial===seq){starting=false;pendingRetryId='';updateSummary();planStatus.textContent=err(e)}}
  finally{if(serial===seq)starting=false}
 }
 const useInlineInspector=()=>workspace.clientWidth<693||Boolean(inline?.dialog.classList.contains('next-mixed-small'));
 function focusItem(id,showMobile=false,focusDOM=false){
  if(!visibleItems().some(item=>item.id===id))return;
  if(showMobile&&useInlineInspector()&&!workspace.classList.contains('show-item-detail'))listAnchor={page,filter:search.value,scroll:list.scrollTop};
  inspectedId=id;inspectorScope='item';
  for(const row of list.querySelectorAll('.next-batch-row'))row.classList.toggle('is-focused',row.dataset.entryId===id);
  updateInspector();if(showMobile&&useInlineInspector()){workspace.classList.add('show-item-detail');detailBack.focus({preventScroll:true});return}
  if(focusDOM){focusAnchorId=id;[...list.querySelectorAll('.next-batch-row')].find(r=>r.dataset.entryId===id)?.focus({preventScroll:true});}
 }
 function navigateRow(item,key,range=false){
  const ordered=matches();let idx=ordered.findIndex(x=>x.id===item.id);
  if(key==='Home')idx=0;else if(key==='End')idx=ordered.length-1;else idx=Math.max(0,Math.min(ordered.length-1,idx+(key==='ArrowDown'?1:-1)));
  const target=ordered[idx];if(!target)return;
  if(range&&ready(target)){freezeReviewHeight();
   if(!lastChosenId)lastChosenId=item.id;
   const from=ordered.findIndex(x=>x.id===lastChosenId);
   if(from>=0){for(const x of ordered.slice(Math.min(from,idx),Math.max(from,idx)+1))if(ready(x))selected.add(x.id);invalidate();}
  }
  inspectedId=target.id;focusAnchorId=target.id;inspectorScope='item';page=Math.floor(idx/size);updateItems(target.id,'row');
  [...list.querySelectorAll('.next-batch-row')].find(r=>r.dataset.entryId===target.id)?.scrollIntoView({block:'nearest'});
 }
 // Keep the original option values and change handlers as the single
 // source of truth for preview invalidation and cross-field constraints.
 function batchChoices(title,control,name){
  const group=n('fieldset');group.className='batch-choices';
  control.hidden=true;group.append(n('legend',title),control);
  for(const option of control.options){
   const label=n('label'),radio=n('input');
   radio.type='radio';radio.name=name;radio.value=option.value;
   radio.addEventListener('change',()=>{
    if(!radio.checked)return;
    control.value=radio.value;
    control.dispatchEvent(new Event('change',{bubbles:true}));
   });
   label.append(radio,n('span',option.textContent));group.append(label);
  }
  return group;
 }
 function syncBatchChoices(){
  for(const group of mediaControls.querySelectorAll('.batch-choices')){
   const control=group.querySelector('select');
   group.querySelectorAll('input').forEach((radio,i)=>{
    radio.checked=radio.value===control.value;
    radio.disabled=busy()||control.disabled||control.options[i].disabled;
   });
  }
 }

 function openScope(scope){if(useInlineInspector()&&!workspace.classList.contains('show-item-detail'))listAnchor={page,filter:search.value,scroll:list.scrollTop};inspectorScope=scope;updateInspector();workspace.classList.add('show-item-detail');inspector.scrollTop=0;inspectorBack.hidden=scope==='item';if(scope!=='item')inspectorBack.focus();}
 function updateInspector(){
  const view=deriveReview(),media=view.eligible.filter(x=>!x.direct),item=currentItem(),individual=inspectorScope==='item'&&item&&!item.direct&&ready(item);
  if(inspectorScope==='bulk'&&media.length<2)inspectorScope='item';
  const bulk=inspectorScope==='bulk',global=inspectorScope==='global';
  inspector.dataset.inspectedId=inspectorScope==='item'&&item?item.id:'';
  inspector.dataset.scope=inspectorScope;
  // Empty filtered list is one workspace-wide state. Keep bulk/global
  // scopes available, but don't duplicate a no-match message in the item panel.
  inspector.hidden=inspectorScope==='item'&&!view.visibleIDs.size;
  if(inspector.hidden)workspace.classList.remove('show-item-detail');
  const focusMedia=individual?item:null;
  inspectorBack.hidden=inspectorScope==='item';detailBack.hidden=inspectorScope!=='item';
  inspectorSettings.hidden=!global;detailDirectory.hidden=!item||!item.direct||inspectorScope!=='item'||!ready(item);
  if(!detailDirectory.hidden&&detailDirectory.dataset.id!==item.id){detailDirectory.dataset.id=item.id;detailDirectoryInput.value=directoryOverrides.get(item.id)||''}
  detailDirectoryInput.disabled=busy();scopeLabel.hidden=!focusMedia;scopeLabel.textContent=focusMedia?'Edit output':'';
  scopeReset.hidden=!bulk||!media.some(x=>overrides.has(x.id));
  mediaControls.hidden=!bulk;if(bulk)syncBatchChoices();overrideField.hidden=true;
  const chips=inspector.querySelector('.next-batch-format-chips');chips.hidden=!focusMedia;chips.setAttribute('aria-label',focusMedia?'Available outputs for '+safeTitle(focusMedia):'Available outputs');
  const automatic=mode.value==='auto'&&preference.value==='recommended'&&containerFormat.value==='original';
  const actualAuto=focusMedia&&!overrides.has(focusMedia.id)?directFormats(focusMedia).find(f=>f.id===planRows.get(focusMedia.id)?.formatId):null;
  const defaultChoice=automatic?(actualAuto?'Auto · '+(actualAuto.label||actualAuto.extension):'Recommended'):'Use shared preference';
  const choices=focusMedia?[['',defaultChoice],...directFormats(focusMedia).map(f=>[f.id,f.label||f.extension])]:[];
  const chipKey=JSON.stringify([focusMedia?.id,choices]);
  if(chips.dataset.key!==chipKey){chips.dataset.key=chipKey;chips.replaceChildren(...choices.map(([id,label])=>{const btn=b(label,()=>{if(busy()||inspectorScope!=='item'||currentItem()?.id!==focusMedia.id)return;if(id)overrides.set(focusMedia.id,id);else overrides.delete(focusMedia.id);invalidate();updateItems()});btn.dataset.formatId=id;return btn}));}
  for(const btn of chips.children){btn.setAttribute('aria-pressed',String((overrides.get(focusMedia?.id)||'')===btn.dataset.formatId));btn.disabled=busy()}
  const planned=item&&planRows.get(item.id),fileDetails=inspector.querySelector('.next-batch-item-detail');
  const detailKey=JSON.stringify([inspectorScope,item?.id,item?.status,item?.message,planned,Boolean(item&&selected.has(item.id)),busy(),media.map(x=>[x.id,overrides.has(x.id)]),view.problems.map(x=>x.id)]);
  if(fileDetails.dataset.key!==detailKey){
   fileDetails.dataset.key=detailKey;fileDetails.replaceChildren();
   if(bulk||global){const title=n('strong',bulk?'Edit output for '+media.length+' videos':'Review options');fileDetails.append(title);if(bulk)fileDetails.append(n('small',media.filter(x=>overrides.has(x.id)).length+' individual overrides retained. Direct files are not changed.'))}
   else if(item){
    const title=n('strong',displayTitle(item));title.title=safeTitle(item);title.dir='auto';title.dataset.noTranslate='';const sub=n('small',[item.result?.creator,sourceName(item),duration(item.result?.durationSeconds)].filter(Boolean).join(' · '));fileDetails.append(title,sub);
    if(planned?.fileName&&planned.fileName!==safeTitle(item)){const name=n('p');const outputName=n('bdi',planned.fileName);outputName.dir='ltr';outputName.dataset.noTranslate='';name.append(n('span','Output:'),document.createTextNode(' '),outputName);name.className='next-batch-planned-output';name.title=planned.finalPath||planned.fileName;fileDetails.append(name)}
    else if(!planned&&ready(item)&&selected.has(item.id)){const pending=n('p','Checking output…');pending.className='next-batch-plan-pending';fileDetails.append(pending)}
    if(!ready(item)||planned&&!planned.eligible){
     const note=n('p',planned?.message||item.message||'Unavailable');if(ready(item))note.className='next-batch-plan-error';fileDetails.append(note);
     if(isRetryable(item))fileDetails.append(b('Retry',()=>retryReview(item.id)));
     if(planned&&!planned.eligible&&item.direct&&/Filename already exists|conflicts with another selected/i.test(planned.message||''))fileDetails.append(b('Keep both filenames',()=>{duplicates.value='keep';invalidate();updateItems()}));
     if(planned&&!planned.eligible&&!item.direct&&ready(item))fileDetails.append(b('Change format',()=>{chips.querySelector('button')?.focus();chips.scrollIntoView({block:'nearest'})}));
     if(selected.has(item.id))fileDetails.append(b('Exclude this item',()=>excludeIntent(item.id)));
    }
   }else if(view.filteredIDs.size)fileDetails.append(n('p','Select a visible row to inspect it.'));
  }
 }
 function updateItems(refocus='',focusKind='row'){if(!snapshot||receiptShown)return;const filtered=matches(),limit=Math.max(0,Math.ceil(filtered.length/size)-1);page=Math.min(limit,Math.max(0,page));const visible=filtered.slice(page*size,(page+1)*size),scroll=list.scrollTop,active=document.activeElement,previous=list.contains(active)?active?.closest('.next-batch-row')?.dataset.entryId:'',previousKind=active?.matches('input[type=checkbox]')?'checkbox':active?.matches('summary')?'menu':'row';reconcileInspection(visible);list.replaceChildren();
  for(const item of visible){const row=n('div');row.className='next-batch-row';row.dataset.entryId=item.id;row.tabIndex=0;row.setAttribute('aria-label',safeTitle(item));row.classList.toggle('is-focused',item.id===inspectedId);row.classList.toggle('is-checked',selected.has(item.id));
   const usable=ready(item),checked=check('Select '+safeTitle(item));checked.checked=selected.has(item.id);checked.disabled=!usable||busy();checked.onclick=e=>{e.stopPropagation();setMembership(item,checked.checked,e.shiftKey,true)};const checkTarget=n('label');checkTarget.className='next-batch-check-target';checkTarget.append(checked);
   if(!usable){const reason=item.message||item.status||'Unavailable';checked.title=reason;checkTarget.title=reason}
   const meta=n('div'),subject=safeTitle(item),planned=planRows.get(item.id),title=n('strong',displayTitle(item));title.dataset.noTranslate='';title.title=subject;title.dir='auto';meta.className='next-batch-meta';
   const byline=item.result?.creator||(!snapshot.collectionName||item.direct?sourceName(item):'');const status=n('small');status.className='next-batch-subtitle';if(!usable)status.append(n('span',item.message||item.status));else if(byline){const who=n('bdi',byline);who.dir='auto';who.dataset.noTranslate='';status.append(who)}if(planned&&(!planned.eligible||planned.fileName!==subject)){if(status.childNodes.length)status.append(document.createTextNode(' · '));const exactFormat=planned.eligible&&!item.direct&&planned.fileName?.replace(/\.[^.]+$/,'')===subject?directFormats(item).find(f=>f.id===planned.formatId):null;const output=n('bdi',planned.eligible?(exactFormat?.label||planned.fileName):planned.message||'Unavailable');output.className=planned.eligible?'next-batch-output':'next-batch-error';output.dir=planned.eligible?'ltr':'auto';output.title=planned.finalPath||output.textContent;status.append(output)}meta.append(title,status);if(!status.childNodes.length)status.hidden=true;
   const kind=item.direct?'file':item.result?.kind==='audio'?'audio':'video',art=n('span');art.className='next-batch-art next-batch-placeholder';art.dataset.kind=kind;art.append(placeholderIcon(kind));art.setAttribute('aria-hidden','true');row.dataset.artwork=String(Boolean(item.artwork));if(artCache.has(item.id))paintArtwork(art,artCache.get(item.id));else paintArtwork(art,item.result?.thumbnail);
   const stats=n('small');stats.className='next-batch-stats';renderStats(stats,item,planned);row.append(checkTarget,art,meta,stats);
   const actions=n('details'),menuTrigger=n('summary','⋯');menuTrigger.setAttribute('aria-label','Actions for '+subject);actions.className='next-batch-row-menu';actions.append(menuTrigger);if(usable){actions.append(b('Only this item',()=>{selected.clear();selected.add(item.id);invalidate();focusItem(item.id);updateItems(item.id)}),b('Item details',()=>focusItem(item.id,true)));}else if(!item.direct&&api?.OpenMediaBatchSource)actions.append(b('Open source',async()=>{try{await call('OpenMediaBatchSource',snapshot.token,item.id)}catch(e){summary.textContent=err(e)}}));if(isRetryable(item))actions.append(b('Retry',()=>retryReview(item.id)));
   if(planned&&!planned.eligible&&usable)actions.append(b(item.direct?'Resolve conflict':'Change format',()=>focusItem(item.id,true)),b('Exclude this item',()=>excludeIntent(item.id)));
   if(!usable&&selected.has(item.id))actions.append(b('Exclude this item',()=>excludeIntent(item.id)));
   if(actions.children.length>1)row.append(actions);
   row.onclick=e=>{if(!e.target.closest('button,input,label,details'))focusItem(item.id,true,true)};
   row.onfocus=e=>{if(e.target===row){focusAnchorId=item.id;inspectedId=item.id;inspectorScope='item';for(const r of list.querySelectorAll('.next-batch-row'))r.classList.toggle('is-focused',r.dataset.entryId===item.id);updateInspector()}};
   row.addEventListener('focusin',()=>{focusAnchorId=item.id});row.onkeydown=e=>{if(e.target!==row)return;if(e.key===' '&&usable){e.preventDefault();setMembership(item,!selected.has(item.id),e.shiftKey)}else if(e.key==='Enter'){e.preventDefault();focusItem(item.id,true)}else if(['ArrowDown','ArrowUp','Home','End'].includes(e.key)){e.preventDefault();navigateRow(item,e.key,e.shiftKey)}};list.append(row)
  }
  if(!visible.length){const empty=n('div');empty.className='next-batch-empty';empty.append(n('p','No matching results.'),b('Clear filter',()=>{search.value='';page=0;updateItems();search.focus({preventScroll:true})}));list.append(empty)}prev.disabled=page===0;next.disabled=page===limit;prev.hidden=next.hidden=pagerStatus.hidden=limit===0;pagerStatus.textContent='Page '+(page+1)+' of '+(limit+1);search.hidden=(snapshot.items||[]).length<=2&&!search.value&&!isPlaylist();all.hidden=limit===0&&!search.value;list.scrollTop=scroll;const restore=refocus||previous;if(restore&&active!==search){const el=[...list.querySelectorAll('.next-batch-row')].find(x=>x.dataset.entryId===restore);if(el){const kind=refocus?focusKind:previousKind;const target=kind==='checkbox'?el.querySelector('input[type=checkbox]'):kind==='menu'?el.querySelector('summary')||el:el;target.focus({preventScroll:true})}}updateSummary(filtered,visible);observeArtwork()
 }
 function updateSummary(filtered=matches(),visible=filtered.slice(page*size,(page+1)*size)){
  if(receiptShown)return;
  const view=deriveReview(filtered,visible),chosenItems=view.eligible,chosen=view.checkedVisible.length,eligible=view.eligibleVisible;
  master.checked=eligible.length>0&&chosen===eligible.length;master.indeterminate=chosen>0&&!master.checked;master.disabled=!eligible.length||busy();
  master.setAttribute('aria-label',search.value?'Select visible':filtered.length>size?(isPlaylist()?'Select this page':'Select page'):'Select all available');
  master.parentElement.lastElementChild.textContent=master.getAttribute('aria-label');
  all.hidden=filtered.length<=size&&!search.value;all.textContent='Select all available ('+view.items.filter(ready).length+')';all.disabled=busy()||!view.items.some(ready);
  clear.disabled=busy()||!view.intended.length;
  summary.textContent=(view.problems.length?view.readyRows.length+' ready · '+view.problems.length+' needs a decision':view.intended.length+' selected')+
   (view.hidden&&!isPlaylist()?' · '+view.hidden+' hidden selected':'')+(view.offPage?' · '+view.offPage+' on other pages':'')+(view.unavailable.length?' · '+view.unavailable.length+' unavailable':'')+(view.inspecting.length?' · '+view.inspecting.length+' inspecting':'');
  selectionSummary.hidden=!(view.hidden||view.offPage);selectionSummary.textContent=isPlaylist()?(view.hidden?'Show '+view.hidden+' hidden':'Show '+view.offPage+' on other pages'):'Reveal selected';
  const mediaCount=chosenItems.filter(x=>!x.direct).length;batchOutputAction.hidden=mediaCount<2;batchOutputAction.textContent=(isPlaylist()?'Edit ':'Edit output for ')+mediaCount+' videos';batchOutputAction.disabled=busy();
  if(inline)inline.heading.textContent=snapshot?.collectionName||('Review '+view.items.length+(view.items.length===1?' item':' items'));
  const issue=updateTiming(chosenItems);confirm.disabled=!confirmedPreview||busy()||Boolean(issue)||!!view.problems.length||!view.choices.length||confirmedPreview?.signature!==signature();
  confirm.hidden=!view.intended.length;cancel.disabled=!busy()||submitting||!snapshot;cancel.hidden=cancel.disabled;
  retry.disabled=busy()||(!retryablePlan()&&!view.items.some(isRetryable));retry.hidden=retry.disabled;
  const first=view.problems[0];issueLine.hidden=!first;const firstReason=first?(planRows.get(first.id)?.message||first.message||'Inspection unavailable.'):'';
  // This line always names the blocked intended ID, never a separate failed discovery.
  const key=JSON.stringify([first?.id,firstReason,view.problems.length]);
  if(issueLine.dataset.key!==key){issueLine.dataset.key=key;issueLine.replaceChildren();if(first){
   const brief=/Filename already exists or conflicts with another selected item/i.test(firstReason)?'Filename conflict':firstReason;const gotoIssue=()=>{let idx=matches().findIndex(x=>x.id===first.id);if(idx<0){search.value='';idx=matches().findIndex(x=>x.id===first.id)}if(idx>=0){page=Math.floor(idx/size);updateItems();[...list.querySelectorAll('.next-batch-row')].find(r=>r.dataset.entryId===first.id)?.scrollIntoView({block:'nearest'});}focusItem(first.id,true,true)};
   const label=b('',gotoIssue);if(view.problems.length>1)label.append(n('span',view.problems.length+' need decisions'),document.createTextNode(' · '));const name=n('bdi',displayTitle(first));name.dir='auto';name.dataset.noTranslate='';label.append(name,document.createTextNode(' — '),n('span',brief));label.title=firstReason;label.className='next-batch-issue-title';
   issueLine.append(label,b(first.direct?'Resolve conflict':'Inspect item',gotoIssue),b('Exclude this item',()=>excludeIntent(first.id)));
  }}
  if(snapshot?.state==='review'&&!view.intended.length)planStatus.textContent='Choose at least one item';else if(issue)planStatus.textContent=issue;else if(validationError)planStatus.textContent=validationError;
  if(inline)inline.back.disabled=submitting;closeReview.disabled=submitting;destinationCopy.disabled=!destination.value.trim()||busy();updateInspector();
  // Internal diagnostic snapshot is scoped to the current review, no source credentials.
  panel.dataset.reviewState=JSON.stringify({revision:validationRevision,focusedId:inspectedId,inspectedId,focusAnchorId,focusedControl:document.activeElement===search?'search':document.activeElement?.closest('.next-batch-row')?.dataset.entryId||'',focusControlKind:document.activeElement===search?'search':document.activeElement?.matches('input[type=checkbox]')?'checkbox':document.activeElement?.matches('.next-batch-row')?'row':document.activeElement?.matches('summary')?'menu':document.activeElement?.closest('.next-batch-inspector')?'inspector':'other',pendingRetryId,outputOverrides:[...overrides.entries()],intent:view.intended.map(x=>x.id),eligible:view.eligible.map(x=>x.id),needsDecision:view.problems.map(x=>x.id),hidden:view.hidden,rows:view.items.map(x=>({id:x.id,checked:selected.has(x.id),available:ready(x),status:x.status,validation:planRows.has(x.id)?planRows.get(x.id).eligible:null}))});
 }
 function applySnapshot(result){const initial=!snapshot;if(artToken!==result.token)resetArtwork(result.token);snapshot=result;if(!['pending','resolving','cancelling'].includes(result.state))pendingRetryId='';configurePlaylistToolbar(isPlaylist());titleCounts=new Map();for(const item of result.items||[]){const title=safeTitle(item);titleCounts.set(title,(titleCounts.get(title)||0)+1)}if(seedSelection&&snapshot.state==='review'){for(const item of snapshot.items.filter(ready))selected.add(item.id);seedSelection=false}if(initial&&!search.value&&!inspectedId)inspectedId=(snapshot.items.find(i=>i.url===inline?.focusedURL)||snapshot.items.find(i=>selected.has(i.id)&&!i.direct)||snapshot.items[0])?.id||'';updateItems();if(snapshot.state==='review'&&!confirmedPreview)schedulePreview();if(['pending','resolving','cancelling'].includes(snapshot.state)){clearTimeout(poll);const seq=serial;poll=setTimeout(async()=>{try{const next=await call('MediaBatch',result.token);if(seq===serial)applySnapshot(next)}catch(e){summary.textContent=err(e)}},500)}}
 async function start(links,token='',meta={}){
  if(!links.length||starting||submitting)return;
  const seq=++serial;receiptShown=false;workspace.classList.remove('show-receipt');master.parentElement.hidden=false;search.disabled=false;playlistMore.hidden=false;playlistMoreActions.hidden=true;playlistMoreButton.setAttribute('aria-expanded','false');clear.hidden=false;globalOptionsAction.hidden=false;closeReview.textContent='Cancel';closeReview.removeAttribute('aria-label');folderLine.hidden=false;planStatus.hidden=false;timingReason.hidden=false;resetArtwork();validationInFlight=null;validationRequested=false;mixedSetup();clearTimeout(poll);invalidate();snapshot=null;configurePlaylistToolbar(Boolean(inline?.name));panel.querySelector('#next-media-batch-receipts')?.remove();selected.clear();overrides.clear();directoryOverrides.clear();inspectorScope='item';listAnchor=null;inspectedId=focusAnchorId=pendingRetryId=lastChosenId='';workspace.classList.remove('show-item-detail');page=0;list.replaceChildren();summary.textContent='Inspecting selected media sources…';planStatus.textContent='Inspecting…';analyze.disabled=true;starting=true;seedSelection=Boolean(inline);
  folderName.value=meta.name||'';folderMode.value='base';folderName.disabled=true;folderName.closest('.next-field').hidden=true;folderMode.querySelector('[value="collection"]').disabled=false;numbering.checked=false;
  try{const response=inline&&!token?await call('StartMixedMediaBatch',links):await call('StartMediaBatch',links,token);
   if(seq!==serial){await call('CancelMediaBatch',response.token).catch(()=>{});return}
   if(response.collectionName)folderName.value=response.collectionName;if(inline)setNaturalRows((response.items||[]).length||links.length);starting=false;applySnapshot(response)
  }catch(e){if(seq===serial)summary.textContent=err(e)}
  finally{if(seq===serial){starting=false;analyze.disabled=false}}
 }
 function freezeReviewHeight(){if(!inline||inline.dialog.style.getPropertyValue('--mixed-initial-height'))return;inline.dialog.style.setProperty('--mixed-initial-height',String(Math.ceil(inline.dialog.getBoundingClientRect().height))+'px')}
 window.addEventListener('resize',()=>inline?.dialog.style.removeProperty('--mixed-initial-height'));
 function syncDestinationDisplay(){
  const raw=destination.value.trim();destination.title=raw;destinationPreview.title=raw;
  const slash=raw.includes('\\')?'\\':'/',parts=raw.split(/[\\/]+/).filter(Boolean);
  const root=raw.startsWith('\\\\')?'\\\\'+parts.slice(0,2).join('\\')+'\\':/^[a-z]:[\\/]/i.test(raw)?raw.slice(0,3):raw.startsWith('/')?'/':'';
  destinationPreview.textContent=parts.length>4?root+'…'+slash+parts.slice(-3).join(slash):raw;
  destinationPreview.hidden=!raw;
 }
 function setNaturalRows(count){if(!inline)return;inline.dialog.style.removeProperty('--mixed-initial-height');const capacity=Math.max(1,Math.min(7,count));inline.dialog.style.setProperty('--mixed-initial-rows',String(capacity));inline.dialog.classList.toggle('next-mixed-small',capacity<=2)}
 function mixedSetup(){if(inline){search.value='';mode.value='auto';preference.value='recommended';containerFormat.value='original';panel.querySelectorAll('details.next-batch-options').forEach(x=>x.open=false)}}
 async function runPreview(){if(timingIssue()||busy()||!choiceList().length||snapshot?.state!=='review')return;if(validationInFlight?.session===serial){validationRequested=true;return;}validationRequested=false;const token=snapshot.token,revision=validationRevision,session=serial,choices=choiceList(),sig=signature(),work={session};validationInFlight=work;confirm.disabled=true;try{
   const rows=api.PreviewMediaBatchRequest?await call('PreviewMediaBatchRequest',token,request(choices)):await call('PreviewMediaBatch',token,currentPreset(),choices);
   if(revision!==validationRevision||session!==serial||snapshot?.token!==token||sig!==signature())return;
   if(!Array.isArray(rows)||rows.length!==choices.length||new Set(rows.map(r=>r.id)).size!==rows.length||rows.some(r=>!choices.some(c=>c.id===r.id)))throw Error('The review did not return every selected item. Check again.');
   const eligible=rows.filter(r=>r.eligible),blocked=rows.filter(r=>!r.eligible);planRows=new Map(rows.map(r=>[r.id,r]));const tokens=new Set(rows.map(r=>r.planToken).filter(Boolean));if(tokens.size>1)throw Error('Review revision mismatch. Check again.');confirmedPreview=blocked.length||deriveReview().pending.length?null:{rows,signature:sig,planToken:[...tokens][0]||''};
   const bytes=eligible.reduce((t,r)=>t+(r.sizeBytes||0),0),unknown=eligible.filter(r=>!r.sizeBytes).length;
   const view=deriveReview();planStatus.replaceChildren();if(view.problems.length)planStatus.textContent='Resolve selected items before downloading.';else{if(bytes){const metric=n('bdi',formatSize(bytes));metric.dir='ltr';planStatus.append(metric)}if(unknown){if(bytes)planStatus.append(document.createTextNode(' + '));planStatus.append(n('span',unknown+' unknown size'+(unknown===1?'':'s')))}if(!bytes&&!unknown)planStatus.textContent='Ready'}excludeUnavailable.hidden=true;confirm.textContent=timingCaption(choices.length);confirm.disabled=!confirmedPreview;updateItems();
  }catch(e){if(revision===validationRevision&&session===serial){confirmedPreview=null;confirm.disabled=true;validationError=err(e);planStatus.textContent=validationError;excludeUnavailable.hidden=true;previewButton.hidden=false;previewButton.disabled=false;}}
  finally{if(validationInFlight===work){validationInFlight=null;if(validationRequested||revision!==validationRevision)schedulePreview();}}
 }
 function displayReceipt(receipt,submittedItems,after){const rows=Array.isArray(receipt)?receipt:receipt?.items||receipt?.receipts||[];inline?.onAccepted?.(rows.filter(x=>x.jobId).map(r=>submittedItems.find(x=>x.id===r.id)?.url).filter(Boolean));if(after)snapshot=after;receiptShown=true;summary.textContent=rows.filter(x=>x.jobId).length+' downloads accepted · '+rows.filter(x=>!x.jobId).length+' not added';const result=n('div');result.id='next-media-batch-receipts';for(const r of rows){const item=submittedItems.find(x=>x.id===r.id);const p=n('p',(item?safeTitle(item):r.id)+' · '+(r.jobId?'Added'+(r.fileName?' as '+r.fileName:''):r.message||r.status||'Not added'));p.dataset.noTranslate='';result.append(p)}list.replaceChildren(result);confirmedPreview=null;previewButton.hidden=true;previewButton.disabled=true;confirm.hidden=true;confirm.disabled=true;timingMenu.open=false;timingMenu.hidden=true;timingReason.hidden=true;queueField.hidden=true;folderLine.hidden=true;planStatus.hidden=true;excludeUnavailable.hidden=true;selected.clear();
  master.disabled=true;master.parentElement.hidden=true;search.hidden=true;search.disabled=true;playlistMore.hidden=true;playlistMoreActions.hidden=true;all.hidden=true;clear.hidden=true;selectionSummary.hidden=true;batchOutputAction.hidden=true;globalOptionsAction.hidden=true;retry.hidden=true;issueLine.hidden=true;prev.hidden=next.hidden=pagerStatus.hidden=true;workspace.classList.remove('show-item-detail');workspace.classList.add('show-receipt');closeReview.textContent='Close';closeReview.setAttribute('aria-label','Close review');closeReview.disabled=false;closeReview.focus({preventScroll:true});}
 async function submit(){if(submitting||timingIssue()||deriveReview().problems.length||!confirmedPreview||confirmedPreview.signature!==signature())return;submitting=true;resetArtwork(snapshot?.token||'');confirm.disabled=true;previewButton.disabled=true;if(inline)inline.back.disabled=true;planStatus.textContent='Submitting confirmed selection…';const token=snapshot.token,submittedItems=snapshot.items.slice(),choices=choiceList(),payload={...request(choices),planToken:confirmedPreview.planToken};
  try{const receipt=await call('ConfirmMediaBatch',token,payload);let after=null;try{after=await call('MediaBatch',token)}catch{}displayReceipt(receipt,submittedItems,after)}
  catch(e){try{const after=await call('MediaBatch',token);if(after.state==='submitted'){const ids=new Set(choices.map(c=>c.id)),rows=after.items.filter(r=>ids.has(r.id));if(rows.length===ids.size){displayReceipt(rows,submittedItems,after);return}}}catch{}planStatus.textContent='Submission status uncertain. Retry confirmation to retrieve the same receipt. '+err(e);confirm.disabled=false}
  finally{submitting=false;retry.disabled=receiptShown||busy()||!(snapshot?.items||[]).some(x=>['failed','duplicate','unavailable'].includes(x.status));retry.hidden=retry.disabled;if(inline)inline.back.disabled=false}
 }
 function configurePlaylistToolbar(enabled){
  if(!playlistToolbar||playlistToolbar.classList.contains('next-batch-playlist-controls')===enabled)return;
  const searchWasFocused=document.activeElement===search,anchor=search.selectionStart,end=search.selectionEnd;playlistMoreActions.hidden=true;playlistMoreButton.setAttribute('aria-expanded','false');
  playlistToolbar.classList.toggle('next-batch-playlist-controls',enabled);
  if(enabled){
   playlistSearchLine.append(search,playlistMore);playlistSelectionLine.append(master.parentElement,summary,selectionSummary,batchOutputAction);
   playlistMoreActions.append(all,clear,retry,globalOptionsAction);playlistToolbar.replaceChildren(playlistSearchLine,playlistSelectionLine);
  }else playlistToolbar.replaceChildren(master.parentElement,summary,search,all,clear,selectionSummary,retry,batchOutputAction,globalOptionsAction);
  if(searchWasFocused){search.focus({preventScroll:true});if(anchor!==null)try{search.setSelectionRange(anchor,end??anchor)}catch{}}
 }
 function mount(){if(mounted||!api?.StartMediaBatch)return;const host=document.querySelector('#next-media-panel');if(!host)return;mounted=true;
  panel=n('section');panel.hidden=true;panel.id='next-media-batch';panel.className='next-tools';const caption=n('p','Review up to 1000 explicitly selected links. Inspection uses three concurrent requests. Only available, reviewed formats can be downloaded.');caption.className='next-batch-standalone';panel.append(n('summary','Media batch review'),caption);
  linksInput=n('textarea');linksInput.rows=3;linksInput.placeholder='One media URL per line';linksInput.dir='ltr';search=n('input');search.placeholder='Filter batch results';search.setAttribute('aria-label','Filter media batch results');search.oninput=()=>{freezeReviewHeight();page=0;list.scrollTop=0;updateItems()};
  search.addEventListener('keydown',e=>{if(e.key==='Escape'&&search.value){e.preventDefault();e.stopPropagation();search.value='';page=0;list.scrollTop=0;updateItems();search.focus({preventScroll:true})}});
  analyze=b('Analyze batch',()=>start(linksInput.value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean)),true);analyze.classList.add('next-batch-standalone');
  cancel=b('Cancel batch analysis',async()=>{if(!snapshot)return;serial++;clearTimeout(poll);try{await call('CancelMediaBatch',snapshot.token);applySnapshot(await call('MediaBatch',snapshot.token));}catch(e){summary.textContent=err(e)}});cancel.disabled=true;
  summary=n('p');summary.setAttribute('role','status');list=n('div');list.id='next-media-batch-items';list.className='next-media-items';
  mode=select([['auto','Recommended for each item'],['video-audio','Video + Audio'],['audio-only','Audio only (including videos)'],['video-only','Video only']],'auto');preference=select([['recommended','Recommended'],['compatible','Compatible'],['strict1080','1080p only (strict)'],['up1080','Up to 1080p (allow lower)'],['best-quality','Best available actual format'],['original','Original']],'recommended');containerFormat=select([['original','Original stream'],['mp4','MP4'],['webm','WebM'],['mkv','MKV'],['mp3','MP3'],['m4a','M4A'],['opus','Opus'],['flac','FLAC'],['wav','WAV']],'original');destination=n('input');destination.dir='ltr';destination.placeholder='Default downloads folder';destination.setAttribute('aria-label','Save to');priority=select([['normal','Normal'],['high','High'],['low','Low']],'normal');folderMode=select([['base','Selected base folder'],['category','Existing category folder (choose its path)'],['collection','Create subfolder']],'base');folderMode.querySelector('[value="collection"]').disabled=false;folderName=n('input');folderName.placeholder='Collection name';numbering=check('Prefix original source position');duplicates=select([['','Skip conflicting existing files'],['keep','Download again with unique filename']],'');queue=select([['','Choose queue']],'');duplicates.setAttribute('aria-label','Existing files');queue.setAttribute('aria-label','Destination queue');
  for(const control of [mode,preference,containerFormat,destination,priority,folderMode,folderName,numbering,duplicates,queue])control.addEventListener('change',()=>{
   if(control===destination)return; // input already invalidated; blur must not replace the intended action
   if(control===mode&&mode.value==='auto'){preference.value='recommended';containerFormat.value='original'}
   // An untouched review uses each source's actual recommended representation.
   // Choosing a shared quality/container must only infer a type all selected
   // media actually offer; otherwise validation asks for an explicit common type.
   if((control===preference||control===containerFormat)&&mode.value==='auto'&&(preference.value!=='recommended'||containerFormat.value!=='original')){const media=selectedItems().filter(x=>!x.direct&&!overrides.has(x.id));const possible=['video-audio','audio-only','video-only'].filter(m=>media.length&&media.every(x=>directFormats(x).some(f=>f.mode===m)));if(possible.length)mode.value=possible[0]}
   if(mode.value==='audio-only'&&['up1080','strict1080'].includes(preference.value))preference.value='recommended';for(const value of ['up1080','strict1080'])preference.querySelector('[value="'+value+'"]').disabled=mode.value==='audio-only';syncBatchChoices();folderName.disabled=folderMode.value!=='collection';folderName.closest('.next-field').hidden=folderName.disabled;invalidate();updateSummary();});destination.addEventListener('input',()=>{syncDestinationDisplay();destinationCopy.disabled=!destination.value.trim();invalidate()});folderName.disabled=true;
  const settings=n('div');settings.className='next-form-grid';const pathRow=n('div');pathRow.className='next-mixed-path';const folderIcon=placeholderIcon('folder');folderIcon.classList.add('next-mixed-folder-icon');const pathValue=n('span');pathValue.className='next-mixed-path-value';destinationPreview=n('bdi');destinationPreview.className='next-mixed-path-preview';destinationPreview.dir='ltr';destinationPreview.dataset.noTranslate='';destinationPreview.setAttribute('aria-hidden','true');destinationPreview.hidden=true;pathValue.append(destination,destinationPreview);pathRow.append(folderIcon,pathValue,b('Change',async()=>{try{const value=await call('ChooseDirectory');if(value){destination.value=value;syncDestinationDisplay();destinationCopy.disabled=false;invalidate()}}catch(e){summary.textContent=err(e)}}));
  destinationCopy=b('Copy destination path',async()=>{try{if(!destination.value.trim())return;if(window.runtime?.ClipboardSetText)await window.runtime.ClipboardSetText(destination.value);else if(navigator.clipboard?.writeText)await navigator.clipboard.writeText(destination.value);else throw Error('Clipboard unavailable');}catch(e){summary.textContent=err(e)}});destinationCopy.disabled=true;
  queueField=field('Queue',queue);queueField.className+=' next-batch-inline-only';queueField.hidden=true;
  const options=n('section');options.className='next-batch-options';options.append(batchChoices('Common media type',mode,'batch-type'),batchChoices('Common quality',preference,'batch-quality'),field('Output format preference',containerFormat));const advanced=n('details');advanced.className='next-batch-options';advanced.append(n('summary','More options'),field('Physical folder organization',folderMode),field('Subfolder name',folderName),field('Prefix original source position',numbering),field('Existing files',duplicates),field('Priority',priority),destinationCopy);settings.append(advanced);inspectorSettings=settings;folderLine=field('Save to',pathRow);folderLine.className+=' next-batch-destination';mediaControls=options;scopeLabel=n('strong');scopeReset=b('Reset overrides',()=>{for(const item of selectedItems().filter(x=>!x.direct))overrides.delete(item.id);invalidate();updateItems()});overrideField=field('Item output',select([['','Use common preference']],''));overrideField.hidden=true;const itemFormats=n('div');itemFormats.className='next-batch-format-chips';itemFormats.setAttribute('role','group');options.append(scopeReset,overrideField);
  inspector=n('aside');inspector.className='next-batch-inspector';const itemDetail=n('div');itemDetail.className='next-batch-item-detail';
  const restoreFocus=()=>{workspace.classList.remove('show-item-detail');inspectorScope='item';updateInspector();if(listAnchor&&listAnchor.page===page&&listAnchor.filter===search.value)list.scrollTop=listAnchor.scroll;listAnchor=null;[...list.querySelectorAll('.next-batch-row')].find(r=>r.dataset.entryId===inspectedId)?.focus({preventScroll:true})};
  detailBack=b('Back to list',restoreFocus);detailBack.className+=' next-batch-detail-back';inspectorBack=b('Back',restoreFocus);inspectorBack.className+=' next-batch-scope-back';inspectorBack.hidden=true;
  detailDirectoryInput=n('input');detailDirectoryInput.dir='ltr';detailDirectoryInput.placeholder='Use shared destination';detailDirectoryInput.setAttribute('aria-label','Item destination override');
  detailDirectoryInput.addEventListener('input',()=>{const id=detailDirectory.dataset.id;if(currentItem()?.id!==id||inspectorScope!=='item'||busy())return;const v=detailDirectoryInput.value.trim();if(v)directoryOverrides.set(id,v);else directoryOverrides.delete(id);invalidate()});

  detailDirectory=field('Destination override',detailDirectoryInput);
  const chooseOverride=b('Choose folder',async()=>{const id=detailDirectory.dataset.id;try{const value=await call('ChooseDirectory');if(value&&currentItem()?.id===id){directoryOverrides.set(id,value);detailDirectoryInput.value=value;invalidate();updateItems()}}catch(e){summary.textContent=err(e)}});
  detailDirectory.append(chooseOverride);inspector.append(detailBack,inspectorBack,itemDetail,detailDirectory,scopeLabel,itemFormats,options,settings);

  previewButton=b('Check again',()=>{invalidate();schedulePreview()});previewButton.hidden=true;previewButton.disabled=true;confirm=b('Download now',submit,true);confirm.disabled=true;footer=n('div');footer.className='next-batch-footer';timingReason=n('p');timingReason.className='next-batch-timing-reason';timingReason.setAttribute('role','note');timingMenu=n('details');timingMenu.className='next-media-timing';const trigger=n('summary','▾');trigger.setAttribute('aria-label','Choose download timing');const timingOptions=n('div');timingOptions.className='next-media-timing-menu';const choose=value=>{timing=value;timingMenu.open=false;invalidate();updateSummary();trigger.focus()};nowButton=b('Download now',()=>choose('now'));holdButton=b('Add to list',()=>choose('list'));queueButton=b('Add to queue',()=>choose('queue'));timingHelp=n('small');timingHelp.className='next-batch-timing-help';timingOptions.append(nowButton,holdButton,queueButton,timingHelp);timingMenu.append(trigger,timingOptions);timingMenu.addEventListener('keydown',e=>{if(e.key==='Escape'&&timingMenu.open){e.preventDefault();e.stopPropagation();timingMenu.open=false;trigger.focus()}});const split=n('div');split.className='next-media-split';split.append(confirm,timingMenu);planStatus=n('p');planStatus.className='next-batch-plan-status';planStatus.setAttribute('aria-live','polite');excludeUnavailable=b('Exclude unavailable',()=>{for(const r of planRows.values())if(!r.eligible)selected.delete(r.id);invalidate();updateItems()});excludeUnavailable.hidden=true;closeReview=b('Cancel',()=>{if(inline&&!submitting)inline.dialog.close();else if(!submitting){cancel.click();panel.hidden=true}});closeReview.className+=' next-batch-close';
  const footerActions=n('div');footerActions.className='next-batch-footer-actions';footerActions.append(closeReview,split);
  footer.append(folderLine,planStatus,excludeUnavailable,timingReason,queueField,previewButton,footerActions);
  master=check('Select available items on this page');master.disabled=true;master.onchange=()=>{freezeReviewHeight();for(const item of matches().slice(page*size,(page+1)*size).filter(ready)){if(master.checked)selected.add(item.id);else selected.delete(item.id)}invalidate();updateItems()};all=b('Select all reviewed available',()=>{freezeReviewHeight();for(const item of snapshot?.items||[])if(ready(item))selected.add(item.id);invalidate();updateItems()});all.disabled=true;
  clear=b('Clear all selections',()=>{freezeReviewHeight();selected.clear();invalidate();updateItems()});clear.disabled=true;prev=b('Previous page',()=>{page--;list.scrollTop=0;updateItems()});next=b('Next page',()=>{page++;list.scrollTop=0;updateItems()});prev.disabled=next.disabled=true;
  retry=b('Retry unavailable items',()=>retryReview());retry.disabled=true;
  const source=field('Media URLs',linksInput);source.classList.add('next-batch-standalone');const controls=n('div');controls.className='next-batch-controls';const masterField=n('label');masterField.className='next-batch-master';masterField.append(master,n('span','Select visible'));selectionSummary=b('Reveal selected',()=>{const view=deriveReview(),target=view.hidden?view.intended.find(i=>!view.filteredIDs.has(i.id)):view.intended.find(i=>!view.visibleIDs.has(i.id));if(!target)return;
   if(view.hidden)search.value='';const index=matches().findIndex(i=>i.id===target.id);if(index<0)return;page=Math.floor(index/size);list.scrollTop=0;updateItems(target.id);[...list.querySelectorAll('.next-batch-row')].find(r=>r.dataset.entryId===target.id)?.scrollIntoView({block:'nearest'})});selectionSummary.hidden=true;
  globalOptionsAction=b('Review options',()=>openScope('global'));batchOutputAction=b('Edit output for selected videos',()=>openScope('bulk'));batchOutputAction.hidden=true;
  playlistToolbar=controls;
  playlistSearchLine=n('div');playlistSearchLine.className='next-batch-playlist-search';
  playlistSelectionLine=n('div');playlistSelectionLine.className='next-batch-playlist-selection';
  playlistMore=n('div');playlistMore.className='next-batch-more';
  playlistMoreButton=b('More',()=>{const open=playlistMoreButton.getAttribute('aria-expanded')!=='true';playlistMoreButton.setAttribute('aria-expanded',String(open));playlistMoreActions.hidden=!open});
  playlistMoreButton.setAttribute('aria-label','More selection actions');playlistMoreButton.setAttribute('aria-expanded','false');playlistMoreButton.setAttribute('aria-controls','next-batch-more-actions');
  playlistMoreActions=n('div');playlistMoreActions.id='next-batch-more-actions';playlistMoreActions.className='next-batch-more-actions';playlistMoreActions.hidden=true;
  const closeMore=(focus=false)=>{playlistMoreButton.setAttribute('aria-expanded','false');playlistMoreActions.hidden=true;if(focus)playlistMoreButton.focus({preventScroll:true})};
  playlistMore.addEventListener('keydown',e=>{if(e.key==='Escape'&&!playlistMoreActions.hidden){e.preventDefault();e.stopPropagation();closeMore(true)}});
  playlistMoreActions.addEventListener('click',e=>{if(e.target.closest('button:not(:disabled)'))closeMore(document.activeElement!==inspectorBack)});
  document.addEventListener('pointerdown',e=>{if(!playlistMoreActions.hidden&&!playlistMore.contains(e.target))closeMore()});
  playlistMore.append(playlistMoreButton,playlistMoreActions);
  controls.append(masterField,summary,search,all,clear,selectionSummary,retry,batchOutputAction,globalOptionsAction);
  issueLine=n('div');issueLine.className='next-batch-issue';issueLine.hidden=true;issueLine.setAttribute('aria-live','polite');
  const nav=n('div');nav.className='next-batch-pagination';pagerStatus=n('span');pagerStatus.className='next-batch-page-number';pagerStatus.setAttribute('aria-live','polite');pagerStatus.setAttribute('aria-atomic','true');nav.append(prev,pagerStatus,next);const listPane=n('section');listPane.className='next-batch-list-pane';listPane.append(list,nav);workspace=n('div');workspace.className='next-batch-workspace';workspace.append(listPane,inspector);panel.append(source,analyze,cancel,controls,issueLine,workspace,footer);host.append(panel);const css=n('link');css.rel='stylesheet';css.href='next-batch-review.css';document.head.append(css);

 }
 function restoreInline(){if(!inline||submitting)return false;const previous=inline;previous.footerObserver?.disconnect();inline=null;serial++;resetArtwork();validationInFlight=null;validationRequested=false;clearTimeout(poll);if(snapshot&&['resolving','review','cancelling'].includes(snapshot.state))void call('CancelMediaBatch',snapshot.token).catch(()=>{});snapshot=null;receiptShown=false;selected.clear();inspectedId=focusAnchorId=pendingRetryId='';workspace.classList.remove('show-item-detail','show-receipt');invalidate();previous.host.append(panel);panel.hidden=true;panel.classList.remove('next-mixed-batch');previous.dialog.classList.remove('next-inline-mixed','next-mixed-small');previous.dialog.style.removeProperty('--mixed-initial-rows');previous.dialog.style.removeProperty('--mixed-initial-height');previous.region.remove();previous.back.remove();previous.heading.textContent=previous.headingText;previous.description.textContent=previous.descriptionText;previous.onBack?.();return true}
 window.ywdResetClosedBatchReview=()=>!inline||inline.dialog.open?false:restoreInline();
 window.ywdMediaBatchSubmitting=()=>Boolean(inline&&submitting);
 window.ywdMixedBatchOpen=(urls,options={})=>{
  mount();if(!mounted||!api?.StartMixedMediaBatch||inline||starting||submitting||busy())return false;
  const dialog=document.querySelector('#add-dialog'),form=document.querySelector('#add-form'),host=document.querySelector('#next-media-panel');if(!dialog?.open||!host)return false;
  const region=n('section');region.id='next-inline-mixed-region';region.addEventListener('keydown',e=>{if(e.key==='Enter'&&e.target.matches('input:not([type=checkbox])'))e.preventDefault()});region.setAttribute('aria-label','Mixed download review');const back=b(options.returnToCollection===true?'Back to collection':'Back to links',restoreInline);back.id='next-mixed-back';region.append(panel);
  const heading=document.querySelector('#dialog-heading'),description=document.querySelector('#paste-heading-description');heading.parentElement.before(back);inline={...options,host,dialog,region,heading,description,back,headingText:heading.textContent,descriptionText:description.textContent};
  panel.classList.add('next-mixed-batch');dialog.classList.add('next-inline-mixed');form.append(region);heading.textContent='Review files and media';description.textContent='';
  destination.value=options.directory||'';syncDestinationDisplay();setNaturalRows(urls.length);queue.replaceChildren(new Option('Choose queue',''));for(const q of options.queues||[])queue.append(new Option(q.name,q.id));queue.value=options.queueId||options.timing?.queueId||'';timing=['list','queue'].includes(options.timing?.mode)?options.timing.mode:options.queueId?'queue':'now';
  duplicates.value='';priority.value='normal';panel.hidden=false;linksInput.value=urls.join('\n');back.focus();void start(urls,options.token||'',options);
  const owner=inline;dialog.addEventListener('close',()=>{if(owner===inline&&!dialog.open)restoreInline()},{once:true});return true
 };
 window.ywdMediaBatchOpen=(urls,token='',meta={})=>window.ywdMixedBatchOpen(urls,{...meta,token,queues:meta.queues||state.queues||[]});
 setTimeout(mount,0);window.addEventListener('ywd:interface-ready',mount,{once:true});
})();
