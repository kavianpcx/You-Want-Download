'use strict';
(() => {
 const svgNS='http://www.w3.org/2000/svg';
 const records=new Map(), rendered=new WeakMap(), pending=[];
 const limit=96, workers=3;
 let active=0, closing=false;
 const extOf=name=>String(name||'').trim().match(/\.([a-z0-9]{1,10})$/i)?.[1]?.toLowerCase()||'';
 const safeData=x=>typeof x==='string'&&x.length<=30000&&/^data:image\/png;base64,[a-z0-9+/]+=*$/i.test(x);
 const api=()=>{
   if(new URLSearchParams(location.search).has('preview'))return null;
   const main=window.go?.main;
   if(main?.App?.DownloadTypeIcon)return main.App.DownloadTypeIcon;
   if(main?.NativeReviewWindow?.FileTypeIcon)return main.NativeReviewWindow.FileTypeIcon;
   if(main?.QueueSchedulerWindow?.DownloadTypeIcon)return main.QueueSchedulerWindow.DownloadTypeIcon;
   return null;
 };
 function pump(){
   while(!closing&&active<workers&&pending.length){
     const {ext,method,entry,resolve}=pending.shift();active++;
     Promise.resolve().then(()=>method(ext)).then(x=>safeData(x)?x:'',()=>'').then(value=>{
       entry.data=value;entry.pending=false;entry.until=performance.now()+(value?90000:18000);
       resolve(value);
     }).finally(()=>{active--;pump()});
   }
 }
 function lookup(ext,method){
   if(!ext||!method||closing)return Promise.resolve('');
   const previous=records.get(ext);
   if(previous&&(previous.pending||previous.until>performance.now())){
     records.delete(ext);records.set(ext,previous);return previous.result;
   }
   if(previous)records.delete(ext);
   if(records.size>=limit){
     const older=[...records].find(([,e])=>!e.pending);
     if(!older)return Promise.resolve('');
     records.delete(older[0]);
   }
   const entry={pending:true,data:'',until:0,result:null};
   entry.result=new Promise(resolve=>pending.push({ext,method,entry,resolve}));
   records.set(ext,entry);pump();return entry.result;
 }
 function neutralFallback(type){
   const svg=document.createElementNS(svgNS,'svg');svg.setAttribute('viewBox','0 0 24 24');
   svg.setAttribute('fill','none');svg.setAttribute('stroke','currentColor');svg.setAttribute('stroke-width','1.65');
   svg.setAttribute('stroke-linecap','round');svg.setAttribute('stroke-linejoin','round');
   const path=document.createElementNS(svgNS,'path');
   path.setAttribute('d',({
     archives:'M5 5h14v14H5zM5 9h14m-8 3h2m-2 3h2',
     programs:'M4 5h16v14H4zM4 9h16m-12 3 2 2-2 2m4 0h4',
     images:'M4 5h16v14H4zM4 16l5-5 4 4 3-3 4 4m-5-7h1',
     video:'M3 5h18v14H3zM7 5v14m10-14v14M3 10h4m-4 4h4m10-4h4m-4 4h4',
     music:'M4 12h3l2-5 3 10 3-13 2 10h3',
     documents:'M5 3h9l5 5v13H5zM14 3v5h5m-10 4h6m-6 4h6'
   })[type]||'M5 3h9l5 5v13H5zM14 3v5h5m-10 4h5m-5 4h3');
   svg.append(path);return svg;
 }
 function render(node,name,type='other',fallback){
   if(!node)return;
   const ext=extOf(name);
   const defaultGlyph=()=>neutralFallback(type);
   const current={ext};
   rendered.set(node,current);
   node.setAttribute('aria-hidden','true');
   delete node.dataset.nativeFileIcon;delete node.dataset.iconState;
   const drawFallback=()=>{
     if(rendered.get(node)!==current)return;
     delete node.dataset.nativeFileIcon;
     node.replaceChildren(fallback?fallback():defaultGlyph());
   };
   const show=value=>{
     // Selectors and virtualized rows can repurpose a tile during a lookup.
     if(!value||closing||rendered.get(node)!==current)return;
     const image=document.createElement('img');image.className='windows-file-icon';image.alt='';
     image.addEventListener('error',drawFallback,{once:true});
     image.src=value;node.dataset.nativeFileIcon=ext;node.replaceChildren(image);
   };
   const resolver=api();
   const cached=resolver&&records.get(ext);
   if(cached?.data&&cached.until>performance.now()){show(cached.data);return}
   drawFallback();
   if(ext&&resolver)node.dataset.iconState='pending';
   void lookup(ext,resolver).then(value=>{
     if(rendered.get(node)!==current)return;
     delete node.dataset.iconState;
     show(value);
   });
 }
 window.addEventListener('pagehide',()=>{
   closing=true;
   for(const {resolve} of pending.splice(0))resolve('');
   records.clear();
 },{once:true});
 window.ywdFileIcons={render,extOf};
})();
