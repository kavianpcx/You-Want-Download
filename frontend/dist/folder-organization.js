'use strict';
// A single optional child folder, applied only after explicit user choice.
// The original base is never mutated. Both Windows and POSIX separators are
// handled without accepting traversal, absolute paths or device names.
(()=> {
 const safeSegment=value=>typeof value==='string' && value.length>0 && value.length<=80 &&
   value===value.trim() && !/[<>:"/\\|?*\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]/.test(value) &&
   !/[. ]$/.test(value) && !/^(?:con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])(?:\.|$)/i.test(value);
 const join=(base,child)=>{
   if(!base||!safeSegment(child))return '';
   const sep=/^(?:[A-Za-z]:|\\\\)/.test(base)||base.includes('\\')?'\\':'/';
   return base.replace(/[\\/]+$/,'')+sep+child;
 };
 const make=(base,filename,onChange=()=>{})=>{
   const el=(tag,copy='')=>{const x=document.createElement(tag);x.textContent=copy;return x};
   const row=el('div');row.className='next-folder-organization';
   const label=el('label','Folder organization');const mode=el('select');mode.setAttribute('aria-label','Folder organization');
   for(const [id,title] of [['direct','Use selected folder'],['Videos','Videos'],['Music','Music'],['Documents','Documents'],['Archives','Archives'],['Programs','Programs'],['Images','Images'],['custom','Named subfolder']])mode.append(new Option(title,id));
   const custom=el('input');custom.maxLength=80;custom.placeholder='Subfolder name';custom.setAttribute('aria-label','Subfolder name');custom.hidden=true;
   const preview=el('p');preview.className='next-muted';preview.setAttribute('role','status');preview.dataset.noTranslate='';
   label.append(mode);row.append(label,custom,preview);
   const child=()=>mode.value==='custom'?custom.value:mode.value;
   const value=()=>mode.value==='direct'?base():join(base(),child());
   const valid=()=>mode.value==='direct'||Boolean(value());
   function render(){if(typeof syncCustomSelect==='function')syncCustomSelect(mode);custom.hidden=mode.value!=='custom';const path=value(),file=filename?.();preview.textContent=valid()?(path||'Saved download folder')+(file?(path.includes('\\')?'\\':'/')+file:''):'Enter a valid subfolder name and select a base folder.';return valid()}
   for(const f of [mode,custom])f.addEventListener('input',()=>{render();onChange()});
   return {row,value,valid,render,mode,reset(){mode.value='direct';custom.value='';render()},setDisabled(v){mode.disabled=v;custom.disabled=v}};
 };
 window.ywdFolderOrganization={make,join,safeSegment};
})();
