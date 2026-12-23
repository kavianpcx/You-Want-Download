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
 panel.append(el('h2','Smart rules'),el('p','Rules run in order. The first matching rule for each setting wins; explicit user choices take precedence. Existing files are unchanged.'),head,status,list);
 let initialized=false;
 async function load(){try{rules=await call('ListSmartRules')||[];paint()}catch(e){status.textContent=err(e)}}
 function paint(){list.replaceChildren();if(!rules.length){list.append(el('p','No rules configured.'));return}for(let i=0;i<rules.length;i++){
  const r=rules[i],row=el('article');row.className='next-rule-row';const title=el('strong',r.name);title.dataset.noTranslate='';const enabled=el('input');enabled.type='checkbox';enabled.checked=r.enabled;enabled.setAttribute('aria-label','Enable '+r.name);
  enabled.onchange=async()=>{enabled.disabled=true;try{await call('SaveSmartRule',{...r,enabled:enabled.checked});await load()}catch(e){enabled.checked=!enabled.checked;status.textContent=err(e)}finally{enabled.disabled=false}};
  const main=el('div');main.append(title,el('small',r.enabled?'Enabled':'Disabled'));const actions=el('div');actions.className='next-actions';
  const up=btn('Move up',async()=>{try{await call('MoveSmartRule',r.id,i-1);await load()}catch(e){status.textContent=err(e)}});up.disabled=i===0;
  const down=btn('Move down',async()=>{try{await call('MoveSmartRule',r.id,i+1);await load()}catch(e){status.textContent=err(e)}});down.disabled=i===rules.length-1;
  actions.append(up,down,btn('Edit',()=>edit(r)),btn('Delete',()=>remove(r)));row.append(enabled,main,actions);list.append(row)
 }}
 function dialog(title){const d=el('dialog');d.className='next-dialog next-rule-dialog';const form=el('form');form.method='dialog';const h=el('h2',title);form.append(h);const feedback=el('p');feedback.setAttribute('role','status');feedback.className='next-muted';d.append(form);document.body.append(d);d.addEventListener('close',()=>d.remove());return {d,form,feedback}}
 function split(s){return String(s||'').split(',').map(x=>x.trim()).filter(Boolean)}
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
  const dest=input(a.destination);dest.dir='ltr';const tags=input((a.tagNames||[]).join(', ')),category=input(a.category);
  const priority=choice([['','No change'],['low','Low'],['normal','Normal'],['high','High']],a.priority||'');
  const queues=choice([['','No change'],...(state.queues||[]).map(q=>[q.id,q.name])],a.queueId||'');if(a.queueId&&!queues.value){queues.append(new Option('Unavailable queue',a.queueId));queues.value=a.queueId}
  let collections=[];try{collections=await call('ListCollections')||[]}catch(_){}
  const collection=choice([['','No change'],...collections.filter(c=>c.kind==='manual').map(c=>[c.id,c.name])],a.collectionIds?.[0]||'');if(a.collectionIds?.[0]&&!collection.value){collection.append(new Option('Unavailable collection',a.collectionIds?.[0]));collection.value=a.collectionIds?.[0]}
  let presets=[];try{presets=(await call('ListMediaPresets')).presets||[]}catch(_){}
  const preset=choice([['','No change'],...presets.map(p=>[p.id,p.name])],a.presetId||'');if(a.presetId&&!preset.value){preset.append(new Option('Unavailable preset',a.presetId));preset.value=a.presetId}
  function condition(property,op,control){const row=el('div');row.className='next-rule-condition';const oper=el('span',op);oper.className='next-rule-operator';row.append(el('strong',property),oper,control);return row}
  function chips(control,values){const box=el('div');box.className='next-rule-chips';for(const val of values){const b=btn(val,()=>{const set=new Set(split(control.value));set.has(val)?set.delete(val):set.add(val);control.value=[...set].join(', ');sync()});box.append(b)}function sync(){const set=new Set(split(control.value));for(const b of box.children)b.setAttribute('aria-pressed',String(set.has(b.textContent)))}control.addEventListener('input',sync);sync();return box}
  const extensions=field('File extensions (comma separated)',ext);extensions.append(chips(ext,['zip','rar','7z','pdf','mp4','mp3']));
  const criteria=el('div');criteria.className='next-rule-conditions';
  criteria.append(condition('File extension','is one of',extensions),condition('File size','at least',field('Minimum size',min.group)),condition('File size','at most',field('Maximum size',max.group)));
  const advanced=el('details');advanced.className='next-rule-advanced';advanced.open=Boolean(m.domains?.length||m.filenameContains||m.mediaTypes?.length||m.sources?.length||m.statuses?.length||m.metadataContains);
  const mediaField=field('Media types',media);mediaField.append(chips(media,['video','audio','playlist','album']));
  const statuses=field('Statuses',conditions);statuses.append(chips(conditions,['queued','waiting','paused','completed','error']));
  advanced.append(el('summary','More match conditions'),condition('Source domain','matches',field('Domains',domain)),condition('Filename','contains',field('Filename contains',filename)),condition('Media type','is one of',mediaField),condition('Source','is one of',field('Sources',source)),condition('Download status','is one of',statuses),condition('Metadata','contains',field('Metadata contains',metadata)));
  const targets=el('div');targets.className='next-form-grid';targets.append(field('Destination',dest),field('Category',category),field('Tags',tags),field('Queue',queues),field('Priority',priority),field('Collection',collection),field('Media preset',preset));
  const save=btn('Save rule',async()=>{if(!f.reportValidity()||save.disabled)return;const lo=min.bytes(),hi=max.bytes();if([lo,hi].some(n=>n!==null&&(!Number.isSafeInteger(n)||n<0))||(lo!==null&&hi!==null&&lo>hi)){ui.feedback.textContent='Enter a valid file-size interval in whole bytes.';return}save.disabled=true;try{
   await call('SaveSmartRule',{id:existing.id||'',name:name.value,enabled:existing.enabled??true,
    match:{extensions:split(ext.value),domains:split(domain.value),filenameContains:filename.value,mediaTypes:split(media.value),minBytes:lo,maxBytes:hi,sources:split(source.value),statuses:split(conditions.value),metadataContains:metadata.value},
    action:{destination:dest.value,category:category.value,tagNames:split(tags.value),queueId:queues.value,priority:priority.value,collectionIds:collection.value?[collection.value]:[],presetId:preset.value}});
   ui.d.close();await load()}catch(e){ui.feedback.textContent=err(e);save.disabled=false}
  },true);
  const actions=el('div');actions.className='next-actions';actions.append(btn('Cancel',()=>ui.d.close()),save);
  f.append(field('Name',name),el('h3','Match all specified conditions'),criteria,advanced,el('h3','Apply matching actions'),targets,ui.feedback,actions);
  ui.d.showModal();name.focus()
 }
 function remove(r){const ui=dialog('Delete rule?');ui.form.append(el('p','This removes the automation only, not downloads or files.'),ui.feedback,btn('Cancel',()=>ui.d.close()),btn('Delete rule',async()=>{try{await call('DeleteSmartRule',r.id);ui.d.close();await load()}catch(e){ui.feedback.textContent=err(e)}},true));ui.d.showModal()}
 function preview(){const ui=dialog('Test smart rules');const url=input('','url'),filename=input(),size=input('','number'),dest=input(),source=input(),media=input(),metadata=input();url.required=true;size.min='0';dest.dir='ltr';const result=el('div');result.id='next-rule-preview-result';const test=btn('Preview',async()=>{if(!ui.form.reportValidity())return;try{const decision=await call('PreviewSmartRules',{url:url.value,fileName:filename.value,size:size.value===''?null:Number(size.value),source:source.value,mediaType:media.value,status:'queued',metadata:metadata.value,explicitDestination:dest.value});result.replaceChildren(el('strong',(decision.matchedRuleNames||[]).join(', ')||'No matching rules'));for(const [name,value] of Object.entries({Destination:decision.destination,Queue:decision.queueId,Priority:decision.priority,Category:decision.category,Tags:decision.tagNames?.join(', '),Preset:decision.presetId})){if(value){const p=el('p',name+': '+value);p.dataset.noTranslate='';result.append(p)}}for(const warning of decision.warnings||[])result.append(el('p',warning))}catch(e){ui.feedback.textContent=err(e)}},true);
  ui.form.append(field('URL',url),field('Filename',filename),field('Size (bytes, if known)',size),field('Explicit destination (optional)',dest),field('Source',source),field('Media type',media),field('Metadata',metadata),ui.feedback,result,test,btn('Close',()=>ui.d.close()));ui.d.showModal();url.focus()}
 window.ywdNextRulesMount=()=>{if(initialized||!api?.ListSmartRules)return;const location=document.querySelector('#next-collections-panel');if(!location)return;initialized=true;const toggle=btn('Smart rules',()=>{panel.hidden=!panel.hidden;if(!panel.hidden)void load()});location.querySelector('.next-actions')?.append(toggle);location.append(panel)};
 setTimeout(window.ywdNextRulesMount,0);window.addEventListener('ywd:interface-ready',window.ywdNextRulesMount,{once:true});
})();
