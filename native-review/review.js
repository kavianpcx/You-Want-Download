'use strict';
(async () => {
 const byId=id=>document.getElementById(id);
 const api=window.go?.main?.NativeReviewWindow;
 const files=byId('files'), primary=byId('primary'), folder=byId('folder'), withQueue=byId('queue');
 let timing='start', operationSignature='', operationID='';
 const split=document.createElement('span');split.style.cssText='position:relative;display:inline-flex;gap:2px';primary.before(split);split.append(primary);
 const timingArrow=document.createElement('button');timingArrow.type='button';timingArrow.className='secondary';timingArrow.textContent='▾';timingArrow.setAttribute('aria-label','Choose download timing');timingArrow.setAttribute('aria-expanded','false');
 const timingMenu=document.createElement('div');timingMenu.hidden=true;timingMenu.setAttribute('role','menu');timingMenu.style.cssText='position:absolute;z-index:10;bottom:calc(100% + 6px);right:0;min-width:170px;display:none;background:var(--panel,#182332);border:1px solid #6b7890;border-radius:6px;padding:4px';
 timingArrow.style.minWidth='32px';
 const closeTiming=()=>{timingMenu.hidden=true;timingMenu.style.display='none';timingArrow.setAttribute('aria-expanded','false')};
 for(const [mode,label] of [['start','Download now'],['list','Add to list'],['queue','Add to queue']]){const b=document.createElement('button');b.type='button';b.className='secondary';b.style.cssText='display:block;width:100%;margin:2px 0';b.textContent=label;b.setAttribute('role','menuitemradio');b.dataset.timing=mode;b.onclick=()=>{timing=mode;withQueue.checked=mode==='queue';closeTiming();sync();if(mode==='queue'){const toggle=document.querySelector('.v2-review-settings-toggle');if(!picker.getClientRects().length&&toggle?.getClientRects().length&&toggle.getAttribute('aria-expanded')!=='true')toggle.click();if(!picker.disabled&&picker.getClientRects().length)picker.focus();else if(!toggle?.getClientRects().length)primary.focus()}else primary.focus()};timingMenu.append(b)}
 timingArrow.onclick=()=>{if(!timingMenu.hidden){closeTiming();return}timingMenu.hidden=false;timingMenu.style.display='block';timingArrow.setAttribute('aria-expanded','true');timingMenu.querySelector('[data-timing="'+timing+'"]').focus()};
 timingMenu.addEventListener('keydown',e=>{if(e.key==='Escape'){e.preventDefault();e.stopPropagation();closeTiming();timingArrow.focus()}else if(['ArrowDown','ArrowUp','Home','End'].includes(e.key)){e.preventDefault();const a=[...timingMenu.children];a[e.key==='Home'?0:e.key==='End'?a.length-1:(a.indexOf(document.activeElement)+(e.key==='ArrowDown'?1:-1)+a.length)%a.length].focus()}});
 split.append(timingArrow,timingMenu);withQueue.closest('label').hidden=true;document.addEventListener('pointerdown',e=>{if(!split.contains(e.target))closeTiming()});
 const picker=byId('queue-picker'), queueHint=byId('queue-hint'), cancel=byId('cancel'), feedback=byId('feedback');
 let directory='', busy=false,mounting=true,closed=false,queueEntries=[];
 window.addEventListener('pagehide',()=>{closed=true;},{once:true});
 const checks=[], entries=[];
 let modernGroups=[],sizeSummary=null,captureSize=0,singleDirect=false,organization=null;
 const sizeText=n=>n<1024?n+' B':n<1048576?(n/1024).toFixed(1)+' KB':(n/1048576).toFixed(1)+' MB';
 const list=files.closest('section'), loading=byId('review-loading');
 const finishLoading=()=>{mounting=false;loading.remove();list.setAttribute('aria-busy','false');};
 const yieldForPaint=()=>new Promise(resolve=>requestAnimationFrame(()=>setTimeout(resolve,0)));
 const hiding=byId('hide-pages'),navigation=byId('hide-nav'),images=byId('hide-images'),selectVisible=byId('select-visible');
 const visible=()=>entries.filter(e=>!e.filtered);
 const linkKind=raw=>{
   const u=new URL(raw);
   const p=u.pathname.toLowerCase();
   if(p.endsWith('/')&&(!u.search||/^\?c=[nmsd](?:[;&]o=[ad])?$/i.test(u.search)))return 'nav';
   if(/\.(?:html?|xhtml|shtml|aspx?)$/.test(p)||/\/(?:index|default)(?:\.(?:php|cgi))?$/.test(p)&&!u.search)return 'page';
   if(u.hash&&!u.search&&!/\.[a-z0-9]{1,10}$/.test(p))return 'nav';
   return 'file';
 };
 const filter=()=>{
   let hidden=0;
   const search=byId('review-search')?.value.trim().toLocaleLowerCase()||'';
   for(const e of entries){
     e.filtered=!singleDirect&&((hiding.checked&&e.kind==='page')||(navigation.checked&&e.kind==='nav')||(images.checked&&e.image));
     e.filtered ||= Boolean(search&&!e.searchText.includes(search));
     e.row.hidden=e.filtered||Boolean(e.group?.collapsed);
     if(e.filtered)hidden++
   }
   const tiny=entries.length<=2&&!hidden;
   const filters=document.querySelector('.review-filters');if(filters)filters.hidden=singleDirect||tiny;
   const filterToggle=document.querySelector('.v2-review-filter-toggle');if(filterToggle)filterToggle.hidden=singleDirect||tiny;
   byId('hidden-count').textContent=hidden?(sizeSummary?
     window.ywdNativeReviewV2.count(hidden===1?'{n} link hidden':'{n} links hidden',hidden):
     hidden+' link'+(hidden===1?'':'s')+' hidden'):'';
   sync();
 };
 function groupRows(target,modern){
   const buckets=new Map();
   for(const item of entries){
     try {
       const u=new URL(item.url),raw=decodeURIComponent(u.pathname);
       const match=raw.match(/^(.*?)[._ -]part[._ -]?(\d{1,6})\.(rar|zip|7z)$/i);
       if(!match)continue;
       const key=u.origin+match[1]+'.'+match[3].toLowerCase();
       const bucket=buckets.get(key)||[];bucket.push({item,part:Number(match[2])});buckets.set(key,bucket);
     }catch{}
   }
   for(const [key,items] of buckets){
     if(items.length<2||new Set(items.map(x=>x.part)).size!==items.length)continue;
     const row=document.createElement('tr');row.className='v2-review-group';
     const cell=row.insertCell();cell.colSpan=modern?4:5;
     const label=document.createElement('label'),box=document.createElement('input');box.type='checkbox';
     const groupTitle=document.createElement('span');groupTitle.textContent=key.slice(key.lastIndexOf('/')+1);groupTitle.title=groupTitle.textContent;
     const packageIcon=document.createElement('span');packageIcon.className='v2-review-package';packageIcon.setAttribute('aria-hidden','true');
     packageIcon.innerHTML='<svg viewBox="0 0 24 24"><path d="m3 7 9-4 9 4v10l-9 4-9-4zM3 7l9 4 9-4m-9 4v10M7.5 5l9 4"/></svg>';
     const details=document.createElement('small');details.textContent=modern?window.ywdNativeReviewV2.count('{n} parts',items.length):items.length+' parts';
     const groupHead=document.createElement('div');groupHead.className='v2-review-group-head';
     label.append(box,packageIcon,groupTitle,details);
     const expand=document.createElement('button');expand.type='button';expand.className='v2-review-expand';
     expand.setAttribute('aria-expanded','true');expand.setAttribute('aria-label','Collapse multipart group');
     expand.title='Collapse multipart group';expand.innerHTML='<svg viewBox="0 0 16 16" aria-hidden="true"><path d="m3 6 5 5 5-5"/></svg>';
     groupHead.append(label,expand);cell.append(groupHead);target.insertBefore(row,items[0].item.row);
     const members=items.sort((a,b)=>a.part-b.part).map(x=>x.item),group={row,box,members,collapsed:false};
     let anchor=row;
     for(const member of members){member.group=group;member.row.classList.add('v2-review-member');anchor.after(member.row);anchor=member.row;}
     box.onchange=()=>{for(const e of members.filter(x=>!x.filtered))e.box.checked=box.checked;sync()};
     expand.onclick=()=>{
       group.collapsed=!group.collapsed;
       const name=group.collapsed?'Expand multipart group':'Collapse multipart group';
       expand.title=name;expand.setAttribute('aria-label',name);expand.setAttribute('aria-expanded',String(!group.collapsed));
       members.forEach(e=>e.row.hidden=e.filtered||group.collapsed);
     };
     modernGroups.push(group);
   }
 }
 const sync=()=>{
   const toQueue=withQueue.checked;
   const shown=visible(), visiblePicked=shown.filter(e=>e.box.checked).length;
   const picked=entries.filter(e=>e.box.checked).length;
   const hiddenPicked=picked-visiblePicked;
   const selection=byId('selection-count');
   if(selection)selection.textContent=(sizeSummary||singleDirect?'':picked+' selected')+(hiddenPicked?(sizeSummary?'':' · ')+(sizeSummary?window.ywdNativeReviewV2.count('{n} hidden selected',hiddenPicked):hiddenPicked+' hidden selected'):'');
   const empty=byId('review-empty');if(empty)empty.hidden=mounting||shown.length>0;
   byId('detected-count').textContent=sizeSummary?window.ywdNativeReviewV2.count(entries.length===1?'{n} link detected':'{n} links detected',entries.length):entries.length+(entries.length===1?' link detected':' links detected');
   byId('visible-count').textContent=sizeSummary?window.ywdNativeReviewV2.count(shown.length===1?'{n} link visible':'{n} links visible',shown.length):shown.length+(shown.length===1?' link visible':' links visible');
   if(sizeSummary){
     sizeSummary.textContent=singleDirect?'':picked?(captureSize?picked+' selected · '+sizeText(captureSize):window.ywdNativeReviewV2.count('{n} selected · {n} unknown size',picked)):'No links selected';
     sizeSummary.parentElement.dataset.selected=String(picked>0);
   }
   for(const {row,box,members} of modernGroups){
     const candidates=members.filter(e=>!e.filtered);
     const selected=candidates.filter(e=>e.box.checked).length;
     row.hidden=!candidates.length;
     box.checked=Boolean(candidates.length)&&selected===candidates.length;
     box.indeterminate=selected>0&&selected<candidates.length;
     box.disabled=busy||!candidates.length;
   }
   selectVisible.indeterminate=visiblePicked>0&&visiblePicked<shown.length;
   selectVisible.checked=shown.length>0&&visiblePicked===shown.length;
   selectVisible.disabled=busy||!shown.length;
   primary.disabled=mounting||busy||!picked||(toQueue&&!picker.value)||Boolean(organization&&!organization.valid());
   organization?.setDisabled(busy);
   const actionName=toQueue?`Add ${picked} to ${picker.selectedOptions[0]?.textContent||'queue'}`:timing==='list'?(picked>1?`Add ${picked} to list`:'Add to list'):picked>1?`Download ${picked} now`:'Download now';timingArrow.disabled=busy;for(const b of timingMenu.children)b.setAttribute('aria-checked',String(b.dataset.timing===timing));
   primary.setAttribute('aria-label',actionName);
   primary.title=actionName;
   const actionLabel=primary.querySelector('.review-action-caption');
   if(actionLabel)actionLabel.textContent=busy?'Adding…':actionName;
   window.ywdNativeReviewV2?.primary(actionName,busy);
   byId('start-icon').toggleAttribute('hidden',toQueue);
   byId('queue-icon').toggleAttribute('hidden',!toQueue);
   for(const c of [folder,hiding,navigation,images,...checks,byId('capture-folder-reset'),byId('capture-browser-fallback'),byId('capture-priority'),...document.querySelectorAll('#capture-advanced input')])c.disabled=busy;
   byId('queue-options').hidden=!toQueue||!picker.value;
   queueHint.hidden=!toQueue;
   const selectedQueue=queueEntries.find(q=>q.id===picker.value);
   queueHint.textContent=selectedQueue?(selectedQueue.mayStart?'May start immediately.':selectedQueue.nextStart?'Next start: '+new Date(selectedQueue.nextStart).toLocaleString():('Queued files wait until you start the queue.'+(selectedQueue.nextStop?' Next stop: '+new Date(selectedQueue.nextStop).toLocaleString():''))):'Create a queue in Queues first.';
   picker.disabled=busy||!toQueue||!picker.value;
   withQueue.disabled=busy;
 };
 cancel.onclick=()=>void api?.Close();
 document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!busy) cancel.click()});
 try {
   if(!api)throw Error('Open this review from the desktop app.');
   const model=await api.Review();timing=model.defaultTiming==="list"?"list":"start";
   const capture=Boolean(model.captureId);if(capture){captureSize=Number(model.captureLength)||0;byId('capture-priority-field').hidden=false;document.querySelector('header h1').textContent='Import download';document.querySelector('header p').textContent='Cancel leaves this download unstarted.'}
   if (['cinema','light','cute','black','matrix'].includes(model.theme)) document.documentElement.dataset.theme=model.theme;
   singleDirect=model.links.length===1&&(capture||linkKind(model.links[0])==='file');
   document.documentElement.dataset.reviewMode=singleDirect?'single':'batch';
   const modern=window.ywdNativeReviewV2?.setup(model);
   if(singleDirect){
     document.querySelector('.review-filters').hidden=true;
     selectVisible.closest('label').hidden=true;
     document.querySelector('.v2-review-toolbar')?.setAttribute('hidden','');
     document.querySelector('.check-col').hidden=true;
   } else if(!modern){
     const label=document.createElement('label'), search=document.createElement('input');
     search.id='review-search';search.type='search';search.placeholder='Search in links';
     label.className='review-search-original';search.setAttribute('aria-label','Search in links');label.append(search);
     document.querySelector('.review-list').prepend(label);
   }
   if(capture){document.querySelector('header h1').textContent='Import download';document.querySelector('header p').textContent='Cancel leaves this download unstarted.'}
   if(model.links.length>32)await yieldForPaint();
   const fragment=document.createDocumentFragment();
   let sliceStart=performance.now();
   for(const [i,url] of model.links.entries()){
     const row=document.createElement('tr'), label=document.createElement('label'), box=document.createElement('input');
     const cell=(cls='')=>{const td=document.createElement('td');td.className=cls;row.append(td);return td;};
     box.type='checkbox';box.id='review-item-'+i;box.checked=model.links.length===1;box.onchange=sync;checks.push(box);
     cell('check-col').append(box);if(singleDirect){box.hidden=true;box.closest('td').hidden=true;}else label.htmlFor=box.id;
     const type=document.createElement('span');type.className='type';type.setAttribute('aria-hidden','true');
     const filename=model.previewNames[i], suffix=/\.[a-z0-9]{1,10}$/i.exec(filename)?.[0]||'';
     const ext=suffix.slice(1).toLowerCase();
     const glyph=document.createElementNS('http://www.w3.org/2000/svg','svg');
     glyph.setAttribute('viewBox','0 0 24 24');
     const archive=/^(?:rar|zip|7z|tar|gz|bz2|xz|zst|tgz)$/.test(ext);
     const executable=/^(?:exe|msi|msix|appx)$/.test(ext);
     const picture=/^(?:avif|bmp|gif|heic|ico|jpe?g|png|svg|tiff?|webp)$/.test(ext);
     type.dataset.kind=archive?'archive':executable?'program':picture?'image':'file';
     const path=document.createElementNS(glyph.namespaceURI,'path');
     path.setAttribute('d',archive?'M4 5h16v5H4zm1 5h14v10H5zm5 3h4m-2-8v5':executable?'M3 5h18v13H3zm0 4h18m-14-2h.01m9 6 2 2-2 2m-5-4-2 2 2 2':picture?'M4 4h16v16H4zm2 13 4-5 3 3 2-2 3 4m-5-8h.01':'M6 3h8l4 4v14H6zM14 3v5h4M9 12h6m-6 4h6');
     if(modern&&!archive&&!executable&&!picture){
       const fallback=/^(mp4|mkv|mov|avi|webm|ogv|mpeg)$/.test(ext)?['video','M4 5h16v14H4zM10 8l6 4-6 4z']:
         /^(mp3|wav|flac|ogg|oga|m4a|aac)$/.test(ext)?['audio','M9 17V6l10-2v11M9 16c-4-1-6 3-3 4 2 .7 3-.8 3-3m10-3c-4-1-6 3-3 4 2 .7 3-.8 3-3']:
         /^[di]so$|^img$/.test(ext)?['disc','M5 3h8l6 6v12H5zM13 3v6h6M16.5 14.5a4 4 0 1 1-8 0 4 4 0 0 1 8 0Zm-4 0h.01']:
         ext==='pdf'?['pdf','M5 3h8l6 6v12H5zM13 3v6h6M8 16c3-4 3-8 2-6-.6 2 3 6 6 6 2-1-4-3-8 0Z']:null;
       if(fallback){type.dataset.kind=fallback[0];path.setAttribute('d',fallback[1]);}
     }
     glyph.append(path);
     if(window.ywdFileIcons)window.ywdFileIcons.render(type,filename,archive?'archives':executable?'programs':picture?'images':'other',()=>glyph);
     else type.append(glyph);
     const file=document.createElement('strong');
     file.className='file-name';file.textContent=filename;file.title=filename;
     label.className='filename-label';label.append(type,file);
     cell('filename-cell').append(label);
     const format=cell('file-format');
     if(modern){
       const badge=document.createElement('span');badge.className='v2-review-format';
       badge.dataset.kind=archive?'archive':executable?'program':picture?'image':/^(mp4|mkv|mov|avi|webm|ogv|mp3|wav|flac|ogg|oga)$/.test(ext)?'media':ext==='pdf'?'pdf':'file';
       badge.textContent=ext.toUpperCase()||'FILE';format.append(badge);
     }else format.textContent=ext.toUpperCase()||'FILE';
     const size=cell('file-size');size.textContent='Unknown';size.title='Size unknown';
     if(captureSize){size.textContent=sizeText(captureSize);size.title='Reported size';}
     const link=document.createElement('span');link.className='link';const safe=new URL(url);link.textContent=safe.hostname;link.title=safe.hostname+safe.pathname+(safe.search?'?…':'');
     cell('source-cell').append(link);
     if(modern||singleDirect){
       if(!captureSize)size.textContent=singleDirect?'Size unknown':'Unknown';link.dir='ltr';link.textContent=new URL(url).hostname;file.dir='ltr';
       const identity=document.createElement('span');identity.className=modern?'v2-review-identity':'single-review-identity';
       // Keep the source-cell node for Original; V2 displays source metadata with file identity.
       const source=link.cloneNode(true);identity.append(file,source);label.append(identity);
     }
     fragment.append(row);entries.push({row,box,kind:linkKind(url),image:picture,url,searchText:(filename+' '+url).toLocaleLowerCase()});
     if(performance.now()-sliceStart>7&&i+1<model.links.length){await yieldForPaint();if(closed)return;sliceStart=performance.now();}
   }
   if(!singleDirect)groupRows(fragment,modern);
   if(modern){
     sizeSummary=document.querySelector('.v2-review-subtotal');
   }
   if(modern&&entries.length>40){
     // Preserve grouping and the original selection indexes before any rows are painted.
     // Mount one viewport first, then yield only between remaining measured slices.
     const rows=[...fragment.children], first=Math.max(8,Math.ceil(list.clientHeight/44)+2);
     files.append(...rows.slice(0,first));loading.remove();
     for(let i=first;i<rows.length;){
       await yieldForPaint();if(closed)return;
       const start=performance.now(),batch=document.createDocumentFragment();
       do{batch.append(rows[i++]);}while(i<rows.length&&performance.now()-start<5);
       files.append(batch);
     }
   }else files.append(fragment);
   finishLoading();
   feedback.textContent='';
   queueEntries=model.queues;
   for(const q of queueEntries)picker.add(new Option(q.name,q.id));
   if(!model.queues.length){picker.add(new Option('No queues', ''));queueHint.textContent='Create a queue in Queues first.';}
   if(capture)byId('capture-browser-fallback').onclick=async()=>{if(busy)return;busy=true;sync();try{await api.ReleaseCapture();await api.Close()}catch(e){feedback.textContent=String(e?.message||e);busy=false;sync()}};
   const folderLabel=byId('directory');
   const savedFolder=model.directory||'Default download folder';
   const shortenFolder=path=>path.length<=48?path:path.slice(0,20)+'…'+path.slice(-25);
   const fullFolder=()=>organization?.mode.value!=='direct'&&organization?.value()?organization.value():(directory||savedFolder);
   folderLabel.tabIndex=0;
   folderLabel.addEventListener('focus',()=>folderLabel.textContent=fullFolder());
   folderLabel.addEventListener('blur',()=>folderLabel.textContent=shortenFolder(fullFolder()));
   const copy=document.createElement('button');copy.type='button';copy.className='secondary review-copy-path';copy.textContent='Copy path';copy.onclick=async()=>{try{const path=fullFolder();if(window.runtime?.ClipboardSetText){if(await window.runtime.ClipboardSetText(path)===false)throw Error()}else await navigator.clipboard.writeText(path);feedback.textContent='Path copied.'}catch{feedback.textContent='Could not copy the path.'}};
   folderLabel.parentElement.append(copy);
   copy.hidden=true;
   if(window.ywdFolderOrganization){
     organization=window.ywdFolderOrganization.make(
       ()=>directory||model.directory||'',
       ()=>singleDirect&&(capture&&byId('capture-filename').value.trim()||model.previewNames[0])||'',
       ()=>{paintFolder();sync()}
     );
     const options=document.createElement('details');options.className='review-folder-options';const summary=document.createElement('summary');summary.textContent='Folder options';options.append(summary,organization.row,copy);copy.hidden=false;document.querySelector('.review-destination .destination').after(options);
     if(capture)byId('capture-filename').addEventListener('input',()=>{organization.render();sync()});
   }
   function paintFolder(){
     folderLabel.textContent=document.activeElement===folderLabel?fullFolder():shortenFolder(fullFolder());
     folderLabel.title=fullFolder();folderLabel.setAttribute('aria-label',fullFolder());
     organization?.render();
     if(capture){
       byId('capture-folder-reset').hidden=!directory;
       byId('capture-folder-policy').textContent=directory?'Custom folder for this download only.':'Use the saved download folders unless you choose another folder.';
     }
   }
   paintFolder();
   if(modern){folderLabel.tabIndex=0;picker.title=picker.selectedOptions[0]?.textContent||'';}
   byId('capture-folder-reset').onclick=()=>{if(busy)return;directory='';paintFolder();byId('duplicate-actions').hidden=true;folder.focus()};
   withQueue.onchange=picker.onchange=()=>{if(modern)picker.title=picker.selectedOptions[0]?.textContent||'';sync()};
   folder.onclick=async()=>{
     busy=true;feedback.textContent='';sync();
     try{const dir=await api.ChooseFolder();if(dir){directory=dir;paintFolder();byId('duplicate-actions').hidden=true;}}
     catch(e){feedback.textContent=String(e?.message||e);}
     finally{busy=false;sync();}
   };
   const duplicate=byId('duplicate-actions');
   document.addEventListener('change',()=>{duplicate.hidden=true;});
   byId('duplicate-cancel').onclick=()=>{duplicate.hidden=true;feedback.textContent='';primary.focus();};
   byId('duplicate-keep').onclick=()=>submit('keep');
   primary.onclick=()=>submit('');
   async function submit(action){
     const picked=entries.flatMap((e,i)=>e.box.checked?[i]:[]);
     if(busy||!picked.length||(withQueue.checked&&!picker.value)||Boolean(organization&&!organization.valid()))return;
     const targetDirectory=organization&&organization.mode.value!=='direct'?organization.value():directory;
     if(capture&&(!byId('capture-checksum').reportValidity()||!byId('capture-speed-limit').reportValidity()))return;
     if(capture&&Number(byId('capture-speed-limit').value)>0&&Number(byId('capture-speed-limit').value)<64){feedback.textContent='Use 0 or at least 64 KiB/s.';return;}
     busy=true;cancel.disabled=true;duplicate.hidden=true;feedback.textContent='';sync();
     try {
       const payload={action:timing,picked,directory:targetDirectory,queueId:withQueue.checked?picker.value:'',...(capture?{priority:byId('capture-priority').value,fileName:byId('capture-filename').value.trim(),sha256:byId('capture-checksum').value.trim(),speedLimitKiB:Number(byId('capture-speed-limit').value)||0}:{}),...(action?{duplicateAction:action}:{})};const signature=JSON.stringify(payload);if(!operationID||signature!==operationSignature){operationID=crypto.randomUUID?.()||Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join('');operationSignature=signature}await api.Confirm({...payload,operationId:operationID});
       await api.Close();
     } catch(e) {
       const message=String(e?.message||e);
       duplicate.hidden=!/^YWD_DUPLICATE:([0-9a-f]{32}|-)$/.test(message);
       feedback.textContent=duplicate.hidden?message:'A selected link or filename already exists. Nothing was added.';
       busy=false;cancel.disabled=false;sync();
       if(!duplicate.hidden)byId('duplicate-cancel').focus();
     }
   };
   byId('review-search')?.addEventListener('input',filter);
   hiding.onchange=navigation.onchange=images.onchange=filter;
   selectVisible.onchange=()=>{for(const e of visible())e.box.checked=selectVisible.checked;sync();};
   filter();
   window.ywdNativeReviewV2?.localize(model);
 } catch(e) {finishLoading();feedback.textContent=String(e?.message||e);}
})();
