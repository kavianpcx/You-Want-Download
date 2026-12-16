/* Embedded only in disposable Windows benchmark executables. */
(() => {
 const api=window.go?.main?.App, runtime=window.runtime;
 if(!api||!runtime)return;
 const entries=[], cap=16;
 for(const method of ['State','OpenHistory','HistoryPage','CloseHistory']){
  const fn=api[method]?.bind(api);
  if(!fn)continue;
  api[method]=async(...args)=>{
   const start=performance.now();
   try{return await fn(...args);}
   finally{if(entries.length<cap)entries.push({method,start,end:performance.now()});}
  };
 }
 const once=(name)=>{if(!performance.getEntriesByName(name).length)performance.mark(name);};
 const root=document.documentElement;
 const watch=new MutationObserver(()=>{
  if(document.querySelector('.window-chrome')?.getClientRects().length)once('qa-shell-observed');
  if(document.querySelector('.v2-title-search')?.getClientRects().length)once('qa-v2-shell-observed');
  if(document.querySelector('#download-list .download-row[data-id]'))once('qa-rows-observed');
 });
 watch.observe(root,{childList:true,subtree:true,attributes:true,attributeFilter:['data-interface-design']});
 document.addEventListener('keydown',async e=>{
  if(e.ctrlKey&&e.altKey&&e.code==='F8'){
   e.preventDefault();
   const timings=[], before=document.querySelectorAll('*').length;
   try{
    for(let i=0;i<20;i++)for(const [view,screen] of [['settings','settings-screen'],['all','downloads-screen']]){
     const button=document.querySelector('[data-view="'+view+'"]');
     if(!button)throw new Error('Missing navigation '+view);
     const start=performance.now();
     button.click();
     await new Promise(requestAnimationFrame);
     if(document.getElementById(screen)?.hidden!==false)throw new Error('Navigation did not show '+screen);
     timings.push({view,next_raf_ms:performance.now()-start,nodes:document.querySelectorAll('*').length});
    }
    runtime.ClipboardSetText('YWD-SOAK:'+JSON.stringify({timings,before,after:document.querySelectorAll('*').length}));
   }catch(error){runtime.ClipboardSetText('YWD-SOAK:'+JSON.stringify({error:String(error),timings}));}
   return;
  }
  if(e.ctrlKey&&e.altKey&&e.code==='F6'){
   e.preventDefault();
   const list=document.getElementById('download-list');
   if(!list)return;
   const frames=[], costs=[], old=list.scrollTop;
   let previous=await new Promise(requestAnimationFrame);
   for(let i=0;i<24;i++){
    const start=performance.now();list.scrollTop+=120;
    const frame=await new Promise(requestAnimationFrame);
    frames.push(frame-previous);costs.push(performance.now()-start);previous=frame;
   }
   list.scrollTop=old;
   runtime.ClipboardSetText('YWD-SCROLL:'+JSON.stringify({frames_ms:frames,scroll_to_next_raf_ms:costs,mounted:list.querySelectorAll('.download-row').length}));
   return;
  }

  if(!e.ctrlKey||!e.altKey||e.code!=='F7')return;
  e.preventDefault();
  runtime.ClipboardSetText('YWD-PERF:'+JSON.stringify({
   timeOrigin:performance.timeOrigin, now:performance.now(), marks:Object.fromEntries(performance.getEntriesByType('mark').map(e=>[e.name,e.startTime])),
   entries, ready:root.dataset.historyState||null, mounted:document.querySelectorAll('#download-list .download-row').length,
   nodes:document.querySelectorAll('*').length, design:root.dataset.interfaceDesign||'original',
   version:navigator.userAgent
  }));
 },true);
})();
