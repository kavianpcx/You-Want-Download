import { mkdtemp, readFile, readdir, rm } from 'node:fs/promises';
import { spawnSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createHash } from 'node:crypto';
import { deepEqual, equal, match } from 'node:assert/strict';
import { collectLinks, isInlineLink, isInlineDirectFile, isInterceptableDirectClick, isCaptureCandidate, MAX_LINKS, MAX_SELECTION } from '../browser-extension/links.js';

deepEqual(collectLinks('https://example.test/a\n http://127.0.0.1:8765/item https://example.test/a'), {
  links: ['https://example.test/a', 'http://127.0.0.1:8765/item'], limited: false
});
equal(collectLinks('file:///tmp/a chrome://flags data:text/plain,a javascript:1 https://bad:pass@example.test/ http:// https://example.test/\\x').links.length, 0);
const exactSerialized = 'https://EXAMPLE.test:443/signed.zip?q=a+b%2b!';
deepEqual(collectLinks([exactSerialized, 'https://example.test/signed.zip?q=a+b%2b!', 'https://example.test/two.zip https://example.test/three.zip']),
  {links:[exactSerialized], limited:false});
const many = collectLinks(Array.from({ length: MAX_LINKS + 2 }, (_, i) => `http://example.test/${i}`).join(' '));
equal(many.links.length, MAX_LINKS);
equal(many.limited, true);
deepEqual(collectLinks('x'.repeat(MAX_SELECTION + 1)), { links: [], limited: true });
const manifest = JSON.parse(await readFile(new URL('../browser-extension/manifest.json', import.meta.url), 'utf8'));
deepEqual(manifest.permissions, ['contextMenus', 'storage', 'nativeMessaging', 'activeTab', 'scripting']);
equal(manifest.host_permissions, undefined);
// Observation privilege is opt-in in the explicit browser page, never a
// required/default capability and never a global host grant selected by JS.
deepEqual(manifest.optional_permissions, ['downloads','webRequest']);
deepEqual(manifest.optional_host_permissions, ['https://*/*']);
equal(manifest.externally_connectable, undefined);
equal(isInlineLink('https://files.example.org/archive.zip?token=abc'), true);
for (const unsafe of ['http://127.1/a','http://[::1]/a','http://printer.local/a','http://printer/a','https://user@files.example.org/a','https://files.example.org/','https://foo.home.arpa/x','file:///x','data:text/plain,x','javascript:1']) equal(isInlineLink(unsafe), false, unsafe);
deepEqual(manifest.content_scripts,[{matches:['http://*/*','https://*/*'],js:['selection-button.js'],run_at:'document_end'}]);
const iconSizes = Object.keys(manifest.icons);
deepEqual(iconSizes, ['16','32','48','128','512']);
deepEqual(manifest.action.default_icon, {'16':manifest.icons['16'],'32':manifest.icons['32']});
for (const size of iconSizes) {
  const icon = await readFile(new URL('../browser-extension/' + manifest.icons[size], import.meta.url));
  equal(icon.subarray(0, 8).toString('hex'), '89504e470d0a1a0a');
  equal(icon.readUInt32BE(16), Number(size));
  equal(icon.readUInt32BE(20), Number(size));
  equal(icon[25], 6, 'Approved extension icon carries RGBA alpha');
}
const selectionSource = await readFile(new URL('../browser-extension/selection-button.js', import.meta.url), 'utf8');
const flat = Buffer.from(selectionSource.match(/const officialBrandPNG="([A-Za-z0-9+/=]+)"/)[1], 'base64');
deepEqual(flat, await readFile(new URL('../browser-extension/' + manifest.icons['128'], import.meta.url)));
const linksSource = await readFile(new URL('../browser-extension/links.js', import.meta.url), 'utf8');
equal(selectionSource.match(/const filePath = (.*);/)[1], linksSource.match(/const FILE_PATH = (.*);/)[1]);
const id = createHash('sha256').update(Buffer.from(manifest.key, 'base64')).digest('hex').slice(0, 32)
  .replace(/[0-9a-f]/g, hex => String.fromCharCode(97 + parseInt(hex, 16)));
const host = await readFile(new URL('../cmd/ywd-browser-host/main.go', import.meta.url), 'utf8');
match(host, new RegExp(`chrome-extension://${id}/`));
console.log('Browser extension validation passed');

// Exercise the registered handler with a disposable browser API fixture.
let install, startup, click, toolbarClick, message, updated, removed, mode = 'ready';
let inlineActive=false, blocked=false;
const pageAnchors = [
  ['https://files.example.org/list', false],
  ['https://files.example.org/signed.RAR?sig=a+b%2b!', false],
  ['https://files.example.org/opaque?id=123', true],
  ['https://files.example.org/opaque?id=123', true],
  ['http://127.0.0.1/private.zip', true],
  ['https://someone:password@files.example.org/secret.zip', true],
  ['javascript:void(0)', true],
];
let pageLinks = pageAnchors;
let scannedLinks;
let selectedResult = ['https://example.test/anchor.zip'];
globalThis.document = {get links() {
  scannedLinks = (scannedLinks || 0) + 1;
  return pageLinks.map(([href,download])=>({href,hasAttribute:name=>name==='download' && download}));
}};
const session={}, local={};
const badges = [], titles = [], notices = [];
const menus = [], payloads = [], opened = [], injected = [];
globalThis.chrome = {
  runtime: {
    id: 'extension-test',
    onInstalled: { addListener(fn) { install = fn; } },
    onStartup: { addListener(fn) { startup = fn; } },
    onMessage: { addListener(fn) { message = fn; } },
    getURL: name => 'chrome-extension://test/' + name,
    async sendNativeMessage(hostName, message) {
      payloads.push([hostName, message]);
      if (mode === 'transient') {
        mode = 'ready';
        throw new Error('Native host has exited.');
      }
      if (mode === 'throw') throw new Error('Native host has exited.');
      if (mode === 'missing') throw new Error('Specified native messaging host not found.');
      if(message.capture)return {ok:mode==='ready',captureId:message.capture.id,captureState:mode==='ready'?'pending':'browser'};
      return { ok: mode === 'ready' };
    }
  },
  contextMenus: {
    removeAll() { throw new Error('Repair must not destroy installed menu items'); },
    create(definition, done) {
      queueMicrotask(() => {
        if (menus.some(m => m.id === definition.id)) chrome.runtime.lastError = {message: 'duplicate menu'};
        else menus.push(definition);
        try { done(); } finally { delete chrome.runtime.lastError; }
      });
    },
    update(id, properties, done) {
      queueMicrotask(() => {
        const current = menus.find(m => m.id === id);
        if (!current) chrome.runtime.lastError = {message: 'unknown menu'};
        else Object.assign(current, properties);
        try { done(); } finally { delete chrome.runtime.lastError; }
      });
    },
    onClicked: { addListener(fn) { click = fn; } }
  },
  storage: { local: {
    async get(key) { return Array.isArray(key)?Object.fromEntries(key.map(k=>[k,local[k]])):{[key]:local[key]}; },
    async set(x) { Object.assign(local,x); }
  }, session: {
    async set(x) { Object.assign(session,x); },
    async get(key) { return {[key]:session[key]}; },
    async remove(key) { delete session[key]; }
  } },
  tabs: { onUpdated: {addListener(fn){updated=fn;}}, onRemoved: {addListener(fn){removed=fn;}}, async create(x) { opened.push(x.url); } },
  action: { onClicked:{addListener(fn){toolbarClick=fn;}}, async setBadgeText(x){badges.push(x);}, async setTitle(x){titles.push(x);} },
  scripting: { async executeScript(x) {
    injected.push(x);
    if(blocked) throw new Error('Current frame not granted');
    if(x.func?.name==='showContextNotice'){notices.push(x);return [{result:true}];}
    if(x.func?.name==='pageAnchors') return [{result:x.func()}];
    if(x.files){return [{result:true}];}
    if(x.func?.name==='setDirectPaused'){inlineActive=!x.args[0];return [{result:true}];}
    if(x.func?.name==='stopInline'){const was=inlineActive;inlineActive=false;return [{result:was}];}
    return [{ result: selectedResult }];
  } }
};
await import('../browser-extension/worker.js');
await Promise.all([install(), startup()]);
const removedSelection = menus.splice(menus.findIndex(m => m.contexts.includes('selection')), 1)[0];
await startup();
equal(menus.filter(m => m.id === removedSelection.id).length, 1);
await install();
equal(menus.length, 9);
equal(local['ywd-capture-mode'],'ask','fresh profile defaults Ask');
delete local['ywd-capture-mode'];local['ywd-selection-popup']=false;
await install();
equal(local['ywd-capture-mode'],'browser','legacy explicit popup/direct-interception opt-out is migrated');
equal(menus.find(m=>m.id==='capture-mode-browser').checked,true);
await click({menuItemId:'capture-mode-ask',checked:true});
await click({menuItemId:'toggle-ywd-selection-popup',checked:true});
await install();
equal(menus.filter(m => m.id === "test-ywd-native-host").length, 1);
const toggle=menus.find(m => m.id === "toggle-ywd-selection-popup");
equal(toggle.checked, true);
await click({menuItemId:toggle.id,checked:false});
await install();
equal(menus.find(m => m.id === toggle.id).checked,false);
await click({menuItemId:toggle.id,checked:true});
equal(local["ywd-selection-popup"],true);
const page = menus.find(m => m.id === 'review-ywd-page-files');
equal(page.title, 'Review file links on this page');
deepEqual(page.documentUrlPatterns, ['http://*/*', 'https://*/*']);
const direct = menus.find(m => m.contexts.includes('link'));
const multi = menus.find(m => m.contexts.includes('selection'));
deepEqual(direct.targetUrlPatterns, ['http://*/*', 'https://*/*']);
const exact = 'https://example.test/signed.zip?signature=do-not-trim!';
await click({ menuItemId: direct.id, linkUrl: exact, selectionText: 'https://example.test/ignore.zip' }, { id: 8 });
deepEqual(payloads, [['com.you_want_download.browser', { links: [exact] }]]);
equal(opened.length, 0);
equal(injected.length, 0);
await click({ menuItemId: direct.id, linkUrl: 'file:///one.zip' }, { id: 8 });
await click({ menuItemId: direct.id, linkUrl: 'https://user:pass@example.test/private.zip' }, { id: 8 });
await click({ menuItemId: 'native-browser-download', linkUrl: exact }, { id: 8 });
equal(payloads.length, 1);
equal(opened.length, 0);
mode = 'throw';
await click({ menuItemId: direct.id, linkUrl: exact }, { id: 8 });
match(notices.at(-1).args[0],/Open You Want Download.*Browser integration in Settings/);
deepEqual(payloads.at(-1)[1].links,[exact]);
mode = 'rejected';
await click({ menuItemId: direct.id, linkUrl: exact }, { id: 8 });
match(notices.at(-1).args[0],/could not accept these links/);
await click({ menuItemId: multi.id, selectionText: 'https://example.test/picked.zip' }, { id: 8 });
equal(payloads.length,4);
const selection = ['https://example.test/anchor.zip', 'https://example.test/picked.zip'];
deepEqual(payloads.at(-1), ['com.you_want_download.browser',{links:selection}]);
match(notices.at(-1).args[0],/paste the links/);

mode='ready';
const noticeCount = notices.length;
await click({menuItemId:multi.id,selectionText:exactSerialized},{id:8});
deepEqual(payloads.at(-1)[1].links,['https://example.test/anchor.zip',exactSerialized]);
await click({menuItemId:page.id,frameId:6},{id:8});
deepEqual(injected.at(-1).target,{tabId:8,frameIds:[6]});
deepEqual(payloads.at(-1)[1].links,[pageAnchors[1][0],pageAnchors[2][0]]);
equal(scannedLinks,1);
equal(notices.length,noticeCount);
pageLinks=[];
await click({menuItemId:page.id},{id:8});
match(notices.at(-1).args[0],/No supported download links/);

mode='throw';
pageLinks = Array.from({length:MAX_LINKS+2},(_,i)=>[`https://files.example.org/${i}.zip`,false]);
const beforeOversize=payloads.length;
await click({menuItemId:page.id},{id:8});
equal(payloads.length,beforeOversize);
match(notices.at(-1).args[0],/200 unique links.*Nothing was sent/);
blocked=true;
const blockedCount=payloads.length;
await click({menuItemId:page.id,frameId:6},{id:8});
equal(payloads.length,blockedCount);
deepEqual(badges.at(-1),{tabId:8,text:'!'});
match(titles.at(-1).title,/browser blocked access/);
await click({menuItemId:multi.id,selectionText:exactSerialized},{id:8});
deepEqual(payloads.at(-1)[1].links,[exactSerialized]);
match(titles.at(-1).title,/Browser integration in Settings/);
blocked=false;
equal(opened.length,0);
deepEqual(session,{});
console.log('Direct, selection and scoped page handoff, exact URLs, cap and actionable errors without opening tabs passed');

// A media page menu uses only the explicit page URL and the existing native
// review packet. Attempted retry after a transient native disconnect reuses
// the transaction identity, and never opens a browser download.
const mediaMenu = menus.find(m => m.id === 'review-ywd-media-page');
deepEqual(mediaMenu.contexts,['page','video','audio']);
deepEqual(mediaMenu.documentUrlPatterns,['http://*/*','https://*/*']);
mode='ready';
const mediaURL='https://www.youtube.com/watch?v=example&list=PL-example';
const mediaClick={menuItemId:mediaMenu.id,pageUrl:mediaURL,srcUrl:'https://secret.example.org/video?token=private',selectionText:'https://other.example.org/'};
const entriesBefore=payloads.length;
await click(mediaClick,{id:5,url:'https://unexpected.example.org/'});
equal(payloads.length,entriesBefore+1);
deepEqual(payloads.at(-1)[1].links,[mediaURL]);
match(payloads.at(-1)[1].requestId,/^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/);
const firstId=payloads.at(-1)[1].requestId;
mode='transient';
await click(mediaClick,{id:5});
deepEqual(payloads.at(-1),payloads.at(-2),'retry reuses the same durable review transaction');
equal(payloads.at(-1)[1].requestId===firstId,false,'separate explicit user actions remain separate transactions');
mode='rejected';
await click(mediaClick,{id:5});
match(notices.at(-1).args[0],/could not accept/);
mode='throw';
await click(mediaClick,{id:5});
match(notices.at(-1).args[0],/could not be confirmed/);
const beforeInvalidMedia=payloads.length;
for(const pageUrl of ['file:///private.mp4','chrome://media-internals','https://admin:secret@example.org/watch', undefined])
  await click({menuItemId:mediaMenu.id,pageUrl,srcUrl:mediaURL},{id:5,url:mediaURL});
equal(payloads.length,beforeInvalidMedia);
equal(opened.length,0);
console.log('Explicit media page review: durable identity, no stream sniffing, no implicit tab fallback, no browser-owned transfer');

mode='ready';
const badgeCount=badges.length;
await toolbarClick({id:9,url:'chrome://settings'});
equal(badges.length,badgeCount);
await toolbarClick({id:9,url:'https://public.example.org/list'});
deepEqual(injected.at(-2),{target:{tabId:9},files:['selection-button.js']});
deepEqual(badges.at(-1),{tabId:9,text:'OFF'});
equal(session['ywd-capture-paused-tab-9'],'https://public.example.org');
await updated(9,{status:'loading',url:'https://public.example.org/next'},{url:'https://public.example.org/next'});
await updated(9,{status:'complete'},{url:'https://public.example.org/next'});
deepEqual(injected.at(-2),{target:{tabId:9},files:['selection-button.js']});
const injectionsAfterReload=injected.length;
await updated(9,{status:'loading',url:'https://other.example.net/'},{url:'https://other.example.net/'});
equal(session['ywd-capture-paused-tab-9'],undefined);
await updated(9,{status:'complete'},{url:'https://public.example.org/list'});
await updated(10,{status:'complete'},{url:'https://public.example.org/list'});
equal(injected.length,injectionsAfterReload);
await toolbarClick({id:9,url:'https://public.example.org/list'});
equal(session['ywd-capture-paused-tab-9'],'https://public.example.org');
await toolbarClick({id:9,url:'https://public.example.org/list'});
equal(session['ywd-capture-paused-tab-9'],undefined);
equal(badges.at(-1).text,'');
await toolbarClick({id:9,url:'https://public.example.org/list'});
await removed(9);
equal(session['ywd-capture-paused-tab-9'],undefined);
const beforeUnknownOrigin=injected.length;
await toolbarClick({id:11});
equal(injected.length,beforeUnknownOrigin,'Missing tab URL cannot authorize capture');
const sender = {id:'extension-test',tab:{id:9},frameId:0,url:'https://public.example.org/list'};
const chosen = 'https://files.example.org/a.zip?sig=a+b%2B!';
const request = {type:'ywd-inline-review',links:[chosen]};
const before = payloads.length;
for(const invalid of [{...sender,id:'other'}, {...sender,frameId:1}, {...sender,url:'chrome://extensions'}, {...sender,tab:undefined}])
  equal(message(request,invalid,()=>{}),false);
for(const links of [['http://127.1/a'],['file:///zip'],[chosen,'http://foo.local/a'],[]])
  equal(message({...request,links},sender,()=>{}),false);
equal(payloads.length,before);
const sentBeforeToggle = payloads.length;
await click({menuItemId:toggle.id,checked:false});
deepEqual(await new Promise(resolve=>equal(message(request,sender,resolve),true)),{ok:false,reason:'disabled'});
equal(payloads.length,sentBeforeToggle);
await click({menuItemId:toggle.id,checked:true});
const reply = await new Promise(resolve=>equal(message(request,sender,resolve),true));
deepEqual(reply,{ok:true});
deepEqual(payloads.at(-1),['com.you_want_download.browser',{links:[chosen]}]);
const inlineOpened = opened.length;
const inlineBatch = [chosen,...Array.from({length:MAX_LINKS-1},(_,i)=>'https://files.example.org/' + i + '.rar')];
await new Promise(resolve=>equal(message({...request,links:inlineBatch},sender,resolve),true));
deepEqual(payloads.at(-1),['com.you_want_download.browser',{links:inlineBatch}]);
equal(opened.length,inlineOpened);

equal(isInlineDirectFile('https://files.example.org/retrieve?id=1'),false);
equal(isInlineDirectFile('https://files.example.org/retrieve?id=1',true),true);
equal(isInlineDirectFile('https://files.example.org/item.ZIP?sig=exact'),true);
for (const path of ['photo.webp', 'photo.JPG', 'picture.png', 'movie.vtt']) {
  equal(isInlineDirectFile('https://files.example.org/' + path), true, path);
}
equal(isInlineDirectFile('http://127.0.0.1/item.zip',true),false);
const stableLink='https://public.example.org/book.zip';
const requestId='44444444-4444-4444-8444-444444444444';
const capture = {type:'ywd-capture',url:stableLink,id:requestId,mode:'ask',length:65536,etag:'"fixture"',mime:'application/zip',attachment:true};
equal(isCaptureCandidate(stableLink,sender.url),true);
for(const value of [chosen,'https://files.example.org/book.zip',stableLink+'#f','http://public.example.org:8080/a.zip','blob:https://public.example.org/1','http://127.0.0.1/a.zip'])
  equal(isCaptureCandidate(value,sender.url),false,value);
for(const input of [{...capture,url:stableLink+'?sig=x'},{...capture,id:'invalid'},{...capture,length:0},{...capture,mime:'text/html; charset=x'}])
  equal(message(input,sender,()=>{}),false);
const sendCapture=(p=capture)=>new Promise(resolve=>equal(message(p,sender,resolve),true));
deepEqual(await sendCapture(),{ok:true,state:'pending'});
deepEqual(payloads.at(-1),['com.you_want_download.browser',{capture:{id:requestId,mode:'ask',url:stableLink,length:65536,etag:'"fixture"',mime:'application/zip',attachment:true}}]);
const storedBefore=payloads.length;
await click({menuItemId:'capture-mode-browser',checked:true});
deepEqual(await sendCapture(),{ok:false,state:'browser'});
equal(payloads.length,storedBefore);
await click({menuItemId:'capture-mode-automatic',checked:true});
deepEqual(await sendCapture(),{ok:false,state:'browser'},'mode mismatch may not upgrade Ask to automatic');
deepEqual(await sendCapture({...capture,mode:'automatic'}),{ok:true,state:'pending'});
equal(payloads.at(-1)[1].capture.mode,'automatic');
await click({menuItemId:'capture-mode-ask',checked:true});
await toolbarClick({id:9,url:sender.url});
deepEqual(await sendCapture(),{ok:false,state:'browser'});
await toolbarClick({id:9,url:sender.url});
mode='missing';
let beforeRetry=payloads.length;
deepEqual(await sendCapture(),{ok:false,state:'browser'});equal(payloads.length,beforeRetry+1);
mode='transient';beforeRetry=payloads.length;
deepEqual(await sendCapture(),{ok:true,state:'pending'});equal(payloads.length,beforeRetry+2);deepEqual(payloads.at(-2),payloads.at(-1));
mode='throw';beforeRetry=payloads.length;
deepEqual(await sendCapture(),{ok:false,state:'unconfirmed'});equal(payloads.length,beforeRetry+3);
deepEqual(payloads.at(-3),payloads.at(-2));deepEqual(payloads.at(-1)[1],{capture:{id:requestId,action:'status'}});
mode='ready';
const oldNative=chrome.runtime.sendNativeMessage;
const statusReq={type:'ywd-capture-status',id:requestId,url:stableLink};
const releaseReq={...statusReq,type:'ywd-capture-release'};
deepEqual(await new Promise(resolve=>equal(message(statusReq,sender,resolve),true)),{state:'pending'});
deepEqual(payloads.at(-1)[1],{capture:{id:requestId,action:'status'}});
deepEqual(await new Promise(resolve=>equal(message(releaseReq,sender,resolve),true)),{state:'pending'});
deepEqual(payloads.at(-1)[1],{capture:{id:requestId,action:'release'}});
chrome.runtime.sendNativeMessage=async()=>({ok:true,captureState:'cancelled',captureId:requestId});
deepEqual(await sendCapture(),{ok:false,state:'cancelled'},'cancelled desktop review must never become browser fallback');
const canonical='55555555-5555-4555-8555-555555555555';
chrome.runtime.sendNativeMessage=async()=>({ok:true,captureState:'pending',captureId:canonical});
deepEqual(await sendCapture(),{ok:true,state:'pending',id:canonical},'same active URL coalesces to the durable native ID');
chrome.runtime.sendNativeMessage=async()=>({ok:true,captureState:'browser',captureId:canonical});
deepEqual(await sendCapture(),{ok:false,state:'unconfirmed'},'mismatched terminal state never authorizes browser fallback');
chrome.runtime.sendNativeMessage=oldNative;
equal(opened.length,0);
console.log('Ask/automatic/browser modes, strict same-origin packet, durable retry, uncertain status, terminal cancellation and scoped per-tab pause passed');

// Optionally exercise the exact real helper and its durable capture receipt.
if(process.env.YWD_NATIVE_HELPER){
 const box=await mkdtemp(join(tmpdir(),'ywd-check-native-'));
 try{
  let calls=0;
  chrome.runtime.sendNativeMessage=async(name,payload)=>{
   equal(name,'com.you_want_download.browser');calls++;
   const packet=Buffer.from(JSON.stringify(payload)),size=Buffer.alloc(4);size.writeUInt32LE(packet.length);
   const child=spawnSync(process.env.YWD_NATIVE_HELPER,['chrome-extension://'+id+'/'],{input:Buffer.concat([size,packet]),env:{...process.env,APPDATA:box,XDG_CONFIG_HOME:box}});
   equal(child.status,0,child.stderr.toString());equal(child.stdout.readUInt32LE(0),child.stdout.length-4);
   const accepted=JSON.parse(child.stdout.subarray(4).toString());
   if(calls===1){equal(accepted.ok,true);throw new Error('Native host has exited.');}
   return accepted;
  };
  deepEqual(await sendCapture(),{ok:true,state:'pending'});
  equal(calls,2,'Retry uses precisely the same submitted capture id');
  deepEqual(await sendCapture(),{ok:true,state:'pending'});
  const check=await chrome.runtime.sendNativeMessage('com.you_want_download.browser',{capture:{id:requestId,action:'status'}});
  equal(check.captureState,'pending');
  await new Promise(resolve=>equal(message({...request,links:inlineBatch},sender,resolve),true));
  const batchInbox=JSON.parse(await readFile(join(box,'YouWantDownload','browser-inbox','review.json'),'utf8'));
  deepEqual(batchInbox.links,inlineBatch);
  console.log('Exact direct-link capture and manual batch reached the actual native host');
 }finally{await rm(box,{recursive:true,force:true});}
}
