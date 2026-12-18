import assert from 'node:assert/strict';
import {begin,advance,recover} from './fixtures/ownership/ownership-journal.mjs';

const origin='https://download.example';
const url=origin+'/public-file.zip';
const tx='e1287da7-1866-4174-90ed-ad4390b31606';
const hash='f'.repeat(64);
const size=1024;
const identity={instance:'known-browser',profile:'explicit-profile',id:19};
const extension='pinned-extension';
const receipt={tx,hash,size,durableJobReservation:true,replayVerified:true};
const start={tx,hash,size,url,extension,...identity,userGesture:true,consentedOrigin:true,
  privilegedLaunchBinding:true,independentlyPinned:true};
const item={...identity,url,finalUrl:url,byExtensionId:extension,incognito:false,
  state:'in_progress',danger:'safe',paused:false};

assert.equal(begin(null),null);
for(const key of ['userGesture','consentedOrigin','privilegedLaunchBinding','independentlyPinned'])
  assert.equal(begin({...start,[key]:false}),null,key);
for(const URL of ['http://download.example/a','https://user:pass@download.example/a',url+'?token=abc',url+'#private'])
  assert.equal(begin({...start,url:URL}),null,URL);

const st=begin(start);
assert.equal(st.effect,'native-prepare-no-body');
const step=(s,action,fields)=>advance(s,{action,tx,revision:s.revision,...fields});
for(const claim of [
  {receipt:{...receipt,durableJobReservation:false},item},
  {receipt:{...receipt,replayVerified:false},item},
  {receipt,item:{...item,id:item.id+1}},
  {receipt,item:{...item,profile:'unapproved-profile'}},
  {receipt,item:{...item,byExtensionId:'other-extension'}},
  {receipt,item:{...item,incognito:true}},
  {receipt,item:{...item,finalUrl:url+'/redirect'}},
  {receipt,item:{...item,danger:'accepted'}},
]) assert.equal(step(st.state,'native-prepared',claim),null);

assert.equal(step(st.state,'prepare-failed').effect,'leave-in-browser');
const pausing=step(st.state,'native-prepared',{receipt,item});
assert.equal(pausing.effect,'pause-browser-same-id');
assert.equal(recover(pausing.state),'inspect-original-do-not-start-desktop');
assert.equal(step(pausing.state,'browser-complete',{item:{...item,state:'complete'}}).effect,'abort-native-reservation');

const pausedItem={...item,paused:true};
assert.equal(step(pausing.state,'pause-result',{item:pausedItem,completedPauseCallForID:false}),null);
const paused=step(pausing.state,'pause-result',{item:pausedItem,completedPauseCallForID:true});
assert.equal(paused.effect,'request-explicit-final-confirmation');
assert.equal(step(paused.state,'decline',{item:pausedItem}).effect,'resume-browser-same-id-and-abort-reservation');
assert.equal(step(paused.state,'confirm',{item:pausedItem,userGesture:false}),null);
const cancelling=step(paused.state,'confirm',{item:pausedItem,userGesture:true});
assert.equal(cancelling.effect,'listen-then-cancel-browser-same-id');
assert.equal(recover(cancelling.state),'inspect-original-do-not-start-desktop');
assert.equal(step(cancelling.state,'cancel-unknown').effect,'inspect-original-do-not-start-desktop');

const cancelProof={
  completedCancelCallForID:true,
  item:{...item,state:'interrupted',error:'USER_CANCELED'},
  event:{id:item.id,state:{current:'interrupted'},error:{current:'USER_CANCELED'}},
};
for(const claim of [
  {...cancelProof,item:{...cancelProof.item,state:'complete'}},
  {...cancelProof,item:{...cancelProof.item,error:'NETWORK_FAILED'}},
  {...cancelProof,event:{...cancelProof.event,id:item.id+1}},
  {...cancelProof,completedCancelCallForID:false},
  {...cancelProof,revision:cancelling.state.revision-1},
]) assert.equal(step(cancelling.state,'cancel-proof',claim),null);

const ready=step(cancelling.state,'cancel-proof',cancelProof);
assert.equal(ready.effect,'native-commit-exact-reservation');
assert.equal(recover(ready.state),'lookup-native-commit-same-id');
assert.equal(step(ready.state,'commit-unknown').effect,'lookup-native-commit-same-id');
assert.equal(step(ready.state,'not-committed-status',{receipt}).effect,'retry-native-commit-same-id');
assert.equal(step(ready.state,'committed',{receipt:{...receipt,durableJobID:'unrelated-job'}}),null);
const done=step(ready.state,'committed',{receipt:{...receipt,durableJobID:tx}});
assert.equal(done.state.stage,'desktop-owned');
assert.equal(step(done.state,'committed',{receipt:{...receipt,durableJobID:tx}}),null);
console.log('PASS: extension-initiated download ownership journal, exact ID, explicit final consent, cancel proof, durable job replay policy');
