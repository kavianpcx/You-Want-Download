/* Embedded only in disposable Windows benchmark executables. */
(() => {
 const api=window.go?.main?.App, runtime=window.runtime;
 if(!api?.QAPerfSample||!runtime)return;
 const entries=[], cap=16;
 for(const method of ['InterfaceDesign','State','OpenHistory','HistoryPage','CloseHistory']){
  const fn=api[method]?.bind(api);
  if(!fn)continue;
  api[method]=async(...args)=>{
   const start=performance.now();
   try{return await fn(...args);}
   finally{if(entries.length<cap)entries.push({method,start,end:performance.now()});}
  };
 }
 const once=(name)=>{if(!performance.getEntriesByName(name).length)performance.mark(name);};
 window.addEventListener('ywd:design-v2',()=>once('qa-v2-activation-start'),{capture:true,once:true});
 window.addEventListener('ywd:interface-ready',()=>once('qa-interface-assembled'),{capture:true,once:true});
 const nav=()=>performance.getEntriesByType('navigation')[0]?.toJSON();
 const resources=()=>performance.getEntriesByType('resource').map(e=>({file:e.name.split('/').at(-1).split('?')[0],initiator:e.initiatorType,start:e.startTime,end:e.responseEnd}));
 const root=document.documentElement;
 const watch=new MutationObserver(()=>{
  if(document.querySelector('.window-chrome')?.getClientRects().length)once('qa-shell-observed');
  if(document.querySelector('.v2-title-search')?.getClientRects().length)once('qa-v2-shell-observed');
  if(document.querySelector('#download-list .download-row[data-id]'))once('qa-rows-observed');
 });
 watch.observe(root,{childList:true,subtree:true,attributes:true,attributeFilter:['data-interface-design']});
 const sample=label=>({
  timeOrigin:performance.timeOrigin, now:performance.now(),
  marks:Object.fromEntries(performance.getEntriesByType('mark').map(e=>[e.name,e.startTime])),
  entries,ready:root.dataset.historyState||null,mounted:document.querySelectorAll('#download-list .download-row').length,
  nodes:document.querySelectorAll('*').length,design:root.dataset.interfaceDesign||'original',
  version:navigator.userAgent,navigation:nav(),resources:resources()
 });
 const emit=(label,data)=>api.QAPerfSample(label,JSON.stringify(data)).catch(()=>{});
 let startupTimer=setInterval(()=>{
  const data=sample('startup');
  if(!data.marks['qa-shell-observed'])return;
  void emit('startup',data);
  if(data.marks['ywd-history-complete']||data.marks['ywd-history-error']||
    (!data.ready&&data.entries.some(e=>e.method==='State')&&data.now>1300)){
   clearInterval(startupTimer);watch.disconnect();
  }
 },150);
 // Bounded measurement of the actual number-only path; does not drive app state.
 const transfers=[];
 function measureTransferWindow(){
  const v2=window.ywdV2Downloads;
  if(typeof v2?.patchWindow!=='function')return;
  const patch=v2.patchWindow;
  v2.patchWindow=function(list,...args){
   const start=performance.now();
   const reused=patch.call(this,list,...args);
   if(reused&&transfers.length<160)
    transfers.push({sync_ms:performance.now()-start,mounted_rows:list.querySelectorAll('.download-row[data-id]').length});
   return reused;
  };
 }
 // The application exports the V2 window patcher during its activation listener,
 // not while design-v2-downloads.js initially loads.
 if(window.ywdV2Downloads)measureTransferWindow();
 else window.addEventListener('ywd:design-v2',measureTransferWindow,{once:true});
 let running=false;
 setInterval(async()=>{
  if(running)return;
  running=true;
  const command=await api.QAPerfCommand().catch(()=>null);
  try{
   if(command==='transfer-patch'){
    await emit(command,{samples:transfers,kind:'successful incremental window updates only'});
   }else if(command==='scroll'){
    const list=document.getElementById('download-list');
    const frames=[], costs=[], old=list.scrollTop;
    let previous=await new Promise(requestAnimationFrame);
    for(let i=0;i<24;i++){
     const start=performance.now();list.scrollTop+=120;
     const frame=await new Promise(requestAnimationFrame);
     frames.push(frame-previous);costs.push(performance.now()-start);previous=frame;
    }
    list.scrollTop=old;
    await emit('scroll',{frames_ms:frames,scroll_to_next_raf_ms:costs,mounted:list.querySelectorAll('.download-row').length});
   }else if(command==='soak'){
    const settings=document.querySelector('[data-view="settings"]'),library=document.querySelector('[data-view="all"]');
    const timings=[];
    const before=document.querySelectorAll('*').length;
    for(let i=0;i<40;i++){
     const start=performance.now();
     (i%2?library:settings).click();
     await new Promise(requestAnimationFrame);
     timings.push(performance.now()-start);
    }
    await emit('soak',{timings,nodes_before:before,nodes_after:document.querySelectorAll('*').length,mounted:document.querySelectorAll('#download-list .download-row').length});
   }
  }catch(error){if(command)await emit(command,{error:String(error)})}
  finally{running=false}
 },160);
})();
