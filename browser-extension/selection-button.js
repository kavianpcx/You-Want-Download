/* Selection review is active on Chrome-approved websites. Direct clicks remain opt-in. */
(() => {
  const key = '__ywdSelectionBubble';
  const maxLinks=200;
  // Synchronized with the packaged build/appicon.png (branding smoke test).
  const officialBrandPNG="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";
  let brandBitmap;
  async function paintBrand(canvas){
    try{
      brandBitmap??=createImageBitmap(new Blob([Uint8Array.from(atob(officialBrandPNG),c=>c.charCodeAt(0))],{type:'image/png'}));
      const bitmap=await brandBitmap;
      const ctx=canvas.getContext('2d');if(!ctx)return;
      ctx.imageSmoothingQuality='high';
      ctx.drawImage(bitmap,0,0,canvas.width,canvas.height);
    }catch{ /* The link count and review action remain available. */ }
  }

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
  let host, bar, action, count, status, chosen = [], dismissed = '', displayed = '', pointerStart;
  let pendingReview, scanFrame=0, positionFrame=0, scannedPoints=[], anchors=[], anchorBox, lastView;
  let directStatus, inFlight = false, selectChord = false, selectDeadline = 0, pinned, drag;
  const applyPopup = value => {
    if(!isCurrent())return;
    popupReady = true;
    popupEnabled = value !== false;
    controller.setAttribute(controllerAttr,popupEnabled?'on':'off');
    const queued=pendingGesture;
    pendingGesture=false;
    if (!popupEnabled) { pointerStart = pinned = drag = null; dismissed=''; hide(); resetSurfaces(); }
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
  const retryHint='Open You Want Download, then click the logo to retry.';
  const filePath = /\.(?:7z|apk|avi|avif|bin|bmp|bz2|deb|dmg|doc|docx|epub|exe|flac|gif|gz|heic|ico|iso|jpe?g|m4a|m4v|mkv|mov|mp3|mp4|msi|msix|odp|ods|odt|ogg|pdf|png|ppt|pptx|rar|rpm|srt|tar|tgz|tiff?|vtt|wav|webm|webp|xls|xlsx|xz|zip|zst)$/i;
  const splitArchive=/\.(?:7z|zip|rar)\.\d{3}$/i;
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
  const fileMime=/^(?:audio\/|video\/|image\/|application\/(?:octet-stream|zip|pdf|epub\+zip|gzip|x-(?:7z-compressed|rar-compressed|tar|msdownload)|vnd\.rar)(?:$|\s*;))/i;
  function selectedLinks(selection, geometry=[]) {
    const found=new Map(), ranges=[];
    let remaining=4000, remainingText=maxSelectedText, intersectsAnchor=false;
    const editable='input,textarea,[contenteditable]:not([contenteditable=false])';
    function add(url, explicit=false, anchor=null) {
      if(!candidate(url))return;
      const parsed=new URL(url);
      if(!explicit&&!filePath.test(parsed.pathname)&&!splitArchive.test(parsed.pathname))return;
      parsed.hash=''; // fragments are not sent in an HTTP download request
      if(!found.has(parsed.href)){
        found.set(parsed.href,url);
        if(anchor)geometry.push(anchor);
      }
    }
    for(let i=0;i<Math.min(selection?.rangeCount||0,8);i++){
      const r=selection.getRangeAt(i), common=r.commonAncestorContainer;
      const root=common.nodeType===Node.ELEMENT_NODE?common:common.parentElement;
      if(!root || root.closest(editable))continue;
      let includesEditable=false;
      function accept(anchor) {
        if(!anchor || anchor.closest(editable) || !r.intersectsNode(anchor))return;
        const text=document.createRange();
        text.selectNodeContents(anchor);
        // Positive intersection, not adjacent at a selection endpoint.
        if(r.compareBoundaryPoints(Range.END_TO_START,text)>=0 ||
           r.compareBoundaryPoints(Range.START_TO_END,text)<=0)return;
        intersectsAnchor=true;
        add(anchor.href,anchor.hasAttribute('download')||fileMime.test(anchor.type),anchor);
      }
      accept(root.closest('a[href]'));
      // Skip out-of-range subtrees. Count visited siblings too; a selection
      // whose common root is body must never become an unbounded page scan.
      const walker=document.createTreeWalker(root,NodeFilter.SHOW_ELEMENT|NodeFilter.SHOW_TEXT,{
        acceptNode(node) {
          if(--remaining<0)throw new RangeError('Selection scan budget exceeded');
          return r.intersectsNode(node)?NodeFilter.FILTER_ACCEPT:NodeFilter.FILTER_REJECT;
        }
      });
      try {
        for(let node=root;node;node=walker.nextNode()){
          if(node.nodeType===Node.TEXT_NODE){
            const start=node===r.startContainer?r.startOffset:0;
            const end=node===r.endContainer?r.endOffset:node.length;
            remainingText-=Math.max(0,end-start);
          }else{
            if(node!==root&&node.matches('a[href]'))accept(node);
            if(!includesEditable&&node.matches(editable))includesEditable=true;
          }
          if(found.size>maxLinks)return [...found.values()];
        }
      } catch(err) {
        if(err instanceof RangeError)return [];
        throw err;
      }
      if(!includesEditable)ranges.push(r);
    }
    // Never use URL-shaped text labels to override real anchor destinations.
    // Plain-text URLs are allowed only after the same size and editor checks.
    if(!intersectsAnchor&&remainingText>=0){
      const pieces=ranges.length&&ranges.length===selection.rangeCount
        ?[selection.toString()]:ranges.map(range=>range.toString());
      let textBudget=maxSelectedText;
      for(const piece of pieces){
        textBudget-=piece.length;
        if(textBudget<0)return [];
        for(const token of piece.trim().split(/\s+/u)){
          add(token);
          if(found.size>maxLinks)return [...found.values()];
        }
      }
    }
    return [...found.values()];
  }
  function hide() {
    if(host)host.style.setProperty('display','none','important');
    chosen=[];
    scannedPoints=[];anchors=[];
    anchorBox=lastView=null;
  }
  function updateNotice(message) {
    if(!isCurrent() || !popupEnabled || !chosen.length || !host?.isConnected || host.style.display==='none')return false;
    setToolbarState('error',message);
    position(getSelection());
    return true;
  }
  globalThis.__ywdReviewNotice=updateNotice;
  const svgNS='http://www.w3.org/2000/svg';
  function svg(size,shapes,box='0 0 24 24'){
    const icon=document.createElementNS(svgNS,'svg');
    for(const [key,value] of Object.entries({viewBox:box,width:size,height:size,'aria-hidden':true,focusable:false}))
      icon.setAttribute(key,String(value));
    for(const [kind,attrs] of shapes){
      const part=document.createElementNS(svgNS,kind);
      for(const [key,value] of Object.entries(attrs))part.setAttribute(key,String(value));
      icon.append(part);
    }
    return icon;
  }
  const glyph=(path,size=16)=>svg(size,[['path',{d:path,fill:'none',stroke:'currentColor','stroke-width':1.65,'stroke-linecap':'round','stroke-linejoin':'round'}]]);
  function setToolbarState(value,message=''){
    bar.dataset.state=value;
    bar.setAttribute('aria-busy',String(value==='detecting'||value==='opening'));
    action.disabled=['detecting','opening','limited'].includes(value);
    const number=chosen.length, caption=value==='limited'?'Download selection exceeds 200 links':value==='error'?'Retry download review':value==='opening'?'Opening download review':value==='detecting'?'Checking selected links':`Review ${number} selected download ${number===1?'link':'links'} in You Want Download`;
    action.setAttribute('aria-label',caption);
    action.title=caption;
    count.textContent=value==='limited'?`${maxLinks}+`:String(number);
    status.textContent=message;
    status.hidden=!message;
  }
  function make() {
    resetSurfaces();
    host=document.createElement('span');
    host.setAttribute(surfaceAttr,'selection');
    host.style.cssText='all:initial!important;position:fixed!important;z-index:2147483647!important;display:none!important;color-scheme:dark!important';
    const shadow=host.attachShadow({mode:'closed'});
    const css=`
      .ywd{--surface:#16181e;--accent:#4c7dff;--text:#f4f5f7;--secondary:#a3a9b6;
        box-sizing:border-box;display:grid;grid-template-columns:auto 1px 26px 26px;align-items:center;gap:5px;
        min-height:42px;width:max-content;padding:4px 5px 4px 4px;border:1px solid rgba(255,255,255,.10);
        border-radius:12px;background:var(--surface);color:var(--text);box-shadow:0 3px 12px rgba(0,0,0,.24),0 1px 2px rgba(0,0,0,.2);
        font:500 14px/1.35 "Segoe UI",system-ui,sans-serif;white-space:nowrap;user-select:none}
      button{box-sizing:border-box;display:grid;place-items:center;min-width:0;width:26px;height:30px;color:var(--secondary);
        background:transparent;border:0;border-radius:7px;cursor:pointer;padding:0;font:inherit}
      .action{display:flex;align-items:center;gap:7px;min-width:55px;width:auto;height:32px;padding-inline-end:6px;color:var(--text)}
      .brand{position:relative;display:grid;place-items:center;flex:none;width:32px;height:32px;border-radius:8px;
        color:#fff;background:transparent}
      .count{font-variant-numeric:tabular-nums;min-width:9px;text-align:center;direction:ltr;unicode-bidi:isolate}
      .separator{width:1px;height:17px;background:rgba(255,255,255,.10)}
      .grip{cursor:grab;touch-action:none}
      .grip:active,.grip[data-dragging]{cursor:grabbing}
      button:enabled:hover{background:#242934;color:var(--text)}
      button:enabled:active{background:#2b3345}
      .brand canvas{display:block;width:32px;height:32px}
      button:focus-visible{outline:2px solid var(--accent);outline-offset:-1px}
      button:disabled{cursor:default}
      .activity{display:none;box-sizing:border-box;width:14px;height:14px;border:1.75px solid #b7c9ff;border-top-color:#fff;border-radius:50%}
      [data-state=detecting] .brand canvas,[data-state=opening] .brand canvas{display:none}
      [data-state=detecting] .activity,[data-state=opening] .activity{display:block}
      .status{grid-column:1/-1;width:245px;max-width:100%;margin:1px 4px 3px;padding:4px 0 1px;border-top:1px solid rgba(255,255,255,.1);
        color:#f1c0c5;font:400 12px/1.45 "Segoe UI",system-ui,sans-serif;white-space:normal;overflow-wrap:anywhere}
      .status[hidden]{display:none}
      svg{display:block;flex:none}
      @media(prefers-reduced-motion:no-preference){
        button,.brand{transition:background-color 120ms ease-out,color 120ms ease-out}
        .activity{animation:ywd-wait .8s linear infinite}
      }
      @keyframes ywd-wait{to{transform:rotate(1turn)}}
    `;
    bar=document.createElement('div');bar.className='ywd';bar.setAttribute('role','group');bar.setAttribute('aria-label','You Want Download');
    action=document.createElement('button');action.type='button';action.className='action';
    const brand=document.createElement('span');brand.className='brand';brand.setAttribute('aria-hidden','true');
    // Decode the official packaged PNG from trusted local bytes, not a request
    // inside the host page. This preserves artwork even on restrictive img-src.
    const mark=document.createElement('canvas');mark.width=128;mark.height=128;
    brand.append(mark);
    void paintBrand(mark);
    const activity=document.createElement('span');activity.className='activity';brand.append(activity);
    count=document.createElement('span');count.className='count';count.setAttribute('aria-hidden','true');
    action.append(brand,count);
    const separator=document.createElement('span');separator.className='separator';separator.setAttribute('aria-hidden','true');
    const dismiss=document.createElement('button');dismiss.className='dismiss';dismiss.type='button';
    dismiss.append(glyph('M6 6l12 12M18 6 6 18'));
    dismiss.setAttribute('aria-label','Dismiss download review');dismiss.title='Dismiss for this selection';
    const sheet=new CSSStyleSheet();sheet.replaceSync(css);shadow.adoptedStyleSheets=[sheet];
    status=document.createElement('p');status.className='status';status.setAttribute('role','status');status.hidden=true;
    const grip=document.createElement('button');grip.className='grip';grip.type='button';
    grip.append(svg(16,[8,16].flatMap(cx=>[5,12,19].map(cy=>['circle',{cx,cy,r:1.6,fill:'currentColor'}]))));
    grip.title='Drag to move, or use arrow keys';grip.setAttribute('aria-label','Move download toolbar with arrow keys');
    bar.append(action,separator,dismiss,grip,status);shadow.append(bar);document.documentElement.append(host);
    // Keep webpage selection during toolbar actions; do not capture gestures
    // elsewhere. Keyboard Tab/focus remains available inside the toolbar.
    bar.addEventListener('pointerdown',e=>{e.stopPropagation();e.preventDefault();});
    grip.addEventListener('pointerdown',e=>{
      if(!e.isTrusted || e.button!==0 || !e.isPrimary || !chosen.length)return;
      const box=host.getBoundingClientRect();
      drag={id:e.pointerId,x:e.clientX-box.x,y:e.clientY-box.y};
      grip.setPointerCapture(e.pointerId);grip.setAttribute('data-dragging','');
    });
    grip.addEventListener('pointermove',e=>{
      if(!e.isTrusted || drag?.id!==e.pointerId)return;
      e.stopPropagation();
      pinned={x:e.clientX-drag.x,y:e.clientY-drag.y};
      reposition();
    });
    const stopDrag=e=>{if(drag?.id===e.pointerId){e.stopPropagation();drag=null;grip.removeAttribute('data-dragging');}};
    for(const type of ['pointerup','pointercancel','lostpointercapture'])grip.addEventListener(type,stopDrag);
    grip.addEventListener('click',e=>{e.preventDefault();e.stopPropagation();});
    grip.addEventListener('keydown',e=>{
      const delta={ArrowLeft:[-12,0],ArrowRight:[12,0],ArrowUp:[0,-12],ArrowDown:[0,12]}[e.key];
      if(!delta||!e.isTrusted)return;
      e.preventDefault();e.stopPropagation();
      const box=host.getBoundingClientRect();
      pinned={x:box.x+delta[0],y:box.y+delta[1]};
      position(getSelection());
    });
    dismiss.addEventListener('click',e=>{e.stopPropagation();if(e.isTrusted){dismissed=displayed;hide();}});
    action.addEventListener('click',async e=>{
      e.stopPropagation();
      if(!e.isTrusted || !isCurrent() || !popupEnabled || pendingReview || drag || !chosen.length || chosen.length>maxLinks)return;
      const selection=getSelection();
      if(!selection || selection.isCollapsed || JSON.stringify(selectedLinks(selection))!==JSON.stringify(chosen)){
        hide();
        return;
      }
      const links=chosen.slice(), signature=displayed;
      const request={signature};pendingReview=request;
      setToolbarState('opening');
      let response;
      try {
        response=await chrome.runtime.sendMessage({type:'ywd-inline-review',links});
      } catch(err) {
        if(/extension context invalidated/i.test(err?.message||'')){listeners.abort();return;}
      } finally {
        if(pendingReview===request)pendingReview=null;
      }
      if(!isCurrent() || !popupEnabled || displayed!==signature || !chosen.length || displayed===dismissed)return;
      if(response?.ok || response?.reason==='disabled') {dismissed=signature;hide();return;}
      updateNotice(response?.reason==='rejected'
        ? 'Links were not accepted. Select fewer links, or paste them into You Want Download.'
        : 'Desktop review unavailable. '+retryHint);
    });
  }
  function position(sel) {
    if(!sel || sel.isCollapsed || !sel.rangeCount || !host)return;
    const viewport=window.visualViewport, edge=5;
    const left=(viewport?.offsetLeft||0)+edge, top=(viewport?.offsetTop||0)+edge;
    const right=left+Math.min(viewport?.width||innerWidth,document.documentElement.clientWidth||innerWidth)-2*edge;
    const bottom=top+Math.min(viewport?.height||innerHeight,document.documentElement.clientHeight||innerHeight)-2*edge;
    if(right-left<128||bottom-top<42){host.style.setProperty('display','none','important');return;}
    const direction=(sel.focusNode?.nodeType===Node.ELEMENT_NODE?sel.focusNode:sel.focusNode?.parentElement)?.closest('[dir]')?.getAttribute('dir');
    bar.dir=direction==='rtl'||(!direction&&getComputedStyle(document.documentElement).direction==='rtl')?'rtl':'ltr';
    const view=[left,top,right,bottom,scrollX,scrollY];
    const moved=!lastView||view.some((value,index)=>value!==lastView[index]);
    if(!pinned&&(moved||!anchorBox)){
      const caret=document.createRange();
      caret.setStart(sel.focusNode,sel.focusOffset);caret.collapse(true);
      const inView=box=>box.height&&box.bottom>=top-edge&&box.top<=bottom+edge&&box.right>=left-edge&&box.left<=right+edge;
      let rect=caret.getBoundingClientRect();
      if(!inView(rect)){
        // Only matched anchors or endpoints are queried. Do not materialize
        // every client rectangle of a huge or offscreen selected Range.
        rect=null;
        for(let i=anchors.length-1;i>=0;i--){
          const box=anchors[i].getBoundingClientRect();
          if(inView(box)){rect=box;break;}
        }
        if(!rect&&sel.anchorNode){
          caret.setStart(sel.anchorNode,sel.anchorOffset);caret.collapse(true);
          const box=caret.getBoundingClientRect();
          if(inView(box))rect=box;
        }
      }
      anchorBox=rect;lastView=view;
    }
    if(!pinned&&!anchorBox){host.style.setProperty('display','none','important');return;}
    bar.style.maxWidth=Math.min(status.hidden?155:268,right-left)+'px';
    host.style.setProperty('display','block','important');
    const width=bar.offsetWidth,height=bar.offsetHeight;
    if(height>bottom-top){host.style.setProperty('display','none','important');return;}
    const rect=anchorBox;
    const defaultLeft=rect?(bar.dir==='rtl'?rect.right-width:rect.left):left;
    const defaultTop=rect?(rect.bottom+5+height<=bottom?rect.bottom+5:rect.top-height-5):top;
    const x=Math.max(left,Math.min(right-width,pinned?.x??defaultLeft)),y=Math.max(top,Math.min(bottom-height,pinned?.y??defaultTop));
    if(pinned)pinned={x,y};
    host.style.setProperty('left',x+'px','important');
    host.style.setProperty('top',y+'px','important');
  }
  function sync() {
    if(!isCurrent())return;
    if(!popupReady){pendingGesture=true;return;}
    if(!popupEnabled)return;
    const sel=getSelection();
    if(!sel || sel.isCollapsed || !sel.rangeCount){dismissed='';hide();return;}
    const matchedAnchors=[];
    const links=selectedLinks(sel,matchedAnchors);
    if(!links.length){hide();return;}
    const signature=JSON.stringify(links);
    if(signature!==displayed)pinned=null;
    displayed=signature;
    if(dismissed===displayed){hide();return;}
    if(!host?.isConnected)make();
    if(directStatus?.isConnected)directStatus.remove();
    chosen=links;anchors=matchedAnchors;
    scannedPoints=points();anchorBox=lastView=null;
    const tooMany=links.length>maxLinks;
    setToolbarState(tooMany?'limited':pendingReview?.signature===signature?'opening':'ready',
      tooMany?'Select at most 200 links. Nothing was sent.':'');
    position(sel);
  }
  function scheduleScan(){
    if(scanFrame||!isCurrent()||(!popupEnabled&&popupReady))return;
    if(chosen.length&&!pendingReview)setToolbarState('detecting');
    scanFrame=requestAnimationFrame(()=>{scanFrame=0;sync();});
  }
  function reposition() {
    if(positionFrame||!isCurrent()||!chosen.length)return;
    positionFrame=requestAnimationFrame(()=>{
      positionFrame=0;
      // Scrolling nested scrollers can change the caret without moving the page.
      if(!drag)lastView=null;
      position(getSelection());
    });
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
    const close=document.createElement('button');close.type='button';close.append(glyph('M6 6l12 12M18 6 6 18'));close.setAttribute('aria-label','Dismiss');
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
    if(points().some((part,i)=>part!==before[i]))scheduleScan();
  },options);
  document.addEventListener('pointercancel',()=>{pointerStart=null;},options);
  document.addEventListener('selectionchange',()=>{
    const sel=getSelection();
    if(sel?.isCollapsed){dismissed='';pinned=null;hide();}
    else {
      if(chosen.length && points().some((part,i)=>part!==scannedPoints[i]) && !pointerStart)hide();
      syncKeyboardSelection();
    }
  },options);
  function syncKeyboardSelection(){
    if(!selectDeadline || performance.now()>selectDeadline || getSelection()?.isCollapsed)return;
    selectDeadline=0;
    scheduleScan();
  }
  document.addEventListener('keyup',e=>{
    if(!e.isTrusted)return;
    const selectAll=e.key.toLowerCase()==='a' && (selectChord || e.ctrlKey || e.metaKey);
    if(e.key.toLowerCase()==='a')selectChord=false;
    if(selectAll || e.shiftKey && /^(?:Arrow(?:Left|Right|Up|Down)|Home|End|PageUp|PageDown)$/.test(e.key))scheduleScan();
  },options);
  document.addEventListener('keydown',e=>{
    if(!e.isTrusted)return;
    if((e.ctrlKey || e.metaKey) && !e.altKey && e.key.toLowerCase()==='a'){
      selectChord=true;
      selectDeadline=performance.now()+500;
      requestAnimationFrame(syncKeyboardSelection);
    }
    if(e.key==='Escape'){selectChord=false;selectDeadline=0;pendingGesture=false;dismissed=displayed;cancelAnimationFrame(scanFrame);scanFrame=0;hide();directStatus?.remove();}
  },options);
  window.addEventListener('blur',()=>{selectChord=false;},options);
  window.addEventListener('scroll',reposition,{...options,capture:true,passive:true});
  window.addEventListener('resize',reposition,options);
  window.visualViewport?.addEventListener('scroll',reposition,{...options,passive:true});
  window.visualViewport?.addEventListener('resize',reposition,options);
  window.addEventListener('pagehide',e=>{if(!e.persisted)listeners.abort();},options);
  listeners.signal.addEventListener('abort',()=>{
    cancelAnimationFrame(scanFrame);cancelAnimationFrame(positionFrame);
    host?.remove();directStatus?.remove();controller.remove();
    if(globalThis.__ywdReviewNotice===updateNotice)delete globalThis.__ywdReviewNotice;
    if(globalThis[key]===listeners)delete globalThis[key];
  },{once:true});
  return true;
})();
