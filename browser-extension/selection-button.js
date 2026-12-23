/* Selection review is active on Chrome-approved websites. Direct clicks remain opt-in. */
(() => {
  const key = '__ywdSelectionBubble';
  const maxLinks=200;
  // Approved Concept B flat 128px mark; keep inline to make no page requests.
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
  const captureKey = 'ywd-capture-mode';
  let captureMode=chrome.storage?.local?null:'ask';
  const modeOf=value=>['ask','automatic','browser'].includes(value)?value:'ask';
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
  let host, bar, action, count, countCaption, status, chosen = [], dismissed = '', displayed = '', pointerStart;
  let pendingReview, scanFrame=0, positionFrame=0, scannedPoints=[], anchors=[], anchorBox, lastView;
  let directStatus, inFlight, selectChord = false, selectDeadline = 0, pinned, drag;
  // Only short-lived per-document suppression, not permanent URL deduplication.
  const recentDirect = new Map(), pendingCaptures=new Map(), repeatMs=1600, unconfirmedMs=30000;
  function directRequestId() {
    // randomUUID is restricted to secure contexts; opted-in HTTP tabs still
    // have cryptographically secure getRandomValues.
    const bytes=crypto.getRandomValues(new Uint8Array(16));
    bytes[6]=(bytes[6]&15)|64;
    bytes[8]=(bytes[8]&63)|128;
    const hex=Array.from(bytes,n=>n.toString(16).padStart(2,'0')).join('');
    return [hex.slice(0,8),hex.slice(8,12),hex.slice(12,16),hex.slice(16,20),hex.slice(20)].join('-');
  }
  function rememberDirect(url, duration){
    const now=performance.now();
    for(const [key,until] of recentDirect)if(until<=now)recentDirect.delete(key);
    if(recentDirect.size>=16)recentDirect.delete(recentDirect.keys().next().value);
    recentDirect.set(url,now+duration);
  }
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
      if(area==='local'&&changes[captureKey])captureMode=modeOf(changes[captureKey].newValue);
      if (area === 'local' && changes[bubbleKey]) {
        changed = true;
        applyPopup(changes[bubbleKey].newValue);
      }
    };
    chrome.storage.onChanged.addListener(onChanged);
    chrome.storage.local.get([captureKey,bubbleKey]).then(values=>{if(captureMode===null)captureMode=values[captureKey]===undefined&&values[bubbleKey]===false?'browser':modeOf(values[captureKey]);}).catch(()=>{captureMode='browser'});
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
  // Ogg video is supported by desktop intake, including Commons File description
  // pages ending in .ogv. Admit it only to user-selected review; never widen
  // the direct-click capture gate or guess that the URL is a payload.
  const selectedReviewMediaPath=/\.ogv$/i;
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
      if(!explicit&&!filePath.test(parsed.pathname)&&!splitArchive.test(parsed.pathname)&&!selectedReviewMediaPath.test(parsed.pathname))return;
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
    countCaption.textContent=number===1?'link':'links';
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
      .ywd{--surface:#111720;--accent:#528bff;--text:#edf2f8;--secondary:#a5b3c5;
        box-sizing:border-box;display:grid;grid-template-columns:auto 1px 26px 26px;align-items:center;gap:5px;
        min-height:42px;width:max-content;padding:4px 5px 4px 4px;border:1px solid rgba(255,255,255,.10);
        border-radius:21px;background:var(--surface);color:var(--text);box-shadow:0 3px 12px rgba(0,0,0,.24),0 1px 2px rgba(0,0,0,.2);
        font:500 14px/1.35 "Segoe UI",system-ui,sans-serif;white-space:nowrap;user-select:none}
      button{box-sizing:border-box;display:grid;place-items:center;min-width:0;width:26px;height:30px;color:var(--secondary);
        background:transparent;border:0;border-radius:7px;cursor:pointer;padding:0;font:inherit}
      .action{display:flex;align-items:center;gap:6px;min-width:55px;width:auto;height:32px;padding-inline-end:4px;color:var(--text)}
      .brand{position:relative;display:grid;place-items:center;flex:none;width:32px;height:32px;border-radius:8px;
        color:#fff;background:transparent}
      .selection-summary{display:grid;justify-items:center;line-height:1.04;width:32px;min-width:32px;max-height:28px;overflow:hidden}
      .selection-caption{font:400 10px/1.2 "Segoe UI",system-ui,sans-serif;color:var(--secondary)}
      .count{font-variant-numeric:tabular-nums;font-weight:600;min-width:9px;text-align:center;direction:ltr;unicode-bidi:isolate}
      .separator{width:1px;height:17px;background:rgba(255,255,255,.10)}
      .grip{cursor:grab;touch-action:none}
      .grip:active,.grip[data-dragging]{cursor:grabbing}
      button:enabled:hover{background:#233044;color:var(--text)}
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
      .ywd:has(.status:not([hidden])){border-radius:12px}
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
    // Decode the approved flat PNG from trusted local bytes, not a request
    // inside the host page. This preserves artwork even on restrictive img-src.
    const mark=document.createElement('canvas');mark.width=128;mark.height=128;
    brand.append(mark);
    void paintBrand(mark);
    const activity=document.createElement('span');activity.className='activity';brand.append(activity);
    count=document.createElement('span');count.className='count';count.setAttribute('aria-hidden','true');
    const summary=document.createElement('span');summary.className='selection-summary';summary.setAttribute('aria-hidden','true');
    countCaption=document.createElement('span');countCaption.className='selection-caption';
    summary.append(count,countCaption);
    action.append(brand,summary);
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
    if(height>bottom-top||width>right-left){host.style.setProperty('display','none','important');return;}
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
  function browserFallback(link, url, download, reason, entry=null) {
    if(!isCurrent())return;
    const waiting=reason==='waiting',unsure=reason!=='browser';
    const rect=link.getBoundingClientRect();
    resetSurfaces(host);
    const box=document.createElement('span');
    box.setAttribute(surfaceAttr,'direct');
    box.style.cssText='all:initial!important;position:fixed!important;z-index:2147483647!important';
    const shadow=box.attachShadow({mode:'closed'});
    const sheet=new CSSStyleSheet();
    sheet.replaceSync('div{display:flex;flex-wrap:wrap;align-items:center;gap:7px;padding:6px 8px;background:#1a2537;color:#fff;border:1px solid #536e9a;border-radius:6px;font:12px system-ui,sans-serif;max-width:calc(100vw - 30px);box-shadow:0 3px 12px #0e162a70} span{flex:1 1 130px;min-width:0;overflow-wrap:anywhere}a{color:#c3e1ff;white-space:nowrap}button{font:inherit;color:#fff;background:none;border:0;font-size:15px;cursor:pointer}');
    shadow.adoptedStyleSheets=[sheet];
    const panel=document.createElement('div');panel.setAttribute('role','group');panel.setAttribute('aria-label','Download handoff unavailable');
    const text=document.createElement('span');
    text.textContent=waiting?'Waiting for desktop review. Open You Want Download if it is closed.':unsure?'Desktop receipt not confirmed. Check You Want Download before retrying.':'This link could not be captured safely.';
    const open=document.createElement('a');open.href=url;open.textContent='Open in browser';
    if(link.referrerPolicy)open.referrerPolicy=link.referrerPolicy;
    if(link.relList.contains('noreferrer'))open.rel='noreferrer';
    if(download!==null)open.setAttribute('download',download);
    const close=document.createElement('button');close.type='button';close.append(glyph('M6 6l12 12M18 6 6 18'));close.setAttribute('aria-label','Dismiss');
    panel.append(text);if(!unsure)panel.append(open);
    if(unsure&&entry){
      const release=document.createElement('button');release.type='button';release.textContent='Use browser instead';release.style.fontSize='12px';
      release.addEventListener('click',async e=>{
        if(!e.isTrusted||entry.checking)return;
        release.disabled=true;entry.checking=true;
        try{
          const answer=await chrome.runtime.sendMessage({type:'ywd-capture-release',id:entry.id,url:entry.url});
          if(['browser','cancelled','desktop'].includes(answer?.state))resolveCapture(entry,answer.state);
          else text.textContent='Desktop has not released this download. Check You Want Download.';
        }catch{text.textContent='Could not confirm release. Check You Want Download.';}
        finally{entry.checking=false;release.disabled=false;}
      });
      panel.append(release);
    }
    panel.append(close);shadow.append(panel);document.documentElement.append(box);directStatus=box;
    box.style.setProperty('left',Math.max(6,Math.min(innerWidth-panel.offsetWidth-6,rect.left))+'px','important');
    box.style.setProperty('top',Math.max(6,Math.min(innerHeight-panel.offsetHeight-6,rect.bottom+5))+'px','important');
    close.addEventListener('click',e=>{if(e.isTrusted)box.remove()});
    // A real click now performs the browser's normal action. Remove the
    // consumed notice only after default activation: retaining it can cover
    // the next underlying link and offer a second accidental download.
    let activated=false;
    open.addEventListener('click',e=>{
      if(!e.isTrusted||activated){e.preventDefault();return;}
      activated=true;setTimeout(()=>box.remove(),0);
    });
    return box;
  }
  // The gesture is explicit, but the file must also be suitable for an
  // anonymous direct GET. A same-origin credential-omitted HEAD sends no
  // browser cookies, never follows redirects and transfers no file body.
  const allowedDownloadMimes=new Set(['application/octet-stream','application/pdf','application/zip','application/x-zip-compressed','application/x-7z-compressed','application/vnd.rar','application/x-rar-compressed','application/x-msdownload','application/x-msi','application/gzip','application/x-gzip','application/x-tar','application/x-bzip2','application/x-xz','application/zstd','application/x-iso9660-image','application/vnd.android.package-archive','application/x-apple-diskimage','application/x-debian-package','application/x-rpm','application/msword','application/vnd.ms-powerpoint','application/vnd.ms-excel','application/vnd.openxmlformats-officedocument.wordprocessingml.document','application/vnd.openxmlformats-officedocument.presentationml.presentation','application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','application/epub+zip']);
  const allowedMediaMime=m=>/^(?:audio|video|image)\/[a-z0-9!#$&^_.+-]+$/i.test(m)&&m!=='image/svg+xml';
  async function proveCapture(url){
    const abort=new AbortController(),timer=setTimeout(()=>abort.abort(),3500);
    try{
      const response=await fetch(url,{method:'HEAD',credentials:'omit',redirect:'error',cache:'no-store',referrerPolicy:'no-referrer',signal:abort.signal});
      if(response.status!==200||response.url!==url||response.redirected||response.headers.has('vary')||response.headers.has('content-range')||response.headers.has('location'))return null;
      const coding=response.headers.get('content-encoding');
      if(coding&&coding.toLowerCase()!=='identity')return null;
      const rawLength=response.headers.get('content-length'),length=Number(rawLength);
      if(!/^([1-9]\d{0,14})$/.test(rawLength||'')||!Number.isSafeInteger(length)||length<=0)return null;
      const mime=(response.headers.get('content-type')||'').split(';',1)[0].trim().toLowerCase();
      const disposition=response.headers.get('content-disposition')||'',attachment=/^attachment(?:;|$)/i.test(disposition.trim());
      if(mime==='text/html'||mime==='application/xhtml+xml'||mime==='application/json'||
         !attachment&&!allowedDownloadMimes.has(mime)&&!allowedMediaMime(mime))return null;
      const tag=response.headers.get('etag')||'',etag=/^"[!#-~]{1,253}"$/.test(tag)?tag:'';
      return {length,etag,mime,attachment};
    }catch{return null;}finally{clearTimeout(timer);}
  }
  function resolveCapture(entry,state){
    if(!isCurrent()||pendingCaptures.get(entry.key)!==entry)return;
    if(state==='browser'||state==='cancelled'||state==='desktop'){
      pendingCaptures.delete(entry.key);rememberDirect(entry.key,repeatMs);entry.notice?.remove();
      // A user cancellation is terminal. It never authorizes browser replay.
      if(state==='browser')browserFallback(entry.anchor,entry.url,entry.download,'browser');
      return;
    }
    if(state==='unconfirmed'&&!entry.noticeShown){
      entry.noticeShown=true;entry.notice=browserFallback(entry.anchor,entry.url,entry.download,'unconfirmed',entry);
    }
  }
  async function checkCapture(entry,reopen=false){
    if(pendingCaptures.get(entry.key)!==entry||!isCurrent())return;
    if(reopen)entry.reopenRequested=true;
    if(entry.checking)return;
    entry.checking=true;
    let state='unconfirmed';
    try{
      const latest=await chrome.runtime.sendMessage({type:'ywd-capture-status',id:entry.id,url:entry.url});
      state=latest?.state||'unconfirmed';resolveCapture(entry,state);
    }catch{resolveCapture(entry,state);}finally{entry.checking=false;}
    // Dismissed/replaced notices stay dismissed during background polling,
    // but a deliberate repeat click restores the same durable transaction.
    if(entry.reopenRequested){
      entry.reopenRequested=false;
      if(pendingCaptures.get(entry.key)===entry&&!entry.notice?.isConnected){
        entry.notice=browserFallback(entry.anchor,entry.url,entry.download,state==='pending'||state==='accepting'?'waiting':'unconfirmed',entry);
      }
    }
  }
  // Ask has no extra confirmation. If the desktop does not present itself
  // promptly, provide a small status with a deliberate release request.
  // Automatic follows its short acceptance window. Neither polls forever or
  // replays a browser action; an authorized browser terminal is required.
  function watchCapture(entry,attempt=0){
    if(!isCurrent()||pendingCaptures.get(entry.key)!==entry)return;
    const schedule=entry.mode==='automatic'?[1000,2000,2000,3000,4000,5000,10000]:[1000,3000,7000,15000,30000];
    if(attempt>=schedule.length){
      if(!entry.notice)entry.notice=browserFallback(entry.anchor,entry.url,entry.download,'waiting',entry);
      return;
    }
    setTimeout(async()=>{
      if(!isCurrent()||pendingCaptures.get(entry.key)!==entry)return;
      await checkCapture(entry);
      if(pendingCaptures.get(entry.key)!==entry)return;
      if((entry.mode==='ask'?attempt>=1:attempt>=2)&&!entry.notice){
        entry.notice=browserFallback(entry.anchor,entry.url,entry.download,'waiting',entry);
      }
      watchCapture(entry,attempt+1);
    },schedule[attempt]);
  }
  window.addEventListener('click',async e=>{
    if(!isCurrent() || !e.isTrusted || e.defaultPrevented || !e.cancelable || e.button!==0 ||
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
    // Do not export signed or opaque endpoints, browser-created downloads,
    // fragments, or unusual ports on an automatic opt-in click.
    if(download===null||parsed.origin!==current.origin||/[?#]/.test(url)||parsed.port||!(filePath.test(parsed.pathname)||splitArchive.test(parsed.pathname)))return;
    const sel=getSelection();
    if(sel&&!sel.isCollapsed&&sel.toString().trim())return;
    const key=parsed.href;
    const suppress=()=>{
      e.preventDefault();
      // This opt-in gesture has one owner. A site's later delegated click
      // handler must not start a parallel transfer before the desktop reply.
      e.stopImmediatePropagation();
    };
    if(pendingCaptures.has(key)){
      suppress();void checkCapture(pendingCaptures.get(key),true);return;
    }
    if(inFlight===key || (recentDirect.get(key)||0)>performance.now()){
      suppress();
      return;
    }
    if(!captureMode||captureMode==='browser'||globalThis.__ywdDirectClicks===false)return;
    if(inFlight||pendingCaptures.size>=16)return; // additional distinct links stay browser-owned
    let requestId;
    try{requestId=directRequestId();}catch{return;} // no ownership without a request identity
    suppress();
    directStatus?.remove();
    inFlight=key;
    try{
      const mode=captureMode,proof=await proveCapture(url);
      if(!proof||captureMode!==mode||globalThis.__ywdDirectClicks===false){
        browserFallback(anchor,url,download,'browser');return;
      }
      const response=await chrome.runtime.sendMessage({type:'ywd-capture',id:requestId,url,mode,...proof});
      const entry={id:response?.id||requestId,key,url,anchor,download,mode,checking:false};
      pendingCaptures.set(key,entry);
      resolveCapture(entry,response?.state||'unconfirmed');
      if(pendingCaptures.get(key)===entry)watchCapture(entry);
    }catch{
      // The worker may have completed the handoff before the reply was lost.
      // Never replay it in the browser or ask the user to guess that it failed.
      const entry={id:requestId,key,url,anchor,download,mode:captureMode,checking:false};
      pendingCaptures.set(key,entry);resolveCapture(entry,'unconfirmed');watchCapture(entry);
    }
    finally{inFlight=null;}
  },{...options,capture:true});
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
    pendingCaptures.clear();host?.remove();directStatus?.remove();controller.remove();
    if(globalThis.__ywdReviewNotice===updateNotice)delete globalThis.__ywdReviewNotice;
    if(globalThis[key]===listeners)delete globalThis[key];
  },{once:true});
  return true;
})();
