'use strict';
(()=>{
 if(!document.querySelector('.main')||queueCompanion||propertiesCompanion)return;
 const el=(tag,copy='')=>{const x=document.createElement(tag);if(copy)x.textContent=copy;return x};
 const btn=(copy,fn,primary=false)=>{const x=el('button',copy);x.type='button';x.className=primary?'next-primary':'next-button';x.onclick=fn;return x};
 const field=(title,input)=>{const x=el('label');x.className='next-field';if(input.matches('input,select'))input.setAttribute('aria-label',title);x.append(el('span',title),input);return x};
 const input=(v='',type='text')=>{const x=el('input');x.type=type;x.value=v??'';return x};
 const choice=(values,v='')=>{const x=el('select');x.dataset.nativeSelect='';for(const [id,title] of values)x.append(new Option(title,id));x.value=v;return x};
 const call=async(method,...args)=>{if(!api?.[method])throw Error('This feature is unavailable in this build.');return api[method](...args)};
 const err=e=>e?.message||String(e);
 let rules=[];
 const panel=el('div');panel.id='next-rules-panel';panel.className='next-rule-panel';panel.hidden=true;
 const status=el('p');status.className='next-muted';status.setAttribute('role','status');
 const list=el('div');list.id='next-rule-list';
 const head=el('div');head.className='next-actions';head.append(btn('New rule',()=>edit(),true),btn('Test rules',()=>preview()));
 panel.append(el('p','Rules run in order. The first matching rule for each setting wins; explicit user choices take precedence. Existing files are unchanged.'),head,status,list);
 let initialized=false;
 async function load(){try{rules=await call('ListSmartRules')||[];paint()}catch(e){status.textContent=err(e)}}
 function paint(){list.replaceChildren();if(!rules.length){list.append(el('p','No rules configured.'));return}for(let i=0;i<rules.length;i++){
  const r=rules[i],row=el('article');row.className='next-rule-row';const title=el('strong',r.name);title.dataset.noTranslate='';const enabled=el('input');enabled.type='checkbox';enabled.checked=r.enabled;enabled.setAttribute('aria-label','Enable '+r.name);
  enabled.onchange=async()=>{enabled.disabled=true;try{await call('SaveSmartRule',{...r,enabled:enabled.checked});await load()}catch(e){enabled.checked=!enabled.checked;status.textContent=err(e)}finally{enabled.disabled=false}};
  const main=el('div');main.append(el('small',String(i+1)),title,el('small',r.enabled?'Enabled':'Disabled'),el('small',summary(r)));const actions=el('div');actions.className='next-actions';
  const up=btn('Move up',async()=>{try{await call('MoveSmartRule',r.id,i-1);await load()}catch(e){status.textContent=err(e)}});up.disabled=i===0;
  const down=btn('Move down',async()=>{try{await call('MoveSmartRule',r.id,i+1);await load()}catch(e){status.textContent=err(e)}});down.disabled=i===rules.length-1;
  actions.append(up,down,btn('Edit',()=>edit(r)),btn('Delete',()=>remove(r)));row.append(enabled,main,actions);list.append(row)
 }}
 function dialog(title){const d=el('dialog');d.className='next-dialog next-rule-dialog';const form=el('form');form.method='dialog';const h=el('h2',title);form.append(h);const feedback=el('p');feedback.setAttribute('role','status');feedback.className='next-muted';d.append(form);document.body.append(d);d.addEventListener('close',()=>d.remove());return {d,form,feedback}}
 function summary(rule){
  const m=rule.match||{},a=rule.action||{},fa=document.documentElement.lang==='fa';
  const names=[m.extensions?.join(', '),m.domains?.join(', '),m.filenameContains,m.mediaTypes?.join(', '),m.sources?.join(', '),m.statuses?.join(', '),m.metadataContains,m.minBytes!=null?'≥ '+m.minBytes+' B':'',m.maxBytes!=null?'≤ '+m.maxBytes+' B':''].filter(Boolean);
  const actions=[a.destination,a.category,a.tagNames?.join(', '),a.queueId&&(state.queues?.find(q=>q.id===a.queueId)?.name||'Queue'),a.priority,a.collectionIds?.length?'Collection':'',a.presetId?'Media preset':''].filter(Boolean);
  return (names.join(' + ')||(fa?'شرط':'Condition'))+(fa?' ← ':' → ')+(actions.join(' + ')||(fa?'عمل':'Action'));
 }
 function split(s){return [...new Set(String(s||'').split(',').map(x=>x.trim()).filter(Boolean))]}
 function normalizedExtensions(s){return [...new Set(split(s).map(x=>x.replace(/^\.+/,'').toLowerCase()).filter(Boolean))]}
 async function edit(existing={}){
  const m=existing.match||{},a=existing.action||{},ui=dialog(existing.id?'Edit rule':'New rule'),f=ui.form;
  const name=input(existing.name);name.required=true;name.maxLength=80;
  const ext=input((m.extensions||[]).join(', ')),domain=input((m.domains||[]).join(', ')),filename=input(m.filenameContains),media=input((m.mediaTypes||[]).join(', ')),source=input((m.sources||[]).join(', ')),metadata=input(m.metadataContains),conditions=input((m.statuses||[]).join(', '));
  // The persisted schema stores inclusive byte bounds. Preserve exact legacy
  // byte values and choose a human-readable unit only when exactly divisible.
  function sizeControl(value){
   const units=[['1','bytes'],['1024','KiB'],['1048576','MiB'],['1073741824','GiB']];
   const byteValue=value===null||value===undefined?'':Number(value);
   const scale=byteValue===''?1048576:[1073741824,1048576,1024,1].find(n=>byteValue%n===0)||1;
   const amount=input(byteValue===''?'':byteValue/scale,'number');amount.min='0';amount.step='any';
   const unit=choice(units,String(scale));unit.setAttribute('aria-label','File size unit');
   const group=el('div');group.className='next-rule-size';group.append(amount,unit);
   return {amount,group,bytes(){return amount.value===''?null:Number(amount.value)*Number(unit.value)}}
  }
  const min=sizeControl(m.minBytes),max=sizeControl(m.maxBytes);min.amount.setAttribute('aria-label','Minimum size');max.amount.setAttribute('aria-label','Maximum size');
  const dest=input(a.destination);dest.dir='ltr';dest.maxLength=4096;const tags=input((a.tagNames||[]).join(', '));tags.maxLength=2600;tags.placeholder='Separate tags with commas';
  const destRow=el('div');destRow.className='next-rule-path';destRow.append(field('Destination',dest),btn('Browse',async()=>{try{const path=await call('ChooseDirectory');if(path&&ui.d.open){dest.value=path;dest.dispatchEvent(new Event('input',{bubbles:true}))}}catch(e){ui.feedback.textContent=err(e)}}));
  const destinationPreview=el('p');destinationPreview.className='next-muted next-rule-path-preview';destinationPreview.dir='ltr';destinationPreview.dataset.noTranslate='';
  function absolutePath(path){const normalized=path.replace(/\\/g,'/');return /^[A-Za-z]:\//.test(normalized)||/^\/\/[^/]+\/[^/]+/.test(normalized)||(path.startsWith('/')&&!path.startsWith('//'))}
  function updatePath(){const path=dest.value.trim();dest.setCustomValidity(path&&(!absolutePath(path)||/[\u0000-\u001f]/.test(path))?'Choose an absolute folder path.':'');destinationPreview.textContent=path?(absolutePath(path)?path+'  (folder writability is checked before download)':'Choose an absolute folder path.'):'No destination override';destinationPreview.title=path;destinationPreview.hidden=!path}
  dest.addEventListener('input',updatePath);updatePath();
  const priority=choice([['','No change'],['low','Low'],['normal','Normal'],['high','High']],a.priority||'');
  const queues=choice([['','No change'],...(state.queues||[]).map(q=>[q.id,q.name])],a.queueId||'');if(a.queueId&&!queues.value){queues.append(new Option('Unavailable queue',a.queueId));queues.value=a.queueId}
  let collections=[];try{collections=await call('ListCollections')||[]}catch(_){}
  const collection=choice([['','No change'],...collections.filter(c=>c.kind==='manual').map(c=>[c.id,c.name])],a.collectionIds?.[0]||'');if(a.collectionIds?.[0]&&!collection.value){collection.append(new Option('Unavailable collection',a.collectionIds?.[0]));collection.value=a.collectionIds?.[0]}
  let presets=[];try{presets=(await call('ListMediaPresets')).presets||[]}catch(_){}
  const preset=choice([['','No change'],...presets.map(p=>[p.id,p.name])],a.presetId||'');if(a.presetId&&!preset.value){preset.append(new Option('Unavailable preset',a.presetId));preset.value=a.presetId}
  let categoryNames=[];try{categoryNames=(await call('ListDownloadCategories')||[]).map(c=>c.name).filter(Boolean)}catch(_){}
  categoryNames=[...new Set(categoryNames)];
  const category=choice([['','No change'],...categoryNames.map((name,i)=>['known:'+i,name]),['custom','Custom category…']],a.category?(categoryNames.includes(a.category)?'known:'+categoryNames.indexOf(a.category):'custom'):'');
  const customCategory=input(a.category&&!categoryNames.includes(a.category)?a.category:'');customCategory.maxLength=80;
  const categoryField=field('Custom category name',customCategory);function categorySync(){categoryField.hidden=category.value!=='custom';customCategory.required=!categoryField.hidden}category.addEventListener('change',categorySync);categorySync();
  const categoryGroup=el('div');categoryGroup.className='next-rule-control-group';categoryGroup.append(field('Category',category),categoryField);
  function categoryValue(){return category.value==='custom'?customCategory.value.trim():category.value.startsWith('known:')?categoryNames[Number(category.value.slice(6))]||'':''}
  const tagsGroup=el('div');tagsGroup.className='next-rule-control-group';tagsGroup.append(field('Tags',tags));const tagTokens=el('div');tagTokens.className='next-rule-tag-tokens';tagsGroup.append(tagTokens);
  function syncTags(){tagTokens.replaceChildren();for(const tag of split(tags.value)){const token=btn(tag+' ×',()=>{tags.value=split(tags.value).filter(x=>x!==tag).join(', ');syncTags();tags.focus()});token.setAttribute('aria-label','Remove tag '+tag);token.dataset.noTranslate='';tagTokens.append(token)}}
  tags.addEventListener('input',syncTags);syncTags();
  function condition(property,op,control){const row=el('div');row.className='next-rule-condition';const oper=el('span',op);oper.className='next-rule-operator';row.append(el('strong',property),oper,control);return row}
  function chips(control,values){const box=el('div');box.className='next-rule-chips';for(const val of values){const b=btn(val,()=>{const set=new Set((control===ext?normalizedExtensions:split)(control.value));set.has(val)?set.delete(val):set.add(val);control.value=[...set].join(', ');control.dispatchEvent(new Event('input',{bubbles:true}))});box.append(b)}function sync(){const set=new Set((control===ext?normalizedExtensions:split)(control.value));for(const b of box.children)b.setAttribute('aria-pressed',String(set.has(b.textContent)))}control.addEventListener('input',sync);sync();return box}
  const extensions=field('File extensions (comma separated)',ext);extensions.append(chips(ext,['zip','rar','7z','pdf','mp4','mp3']));
  const criteria=el('div');criteria.className='next-rule-conditions';
  const mediaField=field('Media types',media);mediaField.append(chips(media,['video','audio','playlist','album']));
  const statuses=field('Statuses',conditions);statuses.append(chips(conditions,['queued','waiting','paused','completed','error']));
  const conditionOptions=[
   ['extension','File extension',condition('File extension','is one of',extensions),()=>!!ext.value,()=>ext.value=''],
   ['minimum','Minimum size',condition('File size','at least',field('Minimum size',min.group)),()=>min.amount.value!=='',()=>min.amount.value=''],
   ['maximum','Maximum size',condition('File size','at most',field('Maximum size',max.group)),()=>max.amount.value!=='',()=>max.amount.value=''],
   ['domain','Source domain',condition('Source domain','matches',field('Domains',domain)),()=>!!domain.value,()=>domain.value=''],
   ['filename','Filename',condition('Filename','contains',field('Filename contains',filename)),()=>!!filename.value,()=>filename.value=''],
   ['media','Media type',condition('Media type','is one of',mediaField),()=>!!media.value,()=>media.value=''],
   ['source','Source',condition('Source','is one of',field('Sources',source)),()=>!!source.value,()=>source.value=''],
   ['status','Status',condition('Download status','is one of',statuses),()=>!!conditions.value,()=>conditions.value=''],
   ['metadata','Metadata',condition('Metadata','contains',field('Metadata contains',metadata)),()=>!!metadata.value,()=>metadata.value='']
  ];
  const conditionPicker=choice([['','Add condition…'],...conditionOptions.map(([key,title])=>[key,title])]);conditionPicker.setAttribute('aria-label','Add condition');
  for(const [key,title,control,active,clear] of conditionOptions){
   const row=el('div');row.className='next-rule-condition-choice';row.dataset.condition=key;row.hidden=!active()&&(existing.id||key!=='extension');
   const remove=btn('Remove',()=>{clear();for(const control of row.querySelectorAll('input'))control.dispatchEvent(new Event('input',{bubbles:true}));row.hidden=true;conditionPicker.querySelector('option[value="'+key+'"]').hidden=false;themeSelect(conditionPicker).focus()});remove.setAttribute('aria-label','Remove '+title+' condition');
   row.append(control,remove);criteria.append(row);conditionPicker.querySelector('option[value="'+key+'"]').hidden=!row.hidden;
  }
  conditionPicker.onchange=()=>{const key=conditionPicker.value;if(!key)return;const row=criteria.querySelector('[data-condition="'+key+'"]');row.hidden=false;conditionPicker.querySelector('option[value="'+key+'"]').hidden=true;conditionPicker.value='';row.querySelector('input,.select-trigger,button')?.focus()};
  criteria.append(conditionPicker);
  const targets=el('div');targets.className='next-form-grid next-rule-targets';const destination=el('div');destination.className='next-rule-control-group next-rule-full';destination.append(destRow,destinationPreview);// Show only chosen actions. Existing persisted actions reopen automatically.
  const actionPicker=choice([['','Add action…'],['destination','Destination'],['category','Category'],['tags','Tags'],['queue','Queue'],['priority','Priority'],['collection','Collection'],['preset','Media preset']]);
  actionPicker.setAttribute('aria-label','Add action');
  const actionRows=[['destination',destination,()=>!!dest.value,()=>{dest.value='';updatePath()}],['category',categoryGroup,()=>!!category.value,()=>{category.value='';customCategory.value='';categorySync()}],['tags',tagsGroup,()=>!!tags.value,()=>{tags.value='';syncTags()}],['queue',field('Queue',queues),()=>!!queues.value,()=>queues.value=''],['priority',field('Priority',priority),()=>!!priority.value,()=>priority.value=''],['collection',field('Collection',collection),()=>!!collection.value,()=>collection.value=''],['preset',field('Media preset',preset),()=>!!preset.value,()=>preset.value='']];
  for(const [key,control,active,clear] of actionRows){
   const row=el('div');row.className='next-rule-action-row';row.dataset.action=key;row.hidden=!active()&&(existing.id||key!=='destination');
   const removeAction=btn('Remove',()=>{clear();row.hidden=true;actionPicker.querySelector('option[value="'+key+'"]').hidden=false;themeSelect(actionPicker).focus()});
   removeAction.setAttribute('aria-label','Remove '+actionPicker.querySelector('option[value="'+key+'"]').textContent+' action');row.append(control,removeAction);targets.append(row);
   actionPicker.querySelector('option[value="'+key+'"]').hidden=!row.hidden;
  }
  actionPicker.onchange=()=>{const key=actionPicker.value;if(!key)return;const row=targets.querySelector('[data-action="'+key+'"]');row.hidden=false;actionPicker.querySelector('option[value="'+key+'"]').hidden=true;actionPicker.value='';row.querySelector('input,.select-trigger,button')?.focus()};
  targets.append(actionPicker);
  function payload(){return {id:existing.id||'',name:name.value,enabled:existing.enabled??true,
    match:{extensions:normalizedExtensions(ext.value),domains:split(domain.value),filenameContains:filename.value,mediaTypes:split(media.value),minBytes:min.bytes(),maxBytes:max.bytes(),sources:split(source.value),statuses:split(conditions.value),metadataContains:metadata.value},
    action:{destination:dest.value.trim(),category:categoryValue(),tagNames:split(tags.value),queueId:queues.value,priority:priority.value,collectionIds:collection.value?[collection.value,...(a.collectionIds||[]).slice(1)]:[],presetId:preset.value}}}
  const original=JSON.stringify(payload());
  let saving=false;
  function updateSaveAvailability(){
   const {name,match:m,action:a}=payload();
   const condition=m.extensions.length||m.domains.length||m.filenameContains.trim()||
    m.mediaTypes.length||m.sources.length||m.statuses.length||m.metadataContains.trim()||
    m.minBytes!==null||m.maxBytes!==null;
   const action=a.destination||a.category||a.tagNames.length||a.queueId||a.priority||
    a.collectionIds.length||a.presetId;
   const lo=m.minBytes,hi=m.maxBytes;
   const sizesValid=![lo,hi].some(n=>n!==null&&(!Number.isSafeInteger(n)||n<0))&&
    !(lo!==null&&hi!==null&&lo>hi);
   save.disabled=saving||!(name.trim()&&condition&&action&&sizesValid&&
    (category.value!=='custom'||a.category)&&(!a.destination||absolutePath(a.destination)));
  }
  const save=btn('Save rule',async()=>{
   if(!f.reportValidity()||save.disabled)return;
   const request=payload(),m=request.match,a=request.action,lo=m.minBytes,hi=m.maxBytes;
   const fail=msg=>{ui.feedback.textContent=msg;ui.feedback.scrollIntoView({block:'nearest'})};
   if([lo,hi].some(n=>n!==null&&(!Number.isSafeInteger(n)||n<0))||(lo!==null&&hi!==null&&lo>hi)){fail('Enter a valid file-size interval in whole bytes.');return}
   if(!m.extensions.length&&!m.domains.length&&!m.filenameContains.trim()&&!m.mediaTypes.length&&!m.sources.length&&!m.statuses.length&&!m.metadataContains.trim()&&lo===null&&hi===null){fail('Choose at least one match condition.');return}
   if(category.value==='custom'&&!a.category){fail('Enter a custom category name.');return}
   if(!a.destination&&!a.category&&!a.tagNames.length&&!a.queueId&&!a.priority&&!a.collectionIds.length&&!a.presetId){fail('Choose at least one rule action.');return}
   if(a.queueId&&!(state.queues||[]).some(q=>q.id===a.queueId)||a.collectionIds.some(id=>!collections.some(c=>c.id===id&&c.kind==='manual'))||a.presetId&&!presets.some(p=>p.id===a.presetId)){fail('Choose an existing queue, collection or preset.');return}
   if(a.presetId&&!m.mediaTypes.length){fail('Media preset rules must specify applicable media types.');return}
   saving=true;updateSaveAvailability();cancel.disabled=true;
   try{
    if(a.destination&&a.destination!==(existing.action?.destination||'')&&api?.InspectSmartRuleDestination){
     const checked=await call('InspectSmartRuleDestination',a.destination);
     if(!ui.d.open)return;
     // Keep the draft if the new path changed while its ACL was being checked.
     if(JSON.stringify(payload())!==JSON.stringify(request)){fail('The draft changed. Review the updated values before saving.');saving=false;updateSaveAvailability();cancel.disabled=false;return}
     destinationPreview.textContent=checked.exists?'Destination is accessible: '+checked.path:'Existing parent is accessible; the folder will be created only when a download is added: '+checked.path;
    }
    await call('SaveSmartRule',request);ui.d.close();await load()}catch(e){fail(err(e));saving=false;updateSaveAvailability();cancel.disabled=false}
  },true);
  const actions=el('div');actions.className='next-actions next-rule-footer';const guard=el('div');guard.className='next-rule-discard';guard.hidden=true;
  const cancel=btn('Cancel',requestClose);
  const close=btn('×',requestClose);
  close.className='icon-btn rule-close';
  close.setAttribute('aria-label',document.documentElement.lang==='fa'?'بستن':'Close');
  f.querySelector('h2').append(close);
  f.addEventListener('submit',e=>e.preventDefault());
  if(existing.id){
   const revert=btn('Revert',()=>{if(!saving){ui.d.close();edit(existing)}});
   const del=btn('Delete rule',()=>{if(!saving)remove(existing,ui.d)});
   actions.append(del,revert);
  }
  let lastField=name;
  f.addEventListener('focusin',e=>{if(body.contains(e.target))lastField=e.target});
  function resumeDraft(){guard.hidden=true;actions.hidden=false;body.inert=false;close.disabled=false;lastField.focus()}
  guard.setAttribute('role','alertdialog');guard.setAttribute('aria-label','Discard unsaved rule changes?');
  actions.append(cancel,save);guard.append(el('span','Discard unsaved rule changes?'),btn('Continue editing',resumeDraft),btn('Discard changes',()=>ui.d.close()));
  function requestClose(){if(saving)return;if(!guard.hidden){resumeDraft();return}if(JSON.stringify(payload())===original){ui.d.close();return}body.inert=true;actions.hidden=true;close.disabled=true;guard.hidden=false;guard.querySelector('button').focus()}
  ui.d.addEventListener('cancel',e=>{e.preventDefault();requestClose()});
  const body=el('div');body.className='next-rule-body';
  body.append(el('p',document.documentElement.lang==='fa'?'قانون روی دانلودهای مطابق اعمال می‌شود. مجموعه فقط گروه‌بندی است. پوشه محل ذخیرهٔ واقعی فایل است.':'Rules apply actions to matching downloads. Collections group entries. The destination folder stores the files.'),field('Name',name),el('h3','If all conditions match'),criteria,el('h3','Then apply'),targets,ui.feedback);
  const live=el('p',summary(payload()));live.className='rule-summary';live.setAttribute('role','status');
  body.append(live);
  const refreshSummary=()=>{live.textContent=summary(payload());updateSaveAvailability()};
  for(const event of ['input','change','click'])body.addEventListener(event,refreshSummary);
  f.append(body,guard,actions);updateSaveAvailability();ui.d.classList.add('next-rule-editor');for(const select of body.querySelectorAll('select'))themeSelect(select);ui.d.showModal();name.focus()
 }
 function remove(r,editor){if(!r.id)return;const ui=dialog('Delete rule?');ui.form.append(el('p','This removes the automation only, not downloads or files.'),ui.feedback,btn('Cancel',()=>ui.d.close()),btn('Delete rule',async()=>{try{await call('DeleteSmartRule',r.id);ui.d.close();editor?.close();await load()}catch(e){ui.feedback.textContent=err(e)}},true));ui.d.showModal()}
 function preview(){
  const ui=dialog('Test smart rules'),url=input('','url'),filename=input(),size=input('','number'),dest=input(),source=input(),media=input(),metadata=input();
  url.required=true;url.dir='ltr';size.min='0';dest.dir='ltr';
  const result=el('div');result.id='next-rule-preview-result';result.setAttribute('role','status');result.tabIndex=-1;
  let revision=0;
  function localName(raw){try{const u=new URL(raw);if(!['http:','https:'].includes(u.protocol)||u.username||u.password)return '';const last=u.pathname.split('/').filter(Boolean).pop();return last?decodeURIComponent(last).replace(/[\\/:*?"<>|\u0000-\u001f]/g,'_').slice(0,200):''}catch(_){return ''}}
  const test=btn('Preview',async()=>{
   if(!ui.form.reportValidity())return;
   const current=++revision;test.disabled=true;result.replaceChildren();
   const raw=url.value.trim(),safeName=filename.value.trim()||localName(raw);
   try{
    const decision=await call('PreviewSmartRules',{url:raw,fileName:safeName,size:size.value===''?null:Number(size.value),source:source.value,mediaType:media.value,status:'queued',metadata:metadata.value,explicitDestination:dest.value});
    if(current!==revision||!ui.d.open)return;
    const winner=(decision.matchedRuleNames||[]).join(', ')||'No matching rules';
    result.replaceChildren(el('strong',winner));if(safeName)result.append(el('p',safeName));
    for(const [name,value] of Object.entries({Destination:decision.destination,Queue:decision.queueId,Priority:decision.priority,Category:decision.category,Tags:decision.tagNames?.join(', '),Preset:decision.presetId})){
     if(value){const p=el('p',name+': '+value);p.dataset.noTranslate='';result.append(p)}
    }
    for(const warning of decision.warnings||[])result.append(el('p',warning));
    // Keep every entered field mounted and retain the user's disclosure state.
    // Bring the result into the scroll viewport and move focus on explicit
    // Preview only; a stale response or a subsequent edit can never do this.
    result.scrollIntoView({block:'nearest'});
    result.focus({preventScroll:true});
   }catch(e){if(current===revision&&ui.d.open)ui.feedback.textContent=err(e)}
   finally{if(current===revision)test.disabled=false}
  },true);
  const details=el('details');details.className='next-rule-sample-details';details.append(el('summary','Add sample details'),field('Filename',filename),field('Size (bytes, if known)',size),field('Explicit destination (optional)',dest),field('Source',source),field('Media type',media),field('Metadata',metadata));
  // Local sample derivation only; stale UI callbacks cannot publish a result for
  // a different URL or explicit setting. An explicit filename is never overwritten.
  for(const control of [url,filename,size,dest,source,media,metadata])control.addEventListener('input',()=>{++revision;test.disabled=false;result.replaceChildren();ui.feedback.textContent='';if(control===url)filename.placeholder=localName(url.value)});
  const body=el('div');body.className='next-rule-body';body.append(el('p','Preview only. No files or downloads are created.'),field('URL',url),ui.feedback,result,details);
  const footer=el('div');footer.className='next-actions next-rule-footer';footer.append(btn('Close',()=>ui.d.close()),test);ui.form.append(body,footer);ui.d.classList.add('next-rule-editor');ui.d.showModal();url.focus()
 }
 window.ywdNextRulesMount=()=>{
  if(initialized||!api?.ListSmartRules)return;
  const location=document.querySelector('#next-collections-panel');if(!location)return;
  initialized=true;
  const toggle=btn('Smart rules',()=>setOpen(panel.hidden));panel.setAttribute('role','region');panel.setAttribute('aria-label','Smart rules');
  toggle.setAttribute('aria-controls',panel.id);toggle.setAttribute('aria-expanded','false');
  const close=btn('×',()=>setOpen(false));close.className='icon-btn rule-close';close.setAttribute('aria-label','Close Smart rules');
  head.append(close);
  function setOpen(open){
    panel.hidden=!open;toggle.setAttribute('aria-expanded',String(open));
    if(open){void load();head.firstElementChild.focus();panel.scrollIntoView({block:'nearest'})}
    else toggle.focus();
  }
  panel.addEventListener('keydown',event=>{if(event.key==='Escape'){event.stopPropagation();event.preventDefault();setOpen(false)}});
  const controls=location.querySelector('.next-actions');
  controls.append(toggle);controls.after(panel);
 };
 setTimeout(window.ywdNextRulesMount,0);window.addEventListener("ywd:interface-ready",window.ywdNextRulesMount,{once:true});
})();
