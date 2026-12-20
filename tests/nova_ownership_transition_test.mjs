import {test} from 'node:test';
import assert from 'node:assert/strict';
import {transitionExactDownload} from './fixtures/ownership/ownership-transition.mjs';

function setup() {
 const calls=[], listeners=new Set();
 const now=100000;
 const lease={transaction:'a1234567-0000-4000-8000-0123456789ab',approvalToken:'a'.repeat(32),
  downloadId:7,size:262144,url:'https://downloads.example.com/file.bin',startedAt:now-1000,expiresAt:now+60000};
 const item={id:7,byExtensionId:'test-extension',incognito:false,danger:'safe',url:lease.url,
  finalUrl:lease.url,startTime:new Date(lease.startedAt).toISOString(),
  totalBytes:lease.size,bytesReceived:65536,paused:false,state:'in_progress'};
 const downloads={search:async({id})=>{assert.equal(id,7);return [{...item}]},
  onChanged:{addListener:fn=>listeners.add(fn),removeListener:fn=>listeners.delete(fn)},
  pause:async()=>{calls.push('pause');item.paused=true;},
  resume:async()=>{calls.push('resume');item.paused=false;},
  cancel:async()=>{calls.push('cancel');Object.assign(item,{state:'interrupted',error:'USER_CANCELED',canResume:false});
   for(const fn of listeners)fn({id:7,state:{current:'interrupted'},error:{current:'USER_CANCELED'}});
  },
 };
 const saved=[];
 const args={downloads,extensionId:'test-extension',lease,now:()=>now,wait:async()=>{},
  confirm:async()=>true, ready:async()=>{calls.push('ready');return true},
  persist:async r=>{calls.push(r.phase);saved.push(r)},commit:async r=>{
   assert.equal(r.phase,'cancelled');assert.equal(r.browserReportedBytes,65536);
   calls.push('commit');return {status:'committed',jobId:'same-job'};
  }};
 return {args,calls,item,saved};
}
test('real action sequence and immutable commit retry do not restart the browser again',async()=>{
 const {args,calls,saved}=setup();
 assert.deepEqual(await transitionExactDownload(args),{status:'committed',jobId:'same-job'});
 assert.deepEqual(calls,['pause','ready','cancelling','cancel','cancelled','commit']);
 assert.deepEqual(await transitionExactDownload({...args,state:saved[1]}),{status:'committed',jobId:'same-job'});
 assert.deepEqual(calls.slice(-2),['commit','commit']);
});
test('refusal, different item, redirect, expiry, user pause and unsafe file do not get cancelled',async()=>{
 const cases=[x=>x.args.confirm=async()=>false,x=>x.item.id=8,x=>x.item.danger='uncommon',
  x=>x.item.finalUrl=x.item.url+'/different',x=>x.args.lease.expiresAt=99999,x=>x.item.paused=true,
  x=>x.item.state='complete',x=>x.item.totalBytes=-1];
 for(const vary of cases){const x=setup();vary(x);
  assert.deepEqual(await transitionExactDownload(x.args),{status:'browser-owned'});
  assert.deepEqual(x.calls,[]);
 }
});
test('return the exact item to the browser on readiness refusal',async()=>{
 const x=setup();x.args.ready=async()=>false;
 assert.deepEqual(await transitionExactDownload(x.args),{status:'browser-owned'});
 assert.deepEqual(x.calls,['pause','resume']);
});
test('unknown cancel outcome cannot resume or commit, including after reload',async()=>{
 const x=setup();x.args.downloads.cancel=async()=>{x.calls.push('cancel');throw Error('unknown')};
 assert.deepEqual(await transitionExactDownload(x.args),{status:'recovery-required'});
 assert.deepEqual(await transitionExactDownload({...x.args,state:x.saved[0]}),{status:'recovery-required'});
 assert.deepEqual(x.calls,['pause','ready','cancelling','cancel']);
});
test('a wrong browser event cannot establish ownership, even with matching terminal flag',async()=>{
 const x=setup();x.args.downloads.onChanged.addListener=()=>{};
 assert.deepEqual(await transitionExactDownload(x.args),{status:'recovery-required'});
 assert.deepEqual(x.calls,['pause','ready','cancelling','cancel']);
});
