import assert from 'node:assert/strict';
import {test} from 'node:test';
import {recordBoundedLifecycle} from './nova_bounded_lifecycle.mjs';

const plan={url:'https://downloads.example.invalid/file',extensionId:'a'.repeat(32),nonce:'0'.repeat(64),etag:'"known"',prefix:65536,total:262144,openedAt:100,expiresAt:200};
const event={url:plan.url,initiator:'chrome-extension://'+plan.extensionId,requestId:'1',method:'GET',timeStamp:120};
const h=(name,value)=>({name,value});
const send={...event,timeStamp:121,requestHeaders:[h('X-YWD-Observation',plan.nonce),h('Range','bytes=0-65535'),h('If-Match',plan.etag)]};
const reply={...event,timeStamp:122,statusCode:206,responseHeaders:[h('ETag',plan.etag),h('Content-Length','65536'),h('Content-Range','bytes 0-65535/262144')]};
const complete={...event,timeStamp:123,statusCode:206,fromCache:false};
const item={id:5,url:plan.url,finalUrl:plan.url,byExtensionId:plan.extensionId,incognito:false,danger:'safe',state:'complete',bytesReceived:65536,totalBytes:65536};
function run(actions={}) {
 const c=recordBoundedLifecycle(plan);
 c.assignReturnedID(5);
 c.beforeRequest(event);
 actions.before?.(c);
 c.beforeSendHeaders(actions.send ?? send);
 c.headersReceived(actions.reply ?? reply);
 if(!actions.missing){c.completed(actions.complete ?? complete)}
 actions.after?.(c);
 return c.observeDownload(actions.item ?? item, actions.now ?? 125);
}
test('exact browser lifecycle records minimized data only',()=>{
 assert.deepEqual(run(),{downloadId:5,prefixBytes:65536,totalBytes:262144,terminal:true});
});
test('refuses ambiguity, secrets, wrong ranges, cache, nonterminal and late requests',()=>{
 for (const actions of [
  {before:c=>c.beforeRequest({...event,requestId:'2'})},
  {send:{...send,requestHeaders:[...send.requestHeaders,h('Cookie','not retained')]}},
  {send:{...send,requestHeaders:[...send.requestHeaders,h('Range','bytes=0-65535')]}},
  {reply:{...reply,statusCode:200}},
  {reply:{...reply,responseHeaders:[...reply.responseHeaders.slice(0,2),h('Content-Range','bytes 65536-131071/262144')]}},
  {complete:{...complete,fromCache:true}},
  {after:c=>c.invalidate(event)}, {missing:true},
  {item:{...item,id:6}}, {item:{...item,bytesReceived:1}}, {item:{...item,state:'in_progress'}},
  {now:201}, {now:122}
 ]) assert.equal(run(actions),null);
});
