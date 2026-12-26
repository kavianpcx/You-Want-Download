'use strict';
(() => {
 const dialog=$('add-dialog'), form=$('add-form'), input=$('add-url'), review=$('paste-review'), rowsUI=$('paste-rows');
 const advanced=$('add-advanced'), folder=$('add-directory'), buttonStart=$('paste-start'), checkAll=$('paste-check-all'), selectAll=$('paste-select-all');
 const batchMode=$('paste-batch-mode'), queueChoice=$('paste-queue'), queuePicker=$('paste-queue-picker');
 const filters=$('paste-file-filters'), hideHTML=$('paste-hide-html'), hideNav=$('paste-hide-nav'), hideImages=$('paste-hide-images');
 const cap=30, maxPasteBytes=1024*1024;
 // Keep this aligned with maxPastedBytes in the native review parser.
 const pasteBytes=new TextEncoder();
 let savedFolder="", separateInstallerFolder=false, folderOverride="";
 const designV2=()=>document.documentElement.dataset.interfaceDesign==='v2';
 const canQueue=()=>Boolean(api?.SaveBatch);
 let rows=[], generation=0, timer=0, parsing=false, currentCheck=null, submitting=false, choosing=false, browserReview=false, browserBatch=false;
 let captureEnvelope=null, captureCommitted=false, reviewSessionActive=false, sessionID='',checkSerial=0,collapseDirectAfterParse=false,continueRevision=-1;
 const newID=()=>crypto.randomUUID?.()||Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join('');
 const stage=dialog.querySelector('.paste-stage');const help=$('paste-help');
 input.placeholder='Paste a link';input.rows=2;input.setAttribute('aria-describedby','paste-help paste-feedback');stage.querySelector('label').textContent='Links';
 let previewExpanded=false,composing=false,entryFrame=0,openingFocus=null;
 // Use actual font metrics and the browser's scrollHeight instead of a fixed
 // text-area height. Keep the text editor's own normal keyboard and IME behavior.
 function resizeEntry(){
   if(stage.hidden||!input.getClientRects().length)return;
   const css=getComputedStyle(input),line=parseFloat(css.lineHeight)||20;
   const insets=['paddingTop','paddingBottom','borderTopWidth','borderBottomWidth'].reduce((sum,key)=>sum+(parseFloat(css[key])||0),0);
   const min=Math.ceil(line*2+insets),max=Math.ceil(line*5+insets);
   const oldScroll=input.scrollTop,atEnd=input.selectionStart===input.value.length&&input.selectionEnd===input.value.length;
   input.style.blockSize=min+'px';
   const borders=(parseFloat(css.borderTopWidth)||0)+(parseFloat(css.borderBottomWidth)||0);
   input.style.blockSize=Math.min(max,Math.max(min,input.scrollHeight+borders))+'px';
   input.scrollTop=atEnd&&input===document.activeElement?input.scrollHeight:oldScroll;
 }
 const resizeSoon=()=>{cancelAnimationFrame(entryFrame);entryFrame=requestAnimationFrame(resizeEntry)};
 window.addEventListener('resize',resizeSoon);
 document.fonts?.ready?.then(resizeSoon);
 document.fonts?.addEventListener?.('loadingdone',resizeSoon);
 // Pointer-focused editable fields communicate focus with a single edge.
 // Sequential keyboard traversal retains the independent 2px outer ring.
 const editableControl='textarea,input:not([type]),input[type=text],input[type=url],input[type=search],input[type=number],input[type=time],input[type=date],input[type=datetime-local],input[type=password],input[type=email]';
 document.addEventListener('pointerdown',e=>{const target=e.target.closest?.(editableControl);if(target&&!target.disabled)target.classList.add('ywd-pointer-focus')},true);
 document.addEventListener('focusout',e=>e.target.classList?.remove('ywd-pointer-focus'),true);
 document.addEventListener('keydown',e=>{if(e.key==='Tab')document.activeElement?.classList?.remove('ywd-pointer-focus')},true);
 $('add-advanced').querySelector('summary').replaceChildren(document.createTextNode('Filename, schedule and verification'));
 $('add-advanced').querySelector('.dialog-note').hidden=true;
 const editLink=el('button','secondary-btn paste-edit-link','Edit link');editLink.type='button';editLink.hidden=true;editLink.onclick=()=>{previewExpanded=false;stage.hidden=false;dialog.classList.add('paste-editing-link');editLink.hidden=true;sync();input.focus();resizeSoon()};dialog.querySelector('.paste-heading .icon-btn').before(editLink);
 const reviewToggle=el('button','secondary-btn paste-preview-toggle','Show all links');
 reviewToggle.id='paste-review-toggle';reviewToggle.type='button';reviewToggle.hidden=true;
 reviewToggle.setAttribute('aria-controls','paste-rows');reviewToggle.setAttribute('aria-expanded','false');
 reviewToggle.onclick=()=>{
  if(submitting||choosing||browserBatch||captureEnvelope||rows.length<2)return;
  previewExpanded=!previewExpanded;stage.hidden=previewExpanded;
  dialog.classList.toggle('paste-editing-link',!previewExpanded);
  sync();
  if(previewExpanded){const first=rows.find(row=>eligible(row)&&!row.mark.disabled)?.mark;(first||editLink).focus({preventScroll:true})}
  else resizeSoon();
 };
 checkAll.before(reviewToggle);
 const localLabel=key=>window.ywdNextLocaleCopy?.[document.documentElement.lang||'en']?.get(key)||key;
 const localCount=(number,key)=>{
  const lang=document.documentElement.lang||'en';
  const template=localLabel('{n} '+key);
  return template.replace('{n}',new Intl.NumberFormat(lang).format(number));
 };
 const summaryElement=$('paste-summary');
 const safeDisplayURL=raw=>{try{const u=new URL(raw);return u.host?u.protocol+'//'+u.host+u.pathname+(u.search?'?…':''):''}catch{return 'Invalid link'}};
 const safeFileName=raw=>{try{return decodeURIComponent(new URL(raw).pathname.split('/').pop()||'').replace(/[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]/g,'').trim()}catch{return ''}};
 // A bounded in-process guard prevents replay of a just-resolved browser event.
 // Durable ownership remains in the backend capture receipt.
 const finishedCaptures=new Set();
 function rememberCapture(id){finishedCaptures.add(id);if(finishedCaptures.size>256)finishedCaptures.delete(finishedCaptures.values().next().value)}
 let timing='now', timingExplicit=false, operationID='', operationSignature='', heldPending=[];
 const draftPending=document.createElement('p');draftPending.className='ywd-review-timing-summary';draftPending.setAttribute('role','status');draftPending.hidden=true;$('paste-feedback').before(draftPending);
 const timingWrap=document.createElement('span');timingWrap.className='ywd-review-timing';
 buttonStart.before(timingWrap);timingWrap.append(buttonStart);
 const arrow=document.createElement('button');arrow.type='button';arrow.className='secondary-btn ywd-review-timing-arrow';arrow.textContent='▾';arrow.setAttribute('aria-label','Choose download timing');arrow.setAttribute('aria-expanded','false');
 const menu=document.createElement('div');menu.className='ywd-review-timing-menu';menu.hidden=true;menu.setAttribute('role','menu');
 const timingItems=new Map();
 for(const [mode,label] of [['now','Download now'],['list','Add to list'],['queue','Add to queue']]){
  const item=document.createElement('button');item.type='button';item.setAttribute('role','menuitemradio');item.textContent=label;item.onclick=()=>{setTiming(mode);closeTiming();buttonStart.focus()};menu.append(item);timingItems.set(mode,item)
 }
 timingWrap.append(arrow,menu);
 const summary=document.createElement('p');summary.className='ywd-review-timing-summary';summary.setAttribute('role','status');batchMode.after(summary);
 const closeTiming=()=>{menu.hidden=true;arrow.setAttribute('aria-expanded','false')};
 const setTiming=(mode,queueId)=>{timingExplicit=true;timing=['now','list','queue'].includes(mode)?mode:'now';queueChoice.checked=timing==='queue';$('paste-now').checked=timing!=='queue';if(queueId)queuePicker.value=queueId;rulePreview=null;sync()};
 arrow.onclick=()=>{if(menu.hidden){menu.hidden=false;arrow.setAttribute('aria-expanded','true');timingItems.get(timing)?.focus()}else closeTiming()};
 menu.addEventListener('keydown',e=>{if(e.key==='Escape'){e.preventDefault();e.stopPropagation();closeTiming();arrow.focus()}else if(['ArrowDown','ArrowUp','Home','End'].includes(e.key)){e.preventDefault();const choices=[...timingItems.values()].filter(b=>!b.disabled),idx=choices.indexOf(document.activeElement);choices[e.key==='Home'?0:e.key==='End'?choices.length-1:(idx+(e.key==='ArrowDown'?1:-1)+choices.length)%choices.length]?.focus()}});
 document.addEventListener('pointerdown',e=>{if(!timingWrap.contains(e.target))closeTiming()});
 window.ywdReviewTiming=()=>({mode:timing,queueId:timing==='queue'?queuePicker.value:''});
 window.ywdReviewSetTiming=setTiming;
 function requestOperation(payload){const signature=JSON.stringify(payload);if(!operationID||operationSignature!==signature){operationID=crypto.randomUUID?.()||Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join('');operationSignature=signature}return operationID}

 const captureSettings=document.createElement('section');captureSettings.className='next-rule-confirm';captureSettings.hidden=true;
 const captureInfo=document.createElement('p');captureInfo.textContent='Review this download once in You Want Download. Cancel leaves it unstarted.';
 const capturePriority=document.createElement('select');capturePriority.id='browser-capture-priority';capturePriority.setAttribute('aria-label','Download priority');
 for(const [value,title] of [['normal','Normal'],['high','High'],['low','Low']])capturePriority.append(new Option(title,value));
 const captureLabel=document.createElement('label');captureLabel.append(document.createTextNode('Priority'),capturePriority);
 const browserFallback=document.createElement('button');browserFallback.type='button';browserFallback.className='secondary-btn';browserFallback.textContent='Use browser download manager';
 browserFallback.onclick=async()=>{if(!captureEnvelope||submitting)return;submitting=true;sync();try{const result=await call('ReleaseBrowserCapture',captureEnvelope.requestId);if(!['browser','desktop'].includes(result?.state))throw Error('Browser fallback unavailable.');captureCommitted=true;dialog.close();report(result.state==='browser'?'Browser fallback authorized.':'You Want Download already accepted this download.')}catch(e){feedback(e?.message||String(e),true)}finally{submitting=false;sync()}};
 captureSettings.append(captureInfo,captureLabel,browserFallback);$('paste-feedback').before(captureSettings);
 let rulePreview=null,rulesEnabled=false,rulesLoading=false,ruleTimer=0,ruleSerial=0,rulePendingKey='';
 const ruleRegion=document.createElement('section');ruleRegion.id='paste-rule-preview';ruleRegion.hidden=true;ruleRegion.className='next-rule-confirm';
 const ruleCaption=document.createElement('p');ruleCaption.setAttribute('role','status');
 const ruleChoice=document.createElement('input');ruleChoice.type='checkbox';ruleChoice.checked=true;
 const ruleLabel=document.createElement('label');ruleLabel.append(ruleChoice,document.createTextNode(' Rules on'));
 const undoRule=document.createElement('button');undoRule.type='button';undoRule.className='secondary-btn';undoRule.textContent='Undo';undoRule.hidden=true;undoRule.onclick=()=>{ruleChoice.checked=false;rulePreview=null;sync()};
 ruleRegion.append(ruleLabel,ruleCaption,undoRule);$('paste-feedback').before(ruleRegion);
 ruleChoice.addEventListener('change',()=>{rulePreview=null;sync()});
 function resetRules(){
   clearTimeout(ruleTimer);ruleSerial++;rulePreview=null;rulePendingKey='';rulesEnabled=false;rulesLoading=Boolean(api?.ListSmartRules&&!captureEnvelope);ruleRegion.hidden=true;ruleChoice.checked=true;ruleCaption.textContent='';
   const id=sessionID;
   if(rulesLoading)void api.ListSmartRules().then(rules=>{if(dialog.open&&sessionID===id){rulesEnabled=Array.isArray(rules)&&rules.some(r=>r.enabled);}}).catch(()=>{}).finally(()=>{if(dialog.open&&sessionID===id){rulesLoading=false;sync()}});
 }
 function smartContext(row){
   const queueId=timing==='queue'?queuePicker.value:'';
   return {url:row.url,fileName:$('add-filename').value.trim(),size:Number.isSafeInteger(row.size)&&row.size>=0?row.size:null,status:'queued',explicitDestination:effectiveDirectory(),explicitQueue:timingExplicit||timing==='list'||timing==='queue'||Boolean($('add-schedule').value),queueId,explicitPriority:false,priority:''};
 }
 function ruleState(){
   if(ruleRegion.hidden||!ruleChoice.checked||!api?.PreviewSmartRules||!api?.AddSmartDownload||selectedRows().length!==1)return null;
   const row=selectedRows()[0];if(row.media)return null;
   const context=smartContext(row),key=JSON.stringify([sessionID,generation,context,timing,$('add-schedule').value,$('add-checksum').value]);
   return {key,context};
 }
 function ensureRulePreview(){
   const draft=ruleState();
   if(!draft){clearTimeout(ruleTimer);if(rulePendingKey){ruleSerial++;rulePendingKey=''}ruleCaption.textContent='';undoRule.hidden=true;return false;}
   if(rulePreview?.key===draft.key){
     const result=rulePreview.decision;
     undoRule.hidden=!result?.matchedRuleIds?.length&&!rulePreview.error;
     ruleCaption.textContent=rulePreview.error||result?.blockingReason||(!result?.matchedRuleIds?.length?'':[
       result.destination&&result.destination!==draft.context.explicitDestination?'Destination set by rule':'',
       result.queueId&&result.queueId!==draft.context.queueId?'Queue '+((state.queues||[]).find(q=>q.id===result.queueId)?.name||result.queueId):'',
       result.priority?'Priority '+result.priority:'',
       ...(result.matchedRuleNames||[]),...(result.warnings||[])].filter(Boolean).join(' · '));
     return Boolean(rulePreview.error||result?.blockingReason);
   }
   if(rulePendingKey===draft.key)return true;
   clearTimeout(ruleTimer);const serial=++ruleSerial;rulePendingKey=draft.key;ruleCaption.textContent='Checking rules…';undoRule.hidden=false;
   ruleTimer=setTimeout(async()=>{
     try{const decision=await call('PreviewSmartRules',draft.context);if(serial!==ruleSerial||ruleState()?.key!==draft.key)return;rulePreview={key:draft.key,decision};}
     catch{if(serial!==ruleSerial||ruleState()?.key!==draft.key)return;rulePreview={key:draft.key,error:'Could not check rules. Turn off rules for this download or retry.'};}
     finally{if(serial===ruleSerial){rulePendingKey='';sync()}}
   },200);
   return true;
 }

 // The draft lives outside state.items and outside the virtualized viewport.
 // Only the backend may create a download or update counts/queue membership.
 let pendingPanel=null, pendingSlot=null, pendingRequest=null, pendingSerial=0;
 // A pending request is visible feedback, never a history item or queue member.
 window.ywdInlineRequestVisible=()=>Boolean(pendingPanel&&!pendingPanel.hidden&&!pendingSlot.parentElement.hidden);
 function positionPendingFeedback(){
   if(!pendingPanel||pendingPanel.hidden)return;
   const inline=view==='all'&&!query&&$('file-type-filter').value==='all';
   const destination=inline?pendingSlot:document.querySelector('.main');
   if(!destination)return;
   if(pendingPanel.parentNode!==destination)destination.append(pendingPanel);
   pendingSlot.parentElement.hidden=!inline;
   pendingPanel.classList.toggle('is-inline',inline);
 }
 window.ywdPositionPendingFeedback=positionPendingFeedback;
 function pendingFeedback(message,failed=false){
   if(!pendingPanel){
     pendingPanel=el('div','v2-add-request');
     const row=el('div','v2-add-draft-row');
     row.setAttribute('role','row');
     pendingSlot=el('div');pendingSlot.setAttribute('role','gridcell');pendingSlot.setAttribute('aria-colspan','7');
     row.append(pendingSlot);$('download-list').before(row);
   }
   pendingPanel.hidden=false;
   pendingPanel.dataset.requestId=String(pendingRequest.id);
   pendingPanel.classList.toggle('has-error',failed);
   const identity=el('div','v2-add-draft-copy');
   const name=el('bdi','v2-add-draft-name',pendingRequest.name||'Download request');
   if(pendingRequest.name)name.title=pendingRequest.name;
   const status=el('span','v2-add-draft-status',message);
   status.setAttribute('role','status');
   identity.append(name,status);
   pendingPanel.replaceChildren(icon(failed?'alert':'clock'),identity);
   if(!failed){
     const placeholder=el('span','v2-add-draft-skeleton');
     placeholder.setAttribute('aria-hidden','true');
     pendingPanel.append(placeholder);
   }else{
     const retry=el('button','secondary-btn','Review request');
     const dismiss=el('button','secondary-btn','Dismiss');
     retry.type=dismiss.type='button';
     retry.onclick=()=>{
       if(document.querySelector('dialog[open]:not(.v2-queues-page)'))return;
       cleanupClosedReview();clearPendingFeedback();dialog.showModal();reviewSessionActive=true;
       if(!$('paste-duplicate').hidden)$('paste-duplicate-cancel').focus();
       else $('paste-start').focus();
     };
     dismiss.onclick=clearPendingFeedback;
     pendingPanel.append(retry,dismiss);
   }
   positionPendingFeedback();
   paintDownloadWindow();
 }
 function clearPendingFeedback(){
   pendingRequest=null;
   if(!pendingPanel)return;
   pendingPanel.hidden=true;
   pendingPanel.removeAttribute('data-request-id');
   pendingSlot.parentElement.hidden=true;
   paintDownloadWindow();
 }
 function pendingName(picked,customName){
   if(picked.length!==1)return '';
   if(customName)return customName;
   try{
     const raw=new URL(picked[0].url).pathname.split('/').pop();
     return decodeURIComponent(raw||'').replace(/[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]/g,'').trim().slice(0,255);
   }catch{return '';}
 }

 const views={
   valid:['Not checked','link',''],
   invalid:['Invalid link','alert','This text is not an addable HTTP(S) link.'],
   unsupported:['Unsupported link','alert','Only HTTP(S) links can be added.'],
   duplicate:['Duplicate','file','This link appears earlier in this batch.'],
   checking:['Checking…','clock','Waiting for the server’s HEAD response.'],
   available:['Server replied','check','The HEAD request succeeded. The file download has not been tested.'],
   unavailable:['Size unknown','info','Server did not confirm the link; downloading may still work.'],
   unknown:['Not confirmed','info','An availability check could not confirm this link.'],
   submitted:['Added','check','This link has already been accepted.']
 };
 const eligible=row=>!['invalid','unsupported','duplicate','submitted'].includes(row.status);
 const mediaKind=result=>Boolean(result&&result.source!=='direct'&&(['video','audio','playlist','album','collection','live','restricted'].includes(result.kind)||(result.kind==='webpage'&&result.source==='wikimedia')));
 const selectedRows=()=>rows.filter(r=>r.selected&&eligible(r));
 const selectedMedia=()=>selectedRows().filter(r=>r.media);
 const selectedFiles=()=>selectedRows().filter(r=>!r.media);
 async function classifyRows(token,auto=false){
   if(captureEnvelope||typeof api?.ClassifyLinks!=='function')return;
   const candidates=rows.filter(eligible);
   if(!candidates.length)return;
   try{
     const found=await call('ClassifyLinks',candidates.map(r=>r.url));
     if(!dialog.open||generation!==token)return;
     if(!Array.isArray(found)||found.length!==candidates.length)throw Error('Link classification was incomplete.');
     found.forEach((value,i)=>{const row=candidates[i];row.media=mediaKind(value);row.mediaClass=value;});
     if(auto&&candidates.length===1&&candidates[0].media)void configureMedia(candidates[0],token);
   }catch(e){if(dialog.open&&generation===token)feedback(e?.message||String(e),true);throw e}
 }
 async function configureMedia(row,token=generation){
   if(!row.media||!eligible(row)||!dialog.open||typeof window.ywdNextInspectAdd!=='function')return false;
   try{return await window.ywdNextInspectAdd(row.url,()=>dialog.open&&generation===token,rows.length>1?{onAccepted:()=>{if(dialog.open&&generation===token){row.status='submitted';row.selected=false;sync()}}}:{})}
   catch(e){if(dialog.open&&generation===token)feedback(e?.message||String(e),true);return false}
 }
 const addable=row=>!row.filtered&&eligible(row);
 const feedback=(message,error=false)=>{
   $('paste-feedback').textContent=message;
   $('paste-feedback').classList.toggle('error',error);
 };
 let groups=[];
 function groupMultipart(){
   groups=[];
   if(!designV2()||!browserBatch)return;
   const byKey=new Map();
   for(const row of rows){
     if(!addable(row))continue;
     try{
       const u=new URL(row.url),match=decodeURIComponent(u.pathname).match(/^(.*?)[._ -]part[._ -]?(\d{1,6})\.(rar|zip|7z)$/i);
       if(!match)continue;
       const key=u.origin+match[1]+'.'+match[3].toLowerCase();
       const members=byKey.get(key)||[];
       members.push({row,part:Number(match[2])});byKey.set(key,members);
     }catch{}
   }
   for(const [key,items] of byKey){
     if(items.length<2||new Set(items.map(item=>item.part)).size!==items.length)continue;
     const heading=el('li','v2-paste-group'),label=el('label'),check=el('input');check.type='checkbox';
     const name=key.slice(key.lastIndexOf('/')+1);
     label.append(check,el('span','',name),el('small','',items.length+' parts'));
     const expand=el('button','icon-btn v2-paste-group-expand');expand.type='button';
     expand.append(icon('arrow-down'));expand.title='Collapse multipart group';
     expand.setAttribute('aria-label',expand.title);expand.setAttribute('aria-expanded','true');
     heading.append(label,expand);rowsUI.append(heading);for(const {row} of items)rowsUI.append(row.element);
     const members=items.map(x=>x.row),group={heading,check,members,collapsed:false};
     members.forEach(row=>row.group=group);
     check.onchange=()=>{for(const r of members.filter(x=>addable(x)))r.selected=check.checked;sync()};
     expand.onclick=()=>{
       group.collapsed=!group.collapsed;
       expand.title=group.collapsed?'Expand multipart group':'Collapse multipart group';
       expand.setAttribute('aria-label',expand.title);expand.setAttribute('aria-expanded',String(!group.collapsed));sync();
     };
     groups.push(group);
   }
 }
 function applyResults(row,result){
   if(!result||!Object.hasOwn(views,result.status)||result.status==='checking')return;
   row.status=result.status;
   row.reason=result.reason||'';
   row.size=Number.isSafeInteger(result.sizeBytes)&&result.sizeBytes>=0?result.sizeBytes:null;
   row.checked=true;
   if(!eligible(row))row.selected=false;
   syncRow(row);
 }
 function lockAll(){return Boolean(currentCheck)||submitting||choosing;}
 function syncRow(row){
   const code=row.checking?'checking':row.status;
   const [label,symbol,context]=row.media&&code==='valid'?['Media link','link',row.mediaClass?.message||'Inspect this source for available formats.']:(views[code]||views.unknown);
   if(row.renderedStatus!==code+Boolean(row.media)){
     row.chip.className='paste-status '+code;
     row.chip.replaceChildren(icon(symbol),document.createTextNode(label));
     row.renderedStatus=code+Boolean(row.media);
   }
   const detail=row.checking?context:(row.reason?(row.status==='available'?context:row.reason):context);
   const localizedDetail=localLabel(detail);if(row.detail.textContent!==localizedDetail)row.detail.textContent=localizedDetail;
   row.detail.hidden=!detail;
   row.mark.checked=row.selected;
   row.mark.disabled=lockAll()||parsing||!addable(row);
   row.check.hidden=!addable(row)||(!row.media&&!canCheck(row));
   row.check.disabled=lockAll()||parsing||!addable(row)||(!row.media&&!canCheck(row));
   row.check.textContent=row.media?'Configure media':'Check';
   row.check.setAttribute('aria-label',(row.media?'Configure media link ':'Check link ')+(row.index+1));
   if(row.sizeNode)row.sizeNode.textContent=row.size==null?'Unknown':formatSize(row.size);
   if(row.directSize){
     row.directSize.textContent=row.size==null?'Size unknown':formatSize(row.size);
     const name=row.element.querySelector('.paste-direct-name'),proposed=advancedEligible()&&$('add-filename').value.trim()||safeFileName(row.url)||'Download link';
     if(name.dataset.proposedName!==proposed){
       name.dataset.proposedName=proposed;name.title=proposed;
       const suffix=proposed.match(/(?:\.tar\.(?:gz|bz2|xz|zst)|\.part[._ -]?[0-9]{1,6}\.(?:rar|zip|7z)|\.[a-z0-9]{1,16})$/i);
       if(suffix&&suffix.index>0){
         const stem=el('span','paste-name-stem',proposed.slice(0,suffix.index));
         const extension=el('bdi','paste-name-extension',suffix[0]);extension.dir='ltr';
         name.replaceChildren(stem,extension);
       }else name.textContent=proposed;
     }
   }
 }
 function queueAdmissionRunning(q){const now=Date.now();return !q.scheduledAt&&!(q.stopAt&&Date.parse(q.stopAt)<=now)&&!(q.weeklySchedule&&!q.weeklySchedule.localTime&&Date.parse(q.weeklySchedule.nextAt)<=now)&&state.items.some(i=>i.queueId===q.id&&!i.queueHeld&&['queued','downloading'].includes(i.status));}
 function queueTimingCaption(q){
   if(queueAdmissionRunning(q))return 'May start immediately';
   const nextStart=q.scheduledAt||(q.weeklySchedule?.localTime?q.weeklySchedule.nextAt:'');
   if(nextStart)return 'Next start: '+new Date(nextStart).toLocaleString();
   const nextStop=q.stopAt||(!q.weeklySchedule?.localTime?q.weeklySchedule?.nextAt:'');
   return 'Starts when you start the queue'+(nextStop?' · Next stop: '+new Date(nextStop).toLocaleString():'');
 }
 function advancedEligible(){return !browserBatch&&rows.length===1&&addable(rows[0])&&!rows[0].media;}
 function canCheck(row){try{const u=new URL(row.url);return !row.media&&!u.search&&!u.hash}catch{return false}}
 function remainingChecks(){return rows.filter(r=>addable(r)&&canCheck(r)&&!r.checked);}
 function sync(){
   const placeholder=localLabel('Paste a link');
   if(input.placeholder!==placeholder)input.placeholder=placeholder;
   let hiddenCount=0;
   for(const row of rows){
     row.filtered=browserBatch&&!['invalid','unsupported','duplicate'].includes(row.status)&&(
       (hideHTML.checked&&row.fileKind==='pages')||
       (hideNav.checked&&row.navigation)||
       (hideImages.checked&&row.fileKind==='images'));
     row.element.hidden=Boolean(row.filtered||row.group?.collapsed);
     if(row.filtered)hiddenCount++;
   }
   for(const {heading,check,members} of groups){
     heading.hidden=members.every(r=>r.filtered);
     const active=members.filter(r=>addable(r));
     const selected=active.filter(r=>r.selected).length;
     check.checked=Boolean(active.length)&&selected===active.length;
     check.indeterminate=selected>0&&selected<active.length;
     check.disabled=lockAll()||!active.length;
   }
   const selectedRows=rows.filter(r=>r.selected&&eligible(r));
   const hiddenPicked=selectedRows.filter(r=>r.filtered).length;
   const defaultRows=rows.filter(r=>addable(r));
   const marked=defaultRows.filter(r=>r.selected).length;
   const duplicates=rows.filter(r=>r.status==='duplicate').length,invalid=rows.filter(r=>r.status==='invalid').length,unsupported=rows.filter(r=>r.status==='unsupported').length;
   const locked=lockAll();
   checkAll.hidden=rows.length===1;selectAll.parentElement.hidden=rows.length===1;
   const media=selectedRows.filter(r=>r.media),files=selectedRows.filter(r=>!r.media);
   input.readOnly=submitting||choosing||Boolean(captureEnvelope);
   filters.hidden=!browserBatch;filters.disabled=locked;
   review.hidden=rows.length===0;
   const singleDirect=!browserBatch&&rows.length===1&&addable(rows[0])&&!rows[0].media;
   const emptyEntry=!browserBatch&&!captureEnvelope&&rows.length===0;
   const summaryMode=!browserBatch&&!captureEnvelope&&rows.length>1;
   const previewOnly=summaryMode&&!previewExpanded;
   dialog.classList.toggle('paste-summary-review',summaryMode);
   dialog.classList.toggle('paste-summary-only',previewOnly);
   reviewToggle.hidden=!summaryMode||previewExpanded;
   reviewToggle.disabled=submitting||choosing||parsing;
   const toggleLabel='Show all links';
   if(reviewToggle.dataset.caption!==toggleLabel){reviewToggle.dataset.caption=toggleLabel;reviewToggle.textContent=toggleLabel;}
   reviewToggle.setAttribute('aria-expanded',String(previewExpanded));
   // In the entry stage, only exceptions compete with the multiline editor.
   // Showing all links swaps the editor for the selectable list instead of
   // displaying two copies of every URL. Selection is never changed by this view.
   if(summaryMode)for(const row of rows){
     row.element.hidden=previewOnly&&eligible(row);
   }
   rowsUI.hidden=previewOnly&&!rows.some(r=>!eligible(r));
   if(previewOnly){checkAll.hidden=true;selectAll.parentElement.hidden=true; }
   else if(rows.length!==1){checkAll.hidden=false;selectAll.parentElement.hidden=false;}
   const footer=review.querySelector('.paste-review-foot');
   footer.hidden=previewOnly;
   $('paste-check-all').title='Optional server check (HEAD)';
   dialog.classList.toggle('paste-compact-entry',emptyEntry||singleDirect);
   dialog.classList.toggle('paste-single-direct',singleDirect);
   dialog.classList.toggle('paste-empty-entry',emptyEntry);
   editLink.hidden=(!singleDirect&&!summaryMode)||!stage.hidden||Boolean(captureEnvelope);
   const editCaption=summaryMode?'Edit links':'Edit link';
   if(editLink.dataset.caption!==editCaption){editLink.dataset.caption=editCaption;editLink.textContent=editCaption}
   // Keep the entry label and one actionable hint; do not duplicate the prompt.
   const hint=rows.length>=180?'Up to 200 links per review.':'One link per line';
   if(help.dataset.caption!==hint){help.dataset.caption=hint;help.textContent=hint;}
   help.hidden=stage.hidden||(Boolean(input.value.trim())&&!/[\n\r]/.test(input.value));
   if(!stage.hidden)resizeSoon();
   ruleRegion.hidden=emptyEntry||!rulesEnabled||Boolean(captureEnvelope)||rows.length!==1||!singleDirect;
   if(singleDirect){
     rows[0].mark.hidden=true; rows[0].chip.hidden=true; rows[0].detail.hidden=true;
   }
   if(!browserBatch)filters.hidden=true;else filters.hidden=rows.length<=2&&!hiddenCount;
   arrow.hidden=emptyEntry;
   if(emptyEntry)closeTiming();
   folder.closest('.paste-destination').hidden=emptyEntry;
   organizationPanel.hidden=emptyEntry;
   $('paste-defaults').hidden=emptyEntry;

   const savingQueue=canQueue()&&timing==='queue';
   batchMode.hidden=emptyEntry||!savingQueue;arrow.disabled=locked;for(const [mode,item] of timingItems){item.setAttribute('aria-checked',String(timing===mode));item.disabled=(mode==='queue'&&!canQueue());}
   summary.hidden=selectedRows.length===0;const q=(state.queues||[]).find(q=>q.id===queuePicker.value);summary.textContent=timing==='list'?'Ready to start manually. No transfer starts until you choose Start.':savingQueue?(q?'Queue '+q.name+' · '+queueTimingCaption(q):'Choose an existing queue.'):'';summary.hidden=!selectedRows.length||!summary.textContent;
   advanced.hidden=!advancedEligible()||savingQueue;
   if(advanced.hidden)advanced.open=false;
   for(const field of advanced.querySelectorAll('input,select'))field.disabled=locked||advanced.hidden;
   checkAll.disabled=locked||parsing||!rows.some(r=>addable(r)&&canCheck(r));
   const selectLabel=selectAll.parentElement.lastChild;
   const scopeLabel=browserBatch?'Select all visible':'Select all addable';
   if(selectLabel?.nodeType===Node.TEXT_NODE&&selectLabel.__ywdScope!==scopeLabel){selectLabel.nodeValue=scopeLabel;selectLabel.__ywdScope=scopeLabel;}
   selectAll.disabled=locked||parsing||defaultRows.length===0;
   selectAll.checked=marked>0&&marked===defaultRows.length;
   selectAll.indeterminate=marked>0&&marked<defaultRows.length;
   const noQueue=!queuePicker.value;
   $('paste-queue-fields').hidden=!savingQueue||noQueue;
   $('paste-no-queues').hidden=!savingQueue||!noQueue;
   queuePicker.disabled=!savingQueue||locked||noQueue;
   $('paste-now').disabled=locked;
   queueChoice.disabled=locked||!api?.SaveBatch;
   syncCustomSelect(queuePicker);
   const rulePending=ensureRulePreview();
   renderDestination();
   buttonStart.disabled=locked||parsing||selectedRows.length===0||rulePending||(rulesLoading&&singleDirect)||(files.length>0&&((savingQueue&&noQueue)||!organization.valid()));organization.setDisabled(locked);
   const isReview=emptyEntry||media.length>0;
   buttonStart.querySelector('svg').toggleAttribute('hidden',isReview);
   buttonStart.querySelector('use').setAttribute('href',savingQueue?'#i-queue':'#i-download');
   const scheduled=timing==='now'&&!captureEnvelope&&!savingQueue&&advancedEligible()&&$('add-schedule').value;
   const n=files.length;
   const action=emptyEntry?'Continue':rulePreview?.key===ruleState()?.key&&rulePreview?.decision?.queueId&&ruleChoice.checked&&!savingQueue?'Add to '+((state.queues||[]).find(q=>q.id===rulePreview.decision.queueId)?.name||'queue'):savingQueue?(q?`Add ${n} to ${q.name}`:'Add to queue'):timing==='list'?(n>1?`Add ${n} to list`:'Add to list'):scheduled?'Schedule download':n===1?'Download now':n>1?`Download ${n} now`:'Download now';
   const explicitAction=media.length?(files.length?'Review files and media':media.length===1?'Configure selected media':'Review selected media'):action;
   buttonStart.title=explicitAction;if(!stage.hidden)buttonStart.setAttribute('aria-keyshortcuts','Control+Enter');else buttonStart.removeAttribute('aria-keyshortcuts');
   buttonStart.lastElementChild.textContent=submitting?'Adding…':explicitAction;
   $('browse-directory').disabled=locked;
   $('paste-reset-folder').hidden=!folderOverride;
   $('paste-reset-folder').disabled=locked;
   for(const b of dialog.querySelectorAll('[data-paste-dismiss]'))b.disabled=submitting||choosing;
   for(const row of rows){syncRow(row);if(singleDirect){row.mark.hidden=true;row.chip.hidden=true;row.detail.hidden=true;row.check.hidden=true;}}
   if(designV2()){
     const known=selectedRows.filter(r=>r.size!=null);
     const unknown=selectedRows.length-known.length;
     let subtotal=$('v2-paste-subtotal');
     if(!subtotal){subtotal=el('div','v2-paste-subtotal');subtotal.id='v2-paste-subtotal';$('paste-summary').after(subtotal);}
     subtotal.textContent=[known.length?'Known size: '+formatSize(known.reduce((n,r)=>n+r.size,0)):'',unknown?unknown+' unknown size':''].filter(Boolean).join(' · ');
   }
   if(currentCheck){
     summaryElement.removeAttribute('data-no-translate');
     const n=currentCheck.checked.size;
     $('paste-summary').textContent=`Checking ${n} of ${currentCheck.rows.length}…`;
   }else if(previewOnly){
     summaryElement.dataset.noTranslate='';
     summaryElement.textContent=[localCount(selectedRows.length,'ready to review'),duplicates?localCount(duplicates,'duplicate'):null,invalid?localCount(invalid,'invalid'):null,unsupported?localCount(unsupported,'unsupported'):null].filter(Boolean).join(' · ');
   }else{
     summaryElement.removeAttribute('data-no-translate');
     $('paste-summary').textContent=[`${selectedRows.length} selected` ,browserBatch?rows.length+' detected':null,browserBatch?(rows.length-hiddenCount)+' visible':null,hiddenCount?hiddenCount+' hidden':null,hiddenPicked?hiddenPicked+' hidden selected':null,duplicates?`${duplicates} duplicate`:null,invalid?`${invalid} invalid`:null,unsupported?`${unsupported} unsupported`:null,media.length?media.length+' media to review':null].filter(Boolean).join(' · ');
   }
 }
 function rowUI(value,index){
   const row={index,id:sessionID+':'+index,url:typeof value.url==='string'?value.url:'',reason:value.reason||'',status:Object.hasOwn(views,value.status)&&value.status!=='checking'?value.status:'invalid',checked:false,checking:false};
   if(row.status==='invalid'&&/^[a-z][a-z0-9+.-]*:\/\//i.test(row.url)&&!/^https?:\/\//i.test(row.url)){row.status='unsupported';row.reason='Only HTTP(S) links can be added.'}
   row.selected=addable(row);row.size=captureEnvelope&&Number.isSafeInteger(captureEnvelope.length)&&captureEnvelope.length>0?captureEnvelope.length:null;
   const item=el('li','paste-row');row.element=item;
   row.mark=el('input');row.mark.type='checkbox';row.mark.setAttribute('aria-label',`Select link ${index+1}`);
   row.mark.addEventListener('change',()=>{rulePreview=null;row.selected=row.mark.checked;sync()});
   const info=el('div','paste-url'),url=el('bdi','',safeDisplayURL(row.url)||`Link ${index+1}`);
   url.title=safeDisplayURL(row.url);row.detail=el('small');
   let glyph, badge;
   if(browserBatch){
     let name='';
     try{
       const parsed=new URL(row.url),portion=parsed.pathname.split('/').pop();
       name=decodeURIComponent(portion)||'';
       // Folder indexes can have sort queries; keep extensionless endpoints
       // with real query parameters available to review.
       row.navigation=parsed.pathname.endsWith('/')&&(!parsed.search||/^\?C=[a-z](?:[;&]O=[ad])?$/i.test(parsed.search));
     }catch{}
     name=name.replace(/[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]/g,'');
     const ext=name.match(/\.([a-z0-9]{1,12})$/i)?.[1]?.toUpperCase();
     const type=/^(?:HTML?|XHTML|SHTML)$/.test(ext||'')?'pages':fileType(name);row.fileKind=type;
     const labels={archives:'Archive',documents:'Document',images:'Image',music:'Audio',programs:'Program',video:'Video',pages:'Web page',other:ext?'Other file':'Unknown type'};
     glyph=el('span','file-icon paste-file-icon');renderFileTypeIcon(glyph,name,type);
     const filename=el('bdi','paste-filename',name||'Download link');filename.title=name;
     info.append(filename);
     badge=el('span','paste-file-kind',ext?`${ext} · ${labels[type]}`:labels[type]);badge.title=badge.textContent;
   }
   if(!browserBatch){
     let name='';
     try{name=decodeURIComponent(new URL(row.url).pathname.split('/').pop()||'');}catch{}
     name=name.replace(/[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]/g,'');
     const identity=el('span','v2-paste-add-identity'),fileGlyph=el('span','paste-file-icon');
     const directLabel=el('span','paste-direct-label');
     let host='';try{host=new URL(row.url).hostname}catch{}
     const filename=el('span','paste-direct-name',name||'Download link'),source=el('span','paste-direct-host',host);
     directLabel.title=safeDisplayURL(row.url);row.directSize=el('span','paste-direct-size');directLabel.append(filename,source,row.directSize);
     if(name){renderFileTypeIcon(fileGlyph,name,fileType(name));fileGlyph.setAttribute('aria-hidden','true');if(!designV2())fileGlyph.classList.add('paste-original-direct-icon');identity.append(fileGlyph);}
     identity.append(url,directLabel);info.append(identity);
   }else info.append(url);
   info.append(row.detail);
   row.chip=el('span','paste-status');
   row.check=el('button','secondary-btn paste-check-row','Check');row.check.type='button';
   row.check.setAttribute('aria-label',`Check link ${index+1}`);
   row.check.addEventListener('click',()=>row.media?void configureMedia(row):void check([row]));
   item.append(row.mark);if(glyph)item.append(glyph);item.append(info);if(badge)item.append(badge);
   if(browserBatch&&designV2()){
     const source=el('span','v2-paste-source');
     try{source.textContent=new URL(row.url).hostname}catch{source.textContent='—'}
     source.title=source.textContent;
     const size=el('span','v2-paste-size','Unknown');row.sizeNode=size;
     size.title='Size';
     item.append(source,size);
   }
   item.append(row.chip,row.check);
   rowsUI.append(item);
   return row;
 }
 function resetAdvanced(){
   $('add-filename').value='';
   $('add-schedule').value='';
   $('add-checksum').value='';
   advanced.open=false;
 }
 async function call(method,...args){
   if(!api?.[method])throw new Error('Open the installed app to use this action.');
   return api[method](...args);
 }
 function scheduleReview(){
   clearTimeout(timer);
   // A previous optional lookup must not lock or overwrite an edited URL.
   // The existing revision guard ignores its response; request cancellation
   // when the production bridge exposes it.
   if(currentCheck){
     const previous=currentCheck;currentCheck=null;
     if(api?.CancelPastedLinkCheck)void api.CancelPastedLinkCheck(previous.session,previous.revision).catch(()=>{});
   }
   rulePreview=null;previewExpanded=false;
   const token=++generation,text=input.value;continueRevision=-1;
   rows=[];rowsUI.replaceChildren();resetAdvanced();
   if(pasteBytes.encode(text).length>maxPasteBytes){
     parsing=false;feedback('Pasted text exceeds 1 MiB. Split it into smaller batches.',true);sync();return;
   }
   parsing=Boolean(text.trim());
   input.removeAttribute('aria-invalid');
   feedback(parsing?'Reading links…':'');
   sync();
   if(parsing)timer=setTimeout(()=>void parse(text,token),170);
 }
 async function parse(text,token){
   try{
     const found=await call('ReviewPastedLinks',text);
     if(!dialog.open||generation!==token)return;
     rows=Array.isArray(found)?found.map(rowUI):[];
     await classifyRows(token,false);
     if(!dialog.open||generation!==token)return;
     feedback(rows.length?'':'No links found. Paste an HTTP(S) URL to get started.');
   }catch(error){
     if(dialog.open&&generation===token)feedback(error?.message||String(error),true);
   }finally{
     if(dialog.open&&generation===token){
       parsing=false;
       if(text.trim()&&!rows.some(eligible))input.setAttribute('aria-invalid','true');else input.removeAttribute('aria-invalid');
       const collapse=collapseDirectAfterParse&&rows.length===1&&addable(rows[0])&&!rows[0].media;
       collapseDirectAfterParse=false;if(collapse){stage.hidden=true;dialog.classList.remove('paste-editing-link')}
       sync();if(continueRevision===token){continueRevision=-1;if(!collapse)continueEntry()}if(collapse)(buttonStart.disabled?editLink:buttonStart).focus();
     }
   }
 }
 function checkResult(batch,index,result){
   if(currentCheck!==batch||batch.session!==sessionID||batch.generation!==generation||!Number.isInteger(index)||index<0||index>=batch.rows.length||!result)return;
   const row=batch.rows[index];
   if(result.url!==row.url)return;
   row.checking=false;
   batch.checked.add(index);
   applyResults(row,result);
   sync();
 }
 // Progressive native results are optional; the returned ordered array is authoritative.
 window.runtime?.EventsOn?.('downloads:pasted-link-checked',payload=>{
   // Compatibility only for old bridge or renderer fixtures without the scoped API.
   if(!api?.CheckPastedLinksInReview&&currentCheck&&dialog.open)checkResult(currentCheck,payload?.index,payload?.row);
 });
 window.runtime?.EventsOn?.('downloads:review-link-checked',payload=>{
   if(currentCheck&&dialog.open&&payload?.session===currentCheck.session&&payload?.revision===currentCheck.revision)checkResult(currentCheck,payload.index,payload.row);
 });
 async function check(requested){
   if(lockAll()||parsing||!requested.length)return;
   const filtered=requested.filter(canCheck);if(!filtered.length)return;
   const batch={rows:filtered.slice(0,cap),checked:new Set(),session:sessionID,generation,revision:++checkSerial};
   currentCheck=batch;
   for(const row of batch.rows)row.checking=true;
   feedback('');
   sync();
   try{
     const links=batch.rows.map(row=>row.url);const found=api?.CheckPastedLinksInReview?await call('CheckPastedLinksInReview',links,batch.session,batch.revision):await call('CheckPastedLinks',links);
     if(currentCheck!==batch||!dialog.open)return;
     if(!Array.isArray(found))throw new Error('The availability check did not return results.');
     found.forEach((value,i)=>checkResult(batch,i,value));
     for(const [i,row] of batch.rows.entries()){
       if(!batch.checked.has(i)){row.checking=false;applyResults(row,{status:'unknown',reason:'The check did not return a result for this link.'});}
     }
     const more=remainingChecks().length;
     feedback(more?`Checked ${batch.rows.length} links. ${more} remain. Use Check all to check up to ${cap} more.`:`Checked ${batch.rows.length} link${batch.rows.length===1?'':'s'}. File downloads were not tested.`);
   }catch(error){
     if(dialog.open&&currentCheck===batch)feedback(error?.message||String(error),true);
   }finally{
     if(currentCheck===batch){
       for(const row of batch.rows)row.checking=false;
       currentCheck=null;
       sync();
     }
   }
 }
 const pendingImport=document.createElement('button');pendingImport.type='button';pendingImport.className='secondary-btn';pendingImport.hidden=true;pendingImport.onclick=()=>{if(dialog.open||submitting||window.ywdMediaBatchSubmitting?.()||!heldPending.length)return;const next=heldPending.shift();pendingImport.hidden=!heldPending.length;void open(...next)};dialog.before(pendingImport);
 function cleanupClosedReview(){
   // Native dialog close dispatch is asynchronous. Finalize the closed session
   // before a new showModal can overwrite its capture envelope or timers.
   if(dialog.open||!reviewSessionActive)return;
   reviewSessionActive=false;
   const opener=openingFocus,closedSession=sessionID;openingFocus=null;
   // Native dialog close normally restores the invoking control. If a
   // desktop WebView rebuild left focus on its host/body, repair only that
   // case, and never steal a real focus target or a newly opened modal.
   requestAnimationFrame(()=>{
    if(dialog.open||sessionID!==closedSession||document.querySelector('dialog:modal'))return;
    const active=document.activeElement;
    if(active&&active!==document.body&&active!==document.documentElement&&!dialog.contains(active))return;
    const candidate=opener?.isConnected&&opener.getClientRects().length&&!opener.matches(':disabled')?opener:$('new-download');
    if(candidate?.getClientRects().length&&!candidate.matches(':disabled'))candidate.focus({preventScroll:true});
   });
   if(heldPending.length){pendingImport.hidden=false;pendingImport.textContent=heldPending.length+' browser import'+(heldPending.length>1?'s':'')+' waiting — Review';}
   clearTimeout(timer);clearTimeout(ruleTimer);ruleSerial++;generation++;if(currentCheck&&api?.CancelPastedLinkCheck)void api.CancelPastedLinkCheck(currentCheck.session,currentCheck.revision).catch(()=>{});currentCheck=null;parsing=false;
   const canceled=captureEnvelope,committed=captureCommitted;
   captureEnvelope=null;captureCommitted=false;captureSettings.hidden=true;
   if(canceled){
     rememberCapture(canceled.requestId);
     if(!committed&&!submitting&&api?.CancelBrowserCapture)void api.CancelBrowserCapture(canceled.requestId).catch(e=>{finishedCaptures.delete(canceled.requestId);report(e?.message||String(e))});
   }
 }
 const close=()=>{if(!submitting&&!choosing&&!window.ywdMediaBatchSubmitting?.()){dialog.close();cleanupClosedReview()}};
 async function open(forceClipboard=false,browserUrl='',browserRows=null,capture=null){
   if(window.ywdMiniRestore)await window.ywdMiniRestore();
   cleanupClosedReview();
   if(capture&&(finishedCaptures.has(capture.requestId)||heldPending.some(entry=>entry[3]?.requestId===capture.requestId)))return true;
   if(dialog.open){if(browserUrl||browserRows){if(capture&&(captureEnvelope?.requestId===capture.requestId||heldPending.some(entry=>entry[3]?.requestId===capture.requestId)))return true;heldPending.push([forceClipboard,browserUrl,browserRows,capture]);draftPending.hidden=false;draftPending.textContent=heldPending.length+' browser import'+(heldPending.length>1?'s':'')+' waiting separately. Finish this review first.';return true}if(!lockAll())input.focus();return false;}
   if(submitting||window.ywdMediaBatchSubmitting?.())return false;
   if(document.querySelector('dialog[open]:not(.v2-queues-page)'))return false;
   window.ywdResetClosedInlineMedia?.();window.ywdResetClosedBatchReview?.();
   clearPendingFeedback();duplicateAction='';renameFrom=null;hideDuplicate();
   sessionID=newID();collapseDirectAfterParse=false;previewExpanded=false;composing=false;rulesEnabled=rulesLoading=false;rulePreview=null;captureEnvelope=capture;captureCommitted=false;captureSettings.hidden=!capture;capturePriority.value='normal';syncCustomSelect(capturePriority);if(capture){captureInfo.textContent='Review this download once in You Want Download. Cancel leaves it unstarted.'+(capture.length?' Reported size: '+formatSize(capture.length)+'.':'')}
   browserBatch=Array.isArray(browserRows);
   browserReview=Boolean(browserUrl||browserRows);
   dialog.classList.toggle('browser-batch',browserBatch);
   stage.hidden=browserBatch||Boolean(captureEnvelope);dialog.classList.remove('paste-editing-link');
   $('dialog-heading').textContent=captureEnvelope?'Import download':browserBatch?'Review browser downloads':'Add links';
   $('paste-heading-description').textContent=captureEnvelope?'Choose destination, queue and priority, then confirm the download.':browserBatch?'Choose the files you want to download or save to a queue.':'Paste links to review them and start the ones you choose.';
   dialog.querySelector('.paste-heading [data-paste-dismiss]').setAttribute('aria-label',browserBatch?'Close browser download review':'Close Add links');
   batchMode.hidden=true;
   form.reset();timingExplicit=false;draftPending.hidden=!heldPending.length;timing=(state.settings.defaultDownloadTiming||localStorage.getItem('ywd.v3.defaultDownloadTiming'))==='list'?'list':'now';operationID=operationSignature='';closeTiming();organization.reset();organizationPanel.open=false;folderOverride='';rows=[];groups=[];rowsUI.replaceChildren();
   if(canQueue()){
     queuePicker.replaceChildren();
     for(const q of state.queues||[]){
       const timed=Boolean(q.scheduledAt||q.weeklySchedule||q.stopAt);
       const opt=new Option(q.name+(timed?' (scheduled)':''),q.id);opt.disabled=false;queuePicker.append(opt);
     }
     const first=[...queuePicker.options].find(o=>!o.disabled);
     queuePicker.value=first?.value||'';
   }
   savedFolder=String(designV2()&&!preview&&!historyBoot.settingsReady?'':state.settings.downloadDirectory||'');
   separateInstallerFolder=Boolean(state.settings.separatePrograms&&state.settings.programsDirectory);
   renderDestination();
   currentCheck=null;submitting=choosing=false;
   resetAdvanced();parsing=false;feedback('');sync();
   const token=++generation;
   openingFocus=document.activeElement;dialog.showModal();resizeSoon();reviewSessionActive=true;resetRules();if(captureEnvelope){ruleRegion.hidden=true;themeSelect(capturePriority).focus();$('add-schedule').closest('label').hidden=true}else { $('add-schedule').closest('label').hidden=false;if(!browserBatch)input.focus();}
   if(browserRows){
     input.value=browserRows.map(row=>row.url).join('\n');
     rows=browserRows.map((value,i)=>{const row=rowUI(value,i);row.selected=browserRows.length===1&&eligible(row);return row});
     groupMultipart();sync();
     parsing=true;sync();try{await classifyRows(token)}catch(_){}finally{if(dialog.open&&generation===token){parsing=false;sync()}}
     if(dialog.open&&generation===token)(rows.length===1?buttonStart:$('paste-select-all')).focus();
     return true;
   }
   if(browserReview){
     input.value=browserUrl;stage.hidden=true;
     // This exact URL was explicitly selected in the browser and validated by
     // the native inbox. The prose parser would trim edge punctuation, which
     // can change a signed link. Submission still validates on the backend.
     rows=[rowUI({url:browserUrl,status:'valid'},0)];
     sync();
     if(!captureEnvelope){parsing=true;sync();try{await classifyRows(token,true)}catch(_){}finally{if(dialog.open&&generation===token){parsing=false;sync()}}}
     return true;
   }
   if(!forceClipboard&&(state.settings.autoPaste===false||(designV2()&&!preview&&!historyBoot.settingsReady)))return true;
   try {
     const copied=await call('Clipboard');
     if(dialog.open&&generation===token&&!input.value&&typeof copied==='string'&&(forceClipboard||/https?:\/\//i.test(copied))){
       if(pasteBytes.encode(copied).length>maxPasteBytes){
         feedback('Clipboard text exceeds 1 MiB. Split it into smaller batches.',true);
         return true;
       }
       input.value=copied.trim();
       if(input.value){collapseDirectAfterParse=forceClipboard;input.select();scheduleReview();}
     }
   }catch(error){if(forceClipboard&&dialog.open&&generation===token)feedback(error?.message||String(error),true);}
   return true;
 }
 window.openPastedDownloads=open;
 window.ywdOpenExplicitLink=async raw=>{if(dialog.open){if(!lockAll())input.focus();feedback('Finish or cancel this draft before opening another link.');return false}if(!await open(false))return false;collapseDirectAfterParse=true;input.value=String(raw);input.dispatchEvent(new Event('input',{bubbles:true}));input.focus();return true};
 window.addEventListener('ywd:startup-settings',()=>{
   if(!dialog.open)return;
   savedFolder=String(state.settings.downloadDirectory||'');
   separateInstallerFolder=Boolean(state.settings.separatePrograms&&state.settings.programsDirectory);
   renderDestination();sync();
 });
 const editing=target=>target instanceof Element&&(
   target.isContentEditable||Boolean(target.closest('textarea,select,[role="textbox"],[role="combobox"]'))||
   (target instanceof HTMLInputElement&&!['button','checkbox','radio','range','reset','submit','image','color','file','hidden'].includes(target.type))
 );
 // Only intercept paste on the app surface. An active editor or modal owns its
 // normal paste, including when the Add URLs dialog is already displaying text.
 document.addEventListener('keydown',event=>{
   if(event.defaultPrevented||event.isComposing||event.repeat||event.altKey||event.shiftKey||
      !(event.ctrlKey||event.metaKey)||event.key.toLowerCase()!=='v'||
      document.querySelector('dialog[open]:not(.v2-queues-page)')||event.composedPath().some(editing)||editing(document.activeElement))return;
   event.preventDefault();
   void open(true);
 });
 window.openYwdSingleLink=async url=>{
   if(!api?.AddReviewedDownloads||typeof url!=='string'||url.length>2048||!/^https?:\/\//i.test(url)||/[\u0000-\u0020\u007f\\]/u.test(url))return false;
   try{const parsed=new URL(url);if(!parsed.hostname||parsed.username||parsed.password)return false}catch{return false}
   // A closed app may have a pending inbox item as it hydrates saved settings.
   await window.ywdStartupReady;
   return open(false,url);
 };
 window.openYwdCapturedLink=async envelope=>{
   if(!envelope||typeof envelope.requestId!=='string'||!Array.isArray(envelope.links)||envelope.links.length!==1)return false;
   await window.ywdStartupReady;
   return open(false,envelope.links[0],null,envelope);
 };
 window.openYwdBrowserBatch=async urls=>{
   if(!api?.ReviewBatch||!api?.AddReviewedDownloads)return false;
   await window.ywdStartupReady;
   const reviewed=await call('ReviewBatch',urls);
   if(!Array.isArray(reviewed)||!reviewed.length)return false;
   const result=reviewed.map((entry,i)=>({
     url:typeof entry.url==='string'?entry.url:urls[i],
     reason:entry.error||'',
     status:entry.error==='Duplicate link'?'duplicate':entry.error?'invalid':'valid'
   }));
   return open(false,'',result);
 };
 dialog.addEventListener('click',e=>{if(e.target===dialog)close()});
 // Native Chromium dialog traversal can otherwise move focus through the
 // WebView host/browser chrome when wrapping after the last control or before
 // the first. Keep only the Add links modal's boundary traversal inside it.
 // Internal tab order, arrow keys and text editing remain native. A nested
 // modal owns its keyboard navigation; never interfere with another dialog.
 document.addEventListener('keydown',e=>{
   if(e.key!=='Tab'||e.ctrlKey||e.altKey||e.metaKey||e.defaultPrevented||!dialog.open||!dialog.matches(':modal')||document.querySelectorAll('dialog:modal').length!==1)return;
   // Closed details content may still expose layout rectangles in Chromium;
   // only its summary participates in native sequential focus.
   const withinOpenDetails=node=>{for(let details=node.closest('details:not([open])');details;details=details.parentElement?.closest('details:not([open])')){if(!details.querySelector(':scope > summary')?.contains(node))return false}return true};
   const stops=[...dialog.querySelectorAll('button,input,select,textarea,a[href],summary,[tabindex],[contenteditable="true"]')].filter(node=>node.tabIndex>=0&&!node.matches(':disabled')&&!node.closest('[inert]')&&withinOpenDetails(node)&&node.getClientRects().length&&getComputedStyle(node).visibility==='visible');
   // The browser treats a named radio group as one tab stop. Respect that
   // order at the boundary, as well as explicit positive tab indices.
   const ordered=stops.filter(node=>!node.matches('input[type="radio"][name]')||node.checked||!stops.some(other=>other!==node&&other.matches('input[type="radio"]')&&other.name===node.name&&other.form===node.form&&other.checked))
     .sort((a,b)=>(a.tabIndex||Number.MAX_SAFE_INTEGER)-(b.tabIndex||Number.MAX_SAFE_INTEGER));
   if(!ordered.length)return;
   const first=ordered[0],last=ordered[ordered.length-1],active=document.activeElement;
   if(e.shiftKey&&(active===first||!dialog.contains(active)||active===dialog)){e.preventDefault();last.focus()}
   else if(!e.shiftKey&&(active===last||!dialog.contains(active)||active===dialog)){e.preventDefault();first.focus()}
 });
 dialog.addEventListener('cancel',e=>{if(!menu.hidden){e.preventDefault();closeTiming();arrow.focus();return}if(submitting||choosing||window.ywdMediaBatchSubmitting?.())e.preventDefault()});
 dialog.addEventListener('close',cleanupClosedReview);
 dialog.querySelectorAll('[data-paste-dismiss]').forEach(button=>button.addEventListener('click',close));
 input.addEventListener('paste',()=>{collapseDirectAfterParse=true});
 input.addEventListener('compositionstart',()=>{composing=true;clearTimeout(timer);generation++;parsing=true;sync()});
 input.addEventListener('compositionend',()=>{composing=false;scheduleReview()});
 input.addEventListener('input',e=>{resizeSoon();if(!composing&&!e.isComposing)scheduleReview()});
 new MutationObserver(()=>{if(dialog.open)sync();resizeSoon()}).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
 // A multiline Enter must remain native. Ctrl+Enter advances the draft only;
 // a direct transfer still requires a separate explicit confirmation.
 function continueEntry(){
   if(!dialog.open||lockAll()||stage.hidden||!selectedRows().length)return;
   if(parsing){continueRevision=generation;return}
   if(selectedRows().some(r=>!r.mediaClass)&&api?.ClassifyLinks)return;
   if(rows.length===1&&selectedFiles().length===1&&!browserBatch){stage.hidden=true;dialog.classList.remove('paste-editing-link');sync();(buttonStart.disabled?editLink:buttonStart).focus();return}
   if(selectedMedia().length&&!buttonStart.disabled){form.requestSubmit(buttonStart);return}
   if(!buttonStart.disabled)buttonStart.focus();
 }
 input.addEventListener('keydown',e=>{
   if(e.key!=='Enter'||(!e.ctrlKey&&!e.metaKey)||e.altKey||e.shiftKey||e.isComposing)return;
   e.preventDefault();e.stopPropagation();
   if(e.repeat||!input.value.trim()||lockAll())return;
   if(parsing){continueRevision=generation;return}
   continueEntry();
 });
 $('add-schedule').addEventListener('input',sync);
 for(const field of [$('paste-now'),queueChoice,queuePicker])field.addEventListener('input',sync);
 queuePicker.addEventListener('change',sync);
 filters.addEventListener('change',sync);
 checkAll.addEventListener('click',()=>{
   const fresh=remainingChecks();
   void check(fresh.length?fresh:rows.filter(r=>addable(r)&&canCheck(r)));
 });
 selectAll.addEventListener('change',()=>{
   for(const row of rows){if(addable(row))row.selected=selectAll.checked;}
   sync();
 });
 function suggestedDirectory(){const picked=selectedFiles();const name=picked.length===1?safeFileName(picked[0].url):'';return !folderOverride&&separateInstallerFolder&&picked.length===1&&/\.(?:exe|msi|msix|appx|deb|rpm|dmg|pkg|appimage|apk)$/i.test(name)?state.settings.programsDirectory:savedFolder}
 const organization=window.ywdFolderOrganization.make(()=>folderOverride||suggestedDirectory(),()=>{
   const entries=rows.filter(r=>r.selected&&addable(r));if(entries.length!==1)return '';
   if($('add-filename').value.trim())return $('add-filename').value.trim();
   try{return decodeURIComponent(new URL(entries[0].url).pathname.split('/').pop())}catch{return ''}
 },()=>{rulePreview=null;sync()});
 const organizationPanel=document.createElement('details');organizationPanel.className='paste-folder-options';const organizationSummary=document.createElement('summary');organizationSummary.textContent='Organize into subfolders';organizationPanel.append(organizationSummary,organization.row);folder.closest('label').parentElement.after(organizationPanel);
 folder.setAttribute('dir','ltr');
 const directoryTail=el('span','paste-directory-tail');directoryTail.setAttribute('aria-hidden','true');directoryTail.dataset.noTranslate='';
 folder.after(directoryTail);folder.parentElement.classList.add('paste-destination-label');
 const shortDirectory=path=>{
   const parts=path.split(/[\\/]+/).filter(Boolean);
   if(parts.length<=2)return path;
   const volume=/^[a-z]:$/i.test(parts[0])?parts[0]+' / … / ':path.startsWith('/')?'… / ':'… / ';
   return volume+parts.slice(-2).join(' / ');
 };
 $('browse-directory').querySelector('span').textContent='Change';
 $('browse-directory').setAttribute('aria-label','Change folder');
 const copyPath=el('button','secondary-btn paste-copy-path','Copy destination path');copyPath.type='button';copyPath.onclick=async()=>{try{const path=proposedPath()||folder.value;if(window.runtime?.ClipboardSetText){if(await window.runtime.ClipboardSetText(path)===false)throw Error()}else await navigator.clipboard.writeText(path);feedback('Path copied.')}catch{feedback('Could not copy the path.',true)}};organizationPanel.append(copyPath);
 // A readonly field follows the currently proposed folder. It is not input to
 // submission; the user's explicit folder and the rule decision remain separate.
 function displayDirectory(){
   const base=organization.valid()?organization.value():folderOverride||suggestedDirectory();
   const draft=ruleState(),decision=rulePreview?.key===draft?.key&&ruleChoice.checked?rulePreview?.decision:null;
   return String((organization.valid()?effectiveDirectory():'')||decision?.destination||base||'');
 }
 function proposedPath(){
   const dir=displayDirectory(),picked=selectedRows();
   if(!dir||picked.length!==1||picked[0].media)return dir;
   const name=(advancedEligible()&&$('add-filename').value.trim())||safeFileName(picked[0].url);
   if(!name||/[\\/<>:"|?*\u0000-\u001f]/u.test(name))return dir;
   return dir.replace(/[\\/]+$/,'')+(/[\\]/.test(dir)||/^[A-Za-z]:/.test(dir)?'\\':'/')+name;
 }
 function effectiveDirectory(){return organization.mode.value==='direct'?folderOverride:organization.value()}
 function renderDestination(){
   folder.value=displayDirectory();
   folder.title=proposedPath()||folder.value;organization.render();
   directoryTail.textContent=shortDirectory(folder.value);
   directoryTail.hidden=!folder.value;
   // The destination is displayed once, outside the disclosure. Keep only the
   // subfolder validation error there. The proposed full path is available
   // through the explicitly labelled copy action and keyboard selection.
   organization.row.querySelector('p').hidden=organization.valid();
   copyPath.disabled=!folder.value||!organization.valid();
   copyPath.title=proposedPath()||folder.value;
   $('paste-defaults').textContent=folderOverride?'For this download only.':separateInstallerFolder?'Installers use their saved folder.':'';
 }
 $('paste-reset-folder').addEventListener('click',()=>{folderOverride='';organization.reset();renderDestination();sync();$('browse-directory').focus()});
 $('browse-directory').addEventListener('click',async()=>{
   if(lockAll())return;
   choosing=true;sync();
   try{const dir=await call('ChooseDirectory');if(dir&&dialog.open){folderOverride=dir;renderDestination();}}
   catch(error){feedback(error?.message||String(error),true);}
   finally{choosing=false;sync();}
 });
 const duplicateBox=$('paste-duplicate');
 let duplicateAction='',duplicateID='',duplicateURL='',renameFrom=null;
 const hideDuplicate=()=>{duplicateBox.hidden=true;duplicateID='';duplicateURL='';};

 form.addEventListener('input',e=>{hideDuplicate();if(e.target.matches('#add-filename,#add-schedule,#add-checksum'))sync()});
 $('paste-duplicate-cancel').onclick=()=>{hideDuplicate();$('paste-start').focus();};
 $('paste-duplicate-keep').onclick=()=>{duplicateAction='keep';form.requestSubmit();duplicateAction='';};
 $('paste-duplicate-rename').onclick=()=>{
   hideDuplicate();advanced.open=true;
   const field=$('add-filename');field.focus();field.select();
   renameFrom=field.value.trim();
 };
 $('paste-duplicate-relink').onclick=()=>{
   const id=duplicateID,url=duplicateURL;
   if(!id||!url)return;
   dialog.close();
   switchView('all',()=>openPropertiesSurface(id,url));
 };
 form.addEventListener('submit',async e=>{
   e.preventDefault();
   if(lockAll()||parsing||buttonStart.disabled||!selectedRows().length||dialog.classList.contains('next-inline-mixed'))return;
   const token=generation;
   // Classify all selected links again before admission if any previous result
   // is missing. Never fall through to ordinary download after a failed check.
   if(!captureEnvelope&&api?.ClassifyLinks&&selectedRows().some(r=>!r.mediaClass)){
     submitting=true;sync();
     try{await classifyRows(token)}
     catch(_){return}
     finally{submitting=false;sync()}
     if(!dialog.open||generation!==token)return;
   }
   const media=selectedMedia(),picked=selectedFiles();
   if(media.length>1||(picked.length&&media.length)){
     if(!organization.valid()||(canQueue()&&queueChoice.checked&&!queuePicker.value))return;
     const options={timing:window.ywdReviewTiming(),directory:effectiveDirectory()||suggestedDirectory(),queueId:canQueue()&&queueChoice.checked?queuePicker.value:'',queues:(state.queues||[]).map(q=>({id:q.id,name:q.name,scheduledAt:q.scheduledAt,weeklySchedule:q.weeklySchedule,stopAt:q.stopAt,running:queueAdmissionRunning(q)})),
       onAccepted:urls=>{if(generation!==token||!dialog.open)return;const accepted=new Set(urls);for(const row of rows)if(accepted.has(row.url)){row.status='submitted';row.selected=false;}sync();},
       onBack:()=>{if(dialog.open&&generation===token){sync();buttonStart.focus();}}};
     if(!window.ywdMixedBatchOpen?.(selectedRows().map(r=>r.url),options))feedback('Mixed review unavailable. Retry after finishing the current media inspection; no downloads were started.',true);
     return;
   }
   if(!picked.length&&media.length===1){void configureMedia(media[0],token);return}
   if(!picked.length&&media.length>1){
     if(api?.StartMediaBatch&&window.ywdMediaBatchOpen){dialog.close();window.ywdMediaBatchOpen(media.map(r=>r.url));}
     else feedback('Configure media links individually in this review.',true);
     return;
   }
   if(!picked.length||(canQueue()&&queueChoice.checked&&!queuePicker.value)||!form.reportValidity())return;
   const keepMediaDraft=media.length>0;
   const keepDraft=()=>{for(const r of picked){r.status='submitted';r.selected=false;}sync();feedback('Direct files added. Configure the remaining media links when ready.');};
   const single=advancedEligible()&&!(canQueue()&&queueChoice.checked);
   const schedule=$('add-schedule'), startAt=single&&!captureEnvelope&&timing==='now'?schedule.value:'';
   let scheduledAt='';
   if(startAt){
     const date=new Date(startAt);
     const [day,clock]=startAt.split('T');
     const [y,m,d]=day.split('-').map(Number),[h,minute]=clock.split(':').map(Number);
     // Date silently advances times skipped by a daylight-saving transition.
     if(!Number.isFinite(date.getTime())||date.getFullYear()!==y||date.getMonth()+1!==m||date.getDate()!==d||date.getHours()!==h||date.getMinutes()!==minute){
       feedback('That local time does not exist. Choose a time after the clock change.',true);
       schedule.focus();
       return;
     }
     scheduledAt=date.toISOString();
   }
   const newName=$('add-filename').value.trim();
   const action=duplicateAction||(single&&renameFrom!==null&&newName&&newName!==renameFrom?'rename':'');
   duplicateAction='';renameFrom=null;
   const choice=action?{duplicateAction:action}:{};
   const data={...choice,hold:timing==='list',url:picked[0].url,fileName:$('add-filename').value.trim(),directory:effectiveDirectory(),scheduledAt,sha256:$('add-checksum').value.trim()};
   const customized=single&&(data.fileName||data.scheduledAt||data.sha256);data.operationId=requestOperation(customized?data:{urls:picked.map(r=>r.url),directory:effectiveDirectory(),hold:data.hold,queueId:timing==='queue'?queuePicker.value:'',...choice});
   let smart=null;
   const ruleDraft=ruleState();
   if(ruleDraft){
     if(rulePendingKey||rulePreview?.key!==ruleDraft.key||rulePreview.error||rulePreview.decision?.blockingReason){sync();return;}
     const decision=rulePreview.decision;
     if(decision?.matchedRuleIds?.length)smart={download:{...data,queueId:ruleDraft.context.queueId},context:ruleDraft.context,previewFingerprint:decision.fingerprint};
   }

   const background=designV2()&&!preview&&!captureEnvelope&&!keepMediaDraft, submittedView=view;
   submitting=true;feedback('');sync();
   if(background){
     dialog.close('pending');
     pendingRequest={id:++pendingSerial,name:pendingName(picked,single?data.fileName:'')};
     pendingFeedback('Waiting for confirmation…');
   }
   try{
     if(captureEnvelope){
       if(!api?.ConfirmBrowserCapture)throw Error('Browser capture acceptance is not available in this build.');
       const captured=await call('ConfirmBrowserCapture',captureEnvelope.requestId,{hold:data.hold,directory:data.directory,fileName:data.fileName,sha256:data.sha256,duplicateAction:data.duplicateAction||'',priority:capturePriority.value,queueId:canQueue()&&queueChoice.checked?queuePicker.value:''});
       if(captured?.state!=='desktop')throw Error('Browser capture was not accepted.');
       captureCommitted=true;if(dialog.open)dialog.close();clearPendingFeedback();switchView('all');report('Browser download accepted by You Want Download.');return;
     }
     if(smart){const applied=await call('AddSmartDownload',smart);if(!applied?.id)throw Error('Smart rule did not return a download ID.');if(dialog.open)dialog.close();clearPendingFeedback();switchView('all');report(applied.warnings?.length?applied.warnings.join(' · '):'Download added with confirmed smart rules.');return;}
     if(canQueue()&&queueChoice.checked){
       const queueId=queuePicker.value;
       if(!queueId)throw new Error('Create a queue in Queues first.');
       const request={urls:picked.map(r=>r.url),directory:effectiveDirectory(),queueId,...choice};const saved=await call('AddReviewedDownloads',{...request,operationId:data.operationId});
       if(!saved)throw new Error('No downloads were added to the queue.');
       if(keepMediaDraft){keepDraft();}else if(dialog.open)dialog.close();
       clearPendingFeedback();
       report(`${picked.length} download${picked.length===1?'':'s'} saved to queue. Open Queues to start.`);
       return;
     }
     const ids=customized?[await call('Add',data)]:await call('AddReviewedDownloads',{urls:picked.map(r=>r.url),directory:effectiveDirectory(),hold:data.hold,operationId:data.operationId,...choice});
     if(!Array.isArray(ids)||ids.length===0)throw new Error('No downloads were added.');
     if(keepMediaDraft){keepDraft();return;}
     if(dialog.open)dialog.close();
     clearPendingFeedback();
     if(!background||view===submittedView){
       const confirmed=ids.length===1&&state.items.some(item=>item.id===ids[0]);
       selectOnly(ids.length===1&&(!background||confirmed)?ids[0]:null);
       switchView('all');
     }
     report(data.hold?'Added to list. Ready to start.':data.scheduledAt&&customized?'Download scheduled.':`${ids.length} download${ids.length===1?'':'s'} added. Downloads start as slots become available.`);
   }catch(error){
     const message=error?.message||String(error);
     const duplicate=/^YWD_DUPLICATE:([0-9a-f]{32}|-)$/.exec(message);
     if(!duplicate){feedback(message,true);if(background)pendingFeedback('Download request failed.',true);return;}
     duplicateURL=picked.length===1?picked[0].url:'';
     const item=state.items.find(i=>i.id===duplicate[1]);
     duplicateID=duplicateURL&&item&&item.url!==duplicateURL&&['queued','paused','error'].includes(item.status)&&!item.queueHeld?item.id:'';
     $('paste-duplicate-relink').hidden=!duplicateID;
     $('paste-duplicate-rename').hidden=!single;
     duplicateBox.hidden=false;
     if(background)pendingFeedback('A download already exists.',true);
     else $('paste-duplicate-cancel').focus();
   }
   finally{submitting=false;sync();}
 });
})();
