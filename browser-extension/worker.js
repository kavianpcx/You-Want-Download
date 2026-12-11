import { collectLinks, isInlineLink, isInlineDirectFile, MAX_LINKS } from './links.js';

const directMenu = 'download-direct-ywd';
const selectionMenu = 'send-to-you-want-download';
const nativeHost = 'com.you_want_download.browser';
chrome.runtime.onInstalled.addListener(() => {
  // Replace the previous menu definitions when an unpacked install is reloaded.
  chrome.contextMenus.removeAll(() => {
    chrome.contextMenus.create({
      id: directMenu, title: 'Download with You Want Download…', contexts: ['link'],
      targetUrlPatterns: ['http://*/*', 'https://*/*']
    });
    chrome.contextMenus.create({
      id: selectionMenu, title: 'Review selected links in You Want Download', contexts: ['selection']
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

export async function forwardDirectLink(url) {
  if (!isDirectLink(url)) return false;
  try {
    const reply = await chrome.runtime.sendNativeMessage(nativeHost, { links: [url] });
    if (reply?.ok === true) return true;
  } catch { /* Missing helper: keep the person's chosen URL available for review. */ }
  await stageLinks(url, true);
  return false;
}

let pending = Promise.resolve();
export function stageLinks(source, directFallback = false) {
  // Only the most recent request is staged; tokens prevent an older tab showing it.
  pending = pending.catch(() => {}).then(async () => {
    const id = crypto.randomUUID();
    await chrome.storage.session.set({ ywdReview: { id, directFallback, ...collectLinks(source) } });
    return chrome.tabs.create({ url: chrome.runtime.getURL('review.html#' + id) });
  });
  return pending;
}
// Runs only on the current tab after the person explicitly chooses our menu.
function selectedAnchorURLs() {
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
        if(found.size>=21)return [...found];
      }
    }
    const ancestor=root.closest?.('a[href]');
    if(ancestor && range.intersectsNode(ancestor) && typeof ancestor.href==='string'&&ancestor.href.length<=2048)found.add(ancestor.href);
  }
  return [...found];
}
chrome.contextMenus.onClicked.addListener(async (info,tab) => {
  if (info.menuItemId === directMenu) {
    // This is a separate, explicit browser command; ordinary browser downloads
    // and left-clicks are not observed or intercepted.
    try { await forwardDirectLink(info.linkUrl); }
    catch (error) { console.error('Could not forward the link for desktop review', error); }
    return;
  }
  if (info.menuItemId !== selectionMenu) return;
  const source=[info.linkUrl||''];
  if(info.selectionText && Number.isInteger(tab?.id)){
    try{
      const opt={target:{tabId:tab.id,frameIds:[Number.isInteger(info.frameId)?info.frameId:0]},func:selectedAnchorURLs};
      const results=await chrome.scripting.executeScript(opt);
      if(Array.isArray(results[0]?.result))source.push(...results[0].result.slice(0,21));
    }catch{ /* Restricted pages/frames: review only the explicit link or text. */ }
  }
  if(typeof info.selectionText==='string' && info.selectionText.length<=16384)source.push(info.selectionText);
  try { await stageLinks(source.join('\n')); }
  catch (error) { console.error('Could not open You Want Download review', error); }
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
  const [result] = await chrome.scripting.executeScript({ target:{tabId}, files:['selection-button.js'] });
  return result?.result === true;
}
function stopInline() {
  const listener = globalThis.__ywdSelectionBubble;
  if (!listener) return false;
  listener.abort();
  delete globalThis.__ywdSelectionBubble;
  return true;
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
  (links.length === 1 ? forwardDirectLink(links[0]) : stageLinks(links.join('\n')))
    .then(() => reply({ok:true}), () => reply({ok:false}));
  return true;
});
