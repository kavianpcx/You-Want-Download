'use strict';
(async () => {
 const byId=id=>document.getElementById(id);
 const api=window.go?.main?.NativeReviewWindow;
 const files=byId('files'), primary=byId('primary'), folder=byId('folder'), withQueue=byId('queue');
 const picker=byId('queue-picker'), queueHint=byId('queue-hint'), cancel=byId('cancel'), feedback=byId('feedback');
 let directory='', busy=false;
 const checks=[], entries=[];
 const hiding=byId('hide-pages'),images=byId('hide-images'),selectVisible=byId('select-visible');
 const visible=()=>entries.filter(e=>!e.li.hidden);
 const looksLikePage=raw=>{
   const u=new URL(raw);
   const p=u.pathname.toLowerCase();
   const directorySort=/^\?c=[nmsd](?:[;&]o=[ad])?$/i.test(u.search);
   if(p.endsWith('/')&&(!u.search||directorySort)||/\.(?:html?|xhtml|shtml|aspx?)$/.test(p))return true;
   if(/(?:^|\/)(?:index|default)(?:\.(?:php|cgi))?$/.test(p)&&!u.search)return true;
   if(u.hash&&!u.search&&!/\.[a-z0-9]{1,10}$/.test(p))return true;
   return false;
 };
 const filter=()=>{
   let hidden=0;
   for(const e of entries){
     e.li.hidden=(hiding.checked&&e.page)||(images.checked&&e.image);
     if(e.li.hidden){e.box.checked=false;hidden++}
   }
   byId('hidden-count').textContent=hidden?hidden+' link'+(hidden===1?'':'s')+' hidden':'';
   sync();
 };
 const sync=()=>{
   const toQueue=withQueue.checked;
   const shown=visible(), picked=shown.filter(e=>e.box.checked).length;
   selectVisible.indeterminate=picked>0&&picked<shown.length;
   selectVisible.checked=shown.length>0&&picked===shown.length;
   selectVisible.disabled=busy||!shown.length;
   primary.disabled=busy||!picked||(toQueue&&!picker.value);
   primary.textContent=toQueue?'Add selected to queue':checks.length===1?'Start download':'Start selected now';
   for(const c of [folder,hiding,images,...checks])c.disabled=busy;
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
     const li=document.createElement('li'), label=document.createElement('label'), box=document.createElement('input');
     box.type='checkbox';box.checked=model.links.length===1;box.onchange=sync;checks.push(box);
     const type=document.createElement('span');type.className='type';type.setAttribute('aria-hidden','true');
     const filename=model.previewNames[i], suffix=/\.[a-z0-9]{1,10}$/i.exec(filename)?.[0]||'';
     const ext=suffix.slice(1).toLowerCase();
     const glyph=document.createElementNS('http://www.w3.org/2000/svg','svg');
     glyph.setAttribute('viewBox','0 0 24 24');
     const archive=/^(?:rar|zip|7z|tar|gz|bz2|xz|zst|tgz)$/.test(ext);
     type.dataset.kind=archive?'archive':'file';
     const path=document.createElementNS(glyph.namespaceURI,'path');
     path.setAttribute('d',archive?'M4 5h16v5H4zm1 5h14v10H5zm5 3h4m-2-8v5':'M6 3h8l4 4v14H6zM14 3v5h4M9 12h6m-6 4h6');
     glyph.append(path);type.append(glyph);
     Promise.resolve(api.FileTypeIcon(suffix.slice(1))).then(src=>{
       if(/^data:image\/png;base64,[a-z0-9+/=]+$/i.test(src||'')){
         const img=document.createElement('img');img.src=src;img.alt='';type.replaceChildren(img);
       }
     }).catch(()=>{});
     const details=document.createElement('span'), file=document.createElement('strong'), link=document.createElement('span');
     file.className='file-name';file.textContent=filename;
     link.className='link';link.textContent=url;link.title=url;
     const format=document.createElement('span');format.className='file-format';format.textContent=suffix.slice(1).toUpperCase()||'FILE';
     details.append(file,link);label.append(box,type,details,format);li.append(label);files.append(li);entries.push({li,box,page:looksLikePage(url),image:/^\.(?:avif|bmp|gif|heic|ico|jpe?g|png|svg|tiff?|webp)$/i.test(suffix)});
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
     const picked=entries.flatMap((e,i)=>e.box.checked&&!e.li.hidden?[i]:[]);
     if(busy||!picked.length)return;
     busy=true;cancel.disabled=true;feedback.textContent='';sync();
     try {
       await api.Confirm({action:withQueue.checked?'queue':'start',picked,directory,queueId:withQueue.checked?picker.value:''});
       await api.Close();
     } catch(e) {feedback.textContent=String(e?.message||e);busy=false;cancel.disabled=false;sync();}
   };
   hiding.onchange=images.onchange=filter;
   selectVisible.onchange=()=>{for(const e of visible())e.box.checked=selectVisible.checked;sync();};
   filter();
 } catch(e) {feedback.textContent=String(e?.message||e);}
})();
