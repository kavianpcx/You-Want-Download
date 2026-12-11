'use strict';
(() => {
 const offer=document.getElementById('startup-offer');
 const yes=document.getElementById('startup-offer-yes');
 const no=document.getElementById('startup-offer-no');
 const message=document.getElementById('startup-offer-feedback');
 if(preview||!api?.WindowsStartupState||!api?.SetWindowsStartup||!api?.DismissWindowsStartupOffer)return;
 let busy=false;
 let answered=false;
 const hide=()=>{
   answered=true;
   offer.hidden=true;
 };
 window.addEventListener('ywd-startup-choice',hide);
 const decide=async enable=>{
   if(busy)return;
   busy=true;yes.disabled=no.disabled=true;
   message.textContent='';
   try{
     if(enable){
       if(!await api.SetWindowsStartup(true))throw new Error('Windows startup was not enabled.');
       window.dispatchEvent(new Event('ywd-startup-choice'));
       if(view==='settings'&&settingsTab==='general') await showWindowsStartupSetting();
       report('Start with Windows enabled. Right-click the tray icon and choose Exit to quit.');
     }else{
       await api.DismissWindowsStartupOffer();
       hide();
     }
   }catch(error){message.textContent=error?.message||'Could not save your startup preference.';}
   finally{busy=false;yes.disabled=no.disabled=false;}
 };
 yes.addEventListener('click',()=>void decide(true));
 no.addEventListener('click',()=>void decide(false));
 window.ywdStartupReady?.then(async()=>{
   try{
     for(let attempt=0;attempt<5&&!answered;attempt++){
       const info=await api.WindowsStartupState();
       if(answered||!info?.supported||info.enabled)return;
       if(info.tray){
         if(info.offer)offer.hidden=false;
         return;
       }
       if(attempt<4)await new Promise(resolve=>setTimeout(resolve,300));
     }
   }catch{}
 });
})();
