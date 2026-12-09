'use strict';
(() => {
 const byId = id => document.getElementById(id);
 const batch = byId('batch-dialog'), manager = byId('queues-dialog');
 const links = byId('batch-input'), rowsContainer = byId('batch-rows'), form = byId('batch-save');
 const filter = byId('batch-filter');
 const all = byId('batch-select-all'), destination = byId('batch-folder'), queuePicker = byId('batch-queue'), name = byId('batch-name');
 const managerPicker = byId('queue-select'), schedule = byId('queue-schedule');
 const createForm=byId('queue-create-form'), newQueue=byId('queue-new'), createName=byId('queue-create-name');
 const createFeedback=byId('queue-create-feedback');
 function toggleCreate(open) {
   createForm.hidden=!open;
   newQueue.setAttribute('aria-expanded',String(open));
   createForm.reset();
   createFeedback.textContent='';
   if (open) createName.focus();
 }
 newQueue.onclick=()=>{setFeedback(manager,'');toggleCreate(createForm.hidden)};
 byId('queue-create-cancel').onclick=()=>{toggleCreate(false);newQueue.focus()};
 createForm.onsubmit=event=>{
   event.preventDefault();
   const queueName=createName.value.trim();
   const limit=Number(byId('queue-create-limit').value);
   createFeedback.textContent='';
   let created=false;
   void run(manager,async()=>{
     let id;
     try {id=await call('CreateQueue',queueName,limit)}
     catch(err) {createFeedback.textContent=err?.message||String(err);return}
     selectedQueue=id;
     created=true;
     closeImports();
     schedule.value='';
     toggleCreate(false);
     await refreshFromBackend();
     setPicker(managerPicker,'Choose a queue',id);
     setFeedback(manager,'Queue created. Add links or existing downloads when ready.');
   }).then(()=>{(created?managerPicker:createName).focus()});
 };

 const assignment = document.createElement('dialog');
 assignment.className='queue-dialog';
 assignment.setAttribute('aria-labelledby','assignment-heading');
 assignment.innerHTML=`
 <form class="dialog-content" id="queue-assignment-form">
  <div class="dialog-head"><div><h2 id="assignment-heading">Add downloads to queue</h2><p id="assignment-summary"></p></div><button type="button" class="icon-btn" id="assignment-close" aria-label="Close queue assignment"><svg aria-hidden="true"><use href="#i-close"/></svg></button></div>
  <label>Destination queue<select id="assignment-queue" data-native-select></select></label>
  <div id="assignment-new">
   <label>New queue name<input id="assignment-name" maxlength="80" autocomplete="off"></label>
   <label>Simultaneous downloads<select id="assignment-limit" data-native-select><option value="1">1 at a time</option><option value="2">2 at a time</option><option value="3">3 at a time</option></select></label>
  </div>
  <p class="queue-note">Files and partial progress stay where they are. Start them from Queues. Pause active downloads first.</p>
  <p id="assignment-feedback" class="queue-feedback" role="status"></p>
  <div class="dialog-buttons"><button type="button" class="secondary-btn" id="assignment-cancel">Cancel</button><button type="submit" class="primary-btn">Add to queue</button></div>
 </form>`;
 document.body.append(assignment);
 const limitControl=document.createElement('div');
 limitControl.className='queue-limit-control';
 limitControl.innerHTML=`<label>Simultaneous downloads<select id="queue-limit" data-native-select><option value="0" disabled>App default</option><option value="1">1 at a time</option><option value="2">2 at a time</option><option value="3">3 at a time</option></select></label><button type="button" class="secondary-btn" id="queue-save-limit">Save limit</button>`;
 byId('queue-summary').before(limitControl);
 byId('queues-heading').textContent='Queues';
 manager.querySelector('[data-queue-dismiss]').setAttribute('aria-label','Close queues');
 const members=byId('queue-jobs'), imports=document.createElement('section');
 members.before(imports);
 imports.className='queue-import';
 imports.innerHTML=`
 <button type="button" class="secondary-btn" id="queue-show-existing" aria-expanded="false" aria-controls="queue-existing">Add existing downloads</button>
 <div id="queue-existing" hidden>
   <p class="queue-note">Select downloads to move here. Pause running downloads first. Nothing starts until you start the queue.</p>
   <ul id="queue-existing-list" aria-label="Existing downloads"></ul>
   <button type="button" id="queue-import-save" class="primary-btn">Add selected downloads</button>
 </div>`;
 const importButton=byId('queue-show-existing'), importPanel=byId('queue-existing');
 const importList=byId('queue-existing-list'), importSave=byId('queue-import-save');
 let memberKey='', importKey='', importSelection=new Set();
 const updateImport=()=>{
   for (const input of importList.querySelectorAll('input')) input.checked=importSelection.has(input.value);
   importSave.disabled=busy||!importSelection.size||importSelection.size>200;
 };
 function closeImports(){
   importSelection.clear();importPanel.hidden=true;importButton.setAttribute('aria-expanded','false');
 }
 function renderImport(q){
   importButton.disabled=busy||!q||!api?.AssignQueue||!!q.scheduledAt;
   if(importPanel.hidden)return;
   if(!q||q.scheduledAt){closeImports();return;}
   const candidates=jobs.filter(j=>j.queueId!==q.id&&['held','paused','queued','error'].includes(j.status)
     && !available.find(x=>x.id===j.queueId)?.scheduledAt);
   const ids=new Set(candidates.map(j=>j.id));
   for(const id of importSelection)if(!ids.has(id))importSelection.delete(id);
   const nextKey=JSON.stringify(candidates.map(j=>[j.id,j.fileName,j.queueId,j.status]));
   if(nextKey!==importKey){
     importKey=nextKey;
     const focused=document.activeElement?.closest('#queue-existing input')?.value;
     importList.replaceChildren(...candidates.map(j=>{
       const item=document.createElement('li'), label=document.createElement('label');
       const check=document.createElement('input');check.type='checkbox';check.value=j.id;
       const name=document.createElement('span');name.textContent=j.fileName;
       const detail=document.createElement('small');
       detail.textContent=[displayStatus(j),available.find(x=>x.id===j.queueId)?.name].filter(Boolean).join(' · ');
       label.append(check,name,detail);item.append(label);
       check.onchange=()=>{check.checked?importSelection.add(j.id):importSelection.delete(j.id);updateImport()};
       return item;
     }));
     if(!candidates.length){const empty=document.createElement('li');empty.textContent='No eligible downloads. Pause a download first, or add new links.';importList.append(empty)}
     if(focused) ([...importList.querySelectorAll('input')].find(x=>x.value===focused)||importButton).focus();
   }
   for(const input of importList.querySelectorAll('input'))input.disabled=busy;
   updateImport();
 }
 function displayStatus(j) {
   const status=j.queueHeld?'held':j.status;
   return ({held:'Waiting to start',paused:'Paused',downloading:'Downloading',queued:'Ready',error:'Failed',completed:'Completed'})[status]||status;
 }
 function renderMembers(q,downloads){
   const key=JSON.stringify([q?.id,downloads.map(j=>[j.id,j.fileName,displayStatus(j)])]);
   if(key!==memberKey){
     memberKey=key;
     const focused=document.activeElement?.closest('#queue-jobs button');
     const focusedID=focused?.dataset.job, focusedMove=focused?.dataset.move;
     members.replaceChildren(...downloads.map((job,i)=>{
       const item=document.createElement('li'), details=document.createElement('div'), actions=document.createElement('div');
       const name=document.createElement('span'), status=document.createElement('small');
       name.textContent=(i+1)+'. '+job.fileName;status.textContent=displayStatus(job);
       details.append(name,status);actions.className='queue-member-actions';
       for(const [delta,icon,direction,atEnd] of [[-1,'↑','up',i===0],[1,'↓','down',i===downloads.length-1]]){
         const button=document.createElement('button');button.type='button';button.className='secondary-btn';
         button.dataset.job=job.id;button.dataset.move=String(delta);button.dataset.end=String(atEnd);
         button.textContent=icon;button.setAttribute('aria-label',`Move ${job.fileName} ${direction}`);
         button.title=`Move ${direction}`;button.onclick=()=>void moveMember(q.id,job.id,delta);
         actions.append(button);
       }
       item.append(details,actions);return item;
     }));
     if(q&&!downloads.length){const empty=document.createElement('li');empty.textContent='No downloads in this queue yet.';members.append(empty);}
     if(focusedID) focusMember(focusedID,focusedMove);
   }
   for(const button of members.querySelectorAll('button')){
     button.disabled=busy||button.dataset.end==='true'||!api?.MoveQueueJob;
   }
 }
 function focusMember(id,delta){
   const candidates=[...members.querySelectorAll('button')].filter(b=>b.dataset.job===id&&b.dataset.end!=='true');
   (candidates.find(b=>b.dataset.move===String(delta))||candidates[0]||managerPicker).focus();
 }
 async function moveMember(queueID,jobID,delta){
   await run(manager,async()=>{
     await call('MoveQueueJob',queueID,jobID,delta);
     await refreshFromBackend();
     setFeedback(manager,'Queue order saved. Active downloads continue.');
   });
   focusMember(jobID,delta);
 }
 importButton.onclick=()=>{
   if(!importPanel.hidden){closeImports();return;}
   importKey='';importPanel.hidden=false;importButton.setAttribute('aria-expanded','true');
   renderManager();importList.querySelector('input')?.focus();
 };
 importSave.onclick=()=>run(manager,async()=>{
   await call('AssignQueue',{ids:[...importSelection],queueId:managerPicker.value,queueName:'',concurrency:1});
   closeImports();await refreshFromBackend();
   setFeedback(manager,'Downloads added. Start the queue when you are ready.');
 });

 const managerHelp=manager.querySelector('.queue-note');
 if(managerHelp) managerHelp.textContent=managerHelp.textContent.replace('Downloads use your usual connection and concurrency settings.', 'Downloads use your usual connection settings. The queue limit and the overall app limit both apply.');

 const assignPicker=byId('assignment-queue'), assignName=byId('assignment-name'), assignLimit=byId('assignment-limit');
 const limitPicker=byId('queue-limit'), limitSave=byId('queue-save-limit');
 let assignIDs=[], assignTrigger=null, shownLimitKey='', dirtyLimit=false;

 let available = [], jobs = [], reviewed = [], selectedQueue = '', busy = false, batchToken = 0;
 let taking = false, pendingBrowserLinks = [];
 const setFeedback = (dialog, message) => byId(dialog === batch ? 'batch-feedback' : 'queue-feedback').textContent = message;
 const localFormat = new Intl.DateTimeFormat(undefined,{dateStyle:'medium',timeStyle:'short'});
 byId('queue-timezone').textContent = '(' + (Intl.DateTimeFormat().resolvedOptions().timeZone || 'system timezone') + ')';

 function option(value,label) { const item = document.createElement('option'); item.value=value; item.textContent=label; return item }
 function setPicker(picker, blank, value) {
   picker.replaceChildren(option('',blank),...available.map(q=>option(q.id,q.name)));
   picker.value=available.some(q=>q.id===value)?value:'';
 }
 function renderManager() {
   const q=available.find(x=>x.id===managerPicker.value);
   const downloads=q?jobs.filter(j=>j.queueId===q.id).reverse().sort((a,b)=>(a.queuePosition||0)-(b.queuePosition||0)):[];
   const waiting=downloads.filter(j=>j.queueHeld).length;
   const paused=downloads.filter(j=>!j.queueHeld&&['paused','error'].includes(j.status)).length;
   const limitKey=q ? q.id+':'+(q.concurrency||0) : '';
   if(limitKey!==shownLimitKey) {
     shownLimitKey=limitKey;dirtyLimit=false;limitPicker.value=String(q?.concurrency||0);
   }
   limitControl.hidden=!q||!api?.SetQueueConcurrency;
   limitPicker.disabled=busy||!q;
   limitSave.disabled=busy||!q||!dirtyLimit;

   byId('queue-summary').textContent=q?`${waiting} held · ${paused ? paused+" paused or failed · " : ""}${downloads.length} total`:'Choose an existing queue or create a new one.';
   renderMembers(q,downloads);
   renderImport(q);
   byId('queue-current').textContent=q?.scheduledAt?'Scheduled: '+localFormat.format(new Date(q.scheduledAt)):'No start scheduled.';
   byId('queue-clear').disabled=busy||!q?.scheduledAt;
   byId('queue-start').disabled=busy||!(waiting||paused);
   byId('queue-stop').disabled=busy||!api?.StopQueue||!(q?.scheduledAt||downloads.some(j=>!j.queueHeld&&['queued','downloading'].includes(j.status)));

   byId('queue-start').textContent=paused?'Start / resume selected queue':'Start selected queue';
   byId('queue-set').disabled=busy||!waiting;
   schedule.disabled=busy||!waiting;
   managerPicker.disabled=busy;
   newQueue.disabled=busy||!api?.CreateQueue;
 }
 function sync(next) {
   const nextQueues=next.queues||[], nextJobs=next.items||[];
   if (JSON.stringify(available) !== JSON.stringify(nextQueues)) {
     const oldBatch=queuePicker.value;
     available=nextQueues;
     if (manager.open) setPicker(managerPicker,'Choose a queue',selectedQueue);
     if (batch.open) {setPicker(queuePicker,'Create a new queue',oldBatch);updateName()}
     if (assignment.open) {setPicker(assignPicker,'Create a new queue',assignPicker.value);updateAssignment()}
   }
   jobs=nextJobs;
   if (manager.open) renderManager();
 }
 window.syncNamedQueueState=sync;
 function updateAssignment(){
   const creating=!assignPicker.value;
   byId('assignment-new').hidden=!creating;
   assignName.required=creating;
 }
 window.openYwdQueueAssignment = (ids, invoker) => {
   if (busy||document.querySelector('dialog[open]')||!Array.isArray(ids)||!ids.length) return;
   if (!api?.AssignQueue) {report('Queue assignment is available in the installed desktop app.');return;}
   assignIDs=[...new Set(ids)];
   assignTrigger=invoker;
   byId('queue-assignment-form').reset();
   byId('assignment-summary').textContent=`Move ${assignIDs.length} selected download${assignIDs.length===1?'':'s'} without starting them.`;
   byId('assignment-feedback').textContent='';
   setPicker(assignPicker,'Create a new queue','');
   updateAssignment();
   assignment.showModal();
   assignPicker.focus();
   void refreshFromBackend().catch(error=>{if(assignment.open)byId('assignment-feedback').textContent=error?.message||String(error)});
 };
 assignPicker.onchange=updateAssignment;
 for(const id of ['assignment-close','assignment-cancel']) byId(id).onclick=()=>{if(!busy)assignment.close()};
 assignment.addEventListener('cancel',e=>{if(busy)e.preventDefault()});
 assignment.addEventListener('close',()=>{if(assignTrigger?.isConnected)assignTrigger.focus();assignTrigger=null});
 byId('queue-assignment-form').onsubmit=async event=>{
   event.preventDefault();
   if(busy||!assignIDs.length)return;
   busy=true;
   const controls=[...assignment.querySelectorAll('button,input,select')];
   controls.forEach(control=>control.disabled=true);
   try {
     const id=await call('AssignQueue',{ids:assignIDs,queueId:assignPicker.value,queueName:assignName.value.trim(),concurrency:Number(assignLimit.value)});
     selectedQueue=id;
     assignment.close();
     report('Downloads added to the queue. Open Queues to start them.');
   } catch(error) {
     byId('assignment-feedback').textContent=error?.message||String(error);
   } finally {controls.forEach(control=>control.disabled=false);busy=false}
 };
 limitPicker.onchange=()=>{
   const q=available.find(x=>x.id===managerPicker.value);
   dirtyLimit=!!q&&Number(limitPicker.value)!==(q.concurrency||0);
   renderManager();
 };
 limitSave.onclick=()=>run(manager,async()=>{
   await call('SetQueueConcurrency',managerPicker.value,Number(limitPicker.value));
   await refreshFromBackend();
   dirtyLimit=false;
   setFeedback(manager,'Saved. The limit applies when the next downloads start.');
 });
 function updateName() {
   byId('batch-name-label').hidden=!!queuePicker.value;
   name.required=!queuePicker.value;
 }
 function updateSelection() {
   const count=reviewed.filter(r=>r.checkbox?.checked).length;
   const valid=reviewed.filter(r=>r.checkbox).length;
   const visible=reviewed.filter(r=>r.checkbox&&!r.node.hidden);
   const visibleChecked=visible.filter(r=>r.checkbox.checked).length;
   all.checked=visible.length>0&&visibleChecked===visible.length;
   all.indeterminate=visibleChecked>0&&visibleChecked<visible.length;
   all.disabled=busy||visible.length===0;
   byId('batch-count').textContent=`${count} selected · ${reviewed.length-valid} invalid or duplicate`;
   byId('batch-confirm').disabled=busy||count===0;
 }
 function clearReview() {
   batchToken++;
   reviewed=[];
   filter.value='';
   rowsContainer.replaceChildren();
   form.hidden=true;
   updateSelection();
 }
 async function call(method,...args) {
   if (!api?.[method]) throw new Error('Queues are available in the installed desktop app.');
   return api[method](...args);
 }
 async function run(dialog,fn) {
   if (busy) return;
   busy=true;
   setFeedback(dialog,'');
   const controls=[...dialog.querySelectorAll('button,input,textarea,select')];
   const wasDisabled=controls.map(element=>element.disabled);
   controls.forEach(element=>element.disabled=true);
   try {await fn()}catch(error){setFeedback(dialog,error?.message||String(error))}
   finally {
     busy=false;
     controls.forEach((element,i)=>element.disabled=wasDisabled[i]);
     updateSelection();
     renderManager();
   }
 }
 async function review() {
   clearReview();
   const token=batchToken;
   const values=links.value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean);
   const result=await call('ReviewBatch',values);
   if (!batch.open||batchToken!==token)return;
   for (const [index,row] of result.entries()) {
     const li=document.createElement('li'), label=document.createElement('label');
     const checkbox=document.createElement('input');
     checkbox.type='checkbox';
     checkbox.disabled=!!row.error;
     // Explicit opt-in; pasted or handed-off links are never selected by default.
     checkbox.addEventListener('change',updateSelection);
     const text=document.createElement('bdi');
     text.textContent=row.url||`Link ${index+1}`;
     label.append(checkbox,text);
     li.append(label);
     if(row.error){const reason=document.createElement('small');reason.textContent=row.error;li.append(reason)}
     rowsContainer.append(li);
     reviewed.push({url:row.url,reason:row.error||'',node:li,checkbox:row.error?null:checkbox});
   }
   form.hidden=false;
   updateSelection();
   filter.focus();
 }
 async function refreshFromBackend() {sync(await call('State'))}
 async function openBatch(initial=[],qid='') {
   if (batch.open||busy||document.querySelector('dialog[open]:not(#queues-dialog)')) {
     report('Finish the open dialog before reviewing another batch.');
     return;
   }
   if(manager.open)manager.close();
   form.reset();
   clearReview();
   links.value=initial.join('\n');
   destination.placeholder=state.settings.downloadDirectory||'Default Downloads folder';
   setFeedback(batch,'');
   setPicker(queuePicker,'Create a new queue',qid);
   updateName();
   batch.showModal();
   if(initial.length) await run(batch,async()=>{await refreshFromBackend();await review()});
   else {links.focus();if(api?.SaveBatch)void refreshFromBackend().catch(error=>setFeedback(batch,error?.message||String(error)))}
 }
 async function openManager(id='') {
   if(manager.open||busy||document.querySelector('dialog[open]'))return;
   selectedQueue=id||selectedQueue;
   toggleCreate(false);
   closeImports();
   schedule.value='';
   setFeedback(manager,'');
   setPicker(managerPicker,'Choose a queue',selectedQueue);
   manager.showModal();
   renderManager();
   await run(manager,async()=>{await refreshFromBackend();setPicker(managerPicker,'Choose a queue',selectedQueue||available[0]?.id);selectedQueue=managerPicker.value});
 }
 function localInstant(value) {
   if(!value)throw new Error('Choose a local date and time.');
   const date=new Date(value);
   const [day,clock]=value.split('T');
   const [y,m,d]=day.split('-').map(Number), [h,min]=clock.split(':').map(Number);
   if (!Number.isFinite(date.getTime())||date.getFullYear()!==y||date.getMonth()+1!==m||date.getDate()!==d||date.getHours()!==h||date.getMinutes()!==min) {
     throw new Error('That local time does not exist. Choose a time after the clock change.');
   }
   return date;
 }
 // Native inbox integrations may only open review, never select or submit rows.
 window.reviewDownloadLinks = async urls => {
   if(!Array.isArray(urls)||!urls.length||urls.length>200||!urls.every(u=>typeof u==='string'&&u.length<=8192&&!/[\r\n]/.test(u))) return false;
   if(busy||document.querySelector('dialog[open]'))return false;
   if(urls.length===1&&typeof window.openYwdSingleLink==='function'&&await window.openYwdSingleLink(urls[0])!==false)return true;
   if(busy||document.querySelector('dialog[open]'))return false;
   await openBatch(urls);
   return true;
 };
 window.runtime?.EventsOn?.('downloads:review-links',window.reviewDownloadLinks);
 async function takeBrowserLinks() {
   if(taking||busy||document.querySelector('dialog[open]')||!api?.TakeBrowserLinks)return;
   taking=true;
   try {
     if (!pendingBrowserLinks.length) pendingBrowserLinks=(await api.TakeBrowserLinks())||[];
     // A regular dialog might have opened while awaiting the native inbox.
     // Keep the dequeued item in memory rather than dropping it in that race.
     if(pendingBrowserLinks.length&&!busy&&!document.querySelector('dialog[open]')){
       const incoming=pendingBrowserLinks;
       if(await window.reviewDownloadLinks(incoming)) {
         pendingBrowserLinks=[];
         try {await api?.ShowBrowserReview?.()} catch (_) { /* staged review is still available */ }
       }
     }
   } catch (error) {
     // Report visibly on focus; the timer retries transient bridge failures.
     if(document.hasFocus()) report('Could not receive browser links: '+(error?.message||String(error)));
   } finally {taking=false}
 }
 if(api?.TakeBrowserLinks){
   setInterval(takeBrowserLinks,1500);
   window.addEventListener('focus',takeBrowserLinks);
   void takeBrowserLinks();
 }
 byId('open-batch-review').onclick=()=>openBatch();
 window.openYwdQueues=openManager;
 byId('open-named-queues').onclick=()=>openManager();
 for(const dialog of [batch,manager]) {
   dialog.querySelectorAll('[data-queue-dismiss]').forEach(button=>button.onclick=()=>{if(!busy)dialog.close()});
   dialog.addEventListener('cancel',e=>{if(busy)e.preventDefault()});
 }
 links.oninput=clearReview;
 byId('batch-review').onclick=()=>run(batch,review);
 filter.oninput=()=>{
   const q=filter.value.trim().toLowerCase();
   for(const row of reviewed)row.node.hidden=!(row.url+' '+row.reason).toLowerCase().includes(q);
   updateSelection();
 };
 all.onchange=()=>{for(const r of reviewed)if(r.checkbox&&!r.node.hidden)r.checkbox.checked=all.checked;updateSelection()};
 queuePicker.onchange=updateName;
 byId('batch-browse').onclick=()=>run(batch,async()=>{const folder=await call('ChooseDirectory');if(folder)destination.value=folder});
 byId('batch-folder-reset').onclick=()=>destination.value='';
 form.onsubmit=event=>{
   event.preventDefault();
   const urls=reviewed.filter(r=>r.checkbox?.checked).map(r=>r.url);
   if(!urls.length)return;
   let id;
   void run(batch,async()=>{
     id=await call('SaveBatch',{urls,directory:destination.value,queueId:queuePicker.value,queueName:name.value.trim()});
     batch.close();
   }).then(()=>{if(id){void openManager(id).then(()=>setFeedback(manager,'Links saved. No downloads have started.'))}});
 };
 managerPicker.onchange=()=>{closeImports();selectedQueue=managerPicker.value;schedule.value='';setFeedback(manager,'');renderManager()};
 byId('queue-add-batch').onclick=()=>openBatch([],managerPicker.value);
 byId('queue-stop').onclick=()=>run(manager,async()=>{
   const q=available.find(x=>x.id===managerPicker.value);
   const count=await call('StopQueue',managerPicker.value);
   await refreshFromBackend();
   setFeedback(manager,(count?`Paused ${count} download${count===1?'':'s'}. `:'')+(q?.scheduledAt?'Scheduled start cleared. ':'')+'Partial data kept.');
 });
 byId('queue-start').onclick=()=>run(manager,async()=>{
   const started=await call('StartQueue',managerPicker.value);
   await refreshFromBackend();
   setFeedback(manager,`${started} download${started===1?'':'s'} released. The queue schedule was cleared.`);
 });
 byId('queue-set').onclick=()=>run(manager,async()=>{
   const when=localInstant(schedule.value);
   await call('ScheduleQueue',managerPicker.value,when.toISOString());
   await refreshFromBackend();
   setFeedback(manager,'Scheduled once for '+localFormat.format(when)+'.');
 });
 byId('queue-clear').onclick=()=>run(manager,async()=>{
   await call('ScheduleQueue',managerPicker.value,'');
   schedule.value='';
   await refreshFromBackend();
   setFeedback(manager,'Schedule cleared. Held downloads will not start automatically.');
 });
})();
