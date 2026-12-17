'use strict';
(() => {
 const root=document.documentElement;
 root.classList.add('properties-companion-window');
 const bridge=()=>window.go?.main?.QueueSchedulerWindow;
 const operations=['State','Pause','Resume','ResumeOriginalLink','EditDownload','CanShowWindowsProperties','ShowWindowsProperties'];
 const api=Object.fromEntries(operations.map(method=>[method, async (...args)=>{
   const response=JSON.parse(await bridge().Call(method,JSON.stringify(args)));
   if(response.error) throw new Error(response.error);
   return response.value;
 }]));
 api.ChooseDirectory=()=>bridge().ChoosePropertyDirectory();
 window.ywdPropertiesCompanion={
   api, close:()=>bridge()?.Close(),
   async startup() {
     const native=bridge();
     if(!native)throw new Error('Download properties are not connected.');
     const {propertyId,theme,language,suggestedUrl,design}=await native.Init();
     if(['cinema','light','cute','black','matrix'].includes(theme))root.dataset.theme=theme;
     else delete root.dataset.theme;
     if(design==='v2')root.dataset.propertiesDesign='v2';
     window.ywdSetLanguage?.(language);
     await native.Ready();
     return {id:propertyId,url:suggestedUrl};
   }
 };
})();
