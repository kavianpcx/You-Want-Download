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

// activeTab grants only the current tab on an explicit toolbar click.
chrome.action.onClicked.addListener(async tab => {
  if (!Number.isInteger(tab?.id)) return;
  // Some Chromium builds omit tab.url here even after activeTab is granted.
  // If absent, the injected script checks the scheme too; Chrome denies
  // injection into browser settings, stores and other restricted documents.
  if (typeof tab.url === 'string' && !/^https?:\/\//i.test(tab.url)) return;
  try {
    const [result] = await chrome.scripting.executeScript({ target:{tabId:tab.id}, files:['selection-button.js'] });
    const on = result?.result === true;
    await chrome.action.setBadgeText({ tabId:tab.id, text:on ? 'ON' : '' });
    await chrome.action.setTitle({ tabId:tab.id, title:on ? 'You Want Download: enabled for this tab (click to turn off)' : 'You Want Download: click to enable direct-file review on this tab' });
  } catch {
    // Don't report that click-to-review is enabled if injection was refused.
    await chrome.action.setBadgeText({tabId:tab.id,text:''}).catch(() => {});
    await chrome.action.setTitle({tabId:tab.id,title:'You Want Download: direct-file review is unavailable on this page'}).catch(() => {});
  }
});
chrome.tabs.onUpdated.addListener((tabId, change) => {
  if (change.status === 'loading') {
    chrome.action.setBadgeText({ tabId, text:'' }).catch(() => {});
    chrome.action.setTitle({tabId,title:'You Want Download: click to enable direct-file review on this tab'}).catch(() => {});
  }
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
