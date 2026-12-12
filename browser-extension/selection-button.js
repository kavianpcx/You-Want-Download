/* Selection review is active on Chrome-approved websites. Direct clicks remain opt-in. */
(() => {
  const key = '__ywdSelectionBubble';
  const maxLinks=200;
  const maxSelectedText=524288;
  if (globalThis[key]) return true; // reinjection after same-origin navigation is idempotent
  if (!document.documentElement || !/^https?:$/.test(location.protocol)) return false;
  const listeners = new AbortController();
  const options = {signal:listeners.signal};
  globalThis[key] = listeners;
  const bubbleKey = 'ywd-selection-popup';
  // The DOM outlives an extension Reload. A narrowly named marker lets the
  // new script remove old copies without touching unrelated page controls.
  const surfaceAttr='data-ywd-browser-review-bbgoclldighafaailfbnaobahnoagabm';
  const resetSurfaces=(except=null)=>{
    for(const node of document.querySelectorAll('span['+surfaceAttr+']')){
      if(node!==except)node.remove();
    }
  };
  resetSurfaces();
  const controllerAttr=surfaceAttr+'-controller';
  for(const node of document.querySelectorAll('span['+controllerAttr+']'))node.remove();
  const controller=document.createElement('span');
  controller.hidden=true;
  controller.setAttribute(controllerAttr,'');
  document.documentElement.append(controller);
  const isCurrent=()=>{
    if(!controller.isConnected && !listeners.signal.aborted)listeners.abort();
    return !listeners.signal.aborted;
  };
  let popupReady = !chrome.storage?.local, popupEnabled = popupReady, pendingGesture = false;
  let host, bar, action, status, chosen = [], dismissed = '', displayed = '', pointerStart;
  let directStatus, inFlight = false, selectChord = false, selectDeadline = 0, pinned, drag;
  const applyPopup = value => {
    if(!isCurrent())return;
    popupReady = true;
    popupEnabled = value !== false;
    controller.setAttribute(controllerAttr,popupEnabled?'on':'off');
    const queued=pendingGesture;
    pendingGesture=false;
    if (!popupEnabled) { pointerStart = pinned = drag = null; hide(); resetSurfaces(); }
    else if(queued)sync();
  };
  if (chrome.storage?.local && chrome.storage?.onChanged) {
    let changed = false;
    const onChanged = (changes, area) => {
      if (area === 'local' && changes[bubbleKey]) {
        changed = true;
        applyPopup(changes[bubbleKey].newValue);
      }
    };
    chrome.storage.onChanged.addListener(onChanged);
    chrome.storage.local.get(bubbleKey).then(values => {
      if (!changed && !listeners.signal.aborted) applyPopup(values[bubbleKey]);
    }).catch(() => {});
    listeners.signal.addEventListener('abort', () => {
      try { chrome.storage.onChanged.removeListener(onChanged); } catch { /* Reload may invalidate the old context. */ }
    }, {once:true});
  } else controller.setAttribute(controllerAttr,popupEnabled?'on':'off');
  const retryHint='Open You Want Download and try again. If needed, check Browser integration in Settings.';
  const filePath = /\.(?:7z|apk|avi|avif|bin|bmp|bz2|deb|dmg|doc|docx|epub|exe|flac|gif|gz|heic|ico|iso|jpe?g|m4a|m4v|mkv|mov|mp3|mp4|msi|msix|odp|ods|odt|ogg|pdf|png|ppt|pptx|rar|rpm|srt|tar|tgz|tiff?|vtt|wav|webm|webp|xls|xlsx|xz|zip|zst)$/i;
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
    const ranges=[];
    const editable='input,textarea,[contenteditable]:not([contenteditable=false])';
    for (let i=0; i<Math.min(selection.rangeCount,8); i++) {
      const r=selection.getRangeAt(i), common=r.commonAncestorContainer;
      const root=common.nodeType===Node.ELEMENT_NODE?common:common.parentElement;
      if (!root || root.closest(editable)) continue;
      let includesEditable=false;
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
        if(!includesEditable && node.matches(editable) && r.intersectsNode(node))includesEditable=true;
        if(found.size>maxLinks)return [...found];
      }
      if(remaining<=0)return [];
      if(!includesEditable)ranges.push(r);
    }
    // If there are real links, their destinations are authoritative. Do not
    // also forward misleading URL-shaped labels displayed by a webpage.
    if (!found.size) {
      let remainingText=maxSelectedText;
      const canonical=new Set();
      // Selection text preserves rendered separators between blocks. The raw
      // Range concatenates a heading with the first URL after a line break.
      // Only use the whole Selection if every range passed the editor checks.
      const pieces=ranges.length && ranges.length===selection.rangeCount
        ? [selection.toString()] : ranges.map(range=>range.toString());
      for (const text of pieces) {
        remainingText-=text.length;
        if (remainingText<0) return [];
        for (const token of text.trim().split(/\s+/u)) {
          if (!candidate(token)) continue;
          const normalized=new URL(token).href;
          if (normalized.length>2048 || canonical.has(normalized)) continue;
          canonical.add(normalized);
          found.add(token);
          if(found.size>maxLinks)return [...found];
        }
      }
    }
    return [...found];
  }
  function hide() {
    if(host)host.style.setProperty('display','none','important');
    chosen=[];
  }
  function updateNotice(text) {
    if(!isCurrent() || !popupEnabled || !chosen.length || !host?.isConnected || host.style.display==='none')return false;
    resetSurfaces(host);
    status.textContent=text;
    status.hidden=false;
    bar.classList.add('has-error');
    position(getSelection());
    return true;
  }
  globalThis.__ywdReviewNotice=updateNotice;
  function make() {
    resetSurfaces();
    host=document.createElement('span');
    host.setAttribute(surfaceAttr,'selection');
    host.style.cssText='all:initial!important;position:fixed!important;z-index:2147483647!important;display:none!important';
    const shadow=host.attachShadow({mode:'closed'});
    const css=`
      .ywd{box-sizing:border-box;display:flex;align-items:center;gap:1px;padding:2px;box-shadow:0 2px 6px #0e162a70;border-radius:7px;background:#1a2537;color:#fff;white-space:nowrap;font:12px system-ui,sans-serif}
      button{box-sizing:border-box;display:grid;place-items:center;width:26px;height:26px;color:inherit;background:transparent;border:0;border-radius:6px;cursor:pointer;padding:0}
      button:first-child{flex:none}
      .dismiss{flex:none;width:24px;height:24px;background:transparent;font:18px/1 system-ui,sans-serif}
      .grip{flex:none;width:10px;height:24px;cursor:grab;touch-action:none;border-radius:3px;background:radial-gradient(circle,#9eb3ce 1px,transparent 1.4px) center/4px 4px;box-shadow:inset 0 0 0 1px #526783}
      .grip:active{cursor:grabbing}
      .ywd.has-error{padding:4px;flex-wrap:wrap;background:#1a2537;border-radius:6px;box-shadow:0 3px 12px #0e162a70}
      .status{width:100%;margin:1px 3px;white-space:normal;overflow-wrap:anywhere;line-height:1.4}
      button:hover{background:#467cc9}button:focus-visible{outline:2px solid #a6d9ff;outline-offset:-2px}
      svg{flex:none;filter:drop-shadow(0 1px 2px #12244290)}
      @media(prefers-reduced-motion:no-preference){button{transition:background-color 120ms ease-out}}
    `;
    bar=document.createElement('div');bar.className='ywd';bar.setAttribute('role','group');bar.setAttribute('aria-label','You Want Download');
    action=document.createElement('button');action.type='button';
    const svgNS='http://www.w3.org/2000/svg';
    const icon=document.createElementNS(svgNS,'svg');
    icon.setAttribute('viewBox','0 0 512 512');icon.setAttribute('width','24');icon.setAttribute('height','24');icon.setAttribute('aria-hidden','true');
    // Inline outline of build/appicon.png. No network request or page CSP exception needed.
    for(const [tag,attrs] of [
      ['rect',{x:25,y:25,width:462,height:462,rx:124,fill:'#488cdf'}],
      ['rect',{x:52,y:51,width:408,height:409,rx:100,fill:'none',stroke:'#76acec','stroke-width':5}],
      ['path',{d:'M235 132h44v146l63-63 28 29-99 98q-15 13-30 0l-98-98 28-29 64 64zM128 362h36v22h185v-22h36v38q0 20-20 20H148q-20 0-20-20z',fill:'#fff'}]
    ]){const node=document.createElementNS(svgNS,tag);for(const [k,v] of Object.entries(attrs))node.setAttribute(k,String(v));icon.append(node);}
    action.append(icon);
    const dismiss=document.createElement('button');dismiss.className='dismiss';dismiss.type='button';dismiss.textContent='×';dismiss.setAttribute('aria-label','Dismiss download review');dismiss.title='Dismiss';
    const sheet=new CSSStyleSheet();
    sheet.replaceSync(css);
    shadow.adoptedStyleSheets=[sheet];
    status=document.createElement('p');status.className='status';status.setAttribute('role','status');status.hidden=true;
    const grip=document.createElement('span');grip.className='grip';grip.title='Drag popup';grip.setAttribute('aria-hidden','true');
    bar.append(action,dismiss,grip,status);shadow.append(bar);document.documentElement.append(host);
    bar.addEventListener('pointerdown',e=>{ e.stopPropagation(); e.preventDefault(); });
    grip.addEventListener('pointerdown',e=>{
      if(!e.isTrusted || e.button!==0 || !e.isPrimary || !chosen.length)return;
      const box=host.getBoundingClientRect();
      drag={id:e.pointerId,x:e.clientX-box.x,y:e.clientY-box.y};
      grip.setPointerCapture(e.pointerId);
    });
    grip.addEventListener('pointermove',e=>{
      if(!e.isTrusted || drag?.id!==e.pointerId)return;
      e.stopPropagation();
      pinned={x:e.clientX-drag.x,y:e.clientY-drag.y};
      position(getSelection());
    });
    const stopDrag=e=>{if(drag?.id===e.pointerId){e.stopPropagation();drag=null;}};
    grip.addEventListener('pointerup',stopDrag);
    grip.addEventListener('pointercancel',stopDrag);
    grip.addEventListener('lostpointercapture',stopDrag);
    grip.addEventListener('click',e=>{e.preventDefault();e.stopPropagation();});
    dismiss.addEventListener('click',e=>{e.stopPropagation();if(e.isTrusted){dismissed=displayed;hide();}});
    action.addEventListener('click',async e=>{
      e.stopPropagation();
      if(!e.isTrusted || !isCurrent() || !popupEnabled || !chosen.length || chosen.length>maxLinks)return;
      const selection=getSelection();
      if(!selection || selection.isCollapsed || JSON.stringify(selectedLinks(selection))!==JSON.stringify(chosen)){
        hide();
        return;
      }
      const links=chosen.slice();
      dismissed=displayed;hide();
      let response;
      try {
        response=await chrome.runtime.sendMessage({type:'ywd-inline-review',links});
      } catch(err) {
        if(/extension context invalidated/i.test(err?.message||'')){listeners.abort();return;}
      }
      if (response?.ok || response?.reason==='disabled') return;
      // Keep a visible recoverable failure; only retry on another real click.
      if (!isCurrent() || !popupEnabled || JSON.stringify(selectedLinks(getSelection() || {rangeCount:0})) !== JSON.stringify(links)) return;
      chosen=links;
      action.setAttribute('aria-label','Retry review in You Want Download');
      action.title='Retry desktop handoff';
      // Reuse the same box for failure, never a second setup overlay.
      host.style.setProperty('display','block','important');
      updateNotice(response?.reason==='rejected'
        ? 'The desktop helper could not accept these links. Try a smaller selection or paste the links into the app.'
        : 'Desktop review unavailable. '+retryHint);
    });
  }
  function position(sel) {
    if (!sel || sel.isCollapsed || !sel.rangeCount) { hide(); return; }
    const viewport = window.visualViewport;
    const edge = 4;
    const left = (viewport?.offsetLeft || 0) + edge, top = (viewport?.offsetTop || 0) + edge;
    const right = left + Math.min(viewport?.width || innerWidth, document.documentElement.clientWidth || innerWidth) - 2*edge;
    const bottom = top + Math.min(viewport?.height || innerHeight, document.documentElement.clientHeight || innerHeight) - 2*edge;
    // Prefer the selection endpoint instead of the bounding rectangle of
    // multiple lines (which can put the control far from the pointer).
    const caret = document.createRange();
    caret.setStart(sel.focusNode, sel.focusOffset);
    caret.collapse(true);
    let rect = caret.getBoundingClientRect();
    if (!rect.height) {
      const selection = sel.getRangeAt(sel.rangeCount-1);
      const fragments = selection.getClientRects();
      rect = fragments[fragments.length-1] || selection.getBoundingClientRect();
    }
    const inView=box=>box.height && box.bottom>=top-edge && box.top<=bottom+edge &&
      box.right>=left-edge && box.left<=right+edge;
    if (!pinned && !inView(rect)) {
      // Select-all or a scrolled selection can end beyond the viewport.
      // Anchor to the last visible fragment in that case, not an offscreen point.
      const fragments=sel.getRangeAt(sel.rangeCount-1).getClientRects();
      rect=null;
      for(let i=fragments.length-1;i>=0;i--){
        if(inView(fragments[i])){rect=fragments[i];break;}
      }
      if(!rect){hide();return;}
    }
    if (right-left<66 || bottom-top<30) { hide(); return; }
    bar.style.maxWidth=Math.min(bar.classList.contains('has-error')?280:100,right-left)+'px';
    host.style.setProperty('display','block','important');
    const width=bar.offsetWidth,height=bar.offsetHeight;
    const desiredTop=rect.bottom+5+height <= bottom ? rect.bottom+5 : rect.top-height-5;
    host.style.setProperty('left',Math.max(left,Math.min(right-width,pinned?.x??rect.left))+'px','important');
    host.style.setProperty('top',Math.max(top,Math.min(bottom-height,pinned?.y??desiredTop))+'px','important');
  }
  function sync() {
    if(!isCurrent())return;
    if(!popupReady){pendingGesture=true;return;}
    if(!popupEnabled)return;
    const sel=getSelection();
    if(!sel || sel.isCollapsed || !sel.rangeCount){dismissed='';hide();return;}
    const links=selectedLinks(sel);
    if(!links.length){hide();return;}
    const signature=JSON.stringify(links);
    if(signature!==displayed)pinned=null;
    displayed=signature;
    if(dismissed===displayed){hide();return;}
    if(!host?.isConnected)make();
    resetSurfaces(host);
    chosen=links;
    const tooMany=links.length>maxLinks;
    status.hidden=!tooMany;status.textContent=tooMany?'Select at most 200 links. Nothing was sent.':'';bar.classList.toggle('has-error',tooMany);
    action.disabled=tooMany;
    action.setAttribute('aria-label',`Review ${links.length === 1 ? 'link' : links.length+' links'} in You Want Download`);
    action.title='Review selected links in You Want Download';
    position(sel);
  }
  function reposition() {
    if(isCurrent() && chosen.length)position(getSelection());
  }
  function browserFallback(link, url, download) {
    if(!isCurrent() || !popupEnabled || chosen.length)return;
    const rect=link.getBoundingClientRect();
    resetSurfaces(host);
    const box=document.createElement('span');
    box.setAttribute(surfaceAttr,'direct');
    box.style.cssText='all:initial!important;position:fixed!important;z-index:2147483647!important';
    const shadow=box.attachShadow({mode:'closed'});
    const sheet=new CSSStyleSheet();
    sheet.replaceSync('div{display:flex;align-items:center;gap:7px;padding:6px 8px;background:#1a2537;color:#fff;border:1px solid #536e9a;border-radius:6px;font:12px system-ui,sans-serif;max-width:calc(100vw - 30px);box-shadow:0 3px 12px #0e162a70} a{color:#c3e1ff;white-space:nowrap}button{font:inherit;color:#fff;background:none;border:0;font-size:15px;cursor:pointer}');
    shadow.adoptedStyleSheets=[sheet];
    const panel=document.createElement('div');panel.setAttribute('role','group');panel.setAttribute('aria-label','Download handoff unavailable');
    const text=document.createElement('span');text.textContent='Desktop unavailable.';
    const open=document.createElement('a');open.href=url;open.rel='noreferrer';open.textContent='Open in browser';
    if(download!==null)open.setAttribute('download',download);
    const close=document.createElement('button');close.type='button';close.textContent='×';close.setAttribute('aria-label','Dismiss');
    panel.append(text,open,close);shadow.append(panel);document.documentElement.append(box);directStatus=box;
    box.style.setProperty('left',Math.max(6,Math.min(innerWidth-panel.offsetWidth-6,rect.left))+'px','important');
    box.style.setProperty('top',Math.max(6,Math.min(innerHeight-panel.offsetHeight-6,rect.bottom+5))+'px','important');
    close.addEventListener('click',e=>{if(e.isTrusted)box.remove()});
    // A real click on the link now performs the browser's normal action.
    open.addEventListener('click',e=>{if(!e.isTrusted)e.preventDefault();});
  }
  window.addEventListener('click',async e=>{
    if(!isCurrent() || !popupEnabled || globalThis.__ywdDirectClicks!==true || !e.isTrusted || e.defaultPrevented || !e.cancelable || e.button!==0 ||
        e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    const anchor=e.composedPath().find(node=>node instanceof HTMLAnchorElement);
    if(!anchor || anchor.getRootNode()!==document || !anchor.hasAttribute('href') ||
        anchor.onclick || anchor.hasAttribute('onclick') || anchor.hasAttribute('ping') ||
        anchor.closest('[contenteditable]:not([contenteditable=false])') ||
        (anchor.getAttribute('role') && anchor.getAttribute('role')!=='link'))return;
    const target=(anchor.getAttribute('target')||document.querySelector('base[target]')?.target||'').trim().toLowerCase();
    if(target && target!=='_self')return;
    const url=anchor.href;
    if(!candidate(url))return;
    const parsed=new URL(url);
    const current=new URL(location.href);
    if(parsed.origin===current.origin && parsed.pathname===current.pathname && parsed.search===current.search)return;
    const download=anchor.getAttribute('download');
    if(download===null && !filePath.test(parsed.pathname))return;
    const sel=getSelection();
    if(sel&&!sel.isCollapsed&&sel.toString().trim())return;
    if(inFlight)return; // preserve the browser action when another handoff is pending
    e.preventDefault();
    directStatus?.remove();
    inFlight=true;
    try{
      const response=await chrome.runtime.sendMessage({type:'ywd-inline-click',links:[url],download:download!==null});
      if(!response?.ok)browserFallback(anchor,url,download);
    }catch(err){
      if(/extension context invalidated/i.test(err?.message||''))listeners.abort();
      else browserFallback(anchor,url,download);
    }
    finally{inFlight=false;}
  },options);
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
    if(sel?.isCollapsed){dismissed='';pinned=null;hide();}
    else {
      if(chosen.length && JSON.stringify(selectedLinks(sel))!==JSON.stringify(chosen))hide();
      syncKeyboardSelection();
    }
  },options);
  function syncKeyboardSelection(){
    if(!selectDeadline || performance.now()>selectDeadline || getSelection()?.isCollapsed)return;
    selectDeadline=0;
    sync();
  }
  document.addEventListener('keyup',e=>{
    if(!e.isTrusted)return;
    const selectAll=e.key.toLowerCase()==='a' && (selectChord || e.ctrlKey || e.metaKey);
    if(e.key.toLowerCase()==='a')selectChord=false;
    if(selectAll || e.shiftKey && /^(?:Arrow(?:Left|Right|Up|Down)|Home|End|PageUp|PageDown)$/.test(e.key))sync();
  },options);
  document.addEventListener('keydown',e=>{
    if(!e.isTrusted)return;
    if((e.ctrlKey || e.metaKey) && !e.altKey && e.key.toLowerCase()==='a'){
      selectChord=true;
      selectDeadline=performance.now()+500;
      requestAnimationFrame(syncKeyboardSelection);
    }
    if(e.key==='Escape'){selectChord=false;selectDeadline=0;pendingGesture=false;dismissed=displayed;hide();directStatus?.remove();}
  },options);
  window.addEventListener('blur',()=>{selectChord=false;},options);
  window.addEventListener('scroll',reposition,{...options,capture:true,passive:true});
  window.addEventListener('resize',reposition,options);
  window.visualViewport?.addEventListener('scroll',reposition,{...options,passive:true});
  window.visualViewport?.addEventListener('resize',reposition,options);
  listeners.signal.addEventListener('abort',()=>{
    host?.remove();directStatus?.remove();controller.remove();
    if(globalThis.__ywdReviewNotice===updateNotice)delete globalThis.__ywdReviewNotice;
    if(globalThis[key]===listeners)delete globalThis[key];
  },{once:true});
  return true;
})();
