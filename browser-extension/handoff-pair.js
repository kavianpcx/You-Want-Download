import {observeOneAnonymousRequest,observationHeader} from './anonymous-proof.js';

(() => {
 'use strict';
 const byId=id=>document.getElementById(id);
 const address=byId('address'), start=byId('start'), send=byId('send'), pairing=byId('pairing');
 const observe=byId('observe'), replayStatus=byId('replay-status');
 const copy=byId('copy'), response=byId('response'), check=byId('check'), status=byId('status');
 const hex=/^[a-f0-9]{64}$/;
 let active=null, busy=false;
 function message(text){status.textContent=text}
 function stage(name){status.dataset.reviewStage=name}
 function randomHex(){
  return Array.from(crypto.getRandomValues(new Uint8Array(32)),v=>v.toString(16).padStart(2,'0')).join('');
 }
 function validatedAddress(raw){
  if (typeof raw!=='string'||raw.length>1024||/[^\x21-\x7e]|[?#\\]/.test(raw)) return null;
  try {
   const url=new URL(raw);
   if(url.protocol!=='https:'||url.port||url.username||url.password||url.href!==raw||url.pathname==='/'||
      !url.hostname.includes('.')||/^[\d.]+$/.test(url.hostname)||
      /\.(localhost|local|internal)$/.test(url.hostname)||
      !url.hostname.split('.').every(s=>/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(s))) return null;
   return url;
  } catch {return null}
 }
 async function native(packet){
  let timer;
  try{
   return await Promise.race([
    chrome.runtime.sendNativeMessage('com.you_want_download.browser',packet),
    new Promise((_,reject)=>{timer=setTimeout(()=>reject(new Error('Connector unavailable')),5000)})
   ]);
  } finally {clearTimeout(timer)}
 }
 async function verifyOwnedItem(){
  if(!active)return null;
  const items=await chrome.downloads.search({id:active.downloadId});
  if(items.length!==1){status.dataset.itemCheck='not-found';return null}
  const i=items[0];
  const denial=i.id!==active.downloadId?'id-mismatch':i.byExtensionId!==chrome.runtime.id?'owner-mismatch':
    i.incognito!==false?'private-or-unknown':i.url!==active.url?'url-mismatch':
    i.finalUrl!==active.url?'final-url-mismatch':i.state==='interrupted'?'interrupted':
    i.danger!=='safe'?'safety-not-confirmed':null;
  status.dataset.itemCheck=denial||'exact-safe-item';
  // Never expose arbitrary values or paths to the diagnostic surface.
  status.dataset.itemState=['in_progress','interrupted','complete'].includes(i.state)?i.state:'unknown';
  status.dataset.itemDanger=['safe','accepted','deepScannedSafe','asyncScanning','uncommon','content','file','url',
    'allowlistedByPolicy','blockedPasswordProtected','blockedTooLarge','sensitiveContentWarning',
    'sensitiveContentBlock','deepScannedFailed','dangerousHost','promptForScanning'].includes(i.danger)?i.danger:'other';
  return denial?null:i;
 }
 function showItem(item){
  const summary=byId('item-status');
  summary.dataset.downloadId=String(item.id);
  summary.dataset.downloadState=item.state;
  summary.dataset.browserBytes=Number.isSafeInteger(item.bytesReceived)?String(item.bytesReceived):'';
  summary.textContent=item.state==='complete'?'Completed in this browser.':'Downloading in this browser.';
 }
 function intakeMessage(error){
  if(['The browser has not confirmed an exact eligible item. It remains in the browser.',
    'The desktop connector did not respond. Retry sending the same download for review.',
    'The desktop did not accept the review. The browser transfer remains unchanged.'].includes(error?.message))
   return error.message;
  return 'Could not verify this browser download. Your browser stays in control.';
 }
 async function sendForReview(){
  send.hidden=true;
  stage('verify-browser-item');
  const item=await verifyOwnedItem();
  if(!item)throw new Error('The browser has not confirmed an exact eligible item. It remains in the browser.');
  const packet={code:active.code,profileKey:active.profileKey,transaction:active.transaction,
    downloadId:active.downloadId,url:active.url};
  let reply;
  stage('send-native-intake');
  try{reply=await native({handoffIntake:packet})}
  catch{
   stage('native-intake-unavailable');
   throw new Error('The desktop connector did not respond. Retry sending the same download for review.');
  }
  if(reply?.ok!==true||reply.handoffIntake!=='review-only'){
   stage('native-intake-declined');
   throw new Error('The desktop did not accept the review. The browser transfer remains unchanged.');
  }
  stage('review-code-ready');
  showItem(item);byId('code').value=active.code; pairing.hidden=false;
  message('Copy the review code to You Want Download. Your browser continues normally.');
 }
 start.onclick=async()=>{
  if(busy||active)return;
  const url=validatedAddress(address.value.trim());
  if(!url){message('Enter a complete public HTTPS file address without a login or query.');return}
  busy=true;start.disabled=true;observe.disabled=true;
  let observer=null, invoked=false;
  try {
   // The optional browser permission is requested in the direct user
   // gesture. We never search unrelated history or intercept a page click.
   // Scope webRequest only to the independently chosen origin, never
   // to browser history. The permission is requested in this user gesture.
   stage('request-browser-permission');
   const watching=observe.checked;
   const request={permissions:watching?['downloads','webRequest']:['downloads']};
   if(watching)request.origins=[url.origin+'/*'];
   if(!await chrome.permissions.request(request)){
    stage('browser-permission-declined');
    message('Permission not granted. No browser download was started.');return;
   }
   stage('reserve-review-session');
   const key='ydArtifactSessionCapability';
   const existing=(await chrome.storage.session.get(key))[key];
   const profileKey=hex.test(existing||'')?existing:randomHex();
   if(profileKey!==existing)await chrome.storage.session.set({[key]:profileKey});
   // This is the single user-requested transfer and it is Chrome-owned.
   const args={url:url.href,saveAs:false};
   if(watching){
    // Random correlation tag only, never a URL, pin, nonce, or cookie.
    const tag=randomHex();
    observer=observeOneAnonymousRequest(chrome.webRequest,url.href,chrome.runtime.id,tag);
    args.method='GET';
    args.headers=[{name:observationHeader,value:tag}];
   }
   stage('start-browser-download');
   invoked=true;
   const downloadId=await chrome.downloads.download(args);
   if(!Number.isSafeInteger(downloadId)||downloadId<0){stage('browser-download-unconfirmed');message('The browser did not confirm a new download. Check browser Downloads.');return}
   stage('await-browser-item');
   active={url:url.href,downloadId,profileKey,transaction:crypto.randomUUID(),code:randomHex()};
   address.readOnly=true;
   if(observer)observer.assignReturnedID(downloadId);
   let replay;
   for(let i=0;i<5;i++){
    const current=await verifyOwnedItem();
    if(current){
     replay=observer?.result(current);
     if(!observer||replay?.status==='observed'){
      if(observer)active.replay=observer.capture(current);
      break;
     }
    }
    await new Promise(resolve=>setTimeout(resolve,300));
   }
   if(observer){
    replayStatus.textContent=replay?.status==='observed'?
      'One exact anonymous browser response was observed. No desktop transfer is authorized.':
      'Anonymous replay could not be verified. Your browser stays in control.';
   }
   await sendForReview();
  } catch(e) {
   if(!active&&invoked)stage('browser-download-unconfirmed');
   message(active?intakeMessage(e):'Could not start the browser review. Check browser Downloads before trying again.');
   if(active)send.hidden=false;
   // An error after requesting the transfer can be ambiguous. Never retry
   // initiating a browser download from this page automatically.
   if(!active&&invoked){address.readOnly=true;start.hidden=true;}
  } finally {observer?.close();busy=false;start.disabled=!!active;observe.disabled=!!active;}
 };
 send.onclick=async()=>{
  if(busy||!active)return;
  busy=true;send.disabled=true;
  try{await sendForReview()}catch(e){message(intakeMessage(e));send.hidden=false}
  finally{busy=false;send.disabled=false;}
 };
 copy.onclick=async()=>{
  const code=byId('code'); code.select();
  try{await navigator.clipboard.writeText(code.value);message('Review code copied.') }
  catch{message('Copy the selected review code.')}
 };
 check.onclick=async()=>{
  if(busy||!active)return;
  let receipt;
  try{receipt=JSON.parse(response.value)}catch{message('Paste the complete desktop review response.');return}
  if(!hex.test(receipt?.nonce||'')||!hex.test(receipt?.artifactFingerprint||'')){message('The desktop review response is not valid.');return}
  busy=true;check.disabled=true;
  try {
   const item=await verifyOwnedItem();
   if(!item)throw new Error('The exact browser item is no longer available.');
   showItem(item);
   const packet={nonce:receipt.nonce,artifactFingerprint:receipt.artifactFingerprint,
     profileKey:active.profileKey,transaction:active.transaction,downloadId:active.downloadId};
   const result=await native({handoffOfferClaim:packet});
   if(result?.ok!==true||result.handoffOffer!=='observed-only')throw new Error('This review did not match the live browser or has expired.');
   // Only the browser-owned exact item can submit a fresh scoped
   // observation after matching the same desktop-issued claim. This native
   // message only stores evidence, and has no download side effect.
   const proof=active.replay;
   const still=proof?await verifyOwnedItem():null;
   const now=Date.now();
   let ready=false;
   if(still?.state==='in_progress'&&still.paused===false&&proof&&
      Date.parse(still.startTime)===proof.downloadAtMs&&now-proof.requestAtMs<30_000){
    // A lost response retries the same immutable metadata packet. It
    // must not create another receipt or refresh the original observation.
    active.replaySent ||= {...proof,observedAtMs:now};
    const checked=await native({handoffReplayEvidence:{claim:packet,metadata:active.replaySent}});
    ready=checked?.ok===true&&checked.handoffReplay==='received-browser-owned';
   }
   message(ready?'Browser proof received. Choose Check protected replay in You Want Download. The file remains browser-owned.':
      'Desktop review verified for this browser profile. The file remains browser-owned.');
   response.value='';check.disabled=true;return;
  }catch(e){message(e.message);check.disabled=false}
  finally{busy=false}
 };
 (async()=>{
  try{
   // Direct navigation to this packaged page is not permission to show a
   // misleading setup action on Linux, Firefox, or an unsupported package.
   const hasScope=chrome.runtime.getManifest().optional_permissions?.includes('downloads');
   if(!hasScope||(await chrome.runtime.getPlatformInfo()).os!=='win'){
    start.hidden=true;
    message('Published-file review is available only in supported Windows Chromium browsers.');return;
   }
   stage('check-connector');
   const result=await native({check:'handoff-intake-v1'});
   if(result?.ok===true&&result.check==='handoff-intake-v1'){
    stage('connector-ready');
    message('Ready for one explicit browser download. No automatic handling is enabled.');start.disabled=false;
   } else message('This browser does not have a verified desktop connector. Use your browser normally.');
  }catch{message('Desktop connector unavailable. Use your browser normally.')}
 })();
})();
