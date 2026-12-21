'use strict';
(() => {
 const svgNS='http://www.w3.org/2000/svg';
 const records=new Map(), rendered=new WeakMap(), pending=[];
 const limit=96, workers=3;
 let active=0, closing=false, refreshTimer=0, lastFocus=-Infinity, lastSize=32;
 const extOf=name=>String(name||'').trim().match(/\.([a-z0-9]{1,10})$/i)?.[1]?.toLowerCase()||'';
 const safeData=x=>typeof x==='string'&&x.length<=30000&&/^data:image\/png;base64,[a-z0-9+/]+=*$/i.test(x);
 const sizeOf=()=>window.devicePixelRatio>=1.5?64:32;
 const keyOf=(e,s)=>e+'|'+s;
 const api=()=>{
   if(new URLSearchParams(location.search).has('preview'))return null;
   const main=window.go?.main;
   const candidate=main?.App||main?.NativeReviewWindow||main?.QueueSchedulerWindow;
   const modern=candidate?.DownloadTypeIconAt||candidate?.FileTypeIconAt;
   if(modern)return (ext,size,refresh)=>modern(ext,size,refresh);
   const legacy=candidate?.DownloadTypeIcon||candidate?.FileTypeIcon;
   return legacy?(ext)=>legacy(ext):null;
 };
 function pump(){
   while(!closing&&active<workers&&pending.length){
     const {ext,size,refresh,method,entry,resolve}=pending.shift();active++;
     Promise.resolve().then(()=>method(ext,size,refresh)).then(x=>safeData(x)?x:'',()=>'').then(value=>{
       entry.data=value;entry.pending=false;entry.until=performance.now()+(value?80000:18000);
       resolve(value);
     }).finally(()=>{active--;pump()});
   }
 }
 function lookup(ext,size,method,refresh){
   if(!ext||!method||closing)return Promise.resolve('');
   const key=keyOf(ext,size), previous=records.get(key);
   if(previous&&(previous.pending||(!refresh&&previous.until>performance.now()))){
     records.delete(key);records.set(key,previous);return previous.result;
   }
   if(previous)records.delete(key);
   if(records.size>=limit){
     const older=[...records].find(([,e])=>!e.pending);
     if(!older)return Promise.resolve('');
     records.delete(older[0]);
   }
   const entry={pending:true,data:'',until:0,result:null};
   entry.result=new Promise(resolve=>pending.push({ext,size,refresh,method,entry,resolve}));
   records.set(key,entry);pump();return entry.result;
 }
 function refreshVisible(fresh=false){
   if(closing||document.visibilityState==='hidden')return;
   const binding=api();
   if(!binding)return;
   const size=sizeOf();
   let remaining=64;
   for(const node of document.querySelectorAll('[data-ywd-file-icon-target]')){
     const state=rendered.get(node);
     if(!state?.ext)continue;
     const entry=records.get(keyOf(state.ext,size));
     // Join an association/DPI refresh already started by another visible
     // tile of this type. Lookup de-duplicates the RPC; every tile must repaint.
     if(entry?.pending&&!fresh&&state.size===size&&node.dataset.iconState==='pending')continue;
     if(!fresh&&state.size===size&&entry?.until>performance.now())continue;
     // Fresh cached icons cannot change this pass; avoid requesting layout
     // for them on the idle association timer.
     const b=node.getBoundingClientRect();
     if(!b.width||!b.height||b.right<=0||b.bottom<=0||b.left>=innerWidth||b.top>=innerHeight)continue;
     if(!remaining--)break;
     render(node,state.name,state.type,state.fallback,{refresh:fresh,keepCurrent:true});
   }
 }
 window.addEventListener('focus',()=>{
   const at=performance.now();
   if(at-lastFocus<3500)return;
   lastFocus=at;refreshVisible(true);
 });
 window.addEventListener('resize',()=>{
   const s=sizeOf();
   if(s===lastSize)return;
   lastSize=s;refreshVisible();
 },{passive:true});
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
 function render(node,name,type='other',fallback,opts={}){
   if(!node)return;
   const ext=extOf(name), size=sizeOf();
   lastSize=size;
   const defaultGlyph=()=>neutralFallback(type);
   const current={ext,size,name,type,fallback};
   rendered.set(node,current);
   node.setAttribute('aria-hidden','true');
   node.dataset.ywdFileIconTarget='';
   delete node.dataset.iconState;
   const drawFallback=()=>{
     if(rendered.get(node)!==current)return;
     delete node.dataset.nativeFileIcon;
     node.replaceChildren(fallback?fallback():defaultGlyph());
   };
   const show=value=>{
     // Selectors and virtualized rows can repurpose a tile during a lookup.
     if(!value||closing||rendered.get(node)!==current)return;
     const img=node.firstElementChild;
     if(img?.classList.contains('windows-file-icon')&&img.src===value){
       node.dataset.nativeFileIcon=ext;return;
     }
     const image=document.createElement('img');image.className='windows-file-icon';image.alt='';
     image.addEventListener('error',drawFallback,{once:true});
     image.src=value;node.dataset.nativeFileIcon=ext;node.replaceChildren(image);
   };
   const resolver=api();
   if(ext&&resolver&&!refreshTimer)refreshTimer=setInterval(()=>refreshVisible(),15000);
   const cached=resolver&&records.get(keyOf(ext,size));
   if(!opts.refresh&&cached?.data&&cached.until>performance.now()){show(cached.data);return}
   if(!opts.keepCurrent||node.dataset.nativeFileIcon!==ext)drawFallback();
   if(ext&&resolver)node.dataset.iconState='pending';
   void lookup(ext,size,resolver,!!opts.refresh).then(value=>{
     if(rendered.get(node)!==current)return;
     delete node.dataset.iconState;
     if(value)show(value);else if(opts.keepCurrent)drawFallback();
   });
 }
 window.addEventListener('pagehide',()=>{
   closing=true;clearInterval(refreshTimer);
   for(const {resolve} of pending.splice(0))resolve('');
   records.clear();
 },{once:true});
 window.ywdFileIcons={render,extOf};
})();
