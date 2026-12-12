import { collectLinks, isInlineLink, isInlineDirectFile, MAX_LINKS, MAX_SELECTION } from './links.js';

const popupMenu = 'toggle-ywd-selection-popup';
const bubbleKey = 'ywd-selection-popup';
const directMenu = 'download-direct-ywd';
const selectionMenu = 'send-to-you-want-download';
const pageMenu = 'review-ywd-page-files';
const webPages = ['http://*/*', 'https://*/*'];
const nativeHost = 'com.you_want_download.browser';
chrome.runtime.onInstalled.addListener(async () => {
  const settings = await chrome.storage.local.get(bubbleKey).catch(() => ({}));
  // Replace the previous menu definitions when an unpacked install is reloaded.
  chrome.contextMenus.removeAll(() => {
    chrome.contextMenus.create({
      id: popupMenu, title: 'Show logo when selecting links', contexts: ['action'],
      type: 'checkbox', checked: settings[bubbleKey] !== false
    });
    chrome.contextMenus.create({
      id: directMenu, title: 'Download with You Want Download…', contexts: ['link'],
      targetUrlPatterns: webPages
    });
    chrome.contextMenus.create({
      id: selectionMenu, title: 'Review selected links in You Want Download', contexts: ['selection']
    });
    chrome.contextMenus.create({
      id: pageMenu, title: 'Review file links on this page', contexts: ['page'], documentUrlPatterns: webPages
    });
  });
});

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

async function forwardLinks(review) {
  if (review.limited) return { ok:false, reason:'too-many' };
  if (!review.links.length) return { ok:false, reason:'no-links' };
  try {
    const reply = await chrome.runtime.sendNativeMessage(nativeHost, { links: review.links });
    return reply?.ok === true ? { ok:true } : { ok:false, reason:'rejected' };
  } catch {
    return { ok:false, reason:'unavailable' };
  }
}

function showContextNotice(text) {
  // Runs only in the user-invoked tab/frame. No injected network resources,
  // URLs, persistent state, or additional host access.
  if (!document.documentElement || !/^https?:$/.test(location.protocol)) return false;
  globalThis.__ywdContextNotice?.remove();
  const host=document.createElement('span');
  host.style.cssText='all:initial!important;position:fixed!important;z-index:2147483647!important;right:8px!important;bottom:8px!important';
  const shadow=host.attachShadow({mode:'closed'});
  const sheet=new CSSStyleSheet();
  sheet.replaceSync('div{display:flex;align-items:start;gap:8px;box-sizing:border-box;max-width:min(300px,calc(100vw - 16px));background:#182337;color:white;padding:8px 8px 8px 10px;border:1px solid #536e9a;border-radius:8px;font:12px/1.5 system-ui,sans-serif;box-shadow:0 3px 12px #0e162a70}span{flex:1;overflow-wrap:anywhere}button{color:white;background:#2e4666;border:0;border-radius:4px;min-width:24px;min-height:24px;cursor:pointer;font:16px system-ui}button:focus-visible{outline:2px solid #a6d9ff}');
  shadow.adoptedStyleSheets=[sheet];
  const panel=document.createElement('div'), label=document.createElement('span'), close=document.createElement('button');
  label.setAttribute('role','status');
  close.type='button';close.textContent='×';close.setAttribute('aria-label','Dismiss You Want Download message');
  function dismiss(event){if(event.isTrusted){host.remove();document.removeEventListener('keydown',escape);}}
  function escape(event){if(event.key==='Escape')dismiss(event);}
  close.addEventListener('click',dismiss);
  panel.append(label,close);shadow.append(panel);document.documentElement.append(host);
  label.textContent=text;
  document.addEventListener('keydown',escape);
  setTimeout(()=>{host.remove();document.removeEventListener('keydown',escape);},15000);
  globalThis.__ywdContextNotice=host;
  return true;
}

const setupHint='Open You Want Download → Settings → General → Set up in browser. Then reload the extension.';
const outcomeHint={
  'too-many':'Select at most 200 unique links at a time. Nothing was sent.',
  'no-links':'No supported download links found. Select HTTP(S) links or right-click a direct file link.',
  'frame-restricted':'The browser blocked access to links in this frame. Right-click a direct link to send it, or copy its URL into the desktop app.',
  'rejected':'The desktop helper could not accept these links. Try one direct link or paste the links into the desktop app.',
  'unavailable':'Desktop review unavailable. '+setupHint,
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

chrome.contextMenus.onClicked.addListener(async (info,tab) => {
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
const tabKey = tabId => 'ywd-file-review-tab-' + tabId;
const enableTitle = 'You Want Download: enable direct-file review on this tab';
function tabOrigin(url) {
  try {
    const site = new URL(url);
    return /^https?:$/.test(site.protocol) && !site.username && !site.password ? site.origin : '';
  } catch { return ''; }
}
async function setInlineBadge(tabId, enabled, title = enableTitle) {
  await chrome.action.setBadgeText({ tabId, text:enabled ? 'ON' : '' }).catch(() => {});
  await chrome.action.setTitle({ tabId, title:enabled ? 'You Want Download: reviewing direct file clicks on this tab (click to turn off)' : title }).catch(() => {});
}
async function enableInline(tabId) {
  await chrome.scripting.executeScript({ target:{tabId}, files:['selection-button.js'] });
  const [result] = await chrome.scripting.executeScript({target:{tabId},func:startDirect});
  return result?.result === true;
}
function startDirect() {
  if (!globalThis.__ywdSelectionBubble) return false;
  globalThis.__ywdDirectClicks=true;
  return true;
}
function stopInline() {
  const was=globalThis.__ywdDirectClicks===true;
  globalThis.__ywdDirectClicks=false;
  return was;
}
chrome.action.onClicked.addListener(async tab => {
  const tabId=tab?.id, origin=tabOrigin(tab?.url);
  if (!Number.isInteger(tabId) || typeof tab.url === 'string' && !origin) return;
  const key=tabKey(tabId);
  try {
    const [result] = await chrome.scripting.executeScript({ target:{tabId}, func:stopInline });
    if (result?.result === true) {
      await chrome.storage.session.remove(key);
      await setInlineBadge(tabId,false);
      return;
    }
    const on=await enableInline(tabId);
    if (on && origin) await chrome.storage.session.set({[key]:origin});
    await setInlineBadge(tabId,on);
  } catch {
    await chrome.storage.session.remove(key).catch(() => {});
    await setInlineBadge(tabId,false,'You Want Download: direct-file review is unavailable on this page');
  }
});
chrome.tabs.onUpdated.addListener(async (tabId, change, tab) => {
  const key=tabKey(tabId);
  if (change.status === 'loading' || change.url) {
    await setInlineBadge(tabId,false);
    const active=(await chrome.storage.session.get(key).catch(() => ({})))[key];
    if (active && active !== tabOrigin(change.url || tab?.url)) {
      // Clear early on a cross-origin load, even if it is redirected again
      // before reaching "complete". A missing URL is a conservative reset.
      await chrome.storage.session.remove(key).catch(() => {});
    }
  }
  if (change.status !== 'complete') return;
  try {
    const active=(await chrome.storage.session.get(key))[key];
    if (!active) return;
    if (active !== tabOrigin(tab?.url)) {
      // Chrome revokes activeTab access on cross-origin navigation. A missing
      // URL is also treated as a loss of authorization, never as approval.
      await chrome.storage.session.remove(key);
      return;
    }
    const on=await enableInline(tabId);
    if (!on) await chrome.storage.session.remove(key);
    await setInlineBadge(tabId,on);
  } catch {
    await chrome.storage.session.remove(key).catch(() => {});
    await setInlineBadge(tabId,false);
  }
});
chrome.tabs.onRemoved.addListener(tabId => {
  chrome.storage.session.remove(tabKey(tabId)).catch(() => {});
});
chrome.runtime.onMessage.addListener((message, sender, reply) => {
  if (!['ywd-inline-review','ywd-inline-click'].includes(message?.type) || sender.id !== chrome.runtime.id || sender.frameId !== 0 ||
      !Number.isInteger(sender.tab?.id) || !/^https?:\/\//i.test(sender.url || '') ||
      !Array.isArray(message.links) || !message.links.length || message.links.length > MAX_LINKS ||
      !message.links.every(isInlineLink)) return false;
  if (message.type === 'ywd-inline-click' && (message.links.length !== 1 ||
      !isInlineDirectFile(message.links[0], message.download))) return false;
  const links = [...new Set(message.links)];
  const send = async () => {
    if (message.type === 'ywd-inline-review' &&
        (await chrome.storage.local.get(bubbleKey))[bubbleKey] === false) {
      return {ok:false, reason:'disabled'};
    }
    return forwardLinks(collectLinks(links));
  };
  send().then(reply, () => reply({ok:false,reason:'unavailable'}));
  return true;
});
