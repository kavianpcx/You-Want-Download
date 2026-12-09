/* Injected into the isolated world only after a click on the extension's toolbar icon. */
(() => {
  const key = '__ywdSelectionBubble';
  if (globalThis[key]) {
    globalThis[key].abort();
    delete globalThis[key];
    return false;
  }
  if (!document.documentElement || !/^https?:$/.test(location.protocol)) return false;
  const listeners = new AbortController();
  const options = {signal:listeners.signal};
  globalThis[key] = listeners;
  let host, bar, action, chosen = [], dismissed = '', displayed = '', pointerStart;
  // Validate in the worker as well, at the trust boundary before native messaging.
  function candidate(url) {
    try {
      if (typeof url !== 'string' || url.length > 2048 || !/^https?:\/\//i.test(url)
          || /[\u0000-\u0020\u007f\\]/u.test(url)) return false;
      const u = new URL(url), hostName = u.hostname.toLowerCase().replace(/\.$/,'');
      return !u.username && !u.password && u.pathname.length > 1 && /\.[a-z][a-z0-9-]*$/i.test(hostName)
        && !hostName.startsWith('[') && !/\.(?:localhost|local|internal|lan|home|localdomain|test|invalid|onion)$/.test(hostName)
        && !hostName.endsWith('.home.arpa');
    } catch { return false; }
  }
  function selectedLinks(selection) {
    const found = new Set();
    let remaining = 4000;
    for (let i=0; i<Math.min(selection.rangeCount,8); i++) {
      const r=selection.getRangeAt(i), common=r.commonAncestorContainer;
      const root=common.nodeType===Node.ELEMENT_NODE?common:common.parentElement;
      if (!root || root.closest('input,textarea,[contenteditable]:not([contenteditable=false])')) continue;
      function accept(anchor) {
        if (!anchor || anchor.closest('[contenteditable]:not([contenteditable=false])') ||
            !r.intersectsNode(anchor) || !candidate(anchor.href)) return;
        // Intersect actual anchor text, not just tags adjacent to a selection boundary.
        const text=document.createRange();
        text.selectNodeContents(anchor);
        if (!text.toString().trim() || r.compareBoundaryPoints(Range.END_TO_START,text)>=0 ||
            r.compareBoundaryPoints(Range.START_TO_END,text)<=0) return;
        found.add(anchor.href);
      }
      accept(root.closest('a[href]'));
      const walker=document.createTreeWalker(root,NodeFilter.SHOW_ELEMENT);
      for(let node=root; node && remaining-->0; node=walker.nextNode()) {
        if(node.matches('a[href]'))accept(node);
        if(found.size>20)return [];
      }
      if(remaining<=0)return [];
    }
    return [...found];
  }
  function hide() {
    if(host)host.style.setProperty('display','none','important');
    chosen=[];
  }
  function make() {
    host=document.createElement('span');
    host.style.cssText='all:initial!important;position:fixed!important;z-index:2147483647!important;display:none!important';
    const shadow=host.attachShadow({mode:'closed'});
    const css=`
      .ywd{display:flex;align-items:center;gap:4px;padding:4px;background:#1a2537;color:#fff;border:1px solid #536e9a;border-radius:8px;box-shadow:0 4px 16px #0e162a70;font:13px system-ui,sans-serif;white-space:nowrap;max-width:calc(100vw - 20px)}
      button{color:inherit;background:transparent;border:0;border-radius:5px;font:inherit;cursor:pointer;padding:7px 8px}
      button:first-child{background:#3569b3;font-weight:650;overflow:hidden;text-overflow:ellipsis}
      button:hover{background:#467cc9}button:focus-visible{outline:2px solid #a6d9ff;outline-offset:1px}
      @media(prefers-reduced-motion:no-preference){button{transition:background-color 120ms ease-out}}
    `;
    bar=document.createElement('div');bar.className='ywd';bar.setAttribute('role','group');bar.setAttribute('aria-label','You Want Download');
    action=document.createElement('button');action.type='button';
    const dismiss=document.createElement('button');dismiss.type='button';dismiss.textContent='×';dismiss.setAttribute('aria-label','Dismiss You Want Download');
    const sheet=new CSSStyleSheet();
    sheet.replaceSync(css);
    shadow.adoptedStyleSheets=[sheet];
    bar.append(action,dismiss);shadow.append(bar);document.documentElement.append(host);
    bar.addEventListener('pointerdown',e=>{ e.stopPropagation(); e.preventDefault(); });
    dismiss.addEventListener('click',e=>{e.stopPropagation();if(e.isTrusted){dismissed=displayed;hide();}});
    action.addEventListener('click',async e=>{
      e.stopPropagation();
      if(!e.isTrusted || !chosen.length)return;
      const selection=getSelection();
      if(!selection || selection.isCollapsed || JSON.stringify(selectedLinks(selection))!==JSON.stringify(chosen)){
        hide();
        return;
      }
      const links=chosen.slice();
      dismissed=displayed;hide();
      try {
        const response=await chrome.runtime.sendMessage({type:'ywd-inline-review',links});
        if(!response?.ok)throw new Error();
      } catch {
        // Keep a visible recoverable failure; only retry on another real click.
        chosen=links;
        action.textContent='Retry or use right-click';
        host.style.setProperty('display','block','important');
      }
    });
  }
  function sync() {
    if(listeners.signal.aborted)return;
    const sel=getSelection();
    if(!sel || sel.isCollapsed || !sel.rangeCount){dismissed='';hide();return;}
    const links=selectedLinks(sel);
    if(!links.length){hide();return;}
    displayed=JSON.stringify(links);
    if(dismissed===displayed){hide();return;}
    const rect=sel.getRangeAt(sel.rangeCount-1).getBoundingClientRect();
    if(!rect.width || rect.bottom<0 || rect.top>innerHeight){hide();return;}
    if(!host?.isConnected)make();
    chosen=links;action.textContent='↓ Download with You Want Download'+(links.length>1?' ('+links.length+')':'');
    host.style.setProperty('display','block','important');
    const width=bar.offsetWidth,height=bar.offsetHeight;
    host.style.setProperty('left',Math.max(6,Math.min(innerWidth-width-6,rect.left))+'px','important');
    host.style.setProperty('top',Math.max(6,rect.bottom+height+8<innerHeight?rect.bottom+6:rect.top-height-6)+'px','important');
  }
  function points() {
    const sel=getSelection();
    return sel ? [sel.anchorNode,sel.anchorOffset,sel.focusNode,sel.focusOffset] : [];
  }
  document.addEventListener('pointerdown',e=>{if(e.isTrusted)pointerStart=points();},options);
  document.addEventListener('pointerup',e=>{
    if(!e.isTrusted||!pointerStart)return;
    const before=pointerStart;pointerStart=null;
    if(points().some((part,i)=>part!==before[i]))sync();
  },options);
  document.addEventListener('pointercancel',()=>{pointerStart=null;},options);
  document.addEventListener('selectionchange',()=>{
    const sel=getSelection();
    if(sel?.isCollapsed){dismissed='';hide();}
    else if(chosen.length && JSON.stringify(selectedLinks(sel))!==JSON.stringify(chosen))hide();
  },options);
  document.addEventListener('keyup',e=>{
    if(e.isTrusted && e.shiftKey && /^(?:Arrow(?:Left|Right|Up|Down)|Home|End|PageUp|PageDown)$/.test(e.key))sync();
  },options);
  document.addEventListener('keydown',e=>{if(e.isTrusted&&e.key==='Escape'){dismissed=displayed;hide();}},options);
  window.addEventListener('scroll',hide,{...options,capture:true,passive:true});
  window.addEventListener('resize',hide,options);
  listeners.signal.addEventListener('abort',()=>{host?.remove();},{once:true});
  sync();
  return true;
})();
