/*
 * Observation only. Chrome supplies no generally authoritative
 * webRequest<->DownloadItem binding. For one explicitly extension-created
 * download, require its own random per-attempt request tag, trusted
 * extension initiator and exact unchanged URL on every observed event.
 * Never adopt another request or infer identity from URL/time. Only the
 * normalized ETag and byte length can leave the collector for the paired
 * desktop check; no header arrays, credentials, or tag are exported.
 */
export const observationHeader = 'X-YWD-Observation';
const tagName=observationHeader.toLowerCase();
const safeRequestNames=new Set([
 'accept','accept-encoding','accept-language','cache-control','connection','dnt','host','pragma',
 'priority','sec-fetch-dest','sec-fetch-mode','sec-fetch-site','sec-fetch-user','sec-gpc',
 'sec-ch-ua','sec-ch-ua-mobile','sec-ch-ua-platform','upgrade-insecure-requests','user-agent',
 tagName
]);
const missing={status:'unverified'};
const staleAfter=30_000;

function only(headers, name) {
 let found;
 for(const header of headers || []){
  if(header?.name?.toLowerCase()!==name)continue;
  if(found!==undefined||typeof header.value!=='string')return null;
  found=header.value;
 }
 return found;
}
function strongETag(s){
 return typeof s==='string'&&s.length>=3&&s.length<=256&&/^"[!#-~]+"$/.test(s);
}

export function observeOneAnonymousRequest(webRequest,url,extensionId,tag,clock=Date.now){
 if(!webRequest||typeof url!=='string'||url.includes('*')||!/^[a-f0-9]{64}$/.test(tag)||!/^[a-p]{32}$/.test(extensionId))throw new Error('Exact browser request observation unavailable.');
 const initiator='chrome-extension://'+extensionId;
 const filter={urls:[url]};
 const started=clock();
 const links=new Map(), listeners=[];
 let stopped=false, ambiguous=false, matched=null, downloadId;
 const coherent=d=>d?.url===url&&d?.initiator===initiator&&d?.method==='GET'&&typeof d?.requestId==='string';
 const add=(event,listener,opts)=>{
  event.addListener(listener,filter,opts);
  listeners.push([event,listener]);
 };
 function reject(details){
  if(links.has(details.requestId))links.get(details.requestId).invalid=true;
 }
 function dispose(){
  for(const [event,callback] of listeners)event.removeListener(callback);
  links.clear();
  stopped=true;
 }
 const deadline=setTimeout(dispose,staleAfter);
 try{
  add(webRequest.onBeforeRequest,d=>{
   if(!coherent(d))return;
   if(links.size>=6||links.has(d.requestId)){ambiguous=true;return}
   links.set(d.requestId,{invalid:d.requestBody!=null,requestedAt:Math.floor(d.timeStamp)});
  },['requestBody']);
  add(webRequest.onBeforeSendHeaders,d=>{
   const headers=d.requestHeaders;
   if(!Array.isArray(headers)||!headers.some(h=>h?.name?.toLowerCase()===tagName&&h.value===tag))return;
   const candidate=links.get(d.requestId);
   if(!coherent(d)||only(headers,tagName)!==tag||!candidate||matched!==null){ambiguous=true;return}
   matched=d.requestId;
   // Inspect only names and the locally generated tag. Never copy header
   // values belonging to a user or authentication session.
   candidate.allowed=headers.every(h=>safeRequestNames.has(h?.name?.toLowerCase()));
  },['requestHeaders','extraHeaders']);
  add(webRequest.onHeadersReceived,d=>{
   const candidate=links.get(d.requestId);
   if(d.requestId!==matched||!coherent(d)||!candidate)return;
   if(candidate.headers){candidate.invalid=true;return}
   const headers=d.responseHeaders;
   if(!Array.isArray(headers)||d.statusCode!==200)return;
   if(['vary','set-cookie','location','content-range','transfer-encoding'].some(k=>headers.some(h=>h?.name?.toLowerCase()===k)))return;
   const tagValue=only(headers,'etag'), len=only(headers,'content-length'), coding=only(headers,'content-encoding');
   if(!strongETag(tagValue)||typeof len!=='string'||!/^[1-9]\d{0,14}$/.test(len)||
      (coding!==undefined&&coding!=='identity'))return;
   candidate.headers={etag:tagValue,size:Number(len)};
  },['responseHeaders','extraHeaders']);
  add(webRequest.onResponseStarted,d=>{
   const candidate=links.get(d.requestId);
   if(d.requestId===matched&&coherent(d)&&candidate&&d.statusCode===200&&d.fromCache===false){
    candidate.network=true;
    candidate.respondedAt=Math.floor(d.timeStamp);
   }
  },[]);
  add(webRequest.onBeforeRedirect,reject,[]);
  add(webRequest.onErrorOccurred,reject,[]);
 }catch(error){clearTimeout(deadline);dispose();throw error}
 const result=item=>{
  const proof=links.get(matched);
  return !stopped&&!ambiguous&&clock()-started<staleAfter&&
   downloadId!==undefined&&item?.id===downloadId&&item?.byExtensionId===extensionId&&
   item?.incognito===false&&item?.danger==='safe'&&item?.state!=='interrupted'&&
   item?.url===url&&item?.finalUrl===url&&proof?.allowed===true&&proof?.headers&&proof?.network&&!proof?.invalid
     ? {status:'observed',downloadId}
     : {...missing};
 };
 return {
  assignReturnedID(id){
   if(downloadId!==undefined||!Number.isSafeInteger(id)||id<0){ambiguous=true;return}
   downloadId=id;
  },
  result,
  capture(item){
   const proof=links.get(matched),startAt=Date.parse(item?.startTime), now=clock();
   if(result(item).status!=='observed'||item.state!=='in_progress'||item.paused!==false||
      ![startAt,proof.requestedAt,proof.respondedAt].every(t=>Number.isSafeInteger(t)&&t>0&&now>=t&&now-t<staleAfter)||
      proof.respondedAt<proof.requestedAt)return null;
   // This is minimized native metadata only. Request/response header
   // arrays, user credentials and the opaque correlation tag stay local.
   return {etag:proof.headers.etag,size:proof.headers.size,requestAtMs:proof.requestedAt,
      responseAtMs:proof.respondedAt,downloadAtMs:startAt,observedAtMs:now,state:'in_progress'};
  },

  diagnostics(){
   const p=links.get(matched);
   return {matchedTaggedRequest:matched!==null,unambiguous:!ambiguous,
      requestHeadersSafe:p?.allowed===true,representationObserved:!!p?.headers,
      networkResponseObserved:p?.network===true,requestStayedValid:p?.invalid===false};
  },
  close(){clearTimeout(deadline);dispose()}
 };
}
