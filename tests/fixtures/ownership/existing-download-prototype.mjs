/*
 * TEST-ONLY state model, no extension API calls; the packaged extension does
 * not claim ownership of browser-created downloads. Every effect must be
 * persisted first, then carried out by a future appropriately scoped actor.
 */
import assert from 'node:assert/strict';

export const initial = Object.freeze({phase:'browser', eligible:false});
export function step(s,e) {
  const effects = [];
  const move = (phase, effect) => {
    if (effect) effects.push(effect);
    return [{...s,phase},effects];
  };
  if (e.action === 'begin' && s.phase === 'browser' &&
      e.explicitConsent && e.optionalPermission &&
      e.knownPublicGet && e.knownNoCredentialsOrRedirect && e.trustedDigest &&
      e.browserId && e.profileId && Number.isInteger(e.downloadId) && e.transactionId) {
    return [{phase:'pausing', eligible:true, key:[e.browserId,e.profileId,e.downloadId], tx:e.transactionId},['pause-original']];
  }
  if (!s.eligible || e.tx !== s.tx) return [s,effects];
  switch(s.phase) {
    case 'pausing':
      if(e.action==='safely-paused') return move('preparing','native-prepare-no-body');
      if(e.action==='browser-complete') return move('browser-complete');
      if(e.action==='pause-failed') return move('browser-owned');
      if(e.action==='pause-unknown') return move('observe-pause','observe-browser-do-not-commit');
      break;
    case 'observe-pause':
      if(e.action==='safely-paused') return move('preparing','native-prepare-no-body');
      if(e.action==='browser-active') return move('browser-owned');
      if(e.action==='browser-complete') return move('browser-complete');
      break;
    case 'preparing':
      if(e.action==='prepared') return move('review','request-user-consent');
      if(e.action==='prepare-unknown') return move('preparing','lookup-native-receipt-same-id');
      if(e.action==='declined' && e.provenPausedByUs) return move('browser-owned','resume-original-no-replay');
      if(e.action==='browser-complete') return move('browser-complete','abort-native-prepare');
      break;
    case 'review':
      if(e.action==='confirm' && e.provenPausedByUs) return move('cancelling','cancel-original');
      if(e.action==='declined' && e.provenPausedByUs) return move('browser-owned','resume-original-no-replay');
      if(e.action==='browser-complete') return move('browser-complete','abort-native-prepare');
      break;
    case 'cancelling':
    case 'observe-cancel':
      if(e.action==='verified-cancelled-by-us' && e.freshTerminalProof && e.sameDownload) {
        return move('committing','native-commit-same-id');
      }
      if(e.action==='browser-complete') return move('browser-complete','abort-native-prepare');
      if(e.action==='cancel-failed' && e.provenPausedByUs) return move('browser-owned','resume-original-no-replay');
      if(e.action==='cancel-unknown') return move('observe-cancel','observe-browser-do-not-commit');
      if(e.action==='unrecoverable-browser-loss') return move('recovery','explain-cancel-or-status-not-confirmed');
      break;
    case 'committing':
      if(e.action==='committed') return move('desktop-owned');
      if(e.action==='commit-unknown') return move('committing','lookup-native-receipt-same-id');
      if(e.action==='prepared-not-committed') return move('committing','native-commit-same-id');
      if(e.action==='commit-failed' || e.action==='url-expired') return move('recovery','explain-original-cancelled-offer-fresh-link');
      break;
  }
  return [s,effects];
}

const start={action:'begin', explicitConsent:true, optionalPermission:true, knownPublicGet:true,
  knownNoCredentialsOrRedirect:true, trustedDigest:true, browserId:'vendor:channel', profileId:'profile',
  downloadId:17, transactionId:'e1287da7-1866-4174-90ed-ad4390b31606'};
const event=(action,fields)=>({action,tx:start.transactionId,...fields});
const permitted=step(initial,start)[0];
for(const key of ['explicitConsent','optionalPermission','knownPublicGet','knownNoCredentialsOrRedirect','trustedDigest'])
  assert.deepEqual(step(initial,{...start,[key]:false}),[initial,[]]);
const paused=step(permitted,event('safely-paused'))[0];
assert.deepEqual(step(paused,event('prepare-unknown'))[1],['lookup-native-receipt-same-id']);
const reviewing=step(paused,event('prepared'))[0];
assert.deepEqual(step(reviewing,event('declined',{provenPausedByUs:true}))[1],['resume-original-no-replay']);
assert.deepEqual(step(reviewing,event('confirm'))[1],[]);
const cancelling=step(reviewing,event('confirm',{provenPausedByUs:true}))[0];
assert.deepEqual(step(cancelling,event('verified-cancelled-by-us',{sameDownload:true}))[1],[]);
const uncertain=step(cancelling,event('cancel-unknown'))[0];
assert.deepEqual(step(uncertain,event('browser-complete'))[1],['abort-native-prepare']);
assert.deepEqual(step(uncertain,event('unrecoverable-browser-loss'))[1],['explain-cancel-or-status-not-confirmed']);
const [committing,effects]=step(uncertain,event('verified-cancelled-by-us',{freshTerminalProof:true,sameDownload:true}));
assert.deepEqual(effects,['native-commit-same-id']);
assert.deepEqual(step(committing,event('commit-unknown'))[1],['lookup-native-receipt-same-id']);
assert.deepEqual(step(committing,event('url-expired'))[1],['explain-original-cancelled-offer-fresh-link']);
const [done]=step(committing,event('committed'));
assert.deepEqual(step(done,event('committed')),[done,[]]);
console.log('PASS: test-only existing download ownership gates and ambiguous recovery');
