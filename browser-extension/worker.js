import { collectLinks, isInlineLink, isInlineDirectFile, isInterceptableDirectClick, isCaptureCandidate, MAX_LINKS, MAX_SELECTION } from './links.js';

const popupMenu = 'toggle-ywd-selection-popup';
const bubbleKey = 'ywd-selection-popup';
const captureKey = 'ywd-capture-mode';
const captureModes={'capture-mode-ask':'ask','capture-mode-automatic':'automatic','capture-mode-browser':'browser'};
const captureLabels={'ask':'Ask before downloading','automatic':'Download automatically','browser':'Use browser download manager'};
const modeOf=value=>Object.values(captureModes).includes(value)?value:'ask';
const selectedMode=settings=>settings[captureKey]===undefined&&settings[bubbleKey]===false?'browser':modeOf(settings[captureKey]);
const directMenu = 'download-direct-ywd';
const testHostMenu = 'test-ywd-native-host';
const artifactReviewMenu = 'review-ywd-known-artifact';
async function supportsArtifactReview() {
  try {
    return chrome.runtime.getManifest().optional_permissions?.includes('downloads') &&
      (await chrome.runtime.getPlatformInfo()).os === 'win';
  } catch { return false; }
}

const selectionMenu = 'send-to-you-want-download';
const pageMenu = 'review-ywd-page-files';
const mediaPageMenu = 'review-ywd-media-page';
const webPages = ['http://*/*', 'https://*/*'];
const nativeHost = 'com.you_want_download.browser';
const uuidV4 = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
// Keep existing commands available during installation/repair. Replacing all
// menus first leaves a real interval in which the first browser click cannot
// see any command, and create() failures arrive via runtime.lastError.
function ensureMenu(definition) {
  return new Promise(resolve => {
    try {
      chrome.contextMenus.create(definition, () => {
        if (!chrome.runtime.lastError) {
          resolve(true);
          return;
        }
        const {id, ...properties} = definition;
        try {
          chrome.contextMenus.update(id, properties, () => resolve(!chrome.runtime.lastError));
        } catch { resolve(false); }
      });
    } catch { resolve(false); }
  });
}

let registeringMenus;
function registerBrowserMenus() {
  if (registeringMenus) return registeringMenus;
  const checks = [
    ensureMenu({id: selectionMenu, title: 'Review selected links in You Want Download', contexts: ['selection']}),
    ensureMenu({id: directMenu, title: 'Download with You Want Download…', contexts: ['link'],
      targetUrlPatterns: webPages}),
    ensureMenu({id: pageMenu, title: 'Review file links on this page', contexts: ['page'],
      documentUrlPatterns: webPages}),
    ensureMenu({id: mediaPageMenu, title: 'Review media from this page in You Want Download…',
      contexts: ['page', 'video', 'audio'], documentUrlPatterns: webPages}),
    ensureMenu({id: testHostMenu, title: 'Test desktop connection', contexts: ['action']}),
    chrome.storage.local.get(bubbleKey).catch(() => ({})).then(settings => ensureMenu({
      id: popupMenu, title: 'Show logo when selecting links', contexts: ['action'],
      type: 'checkbox', checked: settings[bubbleKey] !== false
    }))
  ];
  checks.push(chrome.storage.local.get([captureKey,bubbleKey]).catch(()=>({})).then(async settings=>{
    // Prior releases coupled the popup opt-out to direct click interception.
    // Preserve that explicit user's opt-out across upgrade, while a new
    // profile defaults to Ask. After migration the two controls are independent.
    if(settings[captureKey]===undefined)await chrome.storage.local.set({[captureKey]:selectedMode(settings)});
    return Promise.all(Object.entries(captureModes).map(([id,mode])=>ensureMenu({id,title:captureLabels[mode],contexts:['action'],type:'radio',checked:selectedMode(settings)===mode}))).then(results=>results.every(Boolean));
  }));
  checks.push(supportsArtifactReview().then(supported => !supported || ensureMenu({
    id: artifactReviewMenu,title:'Review one published file…',contexts:['action']
  })));
  registeringMenus = Promise.all(checks).then(results => {
    if (results.includes(false)) console.warn('YWD: some browser commands could not be registered');
  }).finally(() => { registeringMenus = undefined; });
  return registeringMenus;
}
chrome.runtime.onInstalled.addListener(registerBrowserMenus);
chrome.runtime.onStartup.addListener(registerBrowserMenus);

function isDirectLink(url) {
  // Link URLs supplied by Chrome are already serialized. Do not trim or split a
  // signed URL; the native host also validates it before writing to the inbox.
  if (typeof url !== 'string' || url.length > 2048 || !/^https?:\/\//i.test(url)
      || /[\u0000-\u0020\u007f\\]/u.test(url)) return false;
  try {
    const parsed = new URL(url);
    return !!parsed.hostname && !parsed.username && !parsed.password;
  } catch { return false; }
}

function nativeMessage(payload, timeoutMs = 8000) {
  let timer;
  return Promise.race([
    Promise.resolve().then(() => chrome.runtime.sendNativeMessage(nativeHost, payload)),
    new Promise((_, reject) => {
      timer=setTimeout(() => reject(new Error('Native acknowledgment timed out')), timeoutMs);
    }),
  ]).finally(() => clearTimeout(timer));
}

async function forwardLinks(review, requestId) {
  if (review.limited) return { ok:false, reason:'too-many' };
  if (!review.links.length) return { ok:false, reason:'no-links' };
  const packet = {links: review.links, ...(requestId ? {requestId} : {})};
  try {
    const reply = await nativeMessage(packet);
    if(reply?.ok===true) return {ok:true};
    // An explicit rejection means the native helper did not queue a review.
    // A disconnected port or a malformed/missing reply cannot prove that.
    return {ok:false, reason:!requestId||reply?.ok===false ? 'rejected' : 'unconfirmed'};
  } catch (error) {
    // Limit automatic browser fallback eligibility to the documented browser
    // errors that establish the helper did not receive a packet.
    const unavailable=/^(?:Specified native messaging host not found|Access to the specified native messaging host is forbidden)\.?$/i
      .test(error?.message||'');
    if (!requestId || unavailable) return {ok:false, reason:'unavailable'};
    // Each native message opens a fresh host connection. On a closed pipe,
    // retry once using the identical persisted ID. A failure on the retry
    // cannot tell us whether the first connection wrote the original packet.
    if (/^(?:Native host has exited|The message port closed before a response was received)\.?$/i.test(error?.message||'')) {
      try {
        if ((await nativeMessage(packet))?.ok===true) return {ok:true};
      } catch { /* Leave ownership uncertain; do not start a parallel transfer. */ }
    }
    return {ok:false, reason:'unconfirmed'};
  }
}

function showContextNotice(text) {
  // Update the single selection panel if the current content script has it
  // open. Never inject an independent error box into this frame.
  return globalThis.__ywdReviewNotice?.(text) === true;
}

const outcomeHint={
  'too-many':'Select at most 200 unique links at a time. Nothing was sent.',
  'no-links':'No supported download links found. Select HTTP(S) links or right-click a direct file link.',
  'frame-restricted':'The browser blocked access to links in this frame. Right-click a direct link to send it, or copy its URL into the desktop app.',
  'rejected':'The desktop helper could not accept these links. Try one direct link or paste the links into the desktop app.',
  'unconfirmed':'Desktop review could not be confirmed. Check You Want Download before sending again.',
  'unavailable':'Desktop review unavailable. Open You Want Download and try again. If needed, check Browser integration in Settings.',
};

async function notifyContext(info,tab,outcome) {
  if (outcome.ok || !Number.isInteger(tab?.id)) return;
  const text=outcomeHint[outcome.reason]||outcomeHint.unavailable;
  try {
    const [result]=await chrome.scripting.executeScript({target:frameTarget(info,tab),func:showContextNotice,args:[text]});
    if (result?.result===true) return;
  } catch { /* Browser-internal pages or frames can disallow inline notices. */ }
  await chrome.action.setBadgeText({tabId:tab.id,text:'!'}).catch(()=>{});
  await chrome.action.setTitle({tabId:tab.id,title:'You Want Download: '+text}).catch(()=>{});
}

// Runs only on the current tab after the person explicitly chooses our menu.
function selectedAnchorURLs(limit) {
  const selection=globalThis.getSelection();
  if (!selection || selection.isCollapsed) return [];
  const found=new Set();
  for(let i=0;i<Math.min(selection.rangeCount,8);i++){
    const range=selection.getRangeAt(i);
    const common=range.commonAncestorContainer;
    const root=common.nodeType===Node.ELEMENT_NODE?common:common.parentElement;
    if(!root)continue;
    const walker=document.createTreeWalker(root,NodeFilter.SHOW_ELEMENT);
    for(let node=root, visited=0; node && visited++<4000; node=walker.nextNode()){
      if(node.matches?.('a[href]') && range.intersectsNode(node)){
        const url=node.href;
        if(typeof url==='string' && url.length<=2048 && /^https?:\/\//i.test(url))found.add(url);
        if(found.size>=limit)return [...found];
      }
    }
    const ancestor=root.closest?.('a[href]');
    if(ancestor && range.intersectsNode(ancestor) && typeof ancestor.href==='string'&&ancestor.href.length<=2048)found.add(ancestor.href);
  }
  return [...found];
}
// A single user-invoked scan of the current frame. No requests, subframe scans,
// background listener, or automatic download. Filtering runs in the worker.
function pageAnchors() {
  const anchors = document.links;
  const found = [];
  for (let i = 0; i < Math.min(anchors.length, 4000); i++) {
    const anchor = anchors[i];
    if (typeof anchor.href === 'string' && anchor.href.length <= 2048 &&
        /^https?:\/\//i.test(anchor.href)) {
      found.push([anchor.href, anchor.hasAttribute('download')]);
    }
  }
  return found;
}

function frameTarget(info, tab) {
  return { tabId:tab.id, frameIds:[Number.isInteger(info.frameId) ? info.frameId : 0] };
}

// Only the explicit extension action can invoke this check. It sends no
// website or download data and does not create a pending native import.
async function testNativeHost(tab) {
  const scope=Number.isInteger(tab?.id)?{tabId:tab.id}:{};
  const check='native-host-v1';
  let ok=false;
  try {
    const response=await nativeMessage({check});
    ok=response?.ok===true&&response.check===check;
  } catch { /* Missing registration, disabled policy, or unavailable helper. */ }
  // Don't mask an existing per-tab direct-file review indicator.
  const current=await chrome.action.getBadgeText(scope).catch(()=>'');
  if(current!=='ON'&&current!=='OFF') await chrome.action.setBadgeText({...scope,text:ok?'OK':'!'}).catch(()=>{});
  await chrome.action.setTitle({...scope,title:ok?'You Want Download: native host responded. Send a link to verify desktop review.':'You Want Download: connection test failed. Use Repair connection in Browser integration, then test again.'}).catch(()=>{});
}

chrome.contextMenus.onClicked.addListener(async (info,tab) => {
  if (Object.hasOwn(captureModes,info.menuItemId)) {
    if(info.checked===true)await chrome.storage.local.set({[captureKey]:captureModes[info.menuItemId]});
    return;
  }
  if (info.menuItemId === artifactReviewMenu) {
    if(await supportsArtifactReview()) await chrome.tabs.create({url:chrome.runtime.getURL('handoff-pair.html')}).catch(()=>{});
    return;
  }
  if (info.menuItemId === testHostMenu) {
    await testNativeHost(tab);
    return;
  }
  if (info.menuItemId === popupMenu) {
    await chrome.storage.local.set({[bubbleKey]: info.checked === true});
    return;
  }
  if (info.menuItemId === directMenu) {
    // Explicit command only. Do not start a transfer or open a browser tab.
    if (isDirectLink(info.linkUrl)) {
      await notifyContext(info,tab,await forwardLinks({links:[info.linkUrl]}));
    }
    return;
  }
  if (info.menuItemId === mediaPageMenu) {
    // Explicit user action only. Send the actual page URL, not a guessed
    // stream URL (which could contain credentials or be protected). The
    // desktop's common classifier resolves support and asks for confirmation.
    // No browser request, player inspection, or automatic download occurs.
    const url = info.pageUrl;
    if (!isDirectLink(url)) {
      await notifyContext(info,tab,{ok:false,reason:'no-links'});
      return;
    }
    const requestId = crypto.randomUUID();
    await notifyContext(info,tab,await forwardLinks({links:[url]},requestId));
    return;
  }
  if (info.menuItemId !== selectionMenu && info.menuItemId !== pageMenu) return;
  const page = info.menuItemId === pageMenu;
  const source = page ? [] : [info.linkUrl || ''];
  let frameRestricted=false;
  if ((page || info.selectionText) && Number.isInteger(tab?.id)) {
    try {
      const results = await chrome.scripting.executeScript({
        target: frameTarget(info, tab), func: page ? pageAnchors : selectedAnchorURLs,
        ...(page ? {} : {args:[MAX_LINKS + 1]})
      });
      const candidates = results[0]?.result;
      if (Array.isArray(candidates)) {
        if (page) {
          for (const candidate of candidates.slice(0,4000)) {
            if (Array.isArray(candidate) && isInlineDirectFile(candidate[0], candidate[1]))
              source.push(candidate[0]);
          }
        } else {
          source.push(...candidates.slice(0, MAX_LINKS + 1));
        }
      }
    } catch { frameRestricted=true; /* Review only the explicit link or text, if any. */ }
  }
  if (!page && typeof info.selectionText === 'string' && info.selectionText.length > MAX_SELECTION) {
    await notifyContext(info,tab,{ok:false,reason:'too-many'});
    return;
  }
  if (!page && typeof info.selectionText === 'string') {
    for (const token of info.selectionText.trim().split(/\s+/u)) {
      if (/^https?:\/\//i.test(token)) source.push(token);
    }
  }
  const review=collectLinks(source);
  const outcome=frameRestricted&&!review.links.length ? {ok:false,reason:'frame-restricted'} : await forwardLinks(review);
  await notifyContext(info,tab,outcome);
});

// The opt-in is scoped to one tab and origin, and never outlives the browser session.
const tabKey = tabId => 'ywd-capture-paused-tab-' + tabId;
const enableTitle = 'You Want Download: automatic direct-file capture (click to pause on this tab)';
function tabOrigin(url) {
  try {
    const site = new URL(url);
    return /^https?:$/.test(site.protocol) && !site.username && !site.password ? site.origin : '';
  } catch { return ''; }
}
async function setInlineBadge(tabId, paused, title = enableTitle) {
  await chrome.action.setBadgeText({ tabId, text:paused ? 'OFF' : '' }).catch(() => {});
  await chrome.action.setTitle({ tabId, title:paused ? 'You Want Download: capture paused on this tab (click to restore profile mode)' : title }).catch(() => {});
}
function setDirectPaused(paused) {
  if (!globalThis.__ywdSelectionBubble) return false;
  globalThis.__ywdDirectClicks=!paused;
  return true;
}
async function applyTabPause(tabId,paused){
  await chrome.scripting.executeScript({target:{tabId},files:['selection-button.js']});
  const [result]=await chrome.scripting.executeScript({target:{tabId},func:setDirectPaused,args:[paused]});
  return result?.result===true;
}
chrome.action.onClicked.addListener(async tab=>{
  const id=tab?.id,origin=tabOrigin(tab?.url);
  if(!Number.isInteger(id)||!origin)return;
  const key=tabKey(id);
  try{
    const previous=(await chrome.storage.session.get(key))[key]===origin;
    if(previous)await chrome.storage.session.remove(key);
    else await chrome.storage.session.set({[key]:origin});
    if(!await applyTabPause(id,!previous)){
      // Preserve browser ownership if the page did not accept the setting.
      await chrome.storage.session.set({[key]:origin});
      await setInlineBadge(id,true);
      return;
    }
    await setInlineBadge(id,!previous);
  }catch{await setInlineBadge(id,true,'You Want Download: automatic capture unavailable on this page');}
});
chrome.tabs.onUpdated.addListener(async (id,change,tab)=>{
  const key=tabKey(id);
  try{
    const paused=(await chrome.storage.session.get(key))[key];
    if(paused&&paused!==tabOrigin(change.url||tab?.url)){await chrome.storage.session.remove(key);await setInlineBadge(id,false);return;}
    if(change.status==='complete'&&paused){await applyTabPause(id,true);await setInlineBadge(id,true);}
  }catch{/* No access to browser-restricted page. */}
});
chrome.tabs.onRemoved.addListener(id=>{chrome.storage.session.remove(tabKey(id)).catch(()=>{});});

// A submitted request may have been accepted even when its native reply is
// lost. Retry exactly once with the same durable identity, then query state.
// Only an authoritative browser terminal state or absent helper before any
// submission permits the explicit browser fallback button.
async function captureMessage(id,mode,url,length,etag,mime,attachment){
 const packet={capture:{id,mode,url,length,etag,mime,attachment}};
 const decode=reply=>{
  if(reply?.captureId&&reply.captureId!==id){
    // Native store can safely coalesce a new gesture with the exact same
    // actively pending URL. Only a valid canonical active ID may replace
    // this ID; a mismatched terminal response grants no fallback authority.
    if(uuidV4.test(reply.captureId)&&['pending','accepting'].includes(reply.captureState))return {ok:true,state:reply.captureState,id:reply.captureId};
    return {ok:false,state:'unconfirmed'};
  }
  if(['pending','accepting','desktop','browser','cancelled'].includes(reply?.captureState))
    return {ok:reply.captureState!=='browser'&&reply.captureState!=='cancelled',state:reply.captureState};
  return {ok:false,state:'unconfirmed'};
 };
 try{
  const first=decode(await nativeMessage(packet));
  if(first.state!=='unconfirmed')return first;
 }catch(error){
  if(/^(?:Specified native messaging host not found|Access to the specified native messaging host is forbidden)\.?$/i.test(error?.message||''))return {ok:false,state:'browser'};
 }
 try{const retry=decode(await nativeMessage(packet));if(retry.state!=='unconfirmed')return retry;}catch{}
 try{return decode(await nativeMessage({capture:{id,action:'status'}}));}catch{return {ok:false,state:'unconfirmed'};}
}
chrome.runtime.onMessage.addListener((message, sender, reply) => {
  if(['ywd-capture-status','ywd-capture-release'].includes(message?.type)){
    if(sender.id!==chrome.runtime.id||sender.frameId!==0||!Number.isInteger(sender.tab?.id)||
       !uuidV4.test(message.id||'')||!isCaptureCandidate(message.url,sender.url))return false;
    nativeMessage({capture:{id:message.id,action:message.type==='ywd-capture-release'?'release':'status'}}).then(result=>{
      const state=result?.captureId&&result.captureId!==message.id?'unconfirmed':result?.captureState;
      reply({state:['pending','accepting','desktop','browser','cancelled'].includes(state)?state:'unconfirmed'});
    },()=>reply({state:'unconfirmed'}));
    return true;
  }
  if(message?.type==='ywd-capture'){
    if(sender.id!==chrome.runtime.id||sender.frameId!==0||!Number.isInteger(sender.tab?.id)||
       !uuidV4.test(message.id||'')||!isCaptureCandidate(message.url,sender.url)||!isInterceptableDirectClick(message.url)||
       !Number.isSafeInteger(message.length)||message.length<=0||
       typeof message.attachment!=='boolean'||typeof message.mime!=='string'||(message.mime===''?!message.attachment:!/^[a-z0-9!#$&^_.+-]+\/[a-z0-9!#$&^_.+-]+$/i.test(message.mime))||
       message.etag!==''&&(typeof message.etag!=='string'||!/^"[!#-~]{1,253}"$/.test(message.etag)))return false;
    (async()=>{
      const mode=selectedMode(await chrome.storage.local.get([captureKey,bubbleKey]));
      const paused=(await chrome.storage.session.get(tabKey(sender.tab.id)))[tabKey(sender.tab.id)]===tabOrigin(sender.url);
      if(mode==='browser'||paused||mode!==message.mode)return {ok:false,state:'browser'};
      return captureMessage(message.id,mode,message.url,message.length,message.etag,message.mime,message.attachment);
    })().then(reply,()=>reply({ok:false,state:'unconfirmed'}));
    return true;
  }
  if (!['ywd-inline-review'].includes(message?.type) || sender.id !== chrome.runtime.id || sender.frameId !== 0 ||
      !Number.isInteger(sender.tab?.id) || !/^https?:\/\//i.test(sender.url || '') ||
      !Array.isArray(message.links) || !message.links.length || message.links.length > MAX_LINKS ||
      !message.links.every(isInlineLink)) return false;

  const links = [...new Set(message.links)];
  const send = async () => {
    if ((await chrome.storage.local.get(bubbleKey))[bubbleKey] === false) {
      return {ok:false, reason:'disabled'};
    }
    return forwardLinks(collectLinks(links));
  };
  send().then(reply, () => reply({ok:false,reason:'unavailable'}));
  return true;
});
