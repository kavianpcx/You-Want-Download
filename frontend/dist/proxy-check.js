'use strict';
(()=>{
 const button=document.getElementById('test-proxy-connection'), output=document.getElementById('proxy-test-result');
 if(!button||!output)return;
 const copy={
  testing:['Testing this proxy…','در حال آزمایش این پروکسی…'],
  success:['This proxy reached github.com. Nothing was saved.','این پروکسی به github.com متصل شد. تنظیمات ذخیره نشد.'],
  invalid:['Enter an HTTP, HTTPS or SOCKS5 proxy URL without credentials.','نشانی یک پروکسی HTTP، HTTPS یا SOCKS5 را بدون نام کاربری و رمز وارد کنید.'],
  timeout:['The test timed out. Check the proxy address and try again.','مهلت آزمایش تمام شد. نشانی پروکسی را بررسی و دوباره تلاش کنید.'],
  failed:['Could not reach github.com through this proxy.','اتصال به github.com از طریق این پروکسی برقرار نشد.'],
  unavailable:['Proxy testing is unavailable in this window.','آزمایش پروکسی در این پنجره در دسترس نیست.']
 };
 const show=key=>{output.textContent=key?copy[key][Number(document.documentElement.lang==='fa')]:''};
 const heading=document.getElementById('proxy-test-heading'), helper=document.getElementById('proxy-test-description');
 function localize(){
  const fa=document.documentElement.lang==='fa';
  heading.textContent=fa?'آزمایش اتصال':'Connection test';
  helper.textContent=fa?'یک درخواست از طریق پروکسی واردشده به github.com می‌فرستد؛ تنظیمات ذخیره نمی‌شود.':'Sends one request to github.com using the entered proxy. Does not save settings.';
  button.textContent=fa?'آزمایش اتصال':'Test connection';
 }
 localize();
 new MutationObserver(localize).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
 let revision=0;
 document.addEventListener('input',event=>{
  if(!['settings-proxy','v2-proxy-draft'].includes(event.target.id))return;
  revision++;show('');
 });
 button.addEventListener('click',async()=>{
  if(button.disabled)return;
  const draft=document.getElementById('v2-proxy-draft')||document.getElementById('settings-proxy');
  const native=window.go?.main?.App?.TestProxyConnection;
  if(!native){show('unavailable');return}
  if(!draft?.value.trim()){show('invalid');return}
  const value=draft.value, before=revision;
  button.disabled=true;button.setAttribute('aria-busy','true');show('testing');
  try{
   const result=await native(value);
   if(before===revision&&draft.value===value)show(['success','invalid','timeout','failed'].includes(result)?result:'failed');
  }catch{if(before===revision&&draft.value===value)show('failed')}
  finally{button.disabled=false;button.removeAttribute('aria-busy')}
 });
})();
