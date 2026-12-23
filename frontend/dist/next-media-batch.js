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
 let mounted=false,snapshot=null,poll=null,serial=0,page=0,selected=new Set(),overrides=new Map(),confirmedPreview=null,panel,list,summary,linksInput,search,mode,preference,containerFormat,destination,priority,confirm,previewButton,analyze,cancel,master,prev,next,all,clear,folderMode,folderName,numbering,duplicates,queue,retry,footer,inline=null,starting=false,submitting=false,seedSelection=false,timing='now',timingMenu,nowButton,holdButton,queueButton,timingReason,queueField;
 const busy=()=>starting||submitting||['pending','resolving','cancelling','submitting','analyzing','working'].includes(snapshot?.state);
 const ready=x=>x.status==='ready'&&(x.direct||(x.result?.formats||[]).some(f=>f.downloadable&&!f.processingRequired));
 const size=25,currentPreset=()=>({name:'Batch preference',mode:mode.value,preference:['up1080','strict1080'].includes(preference.value)?'compatible':preference.value,outputFormat:containerFormat.value,maxHeight:mode.value!=='audio-only'&&['up1080','strict1080'].includes(preference.value)?1080:0,namingTemplate:'{title}.{ext}'});
 const choiceList=()=>snapshot?.items.filter(x=>selected.has(x.id)&&ready(x)).map(x=>({id:x.id,formatId:overrides.get(x.id)||''}))||[];
 const request=choices=>({choices,preset:currentPreset(),exactHeight:preference.value==='strict1080'?1080:0,directory:destination.value.trim(),priority:priority.value,folderMode:folderMode.value,folderName:folderName.value.trim(),numberItems:numbering.checked,duplicateAction:duplicates.value,hold:timing==='list',queueId:timing==='queue'?queue.value:''});
 const selectedItems=()=> (snapshot?.items||[]).filter(x=>selected.has(x.id)&&ready(x));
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
  nowButton.disabled=busy();holdButton.disabled=busy()||holdBlocked;queueButton.disabled=busy()||queueBlocked;
  holdButton.title=holdBlocked?'Only direct files and explicitly selected verified publisher originals can start later.':'Save selected items for manual start.';
  queueButton.title=queueBlocked?'Only direct files and an existing queue are supported.':'Choose an existing queue.';
  for(const [which,button] of [['now',nowButton],['list',holdButton],['queue',queueButton]])button.setAttribute('aria-pressed',String(which===timing));
  queueField.hidden=timing!=='queue';queue.disabled=busy()||queueBlocked;
  const q=(inline?.queues||[]).find(q=>q.id===queue.value);
  const nextStart=q?.scheduledAt||(q?.weeklySchedule?.localTime?q.weeklySchedule.nextAt:'');
  const nextStop=q?.stopAt||(!q?.weeklySchedule?.localTime?q?.weeklySchedule?.nextAt:'');
  const behavior=q?.running?'May start immediately':nextStart?'Next start: '+new Date(nextStart).toLocaleString():'Starts when you start the queue'+(nextStop?' · Next stop: '+new Date(nextStop).toLocaleString():'');
  const issue=timingIssue(items);timingReason.textContent=issue|| (timing==='list'?'Ready to start manually. Nothing starts until you choose Start.':timing==='queue'?'Queue '+(queue.selectedOptions[0]?.textContent||'the selected queue')+' · '+behavior:'');
  if(timing==='now' && (holdBlocked||queueBlocked))timingReason.textContent=(holdBlocked?'Add to list requires direct files or verified publisher originals. ':'')+(queueBlocked?'Add to queue requires direct files and an existing queue.':'');
  if(!confirmedPreview)confirm.textContent=timingCaption(items.length);
  return issue;
 }
 const signature=()=>JSON.stringify([snapshot?.token,request(choiceList())]);
 const safeTitle=x=>{if(x.result?.title)return x.result.title;try{const u=new URL(x.url);return decodeURIComponent(u.pathname.split('/').pop())||u.hostname}catch{return 'Link'}};const matches=()=>{const q=search.value.trim().toLowerCase();return(snapshot?.items||[]).filter(x=>[safeTitle(x),x.message,x.status].join(' ').toLowerCase().includes(q))};
 function invalidate(){confirmedPreview=null;confirm.disabled=true;panel.querySelector('#next-media-batch-preview')?.remove();if(timingReason&&snapshot&&selectedItems().length){const issue=updateTiming();previewButton.disabled=busy()||Boolean(issue)||snapshot.state!=='review'}}
 function updateItems(){if(!snapshot)return;const filtered=matches(),limit=Math.max(0,Math.ceil(filtered.length/size)-1);page=Math.min(limit,Math.max(0,page));const visible=filtered.slice(page*size,(page+1)*size);list.replaceChildren();
  const renderRow=item=>{
   const row=n('div');row.className='next-batch-row';row.dataset.entryId=item.id;
   const usable=ready(item),checked=check('Select '+safeTitle(item));checked.checked=selected.has(item.id)&&usable;checked.disabled=!usable||busy();checked.onchange=()=>{checked.checked?selected.add(item.id):selected.delete(item.id);invalidate();updateSummary(filtered,visible)};
   const meta=n('div');const subject=safeTitle(item)
   const title=n('strong',(item.position?item.position+'. ':'')+subject);title.dataset.noTranslate='';title.title=subject;const status=n('small',usable?[item.result?.creator,item.result?.durationSeconds?Math.floor(item.result.durationSeconds/60)+':'+String(Math.floor(item.result.durationSeconds%60)).padStart(2,'0'):'',item.result?.source].filter(Boolean).join(' · '):item.message||item.status);meta.append(title);if(status.textContent)meta.append(status);row.append(checked);if(/^data:image\/(?:png|jpeg|webp);base64,/.test(item.result?.thumbnail||'')){const art=n('img');art.className='next-batch-art';art.alt='';art.src=item.result.thumbnail;row.append(art)}row.append(meta);
   if(usable&&!item.direct){const details=n('details'),caption=n('summary',overrides.has(item.id)?'Format overridden':'Format override');const options=[['','Use common preference'],...item.result.formats.filter(f=>f.downloadable&&!f.processingRequired).map(f=>[f.id,f.label||f.extension])];const format=select(options,overrides.get(item.id)||'');format.setAttribute('aria-label','Format override for '+safeTitle(item));format.disabled=busy();format.onchange=()=>{if(format.value)overrides.set(item.id,format.value);else overrides.delete(item.id);caption.textContent=format.value?'Format overridden':'Format override';invalidate();updateSummary(filtered,visible)};details.append(caption,format,b('Only this item',()=>{selected.clear();selected.add(item.id);invalidate();updateItems()}));row.append(details)}
   else if(!usable&&!item.direct&&item.status==='unavailable'&&api?.OpenMediaBatchSource)row.append(b('Open source',async()=>{try{await call('OpenMediaBatchSource',snapshot.token,item.id)}catch(e){summary.textContent=err(e)}}));
   list.append(row)
  };
  if(inline){for(const [heading,items] of [['Files',visible.filter(x=>x.direct&&ready(x))],['Media',visible.filter(x=>!x.direct&&ready(x))],['Unavailable or inspecting',visible.filter(x=>!ready(x))]])if(items.length){const h=n('h3',heading);h.className='next-mixed-group';list.append(h);items.forEach(renderRow)}}else visible.forEach(renderRow);
  if(!visible.length)list.append(n('p','No matching results. Clear the filter.'));prev.disabled=page===0;next.disabled=page===limit;prev.hidden=next.hidden=limit===0;search.hidden=(snapshot.items||[]).length<=2;all.hidden=limit===0;updateSummary(filtered,visible)
 }
 function updateSummary(filtered=matches(),visible=filtered.slice(page*size,(page+1)*size)){
  const ids=new Set(visible.map(x=>x.id)),chosenItems=(snapshot?.items||[]).filter(x=>selected.has(x.id)&&ready(x)),hidden=chosenItems.filter(x=>!ids.has(x.id)).length,eligible=visible.filter(ready),chosen=eligible.filter(x=>selected.has(x.id)).length;
  master.checked=eligible.length>0&&chosen===eligible.length;master.indeterminate=chosen>0&&!master.checked;master.disabled=!eligible.length||busy();all.disabled=busy()||!(snapshot?.items||[]).some(ready);clear.disabled=busy()||!chosenItems.length;
  const items=snapshot?.items||[],readyCount=items.filter(ready).length,unavailable=items.filter(x=>['unavailable','failed','duplicate'].includes(x.status)).length,unresolved=items.filter(x=>['waiting','resolving'].includes(x.status)).length;
  summary.textContent=(snapshot?.collectionName?snapshot.collectionName+' · ':'')+readyCount+' ready of '+items.length+' reviewed · '+(filtered.length?`${page*size+1}–${page*size+visible.length} of ${filtered.length} matches`:'0 matches')+' · '+chosenItems.length+' selected'+(inline?' ('+chosenItems.filter(x=>x.direct).length+' files, '+chosenItems.filter(x=>!x.direct).length+' media)':'')+(hidden?' · '+hidden+' outside this page':'')+(unavailable?' · '+unavailable+' unavailable':'')+(unresolved?' · '+unresolved+' inspecting':'')+' · '+(snapshot?.state||'pending');
  const issue=updateTiming(chosenItems);previewButton.disabled=!chosenItems.length||busy()||Boolean(issue)||snapshot?.state!=='review';confirm.disabled=!confirmedPreview||busy()||Boolean(issue);cancel.disabled=!busy()||submitting||!snapshot;cancel.hidden=cancel.disabled;retry.disabled=busy()||!items.some(x=>['failed','duplicate','unavailable'].includes(x.status));retry.hidden=retry.disabled;const selectedMedia=chosenItems.filter(x=>!x.direct);for(const select of [mode,preference,containerFormat])select.closest('.next-field').hidden=!selectedMedia.length;
  if(inline)inline.back.disabled=submitting;
 }
 function applySnapshot(result){snapshot=result;if(seedSelection&&snapshot.state==='review'){for(const item of snapshot.items.filter(ready))selected.add(item.id);seedSelection=false}updateItems();if(['pending','resolving','cancelling'].includes(snapshot.state)){clearTimeout(poll);const seq=serial;poll=setTimeout(async()=>{try{const next=await call('MediaBatch',result.token);if(seq===serial)applySnapshot(next)}catch(e){summary.textContent=err(e)}},500)}}
 async function start(links,token='',meta={}){
  if(!links.length||starting||submitting)return;
  const seq=++serial;mixedSetup();clearTimeout(poll);invalidate();snapshot=null;panel.querySelector('#next-media-batch-receipts')?.remove();selected.clear();overrides.clear();page=0;list.replaceChildren();summary.textContent='Inspecting selected media sources…';analyze.disabled=true;starting=true;seedSelection=Boolean(inline);
  folderName.value=meta.name||'';folderMode.value='base';folderName.disabled=true;folderMode.querySelector('[value="collection"]').disabled=!token;numbering.checked=false;
  try{const response=inline&&!token?await call('StartMixedMediaBatch',links):await call('StartMediaBatch',links,token);
   if(seq!==serial){await call('CancelMediaBatch',response.token).catch(()=>{});return}
   if(response.collectionName)folderName.value=response.collectionName;starting=false;applySnapshot(response)
  }catch(e){if(seq===serial)summary.textContent=err(e)}
  finally{starting=false;analyze.disabled=false}
 }
 function mixedSetup(){if(inline){search.value='';mode.value='video-audio';preference.value='recommended';containerFormat.value='original';}}
 async function runPreview(){if(timingIssue()||busy())return;const token=snapshot?.token,revision=serial,choices=choiceList(),sig=signature();invalidate();try{
   const rows=api.PreviewMediaBatchRequest?await call('PreviewMediaBatchRequest',token,request(choices)):await call('PreviewMediaBatch',token,currentPreset(),choices);
   if(revision!==serial||snapshot?.token!==token||sig!==signature()){summary.textContent='Selection changed. Preview the current formats again.';return}
   if(!Array.isArray(rows))throw Error('Batch preview unavailable.');const chosen=rows.filter(r=>r.eligible);confirmedPreview=chosen.length&&(timing==='now'||chosen.length===rows.length)?{rows:chosen,signature:sig}:null;
   const readyIDs=new Set(chosen.map(r=>r.id)),fileCount=snapshot.items.filter(x=>readyIDs.has(x.id)&&x.direct).length;
   summary.textContent=chosen.length+' eligible of '+rows.length+' selected. '+(inline?fileCount+' files · '+(chosen.length-fileCount)+' media · '+(destination.value.trim()||'Default downloads folder')+' · '+(timing==='queue'?queue.selectedOptions[0].textContent:timing==='list'?'Manual start':'Download now')+'. ':'')+(rows.length!==chosen.length?(timing==='now'?'Only eligible items will be submitted by the confirmation button. Review the unavailable items below.':'Some selected items cannot use this timing. Change the selection or timing and preview again.'):'');
   confirm.textContent=timingCaption(confirmedPreview?chosen.length:rows.length);confirm.disabled=!confirmedPreview;
   const details=n('div');details.id='next-media-batch-preview';for(const row of rows){const line=n('p',(row.finalPath||row.fileName||row.id)+' · '+(row.eligible?(row.sizeBytes?formatSize(row.sizeBytes):'Unknown size'):row.message||'Unavailable'));line.dataset.noTranslate='';details.append(line)}footer.before(details)
  }catch(e){confirmedPreview=null;confirm.disabled=true;summary.textContent=err(e)}
 }
 async function submit(){if(submitting||timingIssue()||!confirmedPreview||confirmedPreview.signature!==signature())return;submitting=true;confirm.disabled=true;previewButton.disabled=true;if(inline)inline.back.disabled=true;summary.textContent='Submitting confirmed selection…';const token=snapshot.token,submittedItems=snapshot.items.slice();
  try{const receipt=await call('ConfirmMediaBatch',token,request(confirmedPreview.rows.map(r=>({id:r.id,formatId:r.formatId||''}))));const rows=Array.isArray(receipt)?receipt:receipt?.items||receipt?.receipts||[];inline?.onAccepted?.(rows.filter(x=>x.jobId).map(r=>submittedItems.find(x=>x.id===r.id)?.url).filter(Boolean));applySnapshot(await call('MediaBatch',token));summary.textContent=rows.filter(x=>x.jobId).length+' downloads accepted. Review individual results below.';const result=n('div');result.id='next-media-batch-receipts';for(const r of rows){const item=submittedItems.find(x=>x.id===r.id);const p=n('p',(item?.result?.title||item?.url||r.id)+' · '+(r.jobId?'Added':r.message||r.status||'Not added'));p.dataset.noTranslate='';result.append(p)}panel.querySelector('#next-media-batch-receipts')?.remove();footer.before(result);confirmedPreview=null;previewButton.disabled=true;confirm.disabled=true
  }catch(e){summary.textContent=err(e);confirm.disabled=false}
  finally{submitting=false;retry.disabled=busy()||!(snapshot?.items||[]).some(x=>['failed','duplicate','unavailable'].includes(x.status));if(inline)inline.back.disabled=false}
 }
 function mount(){if(mounted||!api?.StartMediaBatch)return;const host=document.querySelector('#next-media-panel');if(!host)return;mounted=true;
  panel=n('details');panel.id='next-media-batch';panel.className='next-tools';const caption=n('p','Review up to 1000 explicitly selected links. Inspection uses three concurrent requests. Only available, reviewed formats can be downloaded.');caption.className='next-batch-standalone';panel.append(n('summary','Media batch review'),caption);
  linksInput=n('textarea');linksInput.rows=3;linksInput.placeholder='One media URL per line';linksInput.dir='ltr';search=n('input');search.placeholder='Filter batch results';search.setAttribute('aria-label','Filter media batch results');search.oninput=()=>{page=0;updateItems()};
  analyze=b('Analyze batch',()=>start(linksInput.value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean)),true);analyze.classList.add('next-batch-standalone');
  cancel=b('Cancel batch analysis',async()=>{if(!snapshot)return;serial++;clearTimeout(poll);try{await call('CancelMediaBatch',snapshot.token);applySnapshot(await call('MediaBatch',snapshot.token));}catch(e){summary.textContent=err(e)}});cancel.disabled=true;
  summary=n('p');summary.setAttribute('role','status');list=n('div');list.id='next-media-batch-items';list.className='next-media-items';
  mode=select([['video-audio','Video + Audio'],['audio-only','Audio only (including videos)'],['video-only','Video only']],'video-audio');preference=select([['recommended','Recommended'],['compatible','Compatible'],['strict1080','1080p only (strict)'],['up1080','Up to 1080p (allow lower)'],['best-quality','Best available actual format'],['original','Original']],'recommended');containerFormat=select([['original','Original stream'],['mp4','MP4'],['webm','WebM'],['mkv','MKV'],['mp3','MP3'],['m4a','M4A'],['opus','Opus'],['flac','FLAC'],['wav','WAV']],'original');destination=n('input');destination.dir='ltr';destination.placeholder='Default downloads folder';destination.setAttribute('aria-label','Save to (optional)');priority=select([['normal','Normal'],['high','High'],['low','Low']],'normal');folderMode=select([['base','Selected base folder'],['category','Existing category folder (choose its path)'],['collection','Named collection subfolder']],'base');folderMode.querySelector('[value="collection"]').disabled=true;folderName=n('input');folderName.placeholder='Collection name';numbering=check('Prefix original source position');duplicates=select([['','Skip conflicting existing files'],['keep','Download again with unique filename']],'');queue=select([['','Choose queue']],'');duplicates.setAttribute('aria-label','Existing files');queue.setAttribute('aria-label','Destination queue');
  for(const control of [mode,preference,containerFormat,destination,priority,folderMode,folderName,numbering,duplicates,queue])control.addEventListener('change',()=>{invalidate();folderName.disabled=folderMode.value!=='collection';if(mode.value==='audio-only'&&['up1080','strict1080'].includes(preference.value))preference.value='recommended';for(const value of ['up1080','strict1080'])preference.querySelector('[value="'+value+'"]').disabled=mode.value==='audio-only'});destination.addEventListener('input',invalidate);folderName.disabled=true;
  const settings=n('div');settings.className='next-form-grid';const pathRow=n('div');pathRow.className='next-mixed-path';pathRow.append(destination,b('Browse',async()=>{try{const value=await call('ChooseDirectory');if(value){destination.value=value;destination.title=value;invalidate()}}catch(e){summary.textContent=err(e)}}));
  queueField=field('Queue',queue);queueField.className+=' next-batch-inline-only';queueField.hidden=true;
  const options=n('details');options.className='next-batch-options';options.append(n('summary','Output options'),field('Common media type',mode),field('Common quality',preference),field('Output format preference',containerFormat));const advanced=n('details');advanced.className='next-batch-options';advanced.append(n('summary','More options'),field('Physical folder organization',folderMode),field('Subfolder name',folderName),field('Prefix original source position',numbering),field('Existing files',duplicates),field('Priority',priority));settings.append(field('Save to (optional)',pathRow),options,advanced);
  previewButton=b('Preview selected formats',runPreview);previewButton.disabled=true;confirm=b('Download now',submit,true);confirm.disabled=true;footer=n('div');footer.className='next-batch-footer';timingReason=n('p');timingReason.className='next-batch-timing-reason';timingReason.setAttribute('role','note');timingMenu=n('details');timingMenu.className='next-media-timing';const trigger=n('summary','▾');trigger.setAttribute('aria-label','Download timing');const timingOptions=n('div');timingOptions.className='next-media-timing-menu';const choose=value=>{timing=value;timingMenu.open=false;invalidate();updateSummary();trigger.focus()};nowButton=b('Download now',()=>choose('now'));holdButton=b('Add to list',()=>choose('list'));queueButton=b('Add to queue',()=>choose('queue'));timingOptions.append(nowButton,holdButton,queueButton);timingMenu.append(trigger,timingOptions);const split=n('div');split.className='next-media-split';split.append(confirm,timingMenu);footer.append(timingReason,queueField,previewButton,split);
  master=check('Select available items on this page');master.disabled=true;master.onchange=()=>{for(const item of matches().slice(page*size,(page+1)*size).filter(ready)){if(master.checked)selected.add(item.id);else selected.delete(item.id)}invalidate();updateItems()};all=b('Select all reviewed available',()=>{for(const item of snapshot?.items||[])if(ready(item))selected.add(item.id);invalidate();updateItems()});all.disabled=true;
  clear=b('Clear selection',()=>{selected.clear();invalidate();updateItems()});clear.disabled=true;prev=b('Previous page',()=>{page--;updateItems()});next=b('Next page',()=>{page++;updateItems()});prev.disabled=next.disabled=true;
  retry=b('Review failed or conflicting items again',async()=>{if(!snapshot||busy())return;if(!api.RetryMediaBatch){summary.textContent='Review these links again in a new batch.';return}const seq=++serial;clearTimeout(poll);invalidate();panel.querySelector('#next-media-batch-receipts')?.remove();const chosenURLs=new Set(snapshot.items.filter(x=>selected.has(x.id)).map(x=>x.url));selected.clear();page=0;seedSelection=false;starting=true;try{const response=await call('RetryMediaBatch',snapshot.token);if(serial!==seq){await call('CancelMediaBatch',response.token).catch(()=>{});return}starting=false;for(const item of response.items||[])if(chosenURLs.has(item.url))selected.add(item.id);applySnapshot(response)}catch(e){summary.textContent=err(e)}finally{starting=false}});retry.disabled=true;
  const source=field('Media URLs',linksInput);source.classList.add('next-batch-standalone');const controls=n('div');controls.className='next-batch-controls';const masterField=n('label');masterField.className='next-batch-master';masterField.append(master,n('span','Select this page'));controls.append(search,masterField,all,clear,summary,list,prev,next,retry);
  panel.append(source,analyze,cancel,controls,settings,footer);host.append(panel)
 }
 function restoreInline(){if(!inline||submitting)return false;const previous=inline;inline=null;serial++;clearTimeout(poll);if(snapshot&&['resolving','review','cancelling'].includes(snapshot.state))void call('CancelMediaBatch',snapshot.token).catch(()=>{});snapshot=null;selected.clear();invalidate();previous.host.append(panel);panel.open=false;panel.classList.remove('next-mixed-batch');previous.dialog.classList.remove('next-inline-mixed');previous.region.remove();previous.heading.textContent=previous.headingText;previous.description.textContent=previous.descriptionText;previous.onBack?.();return true}
 window.ywdResetClosedBatchReview=()=>!inline||inline.dialog.open?false:restoreInline();
 window.ywdMediaBatchSubmitting=()=>Boolean(inline&&submitting);
 window.ywdMixedBatchOpen=(urls,options={})=>{
  mount();if(!mounted||!api?.StartMixedMediaBatch||inline||starting||submitting||busy())return false;
  const dialog=document.querySelector('#add-dialog'),form=document.querySelector('#add-form'),host=document.querySelector('#next-media-panel');if(!dialog?.open||!host)return false;
  const region=n('section');region.id='next-inline-mixed-region';region.setAttribute('aria-label','Mixed download review');const back=b('Back to links',restoreInline);back.id='next-mixed-back';region.append(back,panel);
  const heading=document.querySelector('#dialog-heading'),description=document.querySelector('#paste-heading-description');inline={...options,host,dialog,region,heading,description,back,headingText:heading.textContent,descriptionText:description.textContent};
  panel.classList.add('next-mixed-batch');dialog.classList.add('next-inline-mixed');form.append(region);heading.textContent='Review files and media';description.textContent='Choose items and review available media formats. Nothing starts until confirmation.';
  destination.value=options.directory||'';queue.replaceChildren(new Option('Choose queue',''));for(const q of options.queues||[])queue.append(new Option(q.name,q.id));queue.value=options.queueId||options.timing?.queueId||'';timing=['list','queue'].includes(options.timing?.mode)?options.timing.mode:options.queueId?'queue':'now';
  duplicates.value='';priority.value='normal';panel.open=true;linksInput.value=urls.join('\n');back.focus();void start(urls,options.token||'',options);
  const owner=inline;dialog.addEventListener('close',()=>{if(owner===inline&&!dialog.open)restoreInline()},{once:true});return true
 };
 window.ywdMediaBatchOpen=(urls,token='',meta={})=>window.ywdMixedBatchOpen(urls,{...meta,token,queues:meta.queues||state.queues||[]});
 setTimeout(mount,0);window.addEventListener('ywd:interface-ready',mount,{once:true});
})();
