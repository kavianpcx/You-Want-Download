// Test-only adapter; not distributed until the native controller is wired and qualified.
// One explicit extension-created download only. The caller must provide a
// desktop-authorized, durable transaction, and restore the same journal after
// extension restart. This module does not automatically intercept downloads.
const hex32 = /^[a-f0-9]{32}$/;
const uuid4 = /^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/;

function matches(item, lease, extensionId) {
 return item?.id === lease.downloadId && item.byExtensionId === extensionId &&
  item.incognito === false && item.danger === 'safe' &&
  item.url === lease.url && item.finalUrl === lease.url &&
  Date.parse(item.startTime) === lease.startedAt && item.totalBytes === lease.size;
}

function validLease(lease, now) {
 if(!lease || !uuid4.test(lease.transaction) || !hex32.test(lease.approvalToken) ||
    !Number.isSafeInteger(lease.downloadId) || lease.downloadId<0 ||
    !Number.isSafeInteger(lease.size) || lease.size<1 ||
    !Number.isSafeInteger(lease.startedAt) || !Number.isSafeInteger(lease.expiresAt) ||
    lease.expiresAt<=now || lease.expiresAt>now+5*60_000 || lease.startedAt>now) return false;
 try {
  const u=new URL(lease.url);
  return u.href===lease.url && u.protocol==='https:' && !u.username && !u.password &&
   !u.port && !/[?#\\]/.test(lease.url);
 } catch { return false; }
}

const terminalCancel = item => item.state === 'interrupted' &&
 item.error === 'USER_CANCELED' && item.canResume === false;

/**
 * Browser side of a safe restart. A pre-existing completed item is never
 * cancelled. No desktop commit is sent until the exact cancelled item and
 * the browser event are both corroborated. Native authorization/readiness
 * and final integrity still have to be enforced by the desktop mediator.
 */
export async function transitionExactDownload({downloads,extensionId,lease,state,
 persist,ready,confirm,commit,now=Date.now,wait=()=>new Promise(r=>setTimeout(r,75))}) {
 const browserOwned=()=>({status:'browser-owned'});
 const unresolved=()=>({status:'recovery-required'});
 const read=async()=>{
  const items=await downloads.search({id:lease.downloadId});
  return items.length===1 && matches(items[0],lease,extensionId)?items[0]:null;
 };
 if(state?.phase==='cancelled') {
  // Retrying an immutable, previously verified commit never acts on Chrome.
  // The native side must return the same job ID for an acknowledged replay.
  if(state.transaction!==lease?.transaction || state.token!==lease?.approvalToken ||
     state.downloadId!==lease?.downloadId || state.url!==lease?.url ||
     !Number.isSafeInteger(state.browserReportedBytes) || state.browserReportedBytes<0 ||
     state.browserReportedBytes>lease.size) return unresolved();
  try { return await commit(state); } catch { return unresolved(); }
 }
 // The browser may have stopped between the cancel call and its confirmed
 // receipt. Do not retry cancellation, resume, or start a desktop transfer.
 if(state?.phase==='cancelling') return unresolved();
 if(!validLease(lease,now()) || !extensionId || !await confirm()) return browserOwned();
 const first=await read();
 if(first?.state!=='in_progress' || first.paused!==false) return browserOwned();
 let pausedHere=false, attempted=false, interrupted=false, userCancelled=false;
 const onChange=delta=>{
  if(!attempted || delta.id!==lease.downloadId) return;
  interrupted ||= delta.state?.current==='interrupted';
  userCancelled ||= delta.error?.current==='USER_CANCELED';
 };
 downloads.onChanged.addListener(onChange);
 try {
  // Taking a pause is reversible. Never resume an item paused by the user
  // before requesting handoff, or an item whose identity can no longer be proved.
  await downloads.pause(lease.downloadId);
  pausedHere=true;
  const paused=await read();
  if(paused?.state!=='in_progress' || paused.paused!==true ||
     !Number.isSafeInteger(paused.bytesReceived) || paused.bytesReceived<0 ||
     paused.bytesReceived>=lease.size || !validLease(lease,now()) ||
     !await ready(lease)) return browserOwned();
  const current=await read();
  if(current?.state!=='in_progress' || current.paused!==true ||
     current.bytesReceived!==paused.bytesReceived || !validLease(lease,now())) return browserOwned();
  const record={phase:'cancelling',transaction:lease.transaction,token:lease.approvalToken,
   downloadId:lease.downloadId,url:lease.url,browserReportedBytes:current.bytesReceived};
  await persist(record);
  attempted=true;
  await downloads.cancel(lease.downloadId);
  for(let i=0;i<30;i++){
   const stopped=await read();
   if(stopped && interrupted && userCancelled && terminalCancel(stopped)){
    const receipt={...record,phase:'cancelled',cancelledAt:now()};
    await persist(receipt);
    return await commit(receipt);
   }
   await wait();
  }
  return unresolved();
 } catch {
  return attempted?unresolved():browserOwned();
 } finally {
  downloads.onChanged.removeListener(onChange);
  if(pausedHere && !attempted) {
   try {
    const item=await read();
    if(item?.state==='in_progress' && item.paused===true) await downloads.resume(lease.downloadId);
   } catch { /* No desktop transfer occurred; the original is still browser-owned. */ }
  }
 }
}
