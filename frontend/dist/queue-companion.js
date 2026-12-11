'use strict';
(() => {
 const root=document.documentElement;
 root.classList.add('queue-companion-window');
 const bridge=()=>window.go?.main?.QueueSchedulerWindow;
 const operations=['State','CreateQueue','RenameQueue','DeleteQueue','StartQueue','StopQueue','AssignQueue','RemoveFromQueue','MoveQueueJob','SetQueueConcurrency','SetQueueRetryLimit','ScheduleQueue','ScheduleQueueWindow','ScheduleQueueWeekly'];
 const api=Object.fromEntries(operations.map(method=>[method, async (...args)=>{
   const response=JSON.parse(await bridge().Call(method,JSON.stringify(args)));
   if(response.error) throw new Error(response.error);
   return response.value;
 }]));
 window.ywdQueueCompanion={
   api,
   close:()=>bridge()?.Close(),
   async startup() {
     const native=bridge();
     if(!native)throw new Error('Queue scheduler is not connected.');
     const {queueId,theme,language}=await native.Init();
     if(['cinema','light','cute','black','matrix'].includes(theme))root.dataset.theme=theme;
     else delete root.dataset.theme;
     if(['en','fa'].includes(language)){root.lang=language;window.ywdSetLanguage?.(language);}
     await native.Ready();
     return queueId||'';
   }
 };
})();
