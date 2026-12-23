(() => {
 'use strict';
 const api=window.go?.main?.App, root=document.documentElement;
 const panel=document.createElement('section');
 panel.id='mini-mode-panel';
 panel.setAttribute('aria-label','Mini Mode');
 panel.hidden=true;
 panel.innerHTML=`
 <header class="mini-heading">
  <span class="mini-title" title="Drag to move"><span class="app-brand mini-brand" aria-hidden="true"><img src="application-brand.png" alt="" width="24" height="24" draggable="false"></span><strong>Mini Mode</strong></span>
  <div class="mini-header-actions">
   <button id="mini-top" type="button" class="mini-icon" title="Always on top" aria-label="Always on top" aria-pressed="false"><svg aria-hidden="true" viewBox="0 0 24 24"><path d="m8 3 8 0-1 6 3 4v2h-5v6l-2-2v-4H6v-2l3-4-1-6Z"/></svg></button>
   <button id="mini-restore" type="button" class="mini-restore" title="Restore main window" aria-label="Restore main window"><svg aria-hidden="true"><use href="#i-window-restore"/></svg><span>Restore</span></button>
  </div>
 </header>
 <div class="mini-content">
  <p id="mini-idle" hidden>No active downloads · 0 B/s</p>
  <div class="mini-summary">
   <div><small>Total download speed</small><strong id="mini-speed" dir="ltr">—</strong></div>
   <span id="mini-active">Loading…</span>
  </div>
  <div class="mini-transfer" id="mini-transfer">
   <div class="mini-transfer-title"><bdi id="mini-filename" data-no-translate></bdi><span id="mini-job-status"></span></div>
   <div class="mini-progress"><progress id="mini-progress" max="100" aria-label="Current download progress"></progress><span id="mini-percent"></span></div>
  </div>
  <div class="mini-footer"><span class="mini-secondary"><bdi id="mini-other" data-no-translate hidden></bdi><span id="mini-message" role="status"></span></span><button type="button" class="secondary-btn" id="mini-action" hidden><svg aria-hidden="true"><use id="mini-action-icon" href="#i-pause"/></svg><span id="mini-action-label">Pause</span></button></div>
 </div>`;
 document.body.append(panel);
 const get=id=>document.getElementById(id);
 let active=false, switching=false, pinned=false, busy=false, currentID='', preferredID='', known=false, items=[];
 let waiting=[],pendingAction=null;
 let requestedCompact=false,compactPending=false,compactApplied=false;
 async function reconcileCompact(){
   if(!active||!api?.SetMiniModeCompact||compactPending||requestedCompact===compactApplied)return;
   compactPending=true;const wanted=requestedCompact;
   try{const response=await api.SetMiniModeCompact(wanted);if(active&&response?.enabled)compactApplied=wanted;}
   catch{/* Keep the usable shell if the platform rejects resize. Retry on
          an actual idle/active transition, not on every state sample. */compactApplied=wanted;return;}
   finally{compactPending=false;}
   if(active&&requestedCompact!==compactApplied)void reconcileCompact();
 }
 function clearPending(){clearTimeout(pendingAction?.timer);pendingAction=null;busy=false}
 function checkPending(){if(!known||!pendingAction)return;const job=items.find(i=>i.id===pendingAction.id);if(!job||job.queueHeld||job.status!==pendingAction.from){clearPending()}}
 const finishSwitch=()=>{switching=false;const ready=waiting;waiting=[];for(const resolve of ready)resolve()};
 const rawLabels=new Map();
 const label=(id,value)=>{if(rawLabels.get(id)!==value){rawLabels.set(id,value);get(id).textContent=value}};
 const formatSpeed=n=>{
  if(!Number.isFinite(n)||n<=0)return '0 B/s';
  const unit=Math.min(3,Math.floor(Math.log(n)/Math.log(1024)));
  return (n/1024**unit).toFixed(unit?1:0)+' '+['B/s','KiB/s','MiB/s','GiB/s'][unit];
 };
 function isActionable(i){return i&&!i.queueHeld&&['downloading','paused'].includes(i.status)}
 function render(){
  if(!active)return;
  const running=known?items.filter(i=>i.status==='downloading'&&!i.queueHeld):[];
  label('mini-speed',known?formatSpeed(running.reduce((n,i)=>n+(Math.max(0,Number(i.speed)||0)),0)):'—');
  label('mini-active',known?running.length+' active':'Loading…');
  const selected=known&&(items.find(i=>i.id===preferredID&&isActionable(i))||running.find(i=>i.id===currentID)||running[0]||
    items.find(i=>i.id===currentID&&!i.queueHeld&&i.status==='paused')||items.find(i=>i.status==='paused'&&!i.queueHeld));
  currentID=selected?.id||'';
  const transfer=get('mini-transfer'),progress=get('mini-progress'),action=get('mini-action');
  const idle=known&&!selected;
  panel.dataset.idle=String(idle);get('mini-idle').hidden=!idle;transfer.hidden=!selected;
  panel.querySelector('.mini-summary').hidden=idle;
  requestedCompact=idle;void reconcileCompact();
  const other=selected&&running.find(i=>i.id!==selected.id);
  get('mini-other').hidden=!other;
  if(other){const name=String(other.fileName||'Unnamed download');label('mini-other',name);get('mini-other').title=name;}
  action.hidden=!selected;
  if(!selected){
   if(!busy)label('mini-message',known?'':'Loading transfer summary…');
   return;
  }
  const name=String(selected.fileName||'Unnamed download');
  label('mini-filename',name);get('mini-filename').title=name;
  label('mini-job-status',selected.status==='paused'?'Paused':'Downloading');
  const total=Number(selected.total),done=Number(selected.downloaded);
  const knownSize=total>0&&Number.isFinite(total)&&Number.isFinite(done)&&done>=0;
  progress.hidden=!knownSize&&selected.status!=='downloading';
  if(knownSize){const percent=Math.min(100,Math.max(0,100*done/total));progress.value=percent;label('mini-percent',Math.floor(percent)+'%');}
  else {progress.removeAttribute('value');label('mini-percent','Size unknown');}
  const resume=selected.status==='paused';
  label('mini-action-label',resume?'Resume':'Pause');get('mini-action-icon').setAttribute('href',resume?'#i-play':'#i-pause');
  action.disabled=busy||!api?.[resume?'Resume':'Pause'];
  const more=running.length-Number(selected.status==='downloading')-Number(!!other);
  if(!busy)label('mini-message',more>0?'+'+more+' more active':'');
 }
 // Called with existing renderer snapshot by renderCounts, including
 // hydration completeness. No second poll, engine, or copied job state.
 window.ywdMiniUpdate=(next,complete=true)=>{items=Array.isArray(next)?next:[];known=Boolean(complete);checkPending();render()};
 function status(next,expected){
  if(typeof next?.enabled!=='boolean'||next.enabled!==expected)throw new Error('Mini Mode did not switch.');
  active=next.enabled;pinned=Boolean(next.alwaysOnTop);
  requestedCompact=false;compactApplied=false;
  panel.hidden=!active;root.toggleAttribute('data-mini-mode',active);
  get('mini-top').setAttribute('aria-pressed',String(pinned));
  if(active)render()
 }
 async function transition(enabled){
  if(!enabled){while(switching)await new Promise(resolve=>waiting.push(resolve));}
  if(active===enabled)return true;
  if(switching||!api?.SetMiniMode)return false;
  if(enabled&&document.querySelector('dialog[open]'))return false;
  switching=true;
  const restoreFocus=document.activeElement;
  get('mini-restore').disabled=true;
  try {
   const result=await api.SetMiniMode(enabled,false);
   status(result,enabled);
   if(!enabled){
    preferredID='';currentID='';
    const command=document.querySelector('[data-mini-open],#mini-mode-open');
    if(command?.isConnected)command.focus();else if(restoreFocus?.isConnected&&!panel.contains(restoreFocus))restoreFocus.focus();
   }
   return true;
  }catch(e){if(active)label('mini-message',e?.message||'Could not restore the main window.');return false}
  finally{finishSwitch();get('mini-restore').disabled=false;if(active&&enabled)get('mini-restore').focus();}
 }
 window.ywdMiniOpen=()=>transition(true);
 window.ywdMiniRestore=()=>transition(false);
 get('mini-restore').addEventListener('click',()=>void window.ywdMiniRestore());
 get('mini-top').addEventListener('click',async()=>{
  if(!active||switching||!api?.SetMiniModePin)return;
  switching=true;get('mini-top').disabled=true;
  try{
   const next=await api.SetMiniModePin(!pinned);
   if(next?.enabled!==true)throw new Error('Pin did not change.');
   pinned=Boolean(next.alwaysOnTop);get('mini-top').setAttribute('aria-pressed',String(pinned));
  }catch(e){label('mini-message',e?.message||'Could not change window pin.')}
  finally{finishSwitch();get('mini-top').disabled=false;}
 });
 get('mini-action').addEventListener('click',async()=>{
  const job=items.find(i=>i.id===currentID);
  if(!active||busy||!known||!isActionable(job))return;
  const method=job.status==='paused'?'Resume':'Pause';
  if(!api?.[method])return;
  busy=true;preferredID=job.id;get('mini-action').disabled=true;label('mini-message',method==='Pause'?'Pausing…':'Resuming…');
  const request={id:job.id,from:job.status,timer:0};pendingAction=request;
  try{
   await api[method](job.id);
   // Native IPC completion is not an authoritative transfer snapshot. A
   // delayed event must not re-enable the old Pause/Resume button.
   if(pendingAction!==request)return;checkPending();
   if(pendingAction===request)request.timer=setTimeout(()=>{if(pendingAction!==request)return;clearPending();render();if(active)label('mini-message','Transfer update delayed. Restore main window to check.')},8000);
   render();
  }catch(e){if(pendingAction===request){clearPending();render();if(active)label('mini-message',e?.message||'Could not change this download.')}}
 });
 panel.addEventListener('keydown',e=>{if(active&&e.key==='Escape'){e.preventDefault();void window.ywdMiniRestore()}});
})();
