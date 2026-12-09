'use strict';
(() => {
 const byId = id => document.getElementById(id);
 const batch = byId('batch-dialog'), manager = byId('queues-dialog');
 const links = byId('batch-input'), rowsContainer = byId('batch-rows'), form = byId('batch-save');
 const filter = byId('batch-filter');
 const all = byId('batch-select-all'), destination = byId('batch-folder'), queuePicker = byId('batch-queue'), name = byId('batch-name');
 const managerPicker=byId('queue-select'), scheduleDate=byId('queue-date'), scheduleTime=byId('queue-time');
 const queueList=byId('queue-list'), queueTabs=[byId('queue-tab-schedule'),byId('queue-tab-files')];
 const scheduleMode=byId('queue-mode-repeat'), calendar=byId('queue-calendar'), calendarToggle=byId('queue-calendar-toggle');
 const scheduleZone=Intl.DateTimeFormat().resolvedOptions().timeZone||'UTC';
 const startEnabled=byId('queue-start-enabled'),endEnabled=byId('queue-end-enabled'),endTime=byId('queue-end-time');
 const work=byId('queue-work'), sidebar=byId('queue-sidebar');
 const startFields=byId('queue-start-fields'), endClock=byId('queue-end-clock');
 function setupClock(parent,hidden,label) {
   const row=el('div','clock-selectors'), selects=[];
   for(const [unit,count] of [['hour',24],['minute',60]]){
     const select=el('select');select.setAttribute('aria-label',label+' '+unit);
     for(let i=0;i<count;i++){const value=String(i).padStart(2,'0');select.append(option(value,value))}
     if(selects.length) row.append(el('span','clock-colon',':'));
     selects.push(select);row.append(select);
     select.onchange=()=>hidden.value=selects.map(x=>x.value).join(':');
   }
   parent.append(row);
   return (clock)=>{hidden.value=clock;selects.forEach((select,i)=>{select.value=clock.split(':')[i];syncCustomSelect(select)})};
 }
 const setStartClock=setupClock(byId('queue-start-clock'),scheduleTime,'Start');
 const setEndClock=setupClock(endClock,endTime,'End');
 const dayNames=['Sunday','Monday','Tuesday','Wednesday','Thursday','Friday','Saturday'];
 const dayInputs=dayNames.map((day,i)=>{
   const label=document.createElement('label'), input=document.createElement('input');
   input.type='checkbox';input.value=String(i);
   label.append(input,document.createTextNode(day.slice(0,3)));
   input.setAttribute('aria-label',day);
   byId('queue-repeat-fields').querySelector('.scheduler-weekdays').append(label);
   return input;
 });
 let queueListKey='', scheduleKey='', calendarDate=null;
 const currentQueue=()=>available.find(x=>x.id===managerPicker.value);
 const scheduleTimeZone=()=>scheduleMode.checked?(currentQueue()?.weeklySchedule?.timeZone||scheduleZone):scheduleZone;

 const pad=n=>String(n).padStart(2,'0');
 const dateText=d=>[String(d.getFullYear()).padStart(4,'0'),pad(d.getMonth()+1),pad(d.getDate())].join('-');
 const timeText=d=>pad(d.getHours())+':'+pad(d.getMinutes());
 const dateLong=new Intl.DateTimeFormat(undefined,{dateStyle:'full'});
 const monthLong=new Intl.DateTimeFormat(undefined,{year:'numeric',month:'long'});
 function showTab(index,focus=false){
   queueTabs.forEach((tab,i)=>{
     tab.setAttribute('aria-selected',String(index===i));tab.tabIndex=i===index?0:-1;
     byId(tab.getAttribute('aria-controls')).hidden=i!==index;
   });
   byId('queue-schedule-actions').hidden=index!==0;
   if(index!==0)toggleCalendar(false);
   if(focus)queueTabs[index].focus();
 }
 queueTabs.forEach((tab,i)=>{
   tab.onclick=()=>showTab(i);
   tab.onkeydown=event=>{
     if(!['ArrowLeft','ArrowRight','Home','End'].includes(event.key))return;
     event.preventDefault();
     showTab(event.key==='Home'?0:event.key==='End'?1:1-i,true);
   };
 });
 function selectedQueueButton(){return queueList.querySelector('[aria-current=true]')||newQueue}
 function renderQueueList(){
   const key=JSON.stringify(available.map(q=>[q.id,q.name]));
   const focused=key!==queueListKey&&queueList.contains(document.activeElement);
   if(key!==queueListKey){
     queueListKey=key;
     queueList.replaceChildren(...available.map(q=>{
       const item=document.createElement('li'), button=document.createElement('button');
       button.type='button';button.className='scheduler-queue-button';button.dataset.queue=q.id;
       button.innerHTML='<svg aria-hidden="true"><use href="#i-folder"/></svg>';
       button.append(document.createTextNode(q.name)); item.append(button);
       button.onclick=()=>selectQueue(q.id);
       return item;
     }));
     if(!available.length){
       const empty=document.createElement('li');empty.className='queue-note';empty.textContent='No saved queues yet.';queueList.append(empty);
     }
   }
   for(const button of queueList.querySelectorAll('button')){
     const selected=button.dataset.queue===managerPicker.value;
     button.setAttribute('aria-current',String(selected));button.disabled=busy;
     button.tabIndex=selected||!managerPicker.value&&button===queueList.querySelector('button')?0:-1;
   }
   if(focused)selectedQueueButton().focus();
 }
 queueList.onkeydown=event=>{
   if(!['ArrowUp','ArrowDown','Home','End'].includes(event.key))return;
   const buttons=[...queueList.querySelectorAll('button')], current=buttons.indexOf(event.target);
   if(current<0||!buttons.length||busy)return;
   event.preventDefault();
   const next=event.key==='Home'?0:event.key==='End'?buttons.length-1:Math.max(0,Math.min(buttons.length-1,current+(event.key==='ArrowDown'?1:-1)));
   selectQueue(buttons[next].dataset.queue);buttons[next].focus();
 };
 function selectQueue(id){
   closeImports();toggleCalendar(false);toggleCreate(false);
   selectedQueue=id;managerPicker.value=id;setFeedback(manager,'');renderManager();
 }
 function updateDateLabel(){
   const date=scheduleDate.value?new Date(scheduleDate.value+'T12:00'):null;
   calendarToggle.querySelector('span').textContent=date?dateLong.format(date):'Choose date';
 }
 function scheduleDisplay(q){
   const weekly=q?.weeklySchedule;
   if(weekly?.weekdays?.length){
     const days=[...weekly.weekdays].sort((a,b)=>a-b).map(i=>dayNames[i]?.slice(0,3)).filter(Boolean);
     return `Repeats ${days.join(', ')} · ${[weekly.localTime&&'start '+weekly.localTime,weekly.endLocalTime&&'stop '+weekly.endLocalTime].filter(Boolean).join(' → ')} (${weekly.timeZone})`+
        (weekly.nextAt?` · Next (local): ${localFormat.format(new Date(weekly.nextAt))}`:'');
   }
   return [q?.scheduledAt&&'Starts '+localFormat.format(new Date(q.scheduledAt)),q?.stopAt&&'Stops '+localFormat.format(new Date(q.stopAt))].filter(Boolean).join(' · ')||'No schedule set.';
 }
 function updateScheduleMode(){
   const repeat=scheduleMode.checked;
   byId('queue-timezone').textContent=scheduleTimeZone();
   byId('queue-once-fields').hidden=repeat;
   byId('queue-repeat-fields').hidden=!repeat;
   byId('queue-start-clock').hidden=!startEnabled.checked;
   endClock.hidden=!endEnabled.checked;
   startFields.hidden=!(startEnabled.checked||endEnabled.checked);
   // Both switches remain reachable so end-only schedules do not require a start.
   if(startFields.hidden)toggleCalendar(false);
   if(repeat)toggleCalendar(false);
   byId('queue-schedule-note').textContent=repeat?
     'Repeats on the selected days while the app is open. Missed weekly starts are skipped.':
     'A one-time start is saved as a fixed instant. Missed starts run the next time the app is open and awake.';
 }
 const retryEnabled=byId('queue-retry-enabled'),retryCount=byId('queue-retry-count'),retrySave=byId('queue-retry-save');
 let retryKey='';
 function renderRetry(q){
   const initial=q?.retryLimit||0, key=JSON.stringify([q?.id,initial]);
   if(key!==retryKey){retryKey=key;retryEnabled.checked=initial>0;retryCount.value=String(initial||2)}
   const valid=Number.isInteger(retryCount.valueAsNumber)&&retryCount.valueAsNumber>=1&&retryCount.valueAsNumber<=10;
   byId('queue-retry-settings').hidden=!api?.SetQueueRetryLimit;
   retryEnabled.disabled=busy||!q;
   retryCount.closest('.queue-retry-row').hidden=!retryEnabled.checked&&!initial;
   retryCount.disabled=busy||!q||!retryEnabled.checked;
   retrySave.disabled=busy||!q||(retryEnabled.checked?!valid||retryCount.valueAsNumber===initial:initial===0);
 }
 retryEnabled.onchange=retryCount.oninput=()=>renderRetry(currentQueue());
 retrySave.onclick=()=>run(manager,async()=>{
   const limit=retryEnabled.checked?retryCount.valueAsNumber:0;
   await call('SetQueueRetryLimit',managerPicker.value,limit);
   await refreshFromBackend();
   setFeedback(manager,limit?`Automatic retry enabled: up to ${limit} per file.`:'Automatic retry disabled.');
 });
 function hydrateSchedule(q){
   const weekly=q?.weeklySchedule;
   const nextKey=JSON.stringify([q?.id,q?.scheduledAt,weekly?.localTime,weekly?.endLocalTime,weekly?.weekdays,weekly?.timeZone,weekly?null:q?.stopAt]);
   if(nextKey===scheduleKey)return;
   scheduleKey=nextKey;
   const start=q?.scheduledAt?new Date(q.scheduledAt):null, end=q?.stopAt&&!weekly?new Date(q.stopAt):null;
   const date=start||end||new Date();
   scheduleMode.checked=!!weekly;byId('queue-mode-once').checked=!weekly;
   startEnabled.checked=!!(weekly?.localTime||start);
   endEnabled.checked=!!(weekly?.endLocalTime||end);
   scheduleDate.value=dateText(date);updateDateLabel();
   setStartClock(weekly?.localTime||(start?timeText(start):'09:00'));
   setEndClock(weekly?.endLocalTime||(end?timeText(end):'18:00'));
   for(const input of dayInputs)input.checked=weekly?.weekdays?.includes(Number(input.value))||false;
   updateScheduleMode();
 }
 byId('queue-mode-once').onchange=scheduleMode.onchange=startEnabled.onchange=endEnabled.onchange=()=>renderManager();
 function toggleCalendar(open,focus=false){
   calendar.hidden=!open;calendarToggle.setAttribute('aria-expanded',String(open));
   if(open){
     const inputDate=/^\d{4}-\d{2}-\d{2}$/.test(scheduleDate.value)?new Date(scheduleDate.value+'T12:00'):null;
     calendarDate=inputDate&&!Number.isNaN(inputDate.getTime())?inputDate:new Date();
     renderCalendar(focus);
   }else if(focus)calendarToggle.focus();
 }
 function renderCalendar(focus=false){
   const y=calendarDate.getFullYear(),m=calendarDate.getMonth(), first=new Date(y,m,1,12), days=new Date(y,m+1,0,12).getDate();
   byId('queue-calendar-month').textContent=monthLong.format(first);
   const fields=document.createDocumentFragment(), today=dateText(new Date());
   dayNames.forEach(day=>{const label=document.createElement('span');label.textContent=day.slice(0,2);label.title=day;fields.append(label)});
   for(let i=0;i<first.getDay();i++)fields.append(document.createElement('span'));
   let lead;
   for(let day=1;day<=days;day++){
     const date=new Date(y,m,day,12), value=dateText(date), button=document.createElement('button');
     button.type='button';button.textContent=String(day);
     button.setAttribute('aria-label',dateLong.format(date));
     if(value===today)button.setAttribute('aria-current','date');
     button.setAttribute('aria-pressed',String(value===scheduleDate.value));
     button.tabIndex=day===calendarDate.getDate()?0:-1;
     if(button.tabIndex===0)lead=button;
     button.onclick=()=>{scheduleDate.value=value;updateDateLabel();toggleCalendar(false,true)};
     button.onkeydown=event=>{
       const days={ArrowLeft:-1,ArrowRight:1,ArrowUp:-7,ArrowDown:7};
       if(Object.hasOwn(days,event.key)){
         event.preventDefault();calendarDate=new Date(y,m,day+days[event.key],12);renderCalendar(true);
       }
     };
     fields.append(button);
   }
   byId('queue-calendar-days').replaceChildren(fields);
   if(focus)lead?.focus();
 }
 calendarToggle.onclick=()=>toggleCalendar(calendar.hidden,true);
 for(const [id,direction] of [['queue-prev-month',-1],['queue-next-month',1]])byId(id).onclick=()=>{
   calendarDate=new Date(calendarDate.getFullYear(),calendarDate.getMonth()+direction,1,12);renderCalendar();
 };
 manager.addEventListener('keydown',event=>{
   if(event.key==='Escape'&&!calendar.hidden){event.preventDefault();event.stopPropagation();toggleCalendar(false,true)}
 });
 const createForm=byId('queue-create-form'), newQueue=byId('queue-new'), createName=byId('queue-create-name');
 const createFeedback=byId('queue-create-feedback');
 let renameID='';
 const rename=byId('queue-rename'), removeQueue=byId('queue-delete');
 const renderCreateLabel=(editing)=>{createForm.querySelector('[type=submit]').textContent=editing?'Rename':'Create'};
 function toggleCreate(open, editing=null) {
   createForm.hidden=!open;
   newQueue.setAttribute('aria-expanded',String(open&&!editing));
   rename.setAttribute('aria-expanded',String(open&&!!editing));
   renameID=editing?.id||'';
   createForm.reset();createName.value=editing?.name||'';
   createFeedback.textContent='';renderCreateLabel(!!editing);
   if (open) {createName.focus();if(editing)createName.select()}
 }
 newQueue.onclick=()=>{setFeedback(manager,'');toggleCreate(createForm.hidden||!!renameID)};
 rename.onclick=()=>toggleCreate(createForm.hidden||!renameID,currentQueue());
 byId('queue-create-cancel').onclick=()=>{const invoker=renameID?rename:newQueue;toggleCreate(false);invoker.focus()};
 createForm.onsubmit=event=>{
   event.preventDefault();
   const queueName=createName.value.trim();
   const editing=renameID;
   createFeedback.textContent='';
   let saved=false;
   void run(manager,async()=>{
     let id=editing;
     try {
       if (id) await call('RenameQueue',id,queueName);
       else id=await call('CreateQueue',queueName,1);
     } catch(err) {createFeedback.textContent=err?.message||String(err);return}
     selectedQueue=id;
     saved=true;
     closeImports();
     scheduleKey='';
     toggleCreate(false);
     await refreshFromBackend();
     managerPicker.value=id;if(!editing)showTab(1);
     setFeedback(manager,editing?'Queue renamed.':'Queue created. Add existing downloads when ready.');
   }).then(()=>{(saved?selectedQueueButton():createName).focus()});
 };
 const deletePrompt=document.createElement('dialog');
 deletePrompt.className='queue-dialog queue-assignment';
 deletePrompt.setAttribute('aria-labelledby','queue-delete-heading');
 deletePrompt.innerHTML='<div class="dialog-content"><h2 id="queue-delete-heading">Delete queue?</h2><p id="queue-delete-description"></p><p id="queue-delete-feedback" class="queue-feedback" role="status"></p><div class="dialog-buttons"><button id="queue-delete-cancel" class="secondary-btn">Cancel</button><button id="queue-delete-confirm" class="primary-btn">Delete queue</button></div></div>';
 document.body.append(deletePrompt);
 byId('queue-delete-cancel').onclick=()=>deletePrompt.close();
 removeQueue.onclick=()=>{
   const q=currentQueue();if(!q||busy)return;
   byId('queue-delete-description').textContent=`Delete “${q.name}” and its schedule? Downloads and partial progress will stay in the app.`;
   byId('queue-delete-feedback').textContent='';
   deletePrompt.showModal();byId('queue-delete-cancel').focus();
 };
 byId('queue-delete-confirm').onclick=async()=>{
   if(busy||!currentQueue())return;
   const confirm=byId('queue-delete-confirm');confirm.disabled=true;
   busy=true;let deleted=false;
   try {
     await call('DeleteQueue',currentQueue().id);
     deletePrompt.close();toggleCreate(false);await refreshFromBackend();
     setFeedback(manager,'Queue deleted. Downloads kept.');deleted=true;
   }catch(error){byId('queue-delete-feedback').textContent=error?.message||String(error)}
   finally{confirm.disabled=false;busy=false;renderManager();if(deleted)selectedQueueButton().focus()}
 };

 const assignment=document.createElement('dialog');
 assignment.className='queue-dialog queue-assignment';
 assignment.setAttribute('aria-labelledby','assignment-heading');
 assignment.innerHTML=`
 <form class="dialog-content" id="queue-assignment-form">
  <div class="dialog-head"><h2 id="assignment-heading">Add to queue</h2><button type="button" class="icon-btn" id="assignment-close" aria-label="Close queue assignment"><svg aria-hidden="true"><use href="#i-close"/></svg></button></div>
  <div id="assignment-queues" aria-label="Existing queues"></div>
  <div id="assignment-new" hidden>
   <button id="assignment-create" type="button" class="secondary-btn"><svg aria-hidden="true"><use href="#i-plus"/></svg> Create queue</button>
   <div id="assignment-new-fields" hidden>
    <label>Queue name<input id="assignment-name" maxlength="80" autocomplete="off"></label>
    <button type="submit" class="primary-btn">Create and add</button>
   </div>
  </div>
  <p id="assignment-feedback" class="queue-feedback" role="status"></p>
 </form>`;
 document.body.append(assignment);
 const limitControl=document.createElement('div');
 limitControl.className='queue-limit-control';
 limitControl.innerHTML=`
 <div class="queue-limit-fields">
  <label for="queue-limit">Simultaneous downloads</label>
  <div class="queue-stepper">
   <button id="queue-limit-down" type="button" class="secondary-btn" aria-label="Decrease simultaneous downloads">−</button>
   <input id="queue-limit" type="number" min="1" max="8" step="1" inputmode="numeric" aria-describedby="queue-global-limit">
   <button id="queue-limit-up" type="button" class="secondary-btn" aria-label="Increase simultaneous downloads">+</button>
  </div>
  <button type="button" class="secondary-btn" id="queue-save-limit">Save limit</button>
 </div>
 <small id="queue-global-limit" class="queue-note"></small>`;
 byId('queue-files-settings').append(limitControl);
 enhanceSelects(manager);enhanceSelects(assignment);
 byId('queues-heading').textContent='Queues';
 manager.querySelector('[data-queue-dismiss]').setAttribute('aria-label','Close queues');
 const members=byId('queue-jobs'), imports=document.createElement('section');
 members.closest(".queue-table-scroll").before(imports);
 imports.className='queue-import';
 imports.innerHTML=`
 <button type="button" class="secondary-btn" id="queue-show-existing" aria-expanded="false" aria-controls="queue-existing"><svg aria-hidden="true"><use href="#i-plus"/></svg> Add existing downloads</button>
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
     if(!candidates.length){const empty=document.createElement('li');empty.textContent='No eligible downloads. Pause a download first or add one from the Downloads screen.';importList.append(empty)}
     if(focused) ([...importList.querySelectorAll('input')].find(x=>x.value===focused)||importButton).focus();
   }
   for(const input of importList.querySelectorAll('input'))input.disabled=busy;
   updateImport();
 }
 function displayStatus(j) {
   if(j.status==='queued'&&j.queueRetryAt&&!j.queueHeld)return `Retry pending (${j.queueRetryCount})`;
   const status=j.queueHeld?'held':j.status;
   return ({held:'Waiting to start',paused:'Paused',downloading:'Downloading',queued:'Ready',error:'Failed',completed:'Completed'})[status]||status;
 }
 function formatDelay(value){
   const seconds=Math.max(0,Math.ceil((Date.parse(value)-Date.now())/1000));
   return seconds>=60?Math.ceil(seconds/60)+' min':seconds+' s';
 }
 let memberRows=[];
 function renderMembers(q,downloads){
   const key=JSON.stringify([q?.id,downloads.map(j=>[j.id,j.fileName])]);
   let refocus=null;
   if(key!==memberKey){
     memberKey=key;
     const focused=document.activeElement?.closest('#queue-jobs button');
     if(focused)refocus=[focused.dataset.job,focused.dataset.move];
     memberRows=downloads.map((job,i)=>{
       const row=el('tr'), name=el('th','queue-file-name'), size=el('td'), status=el('td','queue-file-status');
       const eta=el('td'), actionCell=el('td'), actions=el('div','queue-member-actions');
       name.scope='row';const type=fileType(job.fileName);name.append(icon(type==='other'?'file':'file-'+type),el('span','',job.fileName));
       const controls=[];
       for(const [delta,symbol,direction,atEnd] of [[-1,'↑','up',i===0],[1,'↓','down',i===downloads.length-1]]){
         const button=el('button','secondary-btn',symbol);button.type='button';
         button.dataset.job=job.id;button.dataset.move=String(delta);button.dataset.end=String(atEnd);
         button.setAttribute('aria-label',`Move ${job.fileName} ${direction}`);
         button.title=`Move ${direction}`;button.onclick=()=>void moveMember(q.id,job.id,delta);
         actions.append(button);controls.push(button);
       }
       const remove=el('button','secondary-btn','×');remove.type='button';remove.dataset.job=job.id;remove.dataset.move='remove';
       remove.setAttribute('aria-label',`Remove ${job.fileName} from queue`);remove.title='Remove from queue (keep the download)';
       remove.onclick=()=>run(manager,async()=>{
         await call('RemoveFromQueue',[job.id]);await refreshFromBackend();
         setFeedback(manager,'Removed from this queue. Files and progress kept.');
       });
       actions.append(remove);actionCell.append(actions);
       row.append(name,size,status,eta,actionCell);
       return {row,size,status,eta,controls,remove};
     });
     members.replaceChildren(...memberRows.map(x=>x.row));
     if(!downloads.length){
       const row=el('tr'),empty=el('td','queue-file-empty',q?'No downloads in this queue yet.':'Choose a queue to see its downloads.');
       empty.colSpan=5;row.append(empty);members.append(row);
     }
   }
   for(const [i,job] of downloads.entries()){
     const row=memberRows[i];
     const progress=job.status==='downloading'&&job.total>0?` · ${percent(job)}%`:'';
     const eta=job.status==='queued'&&job.queueRetryAt&&!job.queueHeld?'in '+formatDelay(job.queueRetryAt):formatETA(job);
     const text=[formatSize(job.total),displayStatus(job)+progress,eta];
     for(const [j,cell] of [row.size,row.status,row.eta].entries())if(cell.textContent!==text[j])cell.textContent=text[j];
     for(const button of row.controls)button.disabled=busy||button.dataset.end==='true'||!api?.MoveQueueJob;
     row.remove.disabled=busy||job.status==='downloading'||!api?.RemoveFromQueue;
     row.status.title=job.error||'';
   }
   if(refocus)focusMember(...refocus);
 }
 function focusMember(id,delta){
   const candidates=[...members.querySelectorAll('button')].filter(b=>b.dataset.job===id&&!b.disabled);
   (candidates.find(b=>b.dataset.move===String(delta))||candidates[0]||selectedQueueButton()).focus();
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

 const assignName=byId('assignment-name'), assignChoices=byId('assignment-queues');
 const limitPicker=byId('queue-limit'), limitSave=byId('queue-save-limit');
 const limitDown=byId('queue-limit-down'),limitUp=byId('queue-limit-up');
 const effectiveQueueLimit=q=>q?.concurrency||state.settings.concurrency||3;
 let assignIDs=[], assignTrigger=null, shownLimitKey='', dirtyLimit=false;

 let available = [], jobs = [], reviewed = [], selectedQueue = '', busy = false, batchToken = 0;
 let taking = false, pendingBrowserLinks = [];
 const setFeedback = (dialog, message) => byId(dialog === batch ? 'batch-feedback' : 'queue-feedback').textContent = message;
 const localFormat = new Intl.DateTimeFormat(undefined,{dateStyle:'medium',timeStyle:'short'});
 byId('queue-timezone').textContent=scheduleZone;

 function focusSelect(select){(customSelects.get(select)?.querySelector('.select-trigger')||select).focus()}
 function option(value,label) { const item = document.createElement('option'); item.value=value; item.textContent=label; return item }
 function setPicker(picker, blank, value) {
   picker.replaceChildren(option('',blank),...available.map(q=>option(q.id,q.name)));
   picker.value=available.some(q=>q.id===value)?value:'';
   syncCustomSelect(picker);
 }
 function renderManager() {
   const q=available.find(x=>x.id===managerPicker.value);
   const downloads=q?jobs.filter(j=>j.queueId===q.id).reverse().sort((a,b)=>(a.queuePosition||0)-(b.queuePosition||0)):[];
   const waiting=downloads.filter(j=>j.queueHeld).length;
   const paused=downloads.filter(j=>!j.queueHeld&&['paused','error'].includes(j.status)).length;
   const limitKey=q ? q.id+':'+(q.concurrency||0) : '';
   if(limitKey!==shownLimitKey) {
     shownLimitKey=limitKey;dirtyLimit=false;limitPicker.value=String(effectiveQueueLimit(q));
   }
   limitControl.hidden=!q||!api?.SetQueueConcurrency;
   limitPicker.disabled=busy||!q;
   const picked=limitPicker.valueAsNumber, valid=Number.isInteger(picked)&&picked>=1&&picked<=8;
   limitSave.disabled=busy||!q||!dirtyLimit||!valid;
   limitDown.disabled=busy||!q||(valid&&picked<=1);
   limitUp.disabled=busy||!q||(valid&&picked>=8);
   byId('queue-global-limit').textContent=`App-wide limit: ${state.settings.concurrency||3} simultaneous downloads.`;

   renderQueueList();
   work.hidden=!q;byId('queue-footer').hidden=!q;
   byId('queue-list-title').hidden=!q;queueList.hidden=!q;
   manager.classList.toggle('empty-queues',!q);
   rename.disabled=busy||!q||!api?.RenameQueue;removeQueue.disabled=busy||!q||!api?.DeleteQueue;
   byId('queue-selected-name').textContent=q?.name||'No queue selected';
   byId('queue-summary').textContent=q?`${waiting} held · ${paused ? paused+" paused or failed · " : ""}${downloads.length} total`:'Choose an existing queue or create a new one.';
   renderMembers(q,downloads);
   renderImport(q);
   hydrateSchedule(q);renderRetry(q);
   updateScheduleMode();
   byId('queue-current').textContent=scheduleDisplay(q);
   byId('queue-clear').disabled=busy||!(q?.scheduledAt||q?.weeklySchedule||q?.stopAt);
   byId('queue-start').disabled=busy||!(waiting||paused);
   byId('queue-stop').disabled=busy||!api?.StopQueue||!(q?.scheduledAt||q?.weeklySchedule||downloads.some(j=>!j.queueHeld&&['queued','downloading'].includes(j.status)));
   byId('queue-start-label').textContent=paused?'Start / resume selected queue':'Start selected queue';
   byId('queue-schedule-settings').disabled=busy||!q;
   scheduleMode.disabled=!api?.ScheduleQueueWeekly;
   byId('queue-set').disabled=busy||!q||(!startEnabled.checked&&!endEnabled.checked)||(!scheduleMode.checked&&startEnabled.checked&&!waiting)||(scheduleMode.checked&&!api?.ScheduleQueueWeekly);
   endEnabled.disabled=busy||!api?.ScheduleQueueWindow;

   newQueue.disabled=busy||!api?.CreateQueue;
 }
 function sync(next) {
   const nextQueues=next.queues||[], nextJobs=next.items||[];
   if (JSON.stringify(available) !== JSON.stringify(nextQueues)) {
     const oldBatch=queuePicker.value;
     available=nextQueues.map(queue=>({...queue}));
     if(manager.open){selectedQueue=available.some(q=>q.id===selectedQueue)?selectedQueue:available[0]?.id||'';managerPicker.value=selectedQueue}
     if (batch.open) {setPicker(queuePicker,'Create a new queue',oldBatch);updateName()}
     if (assignment.open) renderAssignment();
   }
   jobs=nextJobs;
   if (manager.open) renderManager();
 }
 window.syncNamedQueueState=sync;
 sync(state);
 function renderAssignment(reset=false){
   const creating=!available.length;
   byId('assignment-new').hidden=!creating;
   if(reset||!creating){
     byId('assignment-new-fields').hidden=true;byId('assignment-create').hidden=false;
     assignName.value='';assignName.required=false;
   }
   assignChoices.replaceChildren(...available.map(q=>{
     const destination=el('button','secondary-btn');destination.type='button';
     destination.append(icon('folder'),document.createTextNode(q.name));
     destination.disabled=!!q.scheduledAt;
     if(destination.disabled)destination.title='Clear its one-time start before moving downloads here.';
     destination.onclick=()=>void assign(q.id);
     return destination;
   }));
 }
 byId('assignment-create').onclick=()=>{
   byId('assignment-new-fields').hidden=false;byId('assignment-create').hidden=true;
   assignName.required=true;assignName.focus();
 };
 window.openYwdQueueAssignment = (ids, invoker, anchor) => {
   if (busy||document.querySelector('dialog[open]')||!Array.isArray(ids)||!ids.length) return;
   if (!api?.AssignQueue) {report('Queue assignment is available in the installed desktop app.');return;}
   assignIDs=[...new Set(ids)];assignTrigger=invoker;
   byId('assignment-feedback').textContent='';
   renderAssignment(true);
   assignment.style.margin='';
   assignment.showModal();
   if(anchor){
     const rect=assignment.getBoundingClientRect();
     const onRight=anchor.right+rect.width+6<innerWidth;
     assignment.style.margin='0';
     assignment.style.left=Math.max(6,Math.min(onRight?anchor.right+4:anchor.left-rect.width-4,innerWidth-rect.width-6))+'px';
     assignment.style.top=Math.max(6,Math.min(anchor.top,innerHeight-rect.height-6))+'px';
   }
   (assignChoices.querySelector('button:not(:disabled)')||(!available.length?byId('assignment-create'):byId('assignment-close')))?.focus();
   void refreshFromBackend().catch(error=>{if(assignment.open)byId('assignment-feedback').textContent=error?.message||String(error)});
 };
 byId('assignment-close').onclick=()=>{if(!busy)assignment.close()};
 assignment.addEventListener('cancel',e=>{if(busy)e.preventDefault()});
 assignment.addEventListener('click',e=>{if(e.target===assignment&&!busy)assignment.close()});
 assignment.addEventListener('close',()=>{if(assignTrigger?.isConnected)assignTrigger.focus();assignTrigger=null});
 async function assign(id){
   if(busy||!assignIDs.length||(!id&&available.length))return;
   busy=true;
   const controls=[...assignment.querySelectorAll('button,input')];
   const flags=controls.map(c=>c.disabled);controls.forEach(c=>c.disabled=true);
   try {
     selectedQueue=await call('AssignQueue',{ids:assignIDs,queueId:id,queueName:id?'':assignName.value.trim(),concurrency:1});
     assignment.close();
     report('Downloads added to the queue. Open Queues to start them.');
     await refreshFromBackend();
   } catch(error) {
     byId('assignment-feedback').textContent=error?.message||String(error);
   } finally {controls.forEach((c,i)=>c.disabled=flags[i]);busy=false}
 }
 byId('queue-assignment-form').onsubmit=event=>{event.preventDefault();void assign('')};
 limitPicker.oninput=()=>{
   const q=available.find(x=>x.id===managerPicker.value);
   dirtyLimit=!!q&&limitPicker.valueAsNumber!==effectiveQueueLimit(q);
   renderManager();
 };
 for(const [button,delta] of [[limitDown,-1],[limitUp,1]])button.onclick=()=>{
   const n=limitPicker.valueAsNumber;
   limitPicker.value=String(Math.min(8,Math.max(1,(Number.isFinite(n)?n:effectiveQueueLimit(currentQueue()))+delta)));
   limitPicker.oninput();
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
 function syncDialogSelects(dialog){dialog.querySelectorAll('select').forEach(syncCustomSelect)}
 async function run(dialog,fn) {
   if (busy) return;
   busy=true;
   setFeedback(dialog,'');
   const controls=[...dialog.querySelectorAll('button,input,textarea,select')];
   const wasDisabled=controls.map(element=>element.disabled);
   controls.forEach(element=>element.disabled=true);syncDialogSelects(dialog);
   try {await fn()}catch(error){setFeedback(dialog,error?.message||String(error))}
   finally {
     busy=false;
     controls.forEach((element,i)=>element.disabled=wasDisabled[i]);
     updateSelection();
     renderManager();syncDialogSelects(dialog);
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
   form.reset();syncDialogSelects(batch);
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
   scheduleKey='';toggleCalendar(false);showTab(id?1:0);
   setFeedback(manager,'');
   managerPicker.value=available.some(q=>q.id===selectedQueue)?selectedQueue:'';
   manager.showModal();
   renderManager();
   await run(manager,async()=>{
     await refreshFromBackend();
     selectedQueue=available.some(q=>q.id===selectedQueue)?selectedQueue:available[0]?.id||'';
     managerPicker.value=selectedQueue;
   });
   if(manager.open)selectedQueueButton().focus();
 }
 function localInstant(day,clock) {
   if(!/^\d{4}-\d{2}-\d{2}$/.test(day)||!/^([01]\d|2[0-3]):[0-5]\d$/.test(clock))throw new Error('Enter a date as YYYY-MM-DD and a 24-hour time as HH:MM.');
   const date=new Date(day+'T'+clock);
   if(!Number.isFinite(date.getTime())||dateText(date)!==day||timeText(date)!==clock) {
     throw new Error('That local date or time does not exist. Check the calendar and clock.');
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
 byId('queue-stop').onclick=()=>run(manager,async()=>{
   const q=currentQueue();
   const count=await call('StopQueue',managerPicker.value);
   await refreshFromBackend();
   setFeedback(manager,(count?`Paused ${count} download${count===1?'':'s'}. `:'')+(q?.scheduledAt||q?.weeklySchedule?'Scheduled start cleared. ':'')+'Partial data kept.');
 });
 byId('queue-start').onclick=()=>run(manager,async()=>{
   const started=await call('StartQueue',managerPicker.value);
   await refreshFromBackend();
   const weekly=available.find(x=>x.id===managerPicker.value)?.weeklySchedule;
   setFeedback(manager,`${started} download${started===1?'':'s'} released.`+(weekly?' The weekly schedule is still enabled.':''));
 });
 byId('queue-set').onclick=()=>run(manager,async()=>{
   const clock=startEnabled.checked?scheduleTime.value:'';
   const stop=endEnabled.checked?endTime.value:'';
   if(clock&&stop&&clock===stop)throw new Error('Choose a different stop time.');
   if(scheduleMode.checked){
     const weekdays=dayInputs.filter(x=>x.checked).map(x=>Number(x.value));
     if(!weekdays.length)throw new Error('Choose at least one weekday.');
     await call('ScheduleQueueWeekly',managerPicker.value,{localTime:clock,endLocalTime:stop,weekdays,timeZone:scheduleTimeZone()});
     await refreshFromBackend();setFeedback(manager,'Weekly schedule saved.');
   }else{
     let start=clock?localInstant(scheduleDate.value,clock):null;
     let end=null;
     if(stop){
       let day=scheduleDate.value;
       if(start&&stop<clock){const next=new Date(day+'T12:00');next.setDate(next.getDate()+1);day=dateText(next)}
       end=localInstant(day,stop);
     }
     if(api?.ScheduleQueueWindow)await call('ScheduleQueueWindow',managerPicker.value,start?.toISOString()||'',end?.toISOString()||'');
     else if(start&&!end)await call('ScheduleQueue',managerPicker.value,start.toISOString());
     else throw new Error('Stop scheduling requires the latest desktop app.');
     await refreshFromBackend();
     setFeedback(manager,'Schedule saved.');
   }
 });
 byId('queue-clear').onclick=()=>run(manager,async()=>{
   if(api?.ScheduleQueueWindow)await call('ScheduleQueueWindow',managerPicker.value,'','');
   else await call('ScheduleQueue',managerPicker.value,'');
   scheduleKey='';await refreshFromBackend();
   setFeedback(manager,'Schedule cleared. Held downloads will not start automatically.');
 });

})();
