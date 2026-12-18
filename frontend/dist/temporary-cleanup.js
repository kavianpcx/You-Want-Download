(() => {
 'use strict';
 const el=id=>document.getElementById(id);
 const api=window.go?.main?.App;
 const card=el('temporary-cleanup-card'), dialog=el('temporary-cleanup-dialog');
 if(!card||!dialog||typeof api?.PreviewTemporaryCleanup!=='function'||typeof api?.ConfirmTemporaryCleanup!=='function')return;
 const review=el('temporary-cleanup-preview'), dismiss=el('temporary-cleanup-dismiss'), confirm=el('temporary-cleanup-confirm');
 const counts=el('temporary-cleanup-counts'), status=el('temporary-cleanup-status');
 const copy={
  en:{title:'Clean temporary download files',summary:'Review leftover files from completed downloads. Resumable downloads and unknown files are protected.',review:'Review files',cancel:'Cancel',clean:'Clean files',close:'Close',checking:'Checking for eligible files…',working:'Cleaning eligible files…',none:'There are no verified leftover files to clean.',ready:'Only the eligible files from this review will be considered for removal.',files:'Removable files',space:'Reclaimable space',protected:'Protected resumable downloads',removed:'Files removed',reclaimed:'Space reclaimed',failed:'Files not removed',complete:'Cleanup finished.',partial:'Some files could not be removed.',previewError:'Could not check temporary files. Close and try again.',resultError:'Cleanup did not return a result. Close and review the files again.'},
  fa:{title:'پاک‌کردن فایل‌های موقت دانلود',summary:'فایل‌های باقی‌مانده از دانلودهای کامل را بررسی کنید. دانلودهای قابل‌ادامه و فایل‌های ناشناس دست‌نخورده می‌مانند.',review:'بررسی فایل‌ها',cancel:'انصراف',clean:'پاک‌کردن فایل‌ها',close:'بستن',checking:'در حال بررسی فایل‌ها…',working:'در حال پاک‌کردن فایل‌ها…',none:'فایل موقت تأییدشده‌ای برای پاک‌کردن پیدا نشد.',ready:'فقط فایل‌های واجد شرایطِ همین بررسی برای حذف در نظر گرفته می‌شوند.',files:'فایل‌های قابل حذف',space:'فضای قابل آزادسازی',protected:'دانلودهای قابل‌ادامهٔ محافظت‌شده',removed:'فایل‌های حذف‌شده',reclaimed:'فضای آزادشده',failed:'فایل‌های حذف‌نشده',complete:'پاک‌سازی تمام شد.',partial:'بعضی فایل‌ها حذف نشدند.',previewError:'بررسی فایل‌های موقت انجام نشد. پنجره را ببندید و دوباره تلاش کنید.',resultError:'نتیجهٔ پاک‌سازی مشخص نشد. پنجره را ببندید و دوباره فایل‌ها را بررسی کنید.'},
  ar:{title:'تنظيف ملفات التنزيل المؤقتة',summary:'راجع الملفات المتبقية من التنزيلات المكتملة. تبقى التنزيلات القابلة للاستئناف والملفات المجهولة محمية.',review:'مراجعة الملفات',cancel:'إلغاء',clean:'تنظيف الملفات',close:'إغلاق',checking:'جارٍ فحص الملفات…',working:'جارٍ تنظيف الملفات…',none:'لا توجد ملفات متبقية مؤكدة للتنظيف.',ready:'لن يُنظر إلا في حذف الملفات المؤهلة من هذه المراجعة.',files:'الملفات القابلة للحذف',space:'المساحة القابلة للاسترداد',protected:'التنزيلات القابلة للاستئناف المحمية',removed:'الملفات المحذوفة',reclaimed:'المساحة المستردة',failed:'الملفات التي لم تُحذف',complete:'اكتمل التنظيف.',partial:'تعذر حذف بعض الملفات.',previewError:'تعذر فحص الملفات المؤقتة. أغلق النافذة وحاول مجددًا.',resultError:'تعذر تحديد نتيجة التنظيف. أغلق النافذة وراجع الملفات مجددًا.'}
 };
 const language=()=>document.documentElement.lang||'en';
 const t=key=>(copy[language().split('-')[0]]||copy.en)[key];
 const stat=(value)=>Number.isSafeInteger(value)&&value>=0?value:0;
 const num=(value)=>new Intl.NumberFormat(language()).format(stat(value));
 const size=(value)=>{
  const bytes=stat(value);let n=bytes,u=0;
  while(n>=1024&&u<4){n/=1024;u++}
  return new Intl.NumberFormat(language(),{maximumFractionDigits:u?1:0}).format(n)+' '+['B','KiB','MiB','GiB','TiB'][u];
 };
 const rows=(entries)=>{
  counts.replaceChildren();
  for(const [key,val] of entries){
   const dt=document.createElement('dt'),dd=document.createElement('dd');
   dt.textContent=t(key);dd.textContent=val;
   counts.append(dt,dd);
  }
  counts.hidden=!entries.length;
 };
 let pending=false, token='', state='idle', request=0;
 const label=()=>{
  for(const node of document.querySelectorAll('[data-temp-copy]'))node.textContent=t(node.dataset.tempCopy);
  dismiss.textContent=t(state==='result'?'close':'cancel');
 };
 new MutationObserver(label).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
 label();
 card.hidden=false;
 dialog.addEventListener('cancel',e=>{if(pending&&state==='cleaning')e.preventDefault()});
 dialog.addEventListener('close',()=>{request++;pending=false;token='';review.focus()});
 dismiss.addEventListener('click',()=>{if(!pending||state!=='cleaning')dialog.close()});
 review.addEventListener('click',async()=>{
  if(dialog.open)return;
  const mine=++request;token='';pending=true;state='loading';
  label();rows([]);confirm.disabled=true;confirm.hidden=false;dismiss.disabled=false;
  status.textContent=t('checking');dialog.showModal();
  try{
   const info=await api.PreviewTemporaryCleanup();
   if(request!==mine||!dialog.open)return;
   if(!info||!Number.isSafeInteger(info.removableFiles)||!Number.isSafeInteger(info.reclaimableBytes)||!Number.isSafeInteger(info.protectedDownloads))throw Error('invalid preview');
   token=typeof info.token==='string'?info.token:'';
   if(info.removableFiles>0&&!token)throw Error('unconfirmed preview');
   rows([['files',num(info.removableFiles)],['space',size(info.reclaimableBytes)],['protected',num(info.protectedDownloads)]]);
   confirm.disabled=!(token&&info.removableFiles>0);
   state='preview';status.textContent=t(info.removableFiles?'ready':'none');
  }catch{if(request===mine&&dialog.open){state='result';confirm.hidden=true;status.textContent=t('previewError');label()}}
  finally{if(request===mine)pending=false}
 });
 confirm.addEventListener('click',async()=>{
  if(!dialog.open||pending||!token)return;
  const exact=token;token='';pending=true;state='cleaning';confirm.disabled=true;dismiss.disabled=true;status.textContent=t('working');
  try{
   const result=await api.ConfirmTemporaryCleanup(exact);
   if(!result||!Number.isSafeInteger(result.removedFiles)||!Number.isSafeInteger(result.reclaimedBytes)||!Number.isSafeInteger(result.failedFiles))throw Error('invalid cleanup result');
   rows([['removed',num(result.removedFiles)],['reclaimed',size(result.reclaimedBytes)],['failed',num(result.failedFiles)]]);
   status.textContent=t(result.failedFiles?'partial':'complete');
  }catch{rows([]);status.textContent=t('resultError')}
  finally{pending=false;state='result';confirm.hidden=true;dismiss.disabled=false;label();dismiss.focus()}
 });
})();
