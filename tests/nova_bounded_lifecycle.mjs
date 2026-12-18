// Test-only event validator. This is data for diagnosis, never authority to
// stage bytes, cancel a browser item, or launch a native transfer.
import {observationHeader} from '../browser-extension/anonymous-proof.js';

const safe = new Set(('accept accept-encoding accept-language cache-control connection dnt host pragma priority sec-fetch-dest sec-fetch-mode sec-fetch-site sec-fetch-user sec-gpc sec-ch-ua sec-ch-ua-mobile sec-ch-ua-platform upgrade-insecure-requests user-agent range if-match '+observationHeader.toLowerCase()).split(' '));
const exclusive = (h,k,v) => h.filter(x=>x?.name?.toLowerCase()===k).map(x=>x.value).length===1 && h.some(x=>x.name.toLowerCase()===k && x.value===v);

export function recordBoundedLifecycle(plan, fixtureOrigin = null) {
 const {url, extensionId, nonce, etag, prefix, total, openedAt, expiresAt}=plan;
 const u=new URL(url);
 const loopbackFixture = u.protocol==='http:' && u.hostname==='127.0.0.1' && u.origin===fixtureOrigin;
 if ((!loopbackFixture && u.protocol!=='https:') || u.href!==url || u.username || u.password || u.search || u.hash || url.includes('*') ||
     !/^[a-p]{32}$/.test(extensionId) || !/^[0-9a-f]{64}$/.test(nonce) || !/^"[!#-~]{1,253}"$/.test(etag) ||
     ![prefix,total,openedAt,expiresAt].every(Number.isSafeInteger) || prefix<1 || prefix>8388608 || total<=prefix ||
     openedAt<=0 || expiresAt<=openedAt || expiresAt-openedAt>30_000) throw Error('Invalid bounded observation plan');
 const initiator='chrome-extension://'+extensionId;
 let stage=0, failed=false, request, id, last=openedAt;
 const advance=(expected,d)=>{
  if(failed || stage!==expected || d?.initiator!==initiator || d.url!==url || d.method!=='GET' ||
     typeof d.requestId!=='string' || !d.requestId || (request!==undefined && d.requestId!==request) ||
     !Number.isFinite(d.timeStamp) || d.timeStamp<last || d.timeStamp>expiresAt) {failed=true;return false}
  request=d.requestId;last=d.timeStamp;stage++;return true;
 };
 return {
  assignReturnedID(value) {
   if(id!==undefined || !Number.isSafeInteger(value) || value<0)failed=true;
   else id=value;
  },
  beforeRequest(d) {
   if(d?.url!==url || d.initiator!==initiator)return;
   if(advance(0,d) && d.requestBody!=null)failed=true;
  },
  beforeSendHeaders(d) {
   if(d?.requestId!==request && !(d?.url===url && d.initiator===initiator))return;
   if(!advance(1,d))return;
   const h=d.requestHeaders;
   if(!Array.isArray(h) || !h.every(x=>typeof x?.name==='string' && safe.has(x.name.toLowerCase()) && typeof x.value==='string') ||
      !exclusive(h,observationHeader.toLowerCase(),nonce) || !exclusive(h,'range','bytes=0-'+(prefix-1)) || !exclusive(h,'if-match',etag))failed=true;
  },
  headersReceived(d) {
   if(!request || d?.requestId!==request || !advance(2,d))return;
   const h=d.responseHeaders;
   const prohibited=['vary','set-cookie','location','transfer-encoding'];
   if(!Array.isArray(h) || !h.every(x=>typeof x?.name==='string' && !prohibited.includes(x.name.toLowerCase())) ||
      d.statusCode!==206 || !exclusive(h,'etag',etag) || !exclusive(h,'content-length',String(prefix)) ||
      !exclusive(h,'content-range','bytes 0-'+(prefix-1)+'/'+total) ||
      (h.some(x=>x.name.toLowerCase()==='content-encoding') && !exclusive(h,'content-encoding','identity')))failed=true;
  },
  completed(d) {
   if(!request || d?.requestId!==request || !advance(3,d))return;
   if(d.statusCode!==206 || d.fromCache!==false)failed=true;
  },
  diagnostics() { return {stage, refused:failed, downloadIDAssigned:id!==undefined}; },
  invalidate(d) {if(request && d?.requestId===request)failed=true},
  observeDownload(item, now) {
   if(failed || stage!==4 || !Number.isFinite(now) || now<last || now>expiresAt || id===undefined || item?.id!==id ||
      item.byExtensionId!==extensionId || item.url!==url || item.finalUrl!==url || item.incognito!==false ||
      item.danger!=='safe' || item.state!=='complete' || item.bytesReceived!==prefix || item.totalBytes!==prefix)return null;
   // Browser byte counters are advisory. A caller still needs independent
   // leased-file hashing, authenticated delivery, and local approval.
   return {downloadId:id,prefixBytes:prefix,totalBytes:total,terminal:true};
  }
 };
}
