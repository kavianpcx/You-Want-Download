'use strict';
(async () => {
 const byId=id=>document.getElementById(id);
 const api=window.go?.main?.NativeReviewWindow;
 const files=byId('files'), primary=byId('primary'), folder=byId('folder'), withQueue=byId('queue');
 const picker=byId('queue-picker'), queueHint=byId('queue-hint'), cancel=byId('cancel'), feedback=byId('feedback');
 let directory='', busy=false,mounting=true,closed=false;
 window.addEventListener('pagehide',()=>{closed=true;},{once:true});
 const checks=[], entries=[], iconGroups=new Map();
 let modernGroups=[],sizeSummary=null;
 const list=files.closest('section'), loading=byId('review-loading');
 const finishLoading=()=>{mounting=false;loading.remove();list.setAttribute('aria-busy','false');};
 const yieldForPaint=()=>new Promise(resolve=>requestAnimationFrame(()=>setTimeout(resolve,0)));
 const showType=(type,glyph,data)=>{
   delete type.dataset.iconState;
   if(!data){type.replaceChildren(glyph);return;}
   const img=document.createElement('img');img.alt='';
   img.addEventListener('error',()=>type.replaceChildren(glyph),{once:true});
   img.src=data;type.replaceChildren(img);
 };
 async function resolveIcons(){
   // One lookup per suffix, with at most three native calls outstanding.
   const todo=[...iconGroups];
   let next=0;
   async function worker(){
     for(let group;!closed&&(group=todo[next++]);){
       const [ext,rows]=group;
       let data='';
       try {
         const value=await api.FileTypeIcon(ext);
         if(typeof value==='string'&&value.length<=30000&&/^data:image\/png;base64,[a-z0-9+/]+=*$/i.test(value))data=value;
       } catch {}
       if(!closed)for(const [type,glyph] of rows)showType(type,glyph,data);
     }
   }
   await Promise.all(Array.from({length:Math.min(3,todo.length)},worker));
 }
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
   for(const e of entries){
     e.filtered=(hiding.checked&&e.kind==='page')||(navigation.checked&&e.kind==='nav')||(images.checked&&e.image);
     e.row.hidden=e.filtered||Boolean(e.group?.collapsed);
     if(e.filtered){e.box.checked=false;hidden++}
   }
   byId('hidden-count').textContent=hidden?hidden+' link'+(hidden===1?'':'s')+' hidden':'';
   sync();
 };
 function groupRows(target){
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
     const cell=row.insertCell();cell.colSpan=5;
     const label=document.createElement('label'),box=document.createElement('input');box.type='checkbox';
     const groupTitle=document.createElement('span');groupTitle.textContent=key.slice(key.lastIndexOf('/')+1);groupTitle.title=groupTitle.textContent;
     const packageIcon=document.createElement('span');packageIcon.className='v2-review-package';packageIcon.setAttribute('aria-hidden','true');
     packageIcon.innerHTML='<svg viewBox="0 0 24 24"><path d="m3 7 9-4 9 4v10l-9 4-9-4zM3 7l9 4 9-4m-9 4v10M7.5 5l9 4"/></svg>';
     const details=document.createElement('small');details.textContent=items.length+' parts';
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
   const shown=visible(), picked=shown.filter(e=>e.box.checked).length;
   byId('visible-count').textContent=shown.length+' links visible';
   if(sizeSummary) sizeSummary.textContent=picked?picked+' selected · '+picked+' unknown size':'';
   for(const {row,box,members} of modernGroups){
     const candidates=members.filter(e=>!e.filtered);
     const selected=candidates.filter(e=>e.box.checked).length;
     row.hidden=!candidates.length;
     box.checked=Boolean(candidates.length)&&selected===candidates.length;
     box.indeterminate=selected>0&&selected<candidates.length;
     box.disabled=busy||!candidates.length;
   }
   selectVisible.indeterminate=picked>0&&picked<shown.length;
   selectVisible.checked=shown.length>0&&picked===shown.length;
   selectVisible.disabled=busy||!shown.length;
   primary.disabled=mounting||busy||!picked||(toQueue&&!picker.value);
   const actionName=toQueue?'Add selected to queue':checks.length===1?'Start download':'Start selected now';
   primary.setAttribute('aria-label',actionName);
   primary.title=actionName;
   window.ywdNativeReviewV2?.primary(actionName,busy);
   byId('start-icon').toggleAttribute('hidden',toQueue);
   byId('queue-icon').toggleAttribute('hidden',!toQueue);
   for(const c of [folder,hiding,navigation,images,...checks])c.disabled=busy;
   picker.disabled=busy||!toQueue||!picker.value;
   withQueue.disabled=busy||!picker.value;
 };
 cancel.onclick=()=>void api?.Close();
 document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!busy) cancel.click()});
 try {
   if(!api)throw Error('Open this review from the desktop app.');
   const model=await api.Review();
   if (['cinema','light','cute','black','matrix'].includes(model.theme)) document.documentElement.dataset.theme=model.theme;
   const modern=window.ywdNativeReviewV2?.setup(model);
   if(model.links.length>32)await yieldForPaint();
   const fragment=document.createDocumentFragment();
   let sliceStart=performance.now();
   for(const [i,url] of model.links.entries()){
     const row=document.createElement('tr'), label=document.createElement('label'), box=document.createElement('input');
     const cell=(cls='')=>{const td=document.createElement('td');td.className=cls;row.append(td);return td;};
     box.type='checkbox';box.id='review-item-'+i;box.checked=model.links.length===1;box.onchange=sync;checks.push(box);
     cell('check-col').append(box);label.htmlFor=box.id;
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
     glyph.append(path);
     if(ext&&typeof api.FileTypeIcon==='function'){
       showType(type,glyph,'');
       type.dataset.iconState='pending';
       if(!iconGroups.has(ext))iconGroups.set(ext,[]);
       iconGroups.get(ext).push([type,glyph]);
     }else showType(type,glyph,'');
     const file=document.createElement('strong');
     file.className='file-name';file.textContent=filename;file.title=filename;
     label.className='filename-label';label.append(type,file);
     cell('filename-cell').append(label);
     cell('file-format').textContent=ext.toUpperCase()||'FILE';
     const size=cell('file-size');size.textContent='—';size.title='Size is not requested before you confirm the download.';
     const link=document.createElement('span');link.className='link';link.textContent=url;link.title=url;
     cell('source-cell').append(link);
     if(modern){size.textContent='Unknown';link.dir='ltr';link.textContent=new URL(url).hostname;file.dir='ltr';}
     fragment.append(row);entries.push({row,box,kind:linkKind(url),image:picture,url});
     if(performance.now()-sliceStart>7&&i+1<model.links.length){await yieldForPaint();if(closed)return;sliceStart=performance.now();}
   }
   if(modern){
     groupRows(fragment);
     sizeSummary=document.createElement('span');sizeSummary.className='v2-review-subtotal';byId('visible-count').parentElement.append(sizeSummary);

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
   for(const q of model.queues)picker.add(new Option(q.name,q.id));
   if(!model.queues.length){picker.add(new Option('No queues', ''));queueHint.textContent='Create a queue in Queues first.';}
   const folderLabel=byId('directory');
   folderLabel.textContent=model.directory||'Default download folder';
   if(modern){folderLabel.title=model.directory||'';folderLabel.tabIndex=0;picker.title=picker.selectedOptions[0]?.textContent||'';}
   withQueue.onchange=picker.onchange=()=>{if(modern)picker.title=picker.selectedOptions[0]?.textContent||'';sync()};
   folder.onclick=async()=>{
     busy=true;feedback.textContent='';sync();
     try{const dir=await api.ChooseFolder();if(dir){directory=dir;folderLabel.textContent=dir;if(modern)folderLabel.title=dir;byId('duplicate-actions').hidden=true;}}
     catch(e){feedback.textContent=String(e?.message||e);}
     finally{busy=false;sync();}
   };
   const duplicate=byId('duplicate-actions');
   document.addEventListener('change',()=>{duplicate.hidden=true;});
   byId('duplicate-cancel').onclick=()=>{duplicate.hidden=true;feedback.textContent='';primary.focus();};
   byId('duplicate-keep').onclick=()=>submit('keep');
   primary.onclick=()=>submit('');
   async function submit(action){
     const picked=entries.flatMap((e,i)=>e.box.checked&&!e.filtered?[i]:[]);
     if(busy||!picked.length)return;
     busy=true;cancel.disabled=true;duplicate.hidden=true;feedback.textContent='';sync();
     try {
       await api.Confirm({action:withQueue.checked?'queue':'start',picked,directory,queueId:withQueue.checked?picker.value:'',...(action?{duplicateAction:action}:{})});
       await api.Close();
     } catch(e) {
       const message=String(e?.message||e);
       duplicate.hidden=!/^YWD_DUPLICATE:([0-9a-f]{32}|-)$/.test(message);
       feedback.textContent=duplicate.hidden?message:'A selected link or filename already exists. Nothing was added.';
       busy=false;cancel.disabled=false;sync();
       if(!duplicate.hidden)byId('duplicate-cancel').focus();
     }
   };
   hiding.onchange=navigation.onchange=images.onchange=filter;
   selectVisible.onchange=()=>{for(const e of visible())e.box.checked=selectVisible.checked;sync();};
   filter();
   window.ywdNativeReviewV2?.localize(model);
   void resolveIcons();
 } catch(e) {finishLoading();feedback.textContent=String(e?.message||e);}
})();
