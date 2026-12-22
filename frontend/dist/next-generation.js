'use strict';
(()=>{
 const root=document.documentElement;
 if(!document.querySelector('.main')||queueCompanion||propertiesCompanion)return;
 const node=(tag,id='',txt='')=>{const el=document.createElement(tag);if(id)el.id=id;if(txt)el.textContent=txt;return el};
 const button=(id,label,fn,primary=false)=>{const b=node('button',id,label);b.type='button';b.className=primary?'next-primary':'next-button';b.addEventListener('click',fn);return b};
 const label=(title,child)=>{const l=node('label','','');l.className='next-field';l.append(node('span','',title),child);return l};
 const select=(id,options)=>{const s=node('select',id);s.setAttribute('data-native-select','');for(const [v,t] of options)s.append(new Option(t,v));return s};
 const text=(id,txt)=>{const p=node('p',id,txt);p.className='next-muted';return p};
 const panel=node('section','next-screen');panel.hidden=true;panel.className='screen next-workspace';
 const heading=node('h1','next-heading');const desc=text('next-description','');panel.append(heading,desc);
 const media=node('div','next-media-panel');const cols=node('div','next-collections-panel');panel.append(media,cols);
 document.querySelector('.main').append(panel);
 const urlInput=node('input','next-media-url');urlInput.type='url';urlInput.dir='ltr';urlInput.autocomplete='off';urlInput.placeholder='https://…';
 const sourceField=label('Media URL',urlInput);
 const status=text('next-media-status','Paste a media link to inspect its available formats.');status.setAttribute('role','status');status.setAttribute('aria-live','polite');
 const output=node('div','next-media-results');output.hidden=true;
 const extractor=text('next-media-extractor','Use an installed open-source media extractor where supported; no credentials or automatic tool downloads.');
 const chooseExtractor=button('next-media-choose-extractor','Choose installed extractor',async()=>{try{const path=await call('ChooseMediaExtractor');if(path){extractor.textContent='Selected extractor: '+path;extractor.title=path}}catch(e){status.textContent=error(e)}});
 const analyze=button('next-media-analyze','Inspect link',()=>inspect(),true);
 const cancel=button('next-media-cancel','Cancel',()=>stop('Inspection canceled.'));
 cancel.hidden=true;
 const bar=node('div');bar.className='next-actions';bar.append(analyze,cancel);
 const tools=node('details');tools.className='next-tools';tools.append(node('summary','','Media source setup'),extractor,chooseExtractor,
 text('', 'Only authorized, accessible streams can be downloaded. Protected content is not extracted. Spotify is metadata-only where available.'));
 const supported=node('details');supported.className='next-tools';const services=node('div','next-service-catalog');supported.append(node('summary','','Source compatibility'),services);supported.addEventListener('toggle',async()=>{if(!supported.open||services.childElementCount)return;try{for(const entry of await call('MediaCatalog')){const line=node('p','','');line.append(node('strong','',entry.name+' · '),node('span','',entry.description));services.append(line)}}catch(e){services.textContent=error(e)}});media.append(sourceField,bar,status,output,tools,supported);
 const list=node('div','next-collections-list');list.className='next-collection-grid';
 const create=button('next-collection-create','New collection',()=>editCollection(),true);
 const collectionInfo=text('next-collection-summary','Collections organize existing downloads without moving or deleting files.');
 const collectionActions=node('div');collectionActions.className='next-actions';collectionActions.append(create);
 cols.append(collectionActions,collectionInfo,list);
 const failure=e=>String(e?.message||e||'Operation failed');
 const error=failure;
 const call=async(method,...args)=>{if(typeof api?.[method]!=='function')throw new Error('Available in the installed application.');return api[method](...args)};
 const friendlyModes={'video-audio':'Video + Audio','audio-only':'Audio only','video-only':'Video only'};
 let serial=0, busy=false, result=null, savedToken='', selectedMode='', selectedFormat='', directories='', collections=[], lastScope='', traffic=null;
 function stop(message=''){
  serial++;busy=false;result=null;savedToken='';output.hidden=true;analyze.disabled=false;cancel.hidden=true;
  if(message)status.textContent=message;
  if(typeof api?.CancelMediaResolution==='function')return Promise.resolve(api.CancelMediaResolution()).catch(()=>{});
  return Promise.resolve();
 }
 function isMedia(info){return Boolean(info&&['video','audio','playlist','album','collection','live','restricted'].includes(info.kind)&&info.source!=='direct')}
 async function inspect(collection=false){
  const raw=urlInput.value.trim();if(!raw||busy)return;
  try{const u=new URL(raw);if(!['http:','https:'].includes(u.protocol)||u.username||u.password)throw Error()}catch{status.textContent='Enter a valid HTTP(S) URL.';urlInput.focus();return}
  const canceled=stop();const current=++serial;busy=true;analyze.disabled=true;cancel.hidden=false;status.textContent='Identifying link…';
  try{
   await canceled;if(current!==serial)return;
   const classification=await call('ClassifyLink',raw);if(current!==serial)return;
   if(classification.kind==='direct-file'){status.textContent='Direct file found. Open regular Add URL to download without media inspection.';output.replaceChildren(button('next-media-direct','Open Add URL',()=>openDirect(raw),true));output.hidden=false;return}
   status.textContent='Retrieving media information…';
   const requested='media-'+Date.now()+'-'+current;
   const reply=await call(collection?'ResolveMediaCollection':'ResolveMedia',raw,requested);
   if(current!==serial||lastScope!=='media')return;
   result=reply.result;savedToken=reply.token||'';status.textContent=result.message||({
     'verified-downloadable':'Media found. Choose an available format.',
     'metadata-only':'Metadata only. No permitted downloadable media is available.',
     'partial-support':'Some actions are unavailable for this source.',
     'temporarily-unavailable':'Source temporarily unavailable.',
     'requires-authorized-access':'This content requires authorized access.',
     unsupported:'Unsupported source.'
   }[result.status]||'Inspection complete.');
   if(result.kind==='direct-file'){output.replaceChildren(button('next-media-direct','Open Add URL',()=>openDirect(raw),true));output.hidden=false}else renderMedia();
  }catch(e){if(current===serial)status.textContent=error(e)}
  finally{if(current===serial){busy=false;analyze.disabled=false;cancel.hidden=true}}
 }
 function renderMedia(){
  output.replaceChildren();output.hidden=false;
  const meta=node('div');meta.className='next-media-meta';const thumb=node('div');thumb.className='next-thumbnail';
  if(/^data:image\/(?:png|jpeg|webp);base64,/.test(result.thumbnail||'')){
   const img=node('img');img.src=result.thumbnail;img.alt='Media thumbnail';thumb.append(img)
  }else thumb.textContent='Media';
  const info=node('div');info.className='next-media-identity';info.setAttribute('data-no-translate','');info.append(node('h2','',result.title||'Media link'),text('',[result.creator,result.source].filter(Boolean).join(' · ')));
  if(Number.isFinite(result.durationSeconds)&&result.durationSeconds>0)info.append(text('',Math.floor(result.durationSeconds/60)+' min '+Math.floor(result.durationSeconds%60)+' sec'));
  meta.append(thumb,info);output.append(meta);
  if(result.canResolveCollection&&!result.items?.length)output.append(button('next-media-collection','Inspect collection instead',()=>inspect(true)));
  if(result.items?.length){const entries=node('ul','next-media-items');for(const item of result.items){const li=node('li');const title=node('span','',item.title||'Media item');title.setAttribute('data-no-translate','');li.append(title);if(item.url)li.append(button('','Inspect item',()=>{urlInput.value=item.url;void inspect()}));entries.append(li)}output.append(text('', 'Collection metadata. Individual items must be inspected separately.'),entries);}
  const formats=Array.isArray(result.formats)?result.formats.filter(f=>f.downloadable):[];
  if(!formats.length){
   if(savedToken)output.append(button('next-media-source',result.source==='spotify'?'Open in Spotify':'Open original source',async()=>{try{await call('OpenMediaSource',savedToken)}catch(e){status.textContent=error(e)}}));
   return;
  }
  const modes=[...new Set(formats.map(f=>f.mode))];selectedMode=modes.includes('video-audio')?'video-audio':modes[0];
  const mode=select('next-media-mode',modes.map(m=>[m,friendlyModes[m]||m]));mode.value=selectedMode;
  const fmt=select('next-media-format',[]);const size=text('next-media-size','');const folder=node('input','next-media-folder');folder.type='text';folder.dir='ltr';folder.value=directories||state.settings.downloadDirectory||'';
  const dl=button('next-media-download','Download media',async()=>{
   if(!savedToken||!selectedFormat||busy)return;
   busy=true;dl.disabled=true;
   try{const id=await call('AddResolvedMedia',savedToken,selectedFormat,folder.value.trim());if(!id)throw Error('Download was not added.');stop('Media download added.');report('Media download added to your downloads.');switchView('all')}
   catch(e){status.textContent=error(e);dl.disabled=false}
   finally{busy=false}
  },true);
  const browse=button('next-media-browse','Browse',async()=>{try{const path=await call('ChooseDirectory');if(path){folder.value=path;directories=path}}catch(e){status.textContent=error(e)}});
  function pick(){const options=formats.filter(f=>f.mode===selectedMode);fmt.replaceChildren(...options.map(f=>new Option(f.label||[f.height?f.height+'p':'',f.extension].filter(Boolean).join(' '),f.id)));selectedFormat=fmt.value;updateSize()}
  function updateSize(){const f=formats.find(x=>x.id===selectedFormat);size.textContent=f?.sizeBytes?('Estimated size: '+formatSize(f.sizeBytes)):'Size unavailable until download';dl.disabled=!selectedFormat}
  mode.addEventListener('change',()=>{selectedMode=mode.value;pick()});fmt.addEventListener('change',()=>{selectedFormat=fmt.value;updateSize()});
  const grid=node('div');grid.className='next-form-grid';grid.append(label('Media type',mode),label('Quality and format',fmt));const pathRow=node('div');pathRow.className='next-path';pathRow.append(label('Save to',folder),browse);
  output.append(grid,pathRow,size,dl);pick();
 }
 async function openDirect(raw){
  switchView('all',()=>{void window.openPastedDownloads?.(false).then(()=>{const field=$('add-url');field.value=raw;field.dispatchEvent(new Event('input',{bubbles:true}));field.focus()})})
 }
 urlInput.addEventListener('input',()=>stop('Ready to inspect this link.'));
 urlInput.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();void inspect()}});
 async function route(raw,valid){
  if(typeof api?.ClassifyLink!=='function')return false;
  try{const classified=await call('ClassifyLink',raw);if(!valid()||!isMedia(classified))return false;
   $('add-dialog').close();switchView('media',()=>{urlInput.value=raw;void inspect()});return true
  }catch(_){return false}
 }
 window.ywdNextInspectAdd=route;
 window.ywdNextCheckBatch=async(links,valid)=>{
  if(typeof api?.ClassifyLinks!=='function')return {handled:false};
  const found=await call('ClassifyLinks',links);
  if(!valid())return {handled:true};
  const known=found.filter(isMedia);
  if(!known.length)return {handled:false};
  if(links.length===1)return {handled:await route(links[0],valid)};
  return {handled:true,message:'This selection includes media-page links. Keep your direct files selected and inspect each media link in Media separately.'};
 };
 async function loadCollections(){
  try{collections=await call('ListCollections')||[];paintCollections()}
  catch(e){collectionInfo.textContent=error(e)}
 }
 function paintCollections(){
  list.replaceChildren();if(!collections.length){list.append(text('', 'No collections yet. Create one to organize your downloads.'));return}
  for(const c of collections){
   const article=node('article');article.className='next-collection-card';const title=node('h2','',c.name);title.setAttribute('data-no-translate','');const count=text('','');count.dataset.collectionCount=c.id;article.append(title,count);
   const show=button('', 'View downloads',()=>openCollection(c));
   const actions=node('div');actions.className='next-actions';actions.append(show,button('','Edit',()=>editCollection(c)),button('','Delete',()=>deleteCollection(c)));
   if(c.kind==='manual')actions.append(button('','Add selected downloads',async()=>{try{const ids=[...selectedIds];if(!ids.length)throw Error('Select downloads in the library first.');await call('SetCollectionItems',c.id,ids,true);await loadCollections();report('Selected downloads added to collection.')}catch(e){collectionInfo.textContent=error(e)}}));
   article.append(actions);list.append(article)
  }
  refreshCollectionCounts();
 }
 const collectionMembership=new WeakMap();
 function matchesCollection(c,item){if(c.kind==='manual'){let ids=collectionMembership.get(c);if(!ids){ids=new Set(c.jobIds);collectionMembership.set(c,ids)}return ids.has(item.id)};const r=c.rule||{},statuses=r.statuses||[],types=r.fileTypes||[],needle=(r.query||'').toLowerCase();return (!statuses.length||statuses.includes(item.status)||(statuses.includes('waiting')&&isQueued(item)))&&(!types.length||types.includes(fileType(item.fileName)))&&(!needle||[item.fileName,item.url].join(' ').toLowerCase().includes(needle))}
 function refreshCollectionCounts(){if(lastScope!=='collections')return;for(const c of collections){const target=[...list.querySelectorAll('[data-collection-count]')].find(el=>el.dataset.collectionCount===c.id);if(target){const n=state.items.filter(item=>matchesCollection(c,item)).length;const value=(c.kind==='smart'?'Smart collection':'Manual collection')+' · '+(historyTotalsUnknown()?'…':n)+' files';if(target.textContent!==value)target.textContent=value}}}
 window.ywdNextRefreshCollections=refreshCollectionCounts;
 let collectionScope=null;
 const scopeTag=node('div','next-collection-scope');scopeTag.className='next-collection-scope';scopeTag.hidden=true;
 const scopeName=node('span');scopeTag.append(scopeName,button('next-collection-clear','Show all downloads',()=>{collectionScope=null;scopeTag.hidden=true;selectOnly(null);renderList()}));
 $('downloads-screen').prepend(scopeTag);
 function openCollection(c){collectionScope=c;scopeName.textContent='Collection: '+c.name;scopeTag.hidden=false;selectOnly(null);switchView('all');renderList()}
 window.ywdNextCollectionMatches=item=>{
  if(!collectionScope)return true;
  return matchesCollection(collectionScope,item)
 };
 window.ywdNextCollectionName=()=>collectionScope?.name||'';
 window.ywdNextRemoveCollectionItems=async jobs=>{if(!collectionScope||collectionScope.kind!=='manual')return;try{await call('SetCollectionItems',collectionScope.id,jobs.map(j=>j.id),false);const updated=(await call('ListCollections')).find(c=>c.id===collectionScope.id);if(updated)collectionScope=updated;selectOnly(null);renderList()}catch(e){report(error(e))}};
 window.ywdNextManualCollection=()=>collectionScope?.kind==='manual';
 window.ywdNextClearCollection=()=>{if(collectionScope){collectionScope=null;scopeTag.hidden=true;selectOnly(null)}};
 window.ywdNextPriority=jobs=>{
  const d=node('dialog');d.className='next-dialog';const choice=select('',[['high','High'],['normal','Normal'],['low','Low']]);choice.value=jobs.length===1?(jobs[0].priority||'normal'):'normal';
  const status=text('','Applies to eligible waiting jobs and future attempts. Active downloads are not interrupted.');
  const row=node('div');row.className='next-actions';row.append(button('','Cancel',()=>d.close()),button('','Apply priority',async()=>{try{await call('SetDownloadPriority',jobs.map(j=>j.id),choice.value);d.close();report('Download priority saved.')}catch(e){status.textContent=error(e)}},true));
  d.append(node('h2','','Download priority'),label('Priority',choice),status,row);document.body.append(d);d.addEventListener('close',()=>d.remove());d.showModal()
 };
 window.ywdNextAssignCollection=async jobs=>{
  await loadCollections();const manuals=collections.filter(c=>c.kind==='manual');
  const d=node('dialog');d.className='next-dialog';const choice=select('',manuals.map(c=>[c.id,c.name]));
  const status=text('',manuals.length?'Selected downloads stay in their original locations.':'Create a manual collection first.');
  const row=node('div');row.className='next-actions';row.append(button('','Cancel',()=>d.close()));
  if(manuals.length)row.append(button('','Add to collection',async()=>{try{await call('SetCollectionItems',choice.value,jobs.map(j=>j.id),true);d.close();await loadCollections();report('Added to collection.')}catch(e){status.textContent=error(e)}},true));
  d.append(node('h2','','Add to collection'),label('Collection',choice),status,row);document.body.append(d);d.addEventListener('close',()=>d.remove());d.showModal()
 };
 function editCollection(existing){
  const dialog=node('dialog');dialog.className='next-dialog';const form=node('form');form.method='dialog';
  const name=node('input');name.required=true;name.maxLength=80;name.value=existing?.name||'';
  const type=select('',[['manual','Manual collection'],['smart','Smart collection']]);type.value=existing?.kind||'manual';type.disabled=Boolean(existing);
  const rule=select('',[['','Any status'],['downloading','Downloading'],['completed','Completed'],['error','Failed'],['waiting','Waiting or paused']]);rule.value=existing?.rule?.statuses?.[0]||'';
  const file=select('',[['','All types'],['archives','Archives'],['documents','Documents'],['images','Images'],['music','Music'],['programs','Programs'],['video','Video'],['other','Other']]);file.value=existing?.rule?.fileTypes?.[0]||'';
  const fileField=label('File type',file);
  const q=node('input');q.value=existing?.rule?.query||'';const queryField=label('Filename or URL contains',q);const statusField=label('Status',rule);
  const sync=()=>{statusField.hidden=queryField.hidden=fileField.hidden=type.value!=='smart'};type.addEventListener('change',sync);sync();
  const msg=text('','');msg.setAttribute('role','status');const save=button('','Save collection',async()=>{
   if(!form.reportValidity()||save.disabled)return;
   save.disabled=true;
   try{await call('SaveCollection',{id:existing?.id||'',name:name.value,kind:type.value,rule:{statuses:type.value==='smart'&&rule.value?[rule.value]:[],fileTypes:type.value==='smart'&&file.value?[file.value]:[],query:type.value==='smart'?q.value:''}});dialog.close();await loadCollections()}
   catch(e){msg.textContent=error(e);save.disabled=false}
  },true);
  const row=node('div');row.className='next-actions';row.append(button('','Cancel',()=>dialog.close()),save);
  form.append(node('h2','',existing?'Edit collection':'New collection'),label('Name',name),label('Type',type),statusField,fileField,queryField,msg,row);
  dialog.append(form);document.body.append(dialog);dialog.addEventListener('close',()=>dialog.remove());dialog.showModal();name.focus()
 }
 function deleteCollection(c){
  const d=node('dialog');d.className='next-dialog';d.append(node('h2','','Delete '+c.name+'?'),text('','Only the collection is removed. Downloads and their files remain.'));
  const row=node('div');row.className='next-actions';row.append(button('','Cancel',()=>d.close()),button('','Delete collection',async()=>{try{await call('DeleteCollection',c.id);d.close();await loadCollections()}catch(e){d.append(text('',error(e)))}}));d.append(row);document.body.append(d);d.addEventListener('close',()=>d.remove());d.showModal()
 }
 const modeChoices=[['balanced','Balanced'],['background','Background'],['boost','Focus one file']];
 const mode=select('next-traffic-mode',modeChoices);mode.title='Traffic mode for future transfers';mode.setAttribute('aria-label','Traffic mode');mode.hidden=true;
 async function loadTraffic(){try{traffic=await call('TrafficState');mode.value=traffic.mode;mode.hidden=false;mode.title='Future transfers · '+traffic.effectiveConcurrency+' concurrent files'}catch(_){}}
 mode.addEventListener('change',async()=>{if(mode.disabled)return;mode.disabled=true;const before=traffic?.mode||'balanced';try{await call('SetTrafficMode',mode.value);await loadTraffic();report('Traffic mode applies to future transfers. Active transfers are unchanged.')}catch(e){mode.value=before;report(error(e))}finally{mode.disabled=false}});
 function mountTraffic(){const parent=document.querySelector('.v2-global-status')||document.querySelector('.bottom-row');parent?.append(mode);void loadTraffic()}
 window.ywdNextCommands=()=>[...(isV2()?[]:[{label:'Open Media',group:'Tools',run:()=>switchView('media')},{label:'Open Collections',group:'Library',run:()=>switchView('collections')}]),{label:'Create collection',group:'Library',run:()=>switchView('collections',()=>editCollection())},...modeChoices.map(([v,t])=>({label:'Traffic: '+t,group:'Traffic mode',run:()=>{mode.value=v;mode.dispatchEvent(new Event('change'))}})),...collections.map(c=>({label:c.name,group:'Collection',run:()=>openCollection(c)})),...(state.queues||[]).map(q=>({label:q.name,group:'Queue',run:()=>{if(isV2()){window.ywdDesignV2QueueTarget=q.id;switchView('queues')}else switchView('queues',()=>window.ywdOriginalQueuePage?.open(q.id))}}))];
 window.ywdNextNavigate=next=>{
  const prior=lastScope;lastScope=next;
  if(prior==='media'&&next!=='media')stop();
  if(next!=='all')window.ywdNextClearCollection();
  panel.hidden=!['media','collections'].includes(next);panel.classList.toggle('active-screen',!panel.hidden);
  media.hidden=next!=='media';cols.hidden=next!=='collections';
  if(next==='media'){heading.textContent='Media';desc.textContent='Inspect a supported link and choose the media you are authorized to download.'}
  if(next==='collections'){heading.textContent='Collections';desc.textContent='Organize your library with manual or smart collections.';void loadCollections()}
 };
 document.querySelectorAll('.nav-btn[data-view]').forEach(b=>b.addEventListener('click',()=>window.ywdNextClearCollection(),true));
 window.addEventListener('ywd:interface-ready',()=>{mountTraffic();void loadCollections()},{once:true});
 setTimeout(()=>{mountTraffic();void loadCollections()},0);
 // Original gets an equivalent native-style keyboard palette; Premium keeps its existing richer command surface.
 document.addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'&&root.dataset.interfaceDesign!=='v2'&&!document.querySelector('dialog[open]')){
  e.preventDefault();const d=node('dialog');d.className='next-dialog';const search=node('input');search.placeholder='Search commands or paste link';search.setAttribute('aria-label','Search commands or paste link');search.setAttribute('role','combobox');search.setAttribute('aria-expanded','true');search.setAttribute('aria-controls','next-original-command-options');const options=node('div','next-original-command-options');options.className='next-command-list';options.setAttribute('role','listbox');let active=0;
 const highlight=()=>{const entries=[...options.children];entries.forEach((b,i)=>b.setAttribute('aria-selected',String(i===active)));if(entries[active]){search.setAttribute('aria-activedescendant',entries[active].id);entries[active].scrollIntoView({block:'nearest'})}else search.removeAttribute('aria-activedescendant')};
  const draw=()=>{const value=search.value.trim();options.replaceChildren();const entries=[{label:'Search downloads',run:()=>switchView('all',()=>{$('search').value=value;$('search').dispatchEvent(new Event('input'))})},...window.ywdNextCommands(),{label:'Create queue',run:()=>switchView('queue-overview',()=>document.querySelector('#queue-overview-new')?.click())},{label:'Settings',run:()=>switchView('settings')}];if(/^https?:\/\//i.test(value))entries.unshift({label:'Open link',run:()=>openDirect(value)});for(const entry of entries.filter(a=>!value||a.label.toLowerCase().includes(value.toLowerCase())||a.label==='Search downloads'||a.label==='Open link')){const b=button('next-command-'+options.childElementCount,entry.label,()=>{d.close();entry.run()});b.setAttribute('role','option');options.append(b)}active=0;highlight()};search.addEventListener('input',draw);search.addEventListener('keydown',e=>{const children=[...options.children];if(!children.length)return;if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();active=(active+(e.key==='ArrowDown'?1:-1)+children.length)%children.length;highlight()}else if(e.key==='Enter'){e.preventDefault();children[active]?.click()}});d.append(node('h2','','Commands'),search,options,button('','Close',()=>d.close()));document.body.append(d);d.addEventListener('close',()=>d.remove());draw();d.showModal();search.focus()
 }});
})();
