import { collectLinks } from './links.js';

const menu = 'send-to-you-want-download';
chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({
    id: menu, title: 'Send link(s) to You Want Download', contexts: ['link', 'selection']
  });
});

let pending = Promise.resolve();
export function stageLinks(source) {
  // Only the most recent request is staged; tokens prevent an older tab showing it.
  pending = pending.catch(() => {}).then(async () => {
    const id = crypto.randomUUID();
    await chrome.storage.session.set({ ywdReview: { id, ...collectLinks(source) } });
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
  if (info.menuItemId !== menu) return;
  const source=[info.linkUrl||''];
  if(info.selectionText && Number.isInteger(tab?.id)){
    try{
      const opt={target:{tabId:tab.id,frameIds:[Number.isInteger(info.frameId)?info.frameId:0]},func:selectedAnchorURLs};
      const results=await chrome.scripting.executeScript(opt);
      if(Array.isArray(results[0]?.result))source.push(...results[0].result.slice(0,21));
    }catch{ /* Restricted pages/frames: review only the explicit link or text. */ }
  }
  if(typeof info.selectionText==='string' && info.selectionText.length<=16384)source.push(info.selectionText);
  stageLinks(source.join('\n')).catch(error=>console.error('Could not open You Want Download review', error));
});
