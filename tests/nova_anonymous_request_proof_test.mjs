import assert from 'node:assert/strict';
import {observeOneAnonymousRequest,observationHeader} from '../browser-extension/anonymous-proof.js';

const extensionId='a'.repeat(32), url='https://publisher.example/sample.zip', tag='2'.repeat(64), now=1234;
const names=['onBeforeRequest','onBeforeSendHeaders','onHeadersReceived','onResponseStarted','onBeforeRedirect','onErrorOccurred'];
const base={url,initiator:'chrome-extension://'+extensionId,requestId:'req-a',method:'GET',statusCode:200,fromCache:false};
const sent={...base,requestHeaders:[{name:observationHeader,value:tag},{name:'Accept',value:'*/*'}]};
const response={...base,responseHeaders:[{name:'Content-Length',value:'3'},{name:'ETag',value:'"pin"'}]};
const item={id:42,url,finalUrl:url,byExtensionId:extensionId,incognito:false,danger:'safe',state:'in_progress'};
function setup() {
 const bus={};
 let at=now;
 for(const name of names) {
  bus[name]={handlers:new Set(), addListener(c,f,o){assert.deepEqual(f.urls,[url]);this.handlers.add(c);this.options=o},
   removeListener(c){this.handlers.delete(c)},send(e){for(const c of this.handlers)c(e)}};
 }
 const o=observeOneAnonymousRequest(bus,url,extensionId,tag,()=>at);
 return {bus,o,age(){at=now+30001}};
}
function run(changes,expected){
 let {bus,o,age}=setup();
 try{
  bus.onBeforeRequest.send({...base,...changes?.start});
  assert.equal(o.result(item).status,'unverified');
  bus.onBeforeSendHeaders.send({...sent,...changes?.sent});
  if(changes?.duplicate)bus.onBeforeSendHeaders.send(sent);
  if(changes?.redirect)bus.onBeforeRedirect.send(base);
  if(changes?.error)bus.onErrorOccurred.send(base);
  bus.onHeadersReceived.send({...response,...changes?.headers});
  bus.onResponseStarted.send({...base,...changes?.network});
  if(changes?.expired)age();
  o.assignReturnedID(42);
  assert.equal(o.result({...item,...changes?.item}).status,expected);
  assert.deepEqual(Object.keys(o.result({...item,...changes?.item})).sort(),expected==='observed'?['downloadId','status']:['status']);
  assert.ok(bus.onBeforeSendHeaders.options.includes('extraHeaders'));
 }finally{
  o.close();
  assert.ok(names.every(name=>bus[name].handlers.size===0));
 }
}
run({},'observed');
for(const change of [
 {start:{initiator:undefined}},
 {start:{requestBody:{raw:[]}}},
 {sent:{initiator:'https://publisher.example'}},
 {sent:{requestHeaders:[...sent.requestHeaders,{name:'Cookie',value:'not-exported'}]}},
 {sent:{requestHeaders:[...sent.requestHeaders,{name:'Referer',value:'not-exported'}]}},
 {sent:{requestHeaders:[{name:observationHeader,value:'different'}]}},
 {headers:{requestId:'another-with-same-url'}},
 {headers:{responseHeaders:[...response.responseHeaders,{name:'Vary',value:'Cookie'}]}},
 {headers:{responseHeaders:[...response.responseHeaders,{name:'Set-Cookie',value:'not-exported'}]}},
 {headers:{responseHeaders:[...response.responseHeaders,{name:'Content-Encoding',value:'gzip'}]}},
 {headers:{responseHeaders:[{name:'Content-Length',value:'3'},{name:'ETag',value:'W/"pin"'}]}},
 {network:{fromCache:true}},
 {network:{fromCache:undefined}},
 {item:{id:43}}, {item:{incognito:true}}, {item:{byExtensionId:'foreign'}}, {item:{finalUrl:url+'?redirect'}},
 {expired:true}, {redirect:true}, {error:true}, {duplicate:true},
])run(change,'unverified');
console.log('PASS: narrow Chrome exact-request proof rejects initiator, tag, body, credential, cache, redirect, encoding, identity and lifecycle mismatches');
