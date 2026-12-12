'use strict';
(async () => {
 const byId=id=>document.getElementById(id);
 const api=window.go?.main?.NativeReviewWindow;
 const files=byId('files'), primary=byId('primary'), folder=byId('folder'), withQueue=byId('queue');
 const picker=byId('queue-picker'), queueHint=byId('queue-hint'), cancel=byId('cancel'), feedback=byId('feedback');
 let directory='', busy=false;
 const checks=[], entries=[];
 const hiding=byId('hide-pages'),navigation=byId('hide-nav'),images=byId('hide-images'),selectVisible=byId('select-visible');
 const visible=()=>entries.filter(e=>!e.row.hidden);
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
     e.row.hidden=(hiding.checked&&e.kind==='page')||(navigation.checked&&e.kind==='nav')||(images.checked&&e.image);
     if(e.row.hidden){e.box.checked=false;hidden++}
   }
   byId('hidden-count').textContent=hidden?hidden+' link'+(hidden===1?'':'s')+' hidden':'';
   sync();
 };
 const sync=()=>{
   const toQueue=withQueue.checked;
   const shown=visible(), picked=shown.filter(e=>e.box.checked).length;
   byId('visible-count').textContent=shown.length+' links visible';
   selectVisible.indeterminate=picked>0&&picked<shown.length;
   selectVisible.checked=shown.length>0&&picked===shown.length;
   selectVisible.disabled=busy||!shown.length;
   primary.disabled=busy||!picked||(toQueue&&!picker.value);
   const actionName=toQueue?'Add selected to queue':checks.length===1?'Start download':'Start selected now';
   primary.setAttribute('aria-label',actionName);
   primary.title=actionName;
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
   model.links.forEach((url,i)=>{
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
     glyph.append(path);type.append(glyph);
     Promise.resolve(api.FileTypeIcon(suffix.slice(1))).then(src=>{
       if(/^data:image\/png;base64,[a-z0-9+/=]+$/i.test(src||'')){
         const img=document.createElement('img');img.src=src;img.alt='';type.replaceChildren(img);
       }
     }).catch(()=>{});
     const file=document.createElement('strong');
     file.className='file-name';file.textContent=filename;file.title=filename;
     label.className='filename-label';label.append(type,file);
     cell('filename-cell').append(label);
     cell('file-format').textContent=ext.toUpperCase()||'FILE';
     const size=cell('file-size');size.textContent='—';size.title='Size is not requested before you confirm the download.';
     const link=document.createElement('span');link.className='link';link.textContent=url;link.title=url;
     cell('source-cell').append(link);
     files.append(row);entries.push({row,box,kind:linkKind(url),image:picture});
   });
   for(const q of model.queues)picker.add(new Option(q.name,q.id));
   if(!model.queues.length){picker.add(new Option('No queues', ''));queueHint.textContent='Create a queue in Queues first.';}
   byId('directory').textContent=model.directory||'Default download folder';
   withQueue.onchange=picker.onchange=sync;
   folder.onclick=async()=>{
     busy=true;feedback.textContent='';sync();
     try{const dir=await api.ChooseFolder();if(dir){directory=dir;byId('directory').textContent=dir;}}
     catch(e){feedback.textContent=String(e?.message||e);}
     finally{busy=false;sync();}
   };
   primary.onclick=async()=>{
     const picked=entries.flatMap((e,i)=>e.box.checked&&!e.row.hidden?[i]:[]);
     if(busy||!picked.length)return;
     busy=true;cancel.disabled=true;feedback.textContent='';sync();
     try {
       await api.Confirm({action:withQueue.checked?'queue':'start',picked,directory,queueId:withQueue.checked?picker.value:''});
       await api.Close();
     } catch(e) {feedback.textContent=String(e?.message||e);busy=false;cancel.disabled=false;sync();}
   };
   hiding.onchange=navigation.onchange=images.onchange=filter;
   selectVisible.onchange=()=>{for(const e of visible())e.box.checked=selectVisible.checked;sync();};
   filter();
 } catch(e) {feedback.textContent=String(e?.message||e);}
})();
