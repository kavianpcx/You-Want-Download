/*
 * Pure transition model for an extension-initiated, explicitly consented
 * download. This module does not register permissions, run effects, or
 * launch/cancel any browser download. Persist the returned revision before
 * performing its named effect; effect results must carry that revision.
 */
const uuid = /^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/;
const sha = /^[a-f0-9]{64}$/;
export function begin(data) {
  if (data?.userGesture !== true || data?.consentedOrigin !== true ||
      data?.privilegedLaunchBinding !== true || data?.independentlyPinned !== true ||
      typeof data.instance !== 'string' || !data.instance || typeof data.profile !== 'string' || !data.profile ||
      !Number.isSafeInteger(data.id) || data.id < 0 ||
      !uuid.test(data.tx) || !sha.test(data.hash) || /^0+$/.test(data.hash) ||
      !Number.isSafeInteger(data.size) || data.size <= 0 ||
      typeof data.url !== 'string' || !/^https:\/\//.test(data.url) ||
      /[\s?#\\]/.test(data.url) || typeof data.extension !== 'string' || !data.extension) return null;
  try {
    const url = new URL(data.url);
    if (url.username || url.password || url.toString() !== data.url) return null;
  } catch { return null; }
  const {instance, profile, id, tx, url, hash, size, extension} = data;
  return {state:{instance, profile, id, tx, url, hash, size, extension, stage:'preparing', revision:1}, effect:'native-prepare-no-body'};
}
function matchingItem(item, s) {
  return item?.instance === s.instance && item?.profile === s.profile && item?.id === s.id &&
    item?.url === s.url && item?.finalUrl === s.url && item?.byExtensionId === s.extension && item?.incognito === false;
}
function matchingReceipt(receipt, s) {
  return receipt?.tx === s.tx && receipt?.hash === s.hash && receipt?.size === s.size;
}
function stopped(item) {
  return item.state === 'interrupted' && item.error === 'USER_CANCELED' && item.paused === false;
}

export function advance(s, e) {
  if (!s || e?.tx !== s.tx || e.revision !== s.revision) return null;
  const move = (stage, effect) => ({state:{...s,stage,revision:s.revision+1},effect});
  switch (s.stage) {
    case 'preparing':
      if (e.action === 'prepare-failed') return move('browser-owned', 'leave-in-browser');
      if (e.action === 'native-prepared' && matchingReceipt(e.receipt, s) &&
          e.receipt.durableJobReservation === true && e.receipt.replayVerified === true &&
          matchingItem(e.item, s) && e.item.state === 'in_progress' && e.item.paused === false &&
          e.item.danger === 'safe') return move('pausing', 'pause-browser-same-id');
      break;
    case 'pausing':
      if (e.action === 'browser-complete' && matchingItem(e.item,s) && e.item.state === 'complete')
        return move('browser-owned', 'abort-native-reservation');
      if (e.action === 'pause-result' && matchingItem(e.item,s) && e.item.state === 'in_progress' &&
          e.item.paused === true && e.completedPauseCallForID === true)
        return move('paused-by-us', 'request-explicit-final-confirmation');
      if (e.action === 'pause-unknown') return move('recovery', 'inspect-original-do-not-cancel');
      break;
    case 'paused-by-us':
      if (e.action === 'browser-complete' && matchingItem(e.item,s) && e.item.state === 'complete')
        return move('browser-owned', 'abort-native-reservation');
      if (e.action === 'decline' && matchingItem(e.item,s) && e.item.state === 'in_progress' && e.item.paused === true)
        return move('browser-owned', 'resume-browser-same-id-and-abort-reservation');
      if (e.action === 'confirm' && e.userGesture === true && matchingItem(e.item,s) &&
          e.item.state === 'in_progress' && e.item.paused === true && e.item.danger === 'safe')
        return move('cancelling', 'listen-then-cancel-browser-same-id');
      break;
    case 'cancelling':
      if (e.action === 'browser-complete' && matchingItem(e.item,s) && e.item.state === 'complete')
        return move('browser-owned', 'abort-native-reservation');
      if (e.action === 'cancel-proof' && e.completedCancelCallForID === true && matchingItem(e.item,s) &&
          stopped(e.item) && e.event?.id === s.id && e.event?.state?.current === 'interrupted' &&
          e.event?.error?.current === 'USER_CANCELED')
        return move('commit-authorized', 'native-commit-exact-reservation');
      if (e.action === 'cancel-unknown') return move('recovery', 'inspect-original-do-not-start-desktop');
      break;
    case 'commit-authorized':
      if ((e.action === 'committed' || e.action === 'committed-status') && matchingReceipt(e.receipt,s) &&
          e.receipt.durableJobID === s.tx) return move('desktop-owned', null);
      if (e.action === 'commit-unknown') return move('commit-authorized', 'lookup-native-commit-same-id');
      if (e.action === 'not-committed-status' && matchingReceipt(e.receipt,s) &&
          e.receipt.durableJobReservation === true)
        return move('commit-authorized', 'retry-native-commit-same-id');
      if (e.action === 'commit-terminal-failure') return move('recovery', 'offer-manual-retry-do-not-replay');
      break;
  }
  return null;
}

export function recover(s) {
  if (s.stage === 'commit-authorized') return 'lookup-native-commit-same-id';
  if (s.stage === 'cancelling' || s.stage === 'pausing' || s.stage === 'paused-by-us')
    return 'inspect-original-do-not-start-desktop';
  if (s.stage === 'preparing') return 'lookup-native-reservation-same-id';
  return null;
}
