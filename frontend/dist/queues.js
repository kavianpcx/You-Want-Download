'use strict';
(() => {
 const byId = id => document.getElementById(id);
 const manager = byId('queues-dialog');
 const managerPicker=byId('queue-select'), scheduleDate=byId('queue-date'), scheduleTime=byId('queue-time');
 const queueList=byId('queue-list'), queueTabs=[byId('queue-tab-schedule'),byId('queue-tab-files')];
 const scheduleMode=byId('queue-mode-repeat'), calendar=byId('queue-calendar'), calendarToggle=byId('queue-calendar-toggle');
 const scheduleZone=Intl.DateTimeFormat().resolvedOptions().timeZone||'UTC';
 let stopDay='',choosingStop=false;
 const autoDate=el('button','secondary-btn','×');
 autoDate.type='button';
 autoDate.id='queue-date-auto';
 autoDate.hidden=true;
 autoDate.style.display='none';
 const autoDateNote=el('span','time-caption');
 autoDateNote.id='queue-once-default-note';
 calendarToggle.after(autoDate,autoDateNote);
 autoDate.onclick=()=>{
   stopDay='';choosingStop=false;scheduleDate.value='';
   updateDateLabel();
   toggleCalendar(false);
   calendarToggle.focus();
 };
 const startEnabled=byId('queue-start-enabled'),endEnabled=byId('queue-end-enabled'),endTime=byId('queue-end-time');
 const work=byId('queue-work'), sidebar=byId('queue-sidebar');
 const startClock=byId('queue-start-clock'),endClock=byId('queue-end-clock');
 const startDetail=byId('queue-start-detail'),endDetail=byId('queue-end-detail');
 // Keep the fixed-position fallback outside the scheduler grid's scroll clip.
 manager.append(calendar);
 function setupClock(parent,hidden,label) {
   const field=el('input','queue-clock-field');
   field.type='text';field.dir='ltr';field.inputMode='numeric';field.size=5;field.maxLength=5;
   field.id=hidden.id+'-editor';
   field.placeholder='HH:mm';field.setAttribute('aria-label',label+' time');
   const valid=value=>/^([01]\d|2[0-3]):[0-5]\d$/.test(value);
   field.addEventListener('input',()=>{
     hidden.value=valid(field.value)?field.value:'';
     field.setAttribute('aria-invalid',String(!hidden.value));
     syncSchedulePreview();
   });
   field.addEventListener('keydown',event=>{
     // A clock accepts text/minute navigation only. Enter is not a request
     // to start a queue or save a draft.
     if(event.key==='Enter'){event.preventDefault();event.stopPropagation();return;}
     if(!['ArrowUp','ArrowDown'].includes(event.key)||!valid(field.value))return;
     event.preventDefault();
     const [h,m]=field.value.split(':').map(Number),value=Math.max(0,Math.min(1439,h*60+m+(event.key==='ArrowUp'?1:-1)*(event.shiftKey?15:1)));
     field.value=String(Math.floor(value/60)).padStart(2,'0')+':'+String(value%60).padStart(2,'0');
     field.dispatchEvent(new Event('input'));
   });
   parent.append(field);
   return {
     set:clock=>{hidden.value=clock;field.value=clock;field.setAttribute('aria-invalid','false')},
     disable:off=>{field.disabled=off}
   };
 }
 const startControls=setupClock(startClock,scheduleTime,'Start');
 const endControls=setupClock(endClock,endTime,'End');
 const noEnd=el('span','','No end time');
 noEnd.id='queue-no-end';
 endClock.append(noEnd);
 const dayNames=['Sunday','Monday','Tuesday','Wednesday','Thursday','Friday','Saturday'];
 const dayInputs=dayNames.map((day,i)=>{
   const label=document.createElement('label'), input=document.createElement('input'), caption=el('span','queue-weekday-label',day.slice(0,3));
   input.type='checkbox';input.value=String(i);
   caption.setAttribute('data-no-translate','');
   label.append(input,caption);
   input.setAttribute('aria-label',day);
   byId('queue-repeat-fields').querySelector('.scheduler-weekdays').append(label);
   return input;
 });
 const presets=el('div','queue-day-presets');
 presets.id='queue-day-presets';
 // Explicit ranges avoid assuming a locale's workweek or changing the
 // engine's Sunday-based indices. Only mutate the existing draft inputs.
 for(const indices of [[1,2,3,4,5],[6,0],[0,1,2,3,4,5,6]]){
   const btn=el('button','secondary-btn');
   btn.type='button';btn.dataset.noTranslate='';
   btn.addEventListener('click',()=>{
     if(busy||!scheduleMode.checked||btn.matches(':disabled'))return;
     dayInputs.forEach((input,i)=>input.checked=indices.includes(i));
     syncSchedulePreview();
   });
   btn.days=indices;presets.append(btn);
 }
 byId('queue-repeat-fields').append(presets);

 function localizeWeekdays(){
   const locale=document.documentElement.lang||'en';
   const format=style=>new Intl.DateTimeFormat(locale,{weekday:style,timeZone:'UTC'});
   const short=format('short'), full=format('long');
   for(const [i,input] of dayInputs.entries()){
     const date=new Date(Date.UTC(2023,0,1+i)), label=input.parentElement, caption=label.querySelector('.queue-weekday-label');
     const name=full.format(date);
     input.setAttribute('aria-label',name);label.title=name;caption.textContent=short.format(date);
   }
   for(const btn of presets.children){
     const days=btn.days;
     const name=i=>dayInputs[i].parentElement.querySelector('.queue-weekday-label').textContent;
     btn.textContent=days.length===7?(window.ywdNextLocaleCopy?.[locale]?.get('Every day')||'Every day'):name(days[0])+' – '+name(days.at(-1));
     btn.title=days.map(i=>dayInputs[i].parentElement.title).join(', ');
   }
 }
 new MutationObserver(localizeWeekdays).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
 localizeWeekdays();
 let queueListKey='', scheduleKey='', calendarDate=null, calendarTopLayer=false;
 const currentQueue=()=>available.find(x=>x.id===managerPicker.value);
 // Split only when the actual work area can provide 560px for files,
 // 380px for the schedule, and the 16px separation (not screen width).
 const twoColumnQueue=()=>manager.classList.contains('v2-queues-page')&&work.clientWidth>=956||
   manager.classList.contains('queue-original-page')&&matchMedia('(min-width:1280px)').matches;
 let currentTab=1;
 const draftByQueue=new Map();
 const queueViewByID=new Map();
 const sectionHeadings=queueTabs.map((tab,i)=>{
   const panel=byId(tab.getAttribute('aria-controls'));
   const heading=el('h4','queue-split-heading',i?'Files in the queue':'Schedule');
   heading.id=panel.id+'-heading';heading.hidden=true;
   panel.prepend(heading);return heading;
 });
 const scheduleTimeZone=()=>scheduleMode.checked?(currentQueue()?.weeklySchedule?.timeZone||scheduleZone):scheduleZone;

 const pad=n=>String(n).padStart(2,'0');
 const dateText=d=>[String(d.getFullYear()).padStart(4,'0'),pad(d.getMonth()+1),pad(d.getDate())].join('-');
 const timeText=d=>pad(d.getHours())+':'+pad(d.getMinutes());
 const longDay=date=>new Intl.DateTimeFormat(document.documentElement.lang||'en',{calendar:'gregory',dateStyle:'full'}).format(date);
 const monthLong=new Intl.DateTimeFormat(undefined,{year:'numeric',month:'long'});
 function showTab(index,focus=false){
   currentTab=index;
   const split=twoColumnQueue(), modern=manager.classList.contains('v2-queues-page');
   manager.classList.toggle('queue-detail-split',modern&&split);
   manager.dataset.queueTab=index===1?'files':'schedule';
   const showSections=split&&manager.classList.contains('queue-original-page');
   const tabList=byId('queue-tabs');
   // Both interfaces open the file list first; preserve true schedule targets.
   if(tabList.firstElementChild!==queueTabs[1])tabList.prepend(queueTabs[1]);
   tabList.hidden=split;
   queueTabs.forEach((tab,i)=>{
     tab.setAttribute('aria-selected',String(index===i));tab.tabIndex=i===index?0:-1;
     const panel=byId(tab.getAttribute('aria-controls'));
     panel.hidden=!split&&i!==index;
     sectionHeadings[i].hidden=!showSections;
     panel.setAttribute('role',split?'region':'tabpanel');
     const label=showSections?sectionHeadings[i].id:split&&modern?(i?'v2-queue-files-heading':'v2-queue-schedule-heading'):tab.id;
     panel.setAttribute('aria-labelledby',label);
   });
   byId('queue-schedule-actions').hidden=!split&&index!==0;
   if(!split&&index!==0)toggleCalendar(false);
   if(focus)queueTabs[index].focus();
 }
 manager.addEventListener('keydown',event=>{
   if(event.key!=='Escape'||event.defaultPrevented||currentTab!==0||byId('queue-tabs').hidden||!calendar.hidden)return;
   if(event.target.closest('select, [role="listbox"], [aria-expanded="true"]'))return;
   event.preventDefault();event.stopPropagation();showTab(1,true);
 },true);
 queueTabs.forEach((tab,i)=>{
   tab.onclick=()=>{if(currentTab!==i)setFeedback(manager,'');showTab(i);};
   tab.onkeydown=event=>{
     if(!['ArrowLeft','ArrowRight','Home','End'].includes(event.key))return;
     event.preventDefault();
     setFeedback(manager,'');
     const visualOrder=[...byId('queue-tabs').children].map(t=>queueTabs.indexOf(t));
     showTab(event.key==='Home'?visualOrder[0]:event.key==='End'?visualOrder.at(-1):1-i,true);
   };
 });
 if(typeof ResizeObserver==='function')new ResizeObserver(()=>{
   if(!manager.open||!manager.classList.contains('v2-queues-page')||manager.classList.contains('queue-detail-split')===twoColumnQueue())return;
   const focused=document.activeElement, pane=queueTabs.findIndex(tab=>byId(tab.getAttribute('aria-controls')).contains(focused));
   showTab(pane>=0?pane:currentTab);
 }).observe(work);
 matchMedia('(min-width:1280px)').addEventListener('change',()=>{if(manager.classList.contains('queue-original-page'))showTab(currentTab)});
 const queueRows=new Map();
 const modernWorkspace=()=>manager.classList.contains('v2-queues-page');
 const compactOriginalMedia=matchMedia('(max-width:1279px)');
 const compactOriginal=()=>manager.classList.contains('queue-original-page')&&compactOriginalMedia.matches;
 // Keep the full desktop queue list in Original's spacious workspace, but at
 // narrow sizes avoid spending an entire column on a truncated queue name.
 const originalPickerWrap=el('div','original-queue-picker-wrap');
 originalPickerWrap.hidden=true;
 const originalPicker=el('select','original-queue-picker');
 originalPicker.id='original-queue-picker';
 originalPicker.setAttribute('data-native-select','');
 originalPicker.setAttribute('aria-label','Select queue');
 const originalSingleName=el('span','original-single-queue-name');
 originalSingleName.tabIndex=-1;originalSingleName.dir='auto';originalSingleName.setAttribute('data-no-translate','');
 const originalRename=el('button','icon-btn original-queue-picker-action');
 const originalDelete=el('button','icon-btn original-queue-picker-action original-queue-picker-delete');
 for(const [button,label,glyph] of [[originalRename,'Rename queue','queue-edit'],[originalDelete,'Delete queue','queue-trash']]){
   button.type='button';button.title=label;button.setAttribute('aria-label',label);button.append(icon(glyph));
 }
 originalRename.setAttribute('aria-controls','queue-create-form');
 originalRename.setAttribute('aria-expanded','false');
 originalPicker.addEventListener('change',()=>{
   const target=originalPicker.value;
   // Native selection changes immediately on input. Keep the actual current
   // queue displayed until Save/Discard is accepted, even when cancelled.
   originalPicker.value=managerPicker.value;
   if(!busy)selectQueue(target,null,true);
 });
 originalRename.onclick=()=>{const q=currentQueue();if(!busy&&q){const open=createForm.hidden||renameID!==q.id;toggleCreate(open,q);if(!open)originalRename.focus();}};
 originalDelete.onclick=()=>{const q=currentQueue();if(!busy&&q){toggleCreate(false);promptDelete(q);}};
 originalPickerWrap.append(originalPicker,originalSingleName,originalRename,originalDelete);queueList.before(originalPickerWrap);
 function refreshOriginalPicker(){
   const q=currentQueue(), key=JSON.stringify(available.map(item=>[item.id,item.name]));
   if(originalPicker.dataset.key!==key){
     originalPicker.dataset.key=key;originalPicker.replaceChildren(...available.map(item=>{const entry=option(item.id,item.name);entry.setAttribute('data-no-translate','');return entry;}));
   }
   originalPicker.value=q?.id||'';originalPicker.title=q?.name||'Select queue';
   // A switcher is a choice only when there are two or more queues.
   originalPicker.hidden=available.length<2;
   originalSingleName.hidden=available.length!==1;
   originalSingleName.textContent=q?.name||'';originalSingleName.title=q?.name||'';
   originalPicker.disabled=busy||!q;
   originalRename.disabled=busy||!q||!api?.RenameQueue;originalDelete.disabled=busy||!q||!api?.DeleteQueue;
   for(const [button,label] of [[originalRename,'Rename queue'],[originalDelete,'Delete queue']]){
     const caption=q?label+': '+q.name:label;if(button.dataset.caption!==caption){button.dataset.caption=caption;button.setAttribute('aria-label',caption);}
   }
   originalRename.setAttribute('aria-expanded',String(!!q&&renameID===q.id&&!createForm.hidden));
   originalPickerWrap.hidden=!q||!compactOriginal();
 }
 compactOriginalMedia.addEventListener('change',()=>{
   if(!manager.classList.contains('queue-original-page')||!manager.open)return;
   const focused=queueList.contains(document.activeElement)||originalPickerWrap.contains(document.activeElement);
   renderManager();if(focused)selectedQueueButton().focus({preventScroll:true});
 });
 function selectedQueueButton(){
   if(modernWorkspace()){
     if(work.hidden)return newQueue;
     const strip=byId('v3-queue-strip');
     return (strip&&!strip.hidden&&strip.querySelector('[aria-selected=true]'))||byId('queue-selected-name');
   }
   return compactOriginal()&&!originalPickerWrap.hidden?(originalPicker.hidden?originalSingleName:originalPicker):(queueRows.get(managerPicker.value)?.button||newQueue);
 }
 function revealSelectedQueue(strip,button=strip.querySelector('[aria-selected=true]')){
   if(strip.hidden||!button)return;
   const outer=strip.getBoundingClientRect(),inner=button.getBoundingClientRect();
   const delta=inner.left<outer.left?inner.left-outer.left-5:inner.right>outer.right?inner.right-outer.right+5:0;
   if(delta)strip.scrollBy({left:delta,behavior:'instant'});
 }
 function renderQueueList(){
   // V2's application rail is the single list of queues. A selected-queue
   // menu in the workspace exposes just the actions for that queue.
   if(modernWorkspace()){
     const q=currentQueue(), picker=byId('v2-queue-switcher');
     const key=JSON.stringify(available.map(q=>[q.id,q.name]));
     if(picker){
       // enhanceSelects may wrap the legacy picker. Mount the real tab strip
       // as a sibling of the entire legacy holder rather than inside it.
       const holder=picker.closest('.v2-queue-switcher-wrap')||picker.parentElement;
       holder.hidden=true;
       let strip=byId('v3-queue-strip');
       if(!strip){
         strip=el('div','v3-queue-strip');strip.id='v3-queue-strip';strip.setAttribute('role','tablist');strip.setAttribute('aria-label','Switch queue');
         holder.after(strip);
         let drag=null;
         strip.addEventListener('pointerdown',event=>{
           if(event.button===0&&event.pointerType==='mouse')drag={x:event.clientX,left:strip.scrollLeft,id:event.pointerId};
         });
         strip.addEventListener('pointermove',event=>{
           if(!drag||drag.id!==event.pointerId||!(event.buttons&1))return;
           const dx=event.clientX-drag.x;
           if(!drag.moved&&Math.abs(dx)<6)return;
           strip.setPointerCapture(event.pointerId);drag.moved=true;
           strip.scrollLeft=drag.left-dx;
         });
         strip.addEventListener('click',event=>{
           if(drag?.moved&&event.detail){event.preventDefault();event.stopPropagation()}
           drag=null;
         },true);
         strip.addEventListener('pointercancel',()=>{drag=null});
         strip.addEventListener('wheel',event=>{
           if(event.ctrlKey||event.deltaX||strip.scrollWidth<=strip.clientWidth)return;
           const old=strip.scrollLeft;
           strip.scrollLeft+=event.deltaY*(getComputedStyle(strip).direction==='rtl'?-1:1);
           if(old!==strip.scrollLeft)event.preventDefault();
         },{passive:false});
         if(typeof ResizeObserver==='function')new ResizeObserver(()=>revealSelectedQueue(strip)).observe(strip);
       }
       if(strip.parentElement!==holder.parentElement)holder.after(strip);
       if(strip.dataset.key!==key){
         strip.dataset.key=key;
         strip.replaceChildren(...available.map(item=>{
           const button=el('button','v3-queue-tab',item.name);button.type='button';button.title=item.name;
           button.dataset.queue=item.id;button.setAttribute('role','tab');button.setAttribute('aria-controls','queue-work');button.setAttribute('data-no-translate','');
           button.onclick=()=>selectQueue(item.id,null,true);
           button.onkeydown=event=>{
             if(!['ArrowLeft','ArrowRight','Home','End'].includes(event.key))return;
             const tabs=[...strip.children],idx=tabs.indexOf(button),sign=getComputedStyle(strip).direction==='rtl'?-1:1;
             const next=event.key==='Home'?0:event.key==='End'?tabs.length-1:Math.max(0,Math.min(tabs.length-1,idx+(event.key==='ArrowRight'?1:-1)*sign));
             event.preventDefault();selectQueue(tabs[next].dataset.queue,null,true);
           };
           return button;
         }));
       }
       strip.hidden=available.length<2;
       for(const button of strip.children){
         const selected=button.dataset.queue===q?.id;
         const dirty=selected?savedScheduleDraft!==scheduleDraftKey():draftByQueue.has(button.dataset.queue);
         button.setAttribute('aria-selected',String(selected));button.tabIndex=selected?0:-1;button.disabled=busy;
         button.dataset.dirty=String(dirty);
         button.setAttribute('aria-label',button.textContent+(dirty?' — Unsaved changes':''));
         if(selected&&!strip.hidden&&strip.dataset.visibleID!==q?.id){
           strip.dataset.visibleID=q.id;
           revealSelectedQueue(strip,button);
         }
       }
     }
     const menu=byId('v2-selected-queue-menu');
     if(menu&&menu.dataset.queue!==q?.id){
       menu.open=false;menu.dataset.queue=q?.id||'';
       menu.querySelector('summary').setAttribute('aria-label','Queue actions: '+(q?.name||''));
       for(const action of menu.querySelectorAll('button')){
         action.setAttribute('aria-label',action.dataset.label+': '+(q?.name||''));
       }
     }
     if(menu){
       byId('v2-queue-rename').disabled=busy||!q||!api?.RenameQueue;
       byId('v2-queue-delete').disabled=busy||!q||!api?.DeleteQueue;
     }
     return;
   }
   const key=JSON.stringify(available.map(q=>[q.id,q.name]));
   const focused=key!==queueListKey&&queueList.contains(document.activeElement);
   if(key!==queueListKey){
     queueListKey=key;queueRows.clear();
     queueList.replaceChildren(...available.map(q=>{
       const item=el('li','scheduler-queue-row'), button=el('button','scheduler-queue-button');
       button.type='button';button.dataset.queue=q.id;button.title=q.name;
       button.append(icon('folder'),el('span','scheduler-queue-name',q.name));
       button.onclick=()=>selectQueue(q.id,null,true);
       const rename=el('button','icon-btn scheduler-row-action'), del=el('button','icon-btn scheduler-row-action scheduler-row-delete');
       for(const [control,name,glyph] of [[rename,'Rename queue','queue-edit'],[del,'Delete queue','queue-trash']]){
         control.type='button';control.title=name;
         control.setAttribute('aria-label',name+': '+q.name);control.append(icon(glyph));
       }
       rename.setAttribute('aria-controls','queue-create-form');
       rename.onclick=()=>{
         if(busy)return;
         const open=createForm.hidden||renameID!==q.id;
         selectQueue(q.id,()=>{toggleCreate(open,q);if(!open)rename.focus();});
       };
       del.onclick=()=>{
         if(busy)return;
         selectQueue(q.id,()=>{toggleCreate(false);promptDelete(q);});
       };
       item.append(button,rename,del);queueRows.set(q.id,{button,rename,del,item});
       return item;
     }));
   }
   for(const [id,row] of queueRows){
     const selected=id===managerPicker.value, first=queueRows.values().next().value===row;
     row.item.classList.toggle('is-current',selected);
     if(selected)row.button.setAttribute('aria-current','true');else row.button.removeAttribute('aria-current');
     row.button.disabled=busy;
     row.button.tabIndex=selected||!managerPicker.value&&first?0:-1;
     row.rename.disabled=busy||!api?.RenameQueue;row.del.disabled=busy||!api?.DeleteQueue;
     row.rename.tabIndex=row.del.tabIndex=selected?0:-1;
     row.rename.setAttribute('aria-expanded',String(renameID===id&&!createForm.hidden));
   }
   refreshOriginalPicker();
   if(focused)selectedQueueButton().focus();
 }
 manager.addEventListener('click',event=>{
   const action=event.target.closest('button[data-queue-manage]');
   if(!action)return;
   const q=currentQueue();if(busy||!q)return;
   byId('v2-selected-queue-menu').open=false;
   if(action.dataset.queueManage==='rename'){toggleCreate(true,q);return;}
   toggleCreate(false);promptDelete(q);
 });
 manager.addEventListener('change',event=>{
   if(event.target.id==='v2-queue-switcher')selectQueue(event.target.value);
 });
 queueList.onkeydown=event=>{
   if(!['ArrowUp','ArrowDown','Home','End'].includes(event.key))return;
   const buttons=[...queueRows.values()].map(row=>row.button), current=buttons.indexOf(event.target);
   if(current<0||!buttons.length||busy)return;
   event.preventDefault();
   const next=event.key==='Home'?0:event.key==='End'?buttons.length-1:Math.max(0,Math.min(buttons.length-1,current+(event.key==='ArrowDown'?1:-1)));
   selectQueue(buttons[next].dataset.queue,null,true);
 };
 function rememberQueueDraft(){
   finishTimelineDrag(true);
   const from=managerPicker.value;
   if(from){
     queueViewByID.set(from,{tab:currentTab,scroll:manager.querySelector('.scheduler-grid').scrollTop,filesScroll:manager.querySelector('.queue-table-scroll').scrollTop,scheduleScroll:manager.querySelector('.v2-queue-schedule-scroll')?.scrollTop||0});
     if(savedScheduleDraft!==scheduleDraftKey())draftByQueue.set(from,readScheduleDraft());
     else draftByQueue.delete(from);
   }
 }
 function selectQueue(id,after=null,focus=false){
   if(busy||!available.some(q=>q.id===id))return;
   if(id===managerPicker.value){after?.();if(focus)selectedQueueButton()?.focus({preventScroll:true});return;}
   const navigate=()=>{
     if(!available.some(q=>q.id===id))return;
     rememberQueueDraft();
     closeImports();toggleCalendar(false);toggleCreate(false);
     selectedQueue=id;managerPicker.value=id;setFeedback(manager,'');renderManager();
     const view=queueViewByID.get(id);showTab(view?.tab??1);
     manager.querySelector('.scheduler-grid').scrollTop=view?.scroll||0;
     manager.querySelector('.queue-table-scroll').scrollTop=view?.filesScroll||0;
     const scroller=manager.querySelector('.v2-queue-schedule-scroll');
     if(scroller)scroller.scrollTop=view?.scheduleScroll||0;
     after?.();if(focus)selectedQueueButton()?.focus({preventScroll:true});
   };
   if(!requestLeave(navigate,()=>selectedQueueButton(),id))navigate();
 }
 function updateDateLabel(){
   autoDate.title=document.documentElement.lang==='fa'?'پاک کردن تاریخ':'Clear date';
   autoDate.setAttribute('aria-label',autoDate.title);
   const date=scheduleDate.value?new Date(scheduleDate.value+'T12:00'):null;
   const pair=startEnabled.checked&&endEnabled.checked;
   const labels=new Intl.DateTimeFormat(document.documentElement.lang||'en',{month:'short',day:'numeric',year:'numeric',calendar:'gregory'});
   const stop=pair&&stopDay?new Date(stopDay+'T12:00'):null;
   calendarToggle.querySelector('span').textContent=!date?'Choose date':stop?labels.format(date)+' → '+labels.format(stop):labels.format(date);
   calendarToggle.title=calendarToggle.querySelector('span').textContent;
   autoDate.hidden=!date;
   autoDate.style.display=date?'':'none';
   updateOnceNote();
   if(savedScheduleDraft)syncSchedulePreview();
 }
 function updateOnceNote(){
   const note=byId('queue-once-default-note');
   if(note)note.textContent=scheduleDate.value?'':'Next occurrence on your system clock';
 }
 function scheduleDisplay(q){
   const weekly=q?.weeklySchedule;
   if(weekly?.weekdays?.length){
     if(document.documentElement.lang==='fa'){
       const names=['یکشنبه','دوشنبه','سه‌شنبه','چهارشنبه','پنجشنبه','جمعه','شنبه'];
       const days=[...weekly.weekdays].sort((a,b)=>a-b).map(i=>names[i]).join('، ');
       const {localTime:a,endLocalTime:b,nextAt}=weekly;
       const times=a&&b?a+' تا '+b+(b<a?' (روز بعد)':''):a?'شروع '+a+'، بدون پایان':'توقف '+b;
       return days+' · '+times+(nextAt?' · '+(a?'شروع':'توقف')+' بعدی (محلی) '+localFormat.format(new Date(nextAt)):'');
     }
     const days=[...weekly.weekdays].sort((a,b)=>a-b).map(i=>dayNames[i]?.slice(0,3)).filter(Boolean);
     const range=weekly.localTime&&weekly.endLocalTime?weekly.localTime+' – '+weekly.endLocalTime+(weekly.endLocalTime<weekly.localTime?' (next day)':''):[weekly.localTime&&'start '+weekly.localTime,weekly.endLocalTime&&'stop '+weekly.endLocalTime].filter(Boolean).join('');
     return `Repeats ${days.join(', ')} · ${range}`+
        (weekly.nextAt?` · Next ${weekly.localTime?'start':'stop'} (local): ${localFormat.format(new Date(weekly.nextAt))}`:'');
   }
   return [q?.scheduledAt&&'Starts '+localFormat.format(new Date(q.scheduledAt)),q?.stopAt&&'Stops '+localFormat.format(new Date(q.stopAt))].filter(Boolean).join(' · ')||'Manual';
 }
 const schedulePreview=byId('queue-timeline');
 const duration=el('bdi','queue-duration');
 duration.dataset.noTranslate='';
 schedulePreview.querySelector('.queue-timeline-key').append(duration);
 const previewTrack=schedulePreview.querySelector('.queue-timeline-track');
 const previewBands=el('div','queue-timeline-bands');
 const bands=[el('span','queue-timeline-band'),el('span','queue-timeline-band')];
 previewBands.append(...bands);
 bands[0].setAttribute('role','slider');
 bands[0].setAttribute('aria-label','Move scheduled interval');
 bands[0].setAttribute('aria-valuemin','0');
 bands[0].setAttribute('aria-valuemax','1439');
 bands[1].setAttribute('aria-hidden','true');
 previewTrack.append(previewBands);
 const position=value=>value/14.4+'%';
 const minutes=time=>{const [hour,minute]=time.split(':').map(Number);return hour*60+minute;};
 const dragTime=value=>[Math.floor(value/60),value%60].map(n=>String(n).padStart(2,'0')).join(':');
 const clampMinute=value=>Math.max(0,Math.min(1439,value));
 let schedulePreviewKey='', timelineDrag=null;
 const previewEdges=[
   {kind:'start',toggle:startEnabled,clock:scheduleTime,controls:startControls},
   {kind:'stop',toggle:endEnabled,clock:endTime,controls:endControls}
 ];
 for(const edge of previewEdges){
   const {kind}=edge;
   edge.caption=schedulePreview.querySelector('[data-queue-event="'+kind+'"]');
   edge.handle=el('span','queue-timeline-marker');
   edge.handle.dataset.event=kind;
   edge.handle.hidden=true;
   edge.handle.tabIndex=-1;
   edge.handle.setAttribute('role','slider');
   edge.handle.setAttribute('aria-label',kind==='start'?'Start time':'Stop time');
   edge.handle.setAttribute('aria-valuemin','0');
   edge.handle.setAttribute('aria-valuemax','1439');
   const bubble=el('span','queue-timeline-bubble');bubble.setAttribute('aria-hidden','true');edge.handle.append(bubble);edge.bubble=bubble;
   previewTrack.append(edge.handle);
   edge.handle.addEventListener('keydown',event=>{
     if(edge.handle.tabIndex===-1||timelineDrag||event.altKey||event.ctrlKey||event.metaKey)return;
     const old=minutes(edge.clock.value), step=event.shiftKey?15:1;
     const targets={ArrowLeft:old-step,ArrowDown:old-step,ArrowRight:old+step,ArrowUp:old+step,PageDown:old-60,PageUp:old+60,Home:0,End:1439};
     if(!Object.hasOwn(targets,event.key))return;
     event.preventDefault();
     setDraftMinute(edge,targets[event.key]);
   });
   edge.handle.addEventListener('pointerdown',event=>{
     if(busy||edge.handle.tabIndex===-1||!event.isPrimary||event.button!==0||timelineDrag)return;
     const bounds=previewTrack.getBoundingClientRect();
     if(!bounds.width)return;
     event.preventDefault();
     edge.handle.focus({preventScroll:true});
     edge.handle.setPointerCapture(event.pointerId);
     timelineDrag={edge,id:event.pointerId,original:edge.clock.value,x:event.clientX,width:bounds.width,queue:managerPicker.value};
     edge.handle.dataset.dragging='true';
   });
   edge.handle.addEventListener('pointermove',event=>{
     if(timelineDrag?.id!==event.pointerId||timelineDrag.edge!==edge||!sameTimelineDraft(timelineDrag))return;
     const {x,width,original}=timelineDrag;
     setDraftMinute(edge,minutes(original)+Math.round((event.clientX-x)*1440/width));
   });
   edge.handle.addEventListener('pointerup',event=>{
     if(timelineDrag?.id===event.pointerId&&timelineDrag.edge===edge)finishTimelineDrag(false);
   });
   for(const kind of ['pointercancel','lostpointercapture']){
     edge.handle.addEventListener(kind,event=>{
       if(timelineDrag?.id===event.pointerId&&timelineDrag.edge===edge)finishTimelineDrag(true);
     });
   }
 }
 previewTrack.addEventListener('pointerdown',event=>{
   if(event.target!==previewTrack||busy||timelineDrag||!event.isPrimary||event.button!==0)return;
   const edge=previewEdges.find(edge=>edge.handle===document.activeElement&&edge.toggle.checked);
   if(!edge)return; // A neutral track click must not guess which endpoint.
   const rect=previewTrack.getBoundingClientRect();if(!rect.width)return;
   event.preventDefault();setDraftMinute(edge,Math.round((event.clientX-rect.left)*1440/rect.width));
 });
 function interval(){
   if(!previewEdges.every(edge=>edge.toggle.checked&&edge.clock.value))return null;
   const values=previewEdges.map(edge=>minutes(edge.clock.value));
   return values[0]===values[1]?null:values;
 }
 function rotateInterval(values,delta){
   const wrap=minute=>(minute%1440+1440)%1440;
   for(const [index,edge] of previewEdges.entries())edge.controls.set(dragTime(wrap(values[index]+delta)));
   syncSchedulePreview();
 }
 for(const band of bands){
   band.addEventListener('pointerdown',event=>{
     if(busy||!event.isPrimary||event.button!==0||timelineDrag)return;
     const values=interval(),width=previewTrack.getBoundingClientRect().width;
     if(!values||!width)return;
     event.preventDefault();
     bands[0].focus({preventScroll:true});
     // Capture on the persistent scale node, not a band that may be hidden
     // after an overnight interval is moved across the day boundary.
     previewTrack.setPointerCapture(event.pointerId);
     timelineDrag={handle:previewTrack,id:event.pointerId,values,x:event.clientX,width,queue:managerPicker.value};
   });
 }
 previewTrack.addEventListener('pointermove',event=>{
   const drag=timelineDrag;
   if(drag?.id!==event.pointerId||!drag.values||!sameTimelineDraft(drag))return;
   rotateInterval(drag.values,Math.round((event.clientX-drag.x)*1440/drag.width));
 });
 previewTrack.addEventListener('pointerup',event=>{
   if(timelineDrag?.id===event.pointerId&&timelineDrag.values)finishTimelineDrag(false);
 });
 for(const type of ['pointercancel','lostpointercapture']){
   previewTrack.addEventListener(type,event=>{
     if(timelineDrag?.id===event.pointerId&&timelineDrag.values)finishTimelineDrag(true);
   });
 }
 bands[0].addEventListener('keydown',event=>{
   if(busy||timelineDrag||event.altKey||event.ctrlKey||event.metaKey)return;
   const values=interval();
   if(!values)return;
   const step=event.shiftKey?15:1;
   const offsets={ArrowLeft:-step,ArrowDown:-step,ArrowRight:step,ArrowUp:step,PageDown:-60,PageUp:60,Home:-values[0],End:1439-values[0]};
   if(!Object.hasOwn(offsets,event.key))return;
   event.preventDefault();rotateInterval(values,offsets[event.key]);
 });
 function sameTimelineDraft(drag){
   return manager.open&&managerPicker.value===drag.queue&&(drag.edge?drag.edge.toggle.checked:!!interval());
 }
 function finishTimelineDrag(restore){
   const drag=timelineDrag;
   if(!drag)return;
   timelineDrag=null;
   if(restore&&sameTimelineDraft(drag)){
     if(drag.edge)setDraftMinute(drag.edge,minutes(drag.original));
     else rotateInterval(drag.values,0);
   }
   const handle=drag.edge?.handle||drag.handle;
   if(drag.edge)delete handle.dataset.dragging;
   if(handle.hasPointerCapture(drag.id))handle.releasePointerCapture(drag.id);
 }
 function setDraftMinute(edge,value){
   const time=dragTime(clampMinute(value));
   if(edge.clock.value===time)return;
   edge.controls.set(time);syncSchedulePreview();
 }
 manager.addEventListener('keydown',event=>{
   if(event.key!=='Escape'||!timelineDrag)return;
   event.preventDefault();event.stopPropagation();finishTimelineDrag(true);
 },true);
 manager.addEventListener('close',()=>{finishTimelineDrag(false);rememberQueueDraft()});
 // A window resize changes the pixels-per-minute scale. End the gesture
 // without changing the last draft value rather than applying a stale scale.
 if(typeof ResizeObserver==='function')new ResizeObserver(()=>{
   if(timelineDrag&&Math.abs(previewTrack.getBoundingClientRect().width-timelineDrag.width)>0.5)finishTimelineDrag(false);
 }).observe(previewTrack);
 function syncSchedulePreview(){
   if(timelineDrag&&(!sameTimelineDraft(timelineDrag)||busy))finishTimelineDrag(false);
   const times=previewEdges.map(edge=>edge.toggle.checked?edge.clock.value:'');
   const [a,b]=times.map(time=>time?minutes(time):null);
   updateScheduleDraft();
   const selectedDays=dayInputs.filter(x=>x.checked).map(x=>Number(x.value));
   const key=JSON.stringify([times,busy,scheduleMode.checked,selectedDays,scheduleDate.value,stopDay,document.documentElement.lang]);
   if(key===schedulePreviewKey)return;
   schedulePreviewKey=key;
   for(const btn of presets.children){
     btn.setAttribute('aria-pressed',String(selectedDays.length===btn.days.length&&btn.days.every(i=>selectedDays.includes(i))));
   }
   const dayCount=explicitStopDay()?(Date.parse(stopDay)-Date.parse(scheduleDate.value))/86400000:0;
   const extended=dayCount>1||dayCount===1&&b>=a;
   const overnight=a!==null&&b!==null&&b<a&&!extended;
   const ranges=extended||a===null||b===null||a===b?[]
     :(overnight?[[a,1440],[0,b]]:[[a,b]]).filter(([from,to])=>from<to);
   for(const [index,band] of bands.entries()){
     const range=ranges[index];
     band.hidden=!range;
     if(range){band.style.left=position(range[0]);band.style.width=position(range[1]-range[0]);}
   }
   bands[0].tabIndex=ranges.length&&!busy?0:-1;
   bands[0].setAttribute('aria-disabled',String(busy));
   if(ranges.length){
     bands[0].setAttribute('aria-valuenow',String(a));
     bands[0].setAttribute('aria-valuetext',times.join(' – '));
   }
   for(const [i,offset] of [a,b].entries()){
     const {caption,handle,bubble}=previewEdges[i];
     caption.hidden=handle.hidden=offset===null;
     caption.querySelector('bdi').textContent=times[i];
     handle.tabIndex=offset===null||busy?-1:0;
     handle.setAttribute('aria-disabled',String(busy));
     if(offset===null)continue;
     handle.style.left=position(offset);bubble.textContent=times[i];
     handle.setAttribute('aria-valuenow',String(offset));
     handle.setAttribute('aria-valuetext',times[i]);
   }
   // Wall-clock span of the draft, independent of DST elapsed time.
   const span=a===null||b===null?0:dayCount>0?dayCount*1440+b-a:(b-a+1440)%1440;
   duration.hidden=!span;
   if(span){
     const unit=(n,unit)=>new Intl.NumberFormat(document.documentElement.lang||'en',{style:'unit',unit,unitDisplay:'short'}).format(n);
     duration.textContent=[span>=60&&unit(Math.floor(span/60),'hour'),span%60&&unit(span%60,'minute')].filter(Boolean).join(' ');
   }
   const overnightLabel=byId('queue-timeline-next');
   overnightLabel.hidden=!overnight;
   if(overnight){
     const dayLabel=n=>new Intl.DateTimeFormat(document.documentElement.lang||'en',{weekday:'short',timeZone:'UTC'}).format(new Date(Date.UTC(2023,0,1+n)));
     const day=scheduleMode.checked&&selectedDays.length===1?selectedDays[0]:!scheduleMode.checked&&scheduleDate.value?new Date(scheduleDate.value+'T12:00').getDay():null;
     // Keep the generic localized label separate from the locale's actual
     // weekday/time values. A multi-day repeat has no single weekday pair.
     const value=day===null?'':dayLabel(day)+' '+times[0]+' → '+dayLabel((day+1)%7)+' '+times[1];
     let label=overnightLabel.querySelector('[data-overnight-label]');
     if(!label){
       label=el('bdi','queue-overnight-days');label.dir='ltr';label.dataset.overnightLabel='';label.setAttribute('data-no-translate','');
       overnightLabel.replaceChildren(el('span','','Next day'),label);
     }
     label.hidden=!value;label.textContent=value;
   }
   schedulePreview.hidden=a===null&&b===null;
   schedulePreview.classList.toggle('multi-day',extended);
 }
 let savedScheduleDraft='';
 const scheduleDraftKey=()=>!startEnabled.checked&&!endEnabled.checked?'manual':JSON.stringify([scheduleMode.checked,startEnabled.checked?scheduleTime.value:'',endEnabled.checked?endTime.value:'',
   scheduleMode.checked?'':scheduleDate.value,explicitStopDay(),scheduleMode.checked?dayInputs.filter(x=>x.checked).map(x=>x.value):[]]);
 function readScheduleDraft(){
   return {base:savedScheduleDraft,repeat:scheduleMode.checked,start:startEnabled.checked,stop:endEnabled.checked,clock:scheduleTime.value,end:endTime.value,date:scheduleDate.value,stopDay,days:dayInputs.map(x=>x.checked)};
 }
 let manualOperationDraft=null;
 const nextOccurrence=el('p','queue-note queue-next-occurrence');
 nextOccurrence.id='queue-next-occurrence';nextOccurrence.hidden=true;
 autoDateNote.after(nextOccurrence);
 function updateNextOccurrence(){
   const enabled=startEnabled.checked||endEnabled.checked;
   nextOccurrence.hidden=!enabled||scheduleMode.checked;
   if(nextOccurrence.hidden)return;
   const start=startEnabled.checked?scheduleTime.value:'',end=endEnabled.checked?endTime.value:'';
   if((startEnabled.checked&&!start)||(endEnabled.checked&&!end)||(start&&start===end&&!distinctDays())){
     nextOccurrence.textContent='';return;
   }
   try{
     const [a,b]=onceWindow(scheduleDate.value,start,end);
     const now=new Date();
     if((a&&a<=now)||(b&&b<=now))throw new Error('Choose a future schedule time.');
     const fa=document.documentElement.lang==='fa';
     const value=[a&&(fa?'شروع ':'Starts ')+localFormat.format(a),b&&(fa?'پایان ':'Stops ')+localFormat.format(b)].filter(Boolean).join(' · ');
     if(nextOccurrence.textContent!==value)nextOccurrence.textContent=value;
     nextOccurrence.dataset.invalid='false';
   }catch(error){nextOccurrence.textContent=error?.message||String(error);nextOccurrence.dataset.invalid='true';return nextOccurrence.textContent;}
   return '';
 }
 const draftStatus=el('p','queue-note queue-draft-state');
 draftStatus.id='queue-draft-status';
 // Put the draft cue in the existing timeline legend rather than a new
 // row that would displace a pointer target halfway through a drag. When
 // both endpoints are disabled the timeline is hidden; keep validation
 // visible outside it instead.
 schedulePreview.querySelector('.queue-timeline-key').append(draftStatus);
 const manualMode=el('p','queue-note queue-manual-mode','Manual');
 manualMode.id='queue-manual-mode';manualMode.hidden=true;schedulePreview.before(manualMode);
 const savedSummary=byId('queue-current');
 const savedCaption=el('strong','queue-saved-caption','Saved schedule');
 const savedValue=el('span','queue-saved-value');
 savedSummary.replaceChildren(savedCaption,savedValue);
 const startPolicy=el('p','queue-note queue-start-policy','Start now does not save this draft. Saved stops and weekly rules still apply.');
 startPolicy.id='queue-start-policy';startPolicy.hidden=true;
 savedSummary.after(startPolicy);
 const liveNotice=el('p','queue-note','Scheduled starts require the app to be open and awake.');
 byId('queue-timezone').parentElement.after(liveNotice);
 const policy=el('details','queue-schedule-policy');
 policy.append(el('summary','','Scheduling help'));
 byId('queue-schedule-note').before(policy);policy.append(byId('queue-schedule-note'),byId('queue-clock-note'));
 function updateScheduleDraft(){
   const changed=savedScheduleDraft!==scheduleDraftKey();
   const sameTime=startEnabled.checked&&endEnabled.checked&&scheduleTime.value===endTime.value&&!distinctDays();
   const enabled=startEnabled.checked||endEnabled.checked;
   const noDays=enabled&&scheduleMode.checked&&!dayInputs.some(input=>input.checked);
   const invalidClock=(startEnabled.checked&&!scheduleTime.value)||(endEnabled.checked&&!endTime.value);
   const occurrenceError=updateNextOccurrence();
   const hasTimeline=(startEnabled.checked&&!!scheduleTime.value)||(endEnabled.checked&&!!endTime.value);
   const legend=schedulePreview.querySelector('.queue-timeline-key');
   if(hasTimeline){if(draftStatus.parentElement!==legend)legend.append(draftStatus);}
   else if(draftStatus.nextElementSibling!==schedulePreview)schedulePreview.before(draftStatus);
   draftStatus.hidden=!changed||Boolean(occurrenceError);
   draftStatus.dataset.changed=String(changed);
   draftStatus.setAttribute('aria-hidden',String(!changed));
   const caption=invalidClock?'Enter a valid HH:mm time.':sameTime?'Choose a different stop time.':noDays?'Choose at least one weekday.':occurrenceError||'Unsaved schedule changes';
   if(draftStatus.dataset.caption!==caption){draftStatus.dataset.caption=caption;draftStatus.textContent=caption;}
   draftStatus.dataset.invalid=String(!!(sameTime||noDays||invalidClock||occurrenceError));
   const activeTab=byId('v3-queue-strip')?.querySelector('[aria-selected=true]');
   if(activeTab){activeTab.dataset.dirty=String(changed);activeTab.setAttribute('aria-label',activeTab.textContent+(changed?' — Unsaved changes':''));}
   manager.dataset.scheduleDirty=String(changed);
   const button=byId('queue-set'), start=byId('queue-start'), stop=byId('queue-stop');
   start.classList.toggle('primary-btn',!changed&&!start.hidden);
   start.classList.toggle('secondary-btn',changed||start.hidden);
   stop.classList.toggle('primary-btn',!changed&&!stop.hidden);
   stop.classList.toggle('secondary-btn',changed||stop.hidden);
   const label=changed?'Start now':start.dataset.cleanCaption||'Start selected queue';
   if(start.dataset.caption!==label){start.dataset.caption=label;byId('queue-start-label').textContent=label;}
   start.title=start.disabled&&!jobs.some(item=>item.queueId===managerPicker.value)?(document.documentElement.lang==='fa'?'ابتدا دانلودی به صف اضافه کنید':'Add downloads to this queue first'):changed?'Start now without saving changes. A saved one-time start is consumed; saved stops and weekly rules remain.':'Start the selected queue now';
   startPolicy.hidden=!changed||start.hidden||start.disabled;
   if(!startPolicy.hidden)start.setAttribute('aria-describedby',startPolicy.id);else start.removeAttribute('aria-describedby');
   if(button){
     button.classList.toggle('primary-btn',changed);
     button.classList.toggle('secondary-btn',!changed);

     const unavailable=!currentQueue()||sameTime||noDays||invalidClock||!!occurrenceError||!changed||(!enabled&&!currentQueue()?.scheduledAt&&!currentQueue()?.stopAt&&!currentQueue()?.weeklySchedule)||(!scheduleMode.checked&&startEnabled.checked&&!jobs.some(j=>j.queueId===managerPicker.value&&j.queueHeld))||(enabled&&scheduleMode.checked&&!api?.ScheduleQueueWeekly);
     button.disabled=busy||unavailable;button.dataset.draftReady=String(!unavailable);
   }
 }
 for(const day of dayInputs)day.addEventListener('change',syncSchedulePreview);
 function updateScheduleMode(){
   const repeat=scheduleMode.checked;
   byId('queue-timezone').textContent=scheduleTimeZone();
   const settingTime=startEnabled.checked||endEnabled.checked;
   manualMode.hidden=settingTime;
   const date=byId('queue-once-fields'), days=byId('queue-repeat-fields');
   const detail=!startEnabled.checked&&endEnabled.checked?endDetail:startDetail;
   if(date.parentElement!==detail)detail.append(date);
   date.hidden=repeat||!settingTime;
   days.hidden=!repeat||!settingTime;
   byId('queue-date-caption').textContent=startEnabled.checked&&endEnabled.checked?(document.documentElement.lang==='fa'?'بازهٔ تاریخ':'Date range'):startEnabled.checked?'Start date':'Stop date';
   updateDateLabel();
   byId('queue-clock-note').hidden=!settingTime;
   startControls.disable(!startEnabled.checked);
   endControls.disable(!endEnabled.checked);
   noEnd.hidden=endEnabled.checked;
   byId('queue-end-time-editor').hidden=!endEnabled.checked;
   if(endEnabled.checked)endEnabled.removeAttribute('aria-describedby');
   else endEnabled.setAttribute('aria-describedby',noEnd.id);
   if(repeat||!settingTime)toggleCalendar(false);
   syncSchedulePreview();
   byId('queue-schedule-note').textContent = !settingTime
     ? 'Enable a start, a stop, or both. The app must be open and awake to run the queue.'
     : repeat
       ? (startEnabled.checked ? 'Repeats on selected days. Missed weekly starts are skipped.' :
         'Stops on selected days. A missed stop is applied when the app next opens.')
       : (startEnabled.checked && !endEnabled.checked ?
         'Runs once. A start without a cutoff can run when the app next opens.' : 'Runs once using your system time.');
   if(startEnabled.checked&&endEnabled.checked&&!explicitStopDay()){
     byId('queue-schedule-note').textContent += ' A stop time earlier than the start falls on the next day.';
   }else if(!startEnabled.checked&&endEnabled.checked){
     byId('queue-schedule-note').textContent += ' A stop holds the queue without starting it or deleting partial downloads.';
   }
 }
 const retryEnabled=byId('queue-retry-enabled'),retryCount=byId('queue-retry-count'),retrySave=byId('queue-retry-save');
 let retryKey='';
 function renderRetry(q){
   const initial=q?.retryLimit||0, key=JSON.stringify([q?.id,initial]);
   if(key!==retryKey){retryKey=key;retryEnabled.checked=initial>0;retryCount.value=String(initial||2)}
   const valid=Number.isInteger(retryCount.valueAsNumber)&&retryCount.valueAsNumber>=1&&retryCount.valueAsNumber<=10;
   byId('queue-advanced').hidden=!api?.SetQueueRetryLimit;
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
   const start=q?.scheduledAt&&!weekly?new Date(q.scheduledAt):null, end=q?.stopAt&&!weekly?new Date(q.stopAt):null;
   const date=start||end;
   scheduleMode.checked=!!weekly;byId('queue-mode-once').checked=!weekly;
   startEnabled.checked=!!(weekly?.localTime||start);
   endEnabled.checked=!!(weekly?.endLocalTime||end);
   stopDay=start&&end?dateText(end):'';
   scheduleDate.value=date?dateText(date):'';updateDateLabel();
   startControls.set(weekly?.localTime||(start?timeText(start):'09:00'));
   endControls.set(weekly?.endLocalTime||(end?timeText(end):'18:00'));
   for(const input of dayInputs)input.checked=weekly?.weekdays?.includes(Number(input.value))||false;
   savedScheduleDraft=scheduleDraftKey();
   const inFlight=manualOperationDraft&&q&&manualOperationDraft.id===q.id?manualOperationDraft.draft:null;
   const draft=inFlight||draftByQueue.get(q?.id);
   if(draft&&(inFlight||draft.base===savedScheduleDraft)){
     // Manual execution can consume a *saved* one-time occurrence. Rebase
     // the editor's draft over that change without accidentally saving or
     // discarding it.
     if(inFlight)draftByQueue.set(q.id,{...draft,base:savedScheduleDraft});
     scheduleMode.checked=draft.repeat;byId('queue-mode-once').checked=!draft.repeat;
     startEnabled.checked=draft.start;endEnabled.checked=draft.stop;
     stopDay=draft.stopDay||'';scheduleDate.value=draft.date;updateDateLabel();
     startControls.set(draft.clock);endControls.set(draft.end);
     dayInputs.forEach((x,i)=>x.checked=draft.days[i]);
   }else if(draft)draftByQueue.delete(q.id);
   updateScheduleMode();
 }
 byId('queue-mode-once').onchange=scheduleMode.onchange=endEnabled.onchange=()=>renderManager();
 startEnabled.onchange=()=>{
   if(stopDay){
     const previous=scheduleDate.value;
     scheduleDate.value=stopDay;stopDay=previous;
   }
   renderManager();
 };
 function positionCalendar(){
   if(calendar.hidden)return;
   const anchor=calendarToggle.getBoundingClientRect();
   const dialog=manager.getBoundingClientRect();
   const scroller=calendarToggle.closest('.v2-queue-schedule-scroll')||manager.querySelector('.scheduler-grid');
   const grid=scroller.getBoundingClientRect();
   if(anchor.bottom<=grid.top||anchor.top>=grid.bottom||!anchor.width){
     toggleCalendar(false);
     return;
   }
   const margin=8,gap=5;
   const direction=getComputedStyle(calendar).direction;
   const tabBottom=Math.max(0,...queueTabs.map(tab=>tab.getBoundingClientRect().bottom));
   const upper=Math.max(margin,dialog.top+margin,grid.top+gap,tabBottom+gap);
   const footerTop=Math.min(...['queue-footer','queue-schedule-actions'].map(id=>{
     const bounds=byId(id).getBoundingClientRect();
     return bounds.height?bounds.top:Infinity;
   }));
   const lower=Math.min(innerHeight-margin,dialog.bottom-margin,grid.bottom,footerTop-gap);
   const available=lower-upper;
   if(available<=0){
     toggleCalendar(false,true);
     return;
   }
   calendar.style.maxHeight=available+'px';
   calendar.style.overflowY='auto';
   const {width,height}=calendar.getBoundingClientRect();
   const stop=endClock.getBoundingClientRect();
   const stopTop=endEnabled.checked&&stop.height&&stop.top>anchor.bottom?stop.top-gap:lower;
   const belowLimit=Math.min(lower,stopTop);
   const above=Math.max(0,anchor.top-gap-upper);
   const below=Math.max(0,belowLimit-anchor.bottom-gap);
   const leftLimit=Math.max(margin,dialog.left+margin),rightLimit=Math.min(innerWidth-margin,dialog.right-margin);
   const anchorLeft=direction==='rtl'?anchor.right-width:anchor.left;
   let left=Math.max(leftLimit,Math.min(anchorLeft,rightLimit-width));
   let top;
   if(above>=height)top=anchor.top-height-gap;
   else if(below>=height)top=anchor.bottom+gap;
   else{
     // At desktop width, use the adjacent space before shrinking the calendar.
     const side=direction==='rtl'?[anchor.right+gap,anchor.left-width-gap]:[anchor.left-width-gap,anchor.right+gap];
     const adjacent=side.find(x=>x>=margin&&x+width<=innerWidth-margin);
     const stopLabel=endEnabled.closest('label');
     const stopLabelContents=document.createRange();
     if(stopLabel)stopLabelContents.selectNodeContents(stopLabel);
     const stopToggle=stopLabel?stopLabelContents.getBoundingClientRect():null;
     const compactSide=side.find(x=>{
       if(!stopToggle?.width||!stop.width)return x>=leftLimit&&x+width<=rightLimit;
       const [first,last]=[stopToggle,stop].sort((a,b)=>a.left-b.left);
       return x>=Math.max(leftLimit,first.right+gap)&&x+width<=Math.min(rightLimit,last.left-gap);
     });
     if(innerWidth>=1000&&adjacent!==undefined){
       left=adjacent;
       top=Math.max(upper,Math.min(anchor.top,lower-height));
     }else if(compactSide!==undefined&&available>=height){
       left=compactSide;
       top=Math.max(upper,Math.min(anchor.top,lower-height));
     }else{
       // In a short window the calendar itself scrolls. Keep the window's
       // sticky actions and the stop control below the date picker clear.
       const bottom=Math.max(upper,Math.min(lower,stopTop));
       const heightLimit=Math.max(0,bottom-upper);
       calendar.style.maxHeight=heightLimit+'px';
       top=Math.max(upper,Math.min(anchor.top-height-gap,bottom-calendar.getBoundingClientRect().height));
     }
   }
   calendar.style.left=Math.round(left)+'px';
   calendar.style.top=Math.round(top)+'px';
 }
 function toggleCalendar(open,focus=false){
   if(!open){
     if(calendarTopLayer){calendar.hidePopover();calendarTopLayer=false;}
     calendar.hidden=true;
     calendarToggle.setAttribute('aria-expanded','false');
     if(focus)calendarToggle.focus({preventScroll:true});
     return;
   }
   choosingStop=false;
   const inputDate=/^\d{4}-\d{2}-\d{2}$/.test(scheduleDate.value)?new Date(scheduleDate.value+'T12:00'):null;
   calendarDate=inputDate&&!Number.isNaN(inputDate.getTime())?inputDate:new Date();
   calendar.hidden=false;
   calendarToggle.setAttribute('aria-expanded','true');
   if(typeof calendar.showPopover==='function'&&calendar.hasAttribute('popover')){
     try{calendar.showPopover();calendarTopLayer=true;}
     catch{calendar.removeAttribute('popover');}
   }
   renderCalendar(focus);
 }
 function renderCalendar(focus=false){
   const y=calendarDate.getFullYear(),m=calendarDate.getMonth(), first=new Date(y,m,1,12), days=new Date(y,m+1,0,12).getDate();
   byId('queue-calendar-month').textContent=monthLong.format(first);
   const fields=document.createDocumentFragment(), today=dateText(new Date());
   const fa=document.documentElement.lang==='fa';
   const range=startEnabled.checked&&endEnabled.checked;
   let hint=byId('queue-date-hint');
   if(!hint){
     hint=el('div','queue-note');hint.id='queue-date-hint';hint.setAttribute('role','status');
     byId('queue-calendar-days').before(hint);
   }
   hint.textContent=choosingStop?(fa?'تاریخ پایان را انتخاب کنید':'Choose stop date'):startEnabled.checked?(scheduleDate.value?(fa?'تاریخ شروع جدید را انتخاب کنید':'Choose a new start date'):(fa?'تاریخ شروع را انتخاب کنید':'Choose start date')):(fa?'تاریخ پایان را انتخاب کنید':'Choose stop date');
   const weekday=new Intl.DateTimeFormat(document.documentElement.lang||'en',{weekday:'short'});
   dayNames.forEach((day,i)=>{const label=document.createElement('span');label.textContent=weekday.format(new Date(2023,0,1+i));label.title=day;fields.append(label)});
   for(let i=0;i<first.getDay();i++)fields.append(document.createElement('span'));
   let lead;
   for(let day=1;day<=days;day++){
     const date=new Date(y,m,day,12), value=dateText(date), button=document.createElement('button');
     button.type='button';button.textContent=String(day);
     button.setAttribute('aria-label',longDay(date));
     if(value===today)button.setAttribute('aria-current','date');
     const start=value===scheduleDate.value;
     const stop=range&&value===stopDay;
     const inside=range&&scheduleDate.value&&value>scheduleDate.value&&value<stopDay;
     button.dataset.range=start&&stop?'both':start?(startEnabled.checked?'start':'stop'):stop?'stop':inside?'inside':'';
     button.setAttribute('aria-pressed',String(start||stop));
     const endpoint=button.dataset.range;
     if(endpoint&&endpoint!=='inside'){
       const names=fa?{start:'شروع',stop:'پایان',both:'شروع و پایان'}:{start:'Start',stop:'Stop',both:'Start and stop'};
       button.setAttribute('aria-label',names[endpoint]+' '+longDay(date));
     }
     button.tabIndex=day===calendarDate.getDate()?0:-1;
     if(button.tabIndex===0)lead=button;
     button.onclick=()=>{
       if(range&&choosingStop&&value>=scheduleDate.value){
         stopDay=value;choosingStop=false;
       }else{
         scheduleDate.value=value;stopDay='';choosingStop=range;
       }
       updateDateLabel();
       if(choosingStop){calendarDate=date;renderCalendar(true)}
       else toggleCalendar(false,true);
     };
     button.onkeydown=event=>{
       const sign=getComputedStyle(calendar).direction==='rtl'?-1:1;
       const days={ArrowLeft:-sign,ArrowRight:sign,ArrowUp:-7,ArrowDown:7};
       if(Object.hasOwn(days,event.key)){
         event.preventDefault();calendarDate=new Date(y,m,day+days[event.key],12);renderCalendar(true);
       }
     };
     fields.append(button);
   }
   while(fields.children.length<49)fields.append(document.createElement('span'));
   byId('queue-calendar-days').replaceChildren(fields);
   positionCalendar();
   if(focus&&!calendar.hidden)lead?.focus({preventScroll:true});
 }
 calendarToggle.onclick=()=>toggleCalendar(calendar.hidden,true);
 for(const [id,direction] of [['queue-prev-month',-1],['queue-next-month',1]])byId(id).onclick=()=>{
   calendarDate=new Date(calendarDate.getFullYear(),calendarDate.getMonth()+direction,1,12);renderCalendar();
 };
 manager.addEventListener('keydown',event=>{
   if(event.key==='Escape'&&!calendar.hidden){event.preventDefault();event.stopPropagation();toggleCalendar(false,true)}
 },true);
 document.addEventListener('pointerdown',event=>{
   if(!calendar.hidden&&!calendar.contains(event.target)&&!calendarToggle.contains(event.target))toggleCalendar(false);
 },true);
 manager.addEventListener('focusin',event=>{
   if(!calendar.hidden&&!calendar.contains(event.target)&&!calendarToggle.contains(event.target))toggleCalendar(false);
 });
 manager.addEventListener('scroll',positionCalendar,true);
 window.addEventListener('resize',positionCalendar);
 manager.addEventListener('close',()=>toggleCalendar(false));
 const createForm=byId('queue-create-form'), newQueue=byId('queue-new'), createName=byId('queue-create-name');
 const createFeedback=byId('queue-create-feedback');
 let renameID='';
 const renderCreateLabel=(editing)=>{createForm.querySelector('[type=submit]').replaceChildren(icon(editing?'queue-edit':'plus'),el('span','',editing?'Rename':'Create'))};
 function toggleCreate(open, editing=null) {
   createForm.hidden=!open;
   newQueue.setAttribute('aria-expanded',String(open&&!editing));
   renameID=open?editing?.id||'':'';
   for(const [id,row] of queueRows)row.rename.setAttribute('aria-expanded',String(renameID===id));
   originalRename.setAttribute('aria-expanded',String(!!renameID));
   createForm.reset();createName.value=editing?.name||'';
   createFeedback.textContent='';renderCreateLabel(!!editing);
   if (open) {createName.focus();if(editing)createName.select()}
 }
 newQueue.onclick=()=>{setFeedback(manager,'');toggleCreate(createForm.hidden||!!renameID)};
 byId('queue-create-cancel').onclick=()=>{const invoker=(compactOriginal()&&renameID?originalRename:queueRows.get(renameID)?.rename)||(newQueue.hidden?selectedQueueButton():newQueue);toggleCreate(false);invoker.focus()};
 createForm.onsubmit=event=>{
   event.preventDefault();
   const queueName=createName.value.trim();
   const editing=renameID;
   createFeedback.textContent='';
   let saved=false;
   const commit=()=>void run(manager,async()=>{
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
     setFeedback(manager,editing?'Queue renamed.':'Queue created. Add downloads when ready.');
   }).then(()=>{(saved?selectedQueueButton():createName).focus()});
   if(editing||!requestLeave(commit,()=>selectedQueueButton()))commit();
 };
 const deletePrompt=document.createElement('dialog');
 deletePrompt.className='queue-dialog queue-assignment';
 deletePrompt.setAttribute('aria-labelledby','queue-delete-heading');
 deletePrompt.innerHTML='<div class="dialog-content"><h2 id="queue-delete-heading">Delete queue?</h2><p id="queue-delete-description"></p><p id="queue-delete-feedback" class="queue-feedback" role="status"></p><div class="dialog-buttons"><button id="queue-delete-cancel" class="secondary-btn">Cancel</button><button id="queue-delete-confirm" class="primary-btn">Delete queue</button></div></div>';
 document.body.append(deletePrompt);
 byId('queue-delete-cancel').onclick=()=>{deletePrompt.close();overviewDeleteInvoker?.focus()};
 let deleteID='', overviewDeleteInvoker=null;
 window.ywdConfirmQueueOverviewDelete=(id,focus)=>promptDelete(available.find(q=>q.id===id),focus);
 function promptDelete(q,invoker=null){
   if(!q||busy)return;
   deleteID=q.id;overviewDeleteInvoker=invoker;
   byId('queue-delete-description').textContent=`Delete “${q.name}” and its schedule? Downloads and partial progress will stay in the app.`;
   byId('queue-delete-feedback').textContent='';
   deletePrompt.showModal();byId('queue-delete-cancel').focus();
 };
 byId('queue-delete-confirm').onclick=async()=>{
   if(busy||!deleteID)return;
   const id=deleteID,confirm=byId('queue-delete-confirm'),invoker=overviewDeleteInvoker;confirm.disabled=true;
   busy=true;let deleted=false;
   try {
     await call('DeleteQueue',id);
     deletePrompt.close();toggleCreate(false);await refreshFromBackend();
     setFeedback(manager,'Queue deleted. Downloads kept.');deleted=true;
   }catch(error){byId('queue-delete-feedback').textContent=error?.message||String(error)}
   finally{confirm.disabled=false;busy=false;renderManager();if(deleted&&invoker){byId('queue-overview-new').focus();window.ywdDesignV2UpdateShell?.();}else if(deleted)selectedQueueButton()?.focus()}
 };

 const assignment=document.createElement('dialog');
 assignment.className='queue-dialog queue-assignment queue-context-assignment';
 assignment.setAttribute('aria-labelledby','assignment-heading');
 assignment.setAttribute('aria-describedby','assignment-note');
 assignment.innerHTML=`
 <form class="dialog-content" id="queue-assignment-form">
  <div class="dialog-head"><h2 id="assignment-heading"><svg aria-hidden="true"><use href="#i-queue"/></svg><span>Add to queue</span></h2><button type="button" class="icon-btn" id="assignment-close" aria-label="Close queue assignment"><svg aria-hidden="true"><use href="#i-close"/></svg></button></div>
  <p class="queue-note" id="assignment-note">Active downloads pause; progress stays.</p>
  <div id="assignment-queues" aria-label="Existing queues"></div>
  <div id="assignment-new" hidden>
   <button id="assignment-create" type="button" class="secondary-btn"><svg aria-hidden="true"><use href="#i-plus"/></svg> Create queue</button>
   <div id="assignment-new-fields" hidden>
    <label>Queue name<input id="assignment-name" maxlength="80" placeholder="e.g. Work files" autocomplete="off"></label>
    <button type="submit" class="primary-btn"><svg aria-hidden="true"><use href="#i-check"/></svg><span>Create and add</span></button>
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
   <button id="queue-limit-down" type="button" class="secondary-btn" aria-label="Decrease simultaneous downloads"><svg aria-hidden="true"><use href="#i-minus"/></svg></button>
   <input id="queue-limit" type="number" min="1" max="8" step="1" inputmode="numeric" aria-describedby="queue-global-limit">
   <button id="queue-limit-up" type="button" class="secondary-btn" aria-label="Increase simultaneous downloads"><svg aria-hidden="true"><use href="#i-plus"/></svg></button>
  </div>
  <button type="button" class="secondary-btn" id="queue-save-limit"><svg aria-hidden="true"><use href="#i-check"/></svg><span>Save limit</span></button>
 </div>
 <small class="queue-note"><span id="queue-global-limit"></span><span id="queue-global-cap" hidden> The app-wide limit caps this queue.</span></small>`;
 byId('queue-files-settings').append(limitControl);
 enhanceSelects(manager);
 byId('queues-heading').textContent='Queues';
 manager.querySelector('[data-queue-dismiss]').setAttribute('aria-label','Close queues');
 const members=byId('queue-jobs'), imports=el('div','queue-import');
 members.closest('.queue-table-scroll').before(imports);
 imports.innerHTML='<button type="button" class="secondary-btn" id="queue-show-existing" aria-haspopup="dialog"><svg aria-hidden="true"><use href="#i-plus"/></svg> Add downloads</button>';
 const importButton=byId('queue-show-existing'), importPanel=el('dialog','queue-dialog queue-assignment queue-import-dialog');
 importPanel.id='queue-import-dialog';
 importPanel.setAttribute('aria-labelledby','queue-import-heading');
 importPanel.setAttribute('aria-describedby','queue-import-note');
 importPanel.innerHTML=`
 <div class="dialog-content">
   <div class="dialog-head queue-import-head">
     <span class="queue-import-mark" aria-hidden="true"><svg><use href="#i-queue"/></svg></span>
     <div><h2 id="queue-import-heading">Import downloads</h2><p id="queue-import-target"></p></div>
     <button type="button" class="icon-btn" id="queue-import-close" aria-label="Close import"><svg aria-hidden="true"><use href="#i-close"/></svg></button>
   </div>
   <label class="queue-import-search"><svg aria-hidden="true"><use href="#i-search"/></svg><input id="queue-import-search" type="search" maxlength="255" aria-label="Find downloads" placeholder="Find downloads by name" autocomplete="off"></label>
   <div class="queue-import-files" id="queue-import-files">
     <div class="queue-import-columns"><label class="queue-import-select"><input type="checkbox" id="queue-import-select-all"> Select this page</label><span aria-hidden="true">Status</span></div>
     <ul id="queue-existing-list" aria-label="Downloads in the app" tabindex="0"></ul>
     <div class="queue-import-empty" id="queue-import-empty" hidden><svg aria-hidden="true"><use href="#i-file"/></svg><p></p></div>
     <nav class="queue-import-pages" id="queue-import-pages" aria-label="Download pages" hidden>
       <button type="button" class="secondary-btn" id="queue-import-prev" aria-label="Previous page">‹</button>
       <span id="queue-import-page" aria-live="polite"></span>
       <button type="button" class="secondary-btn" id="queue-import-next" aria-label="Next page">›</button>
     </nav>
   </div>
   <p id="queue-import-feedback" class="queue-feedback" role="status"></p>
   <div class="queue-import-footer">
     <div class="queue-import-selection"><strong id="queue-import-count" aria-live="polite"></strong><button id="queue-import-clear" type="button"><span>Clear selection</span></button></div>
     <div class="dialog-buttons"><button type="button" class="secondary-btn" id="queue-import-cancel">Cancel</button><button type="button" id="queue-import-save" class="primary-btn"><svg aria-hidden="true"><use href="#i-download"/></svg> Import selected</button></div>
   </div>
   <p class="queue-note" id="queue-import-note">Moving a running download pauses it and keeps its partial data. It can resume when the queue starts, if supported.</p>
 </div>`;
 document.body.append(importPanel);
 const importFiles=byId('queue-import-files'), importList=byId('queue-existing-list'), importSave=byId('queue-import-save');
 const importClose=byId('queue-import-close'), importCancel=byId('queue-import-cancel'), importFeedback=byId('queue-import-feedback');
 const importSearch=byId('queue-import-search'), importSelect=byId('queue-import-select-all');
 const importCount=byId('queue-import-count'), importEmpty=byId('queue-import-empty'), importClear=byId('queue-import-clear');
 const importPages=byId('queue-import-pages'), importPageText=byId('queue-import-page'), importPrev=byId('queue-import-prev'), importNext=byId('queue-import-next');
 const importLimit=200, pageSize=50, scanChunk=4096, importSelection=new Set();
 const readyStatuses=new Set(['held','paused','queued','error','downloading']);
 let memberKey='', importKey='', importQueueID='', importPage=0, pageCount=0, pageEligible=[];
 let importSnapshot=null, importScan=null, importModel=null, importRendered=null, importQuery='', importMatches=[];
 let importRemote=null, importRequest=0, importRemoteTimer=0, importRemoteLoading=false;
 const currentImportQuery=()=>importSearch.value.trim().toLowerCase();
 const nextImportKey=()=>JSON.stringify([importQueueID,currentImportQuery(),importPage]);
 function importRow(job,destination,source){
   const reason=job.queueId===destination.id?'Already in this queue':
     source?.scheduledAt?'Clear the source queue schedule first':
     !readyStatuses.has(job.status)?'Unavailable for import':'';
   return {job,reason,description:reason||source?.name||'',search:job.fileName.toLowerCase()};
 }
 function updateImport(){
   for(const input of importList.querySelectorAll('input')){
     input.checked=importSelection.has(input.value);
     input.disabled=busy||input.dataset.blocked==='true';
   }
   const selectedHere=pageEligible.filter(id=>importSelection.has(id)).length;
   importSelect.checked=!!pageEligible.length&&pageEligible.length===selectedHere;
   importSelect.indeterminate=selectedHere>0&&!importSelect.checked;
   importSelect.disabled=busy||!pageEligible.length;
   importSearch.disabled=busy;
   importPrev.disabled=busy||importPage<=0;
   importNext.disabled=busy||importPage+1>=pageCount;
   importClear.disabled=busy||!importSelection.size;
   const count=importSelection.size+' selected';
   if(importCount.dataset.count!==count){importCount.dataset.count=count;importCount.textContent=count}
   importSave.disabled=busy||!importSelection.size||!available.some(q=>q.id===importQueueID&&!q.scheduledAt);
   importClose.disabled=importCancel.disabled=busy;
 }
 function drawImport(resetScroll=false){
   const query=currentImportQuery(), remote=!!api?.QueueImportPage;
   if(!remote&&(importRendered!==importModel||importQuery!==query)){
     importRendered=importModel;importQuery=query;
     const rows=importModel||[];
     importMatches=query?rows.filter(row=>row.search.includes(query)):rows;
   }
   if(remote){
     if(importRemote)pageCount=Math.ceil(importRemote.total/pageSize);
   }else{
     pageCount=Math.ceil(importMatches.length/pageSize);
     importPage=Math.min(importPage,Math.max(0,pageCount-1));
   }
   const loaded=remote?importRemote?.key===nextImportKey():!!importModel;
   const page=remote?(loaded?importRemote.rows:[]):importMatches.slice(importPage*pageSize,(importPage+1)*pageSize);
   pageEligible=page.filter(row=>!row.reason).map(({job})=>job.id);
   importList.hidden=!page.length;
   importEmpty.hidden=!!page.length;
   importFiles.setAttribute('aria-busy',String(!loaded&&(!remote||importRemoteLoading)));
   const emptyMessage=!loaded?(!remote||importRemoteLoading?'Loading downloads…':'Could not load downloads.'):query?'No matching downloads.':'No unfinished downloads to add.';
   if(importEmpty.dataset.message!==emptyMessage){
     importEmpty.dataset.message=emptyMessage;importEmpty.querySelector('p').textContent=emptyMessage;
   }
   importPages.hidden=pageCount<=1;
   const label=pageCount>1?`${importPage+1} / ${pageCount}`:'';
   if(importPageText.textContent!==label)importPageText.textContent=label;
   const nextKey=JSON.stringify(page.map(({job,reason,description})=>[job.id,job.fileName,displayStatus(job),reason,description]));
   if(nextKey!==importKey){
     const focused=document.activeElement?.closest('#queue-existing-list input')?.value;
     const scrollTop=importList.scrollTop, rows=document.createDocumentFragment();
     importKey=nextKey;
     for(const {job,reason,description} of page){
       const item=el('li'), label=el('label','queue-import-row');
       const check=el('input');check.type='checkbox';check.value=job.id;check.dataset.blocked=String(!!reason);
       check.setAttribute('aria-label',job.fileName);
       const type=fileType(job.fileName);
       const fallback=()=>icon(type==='other'?'file':'file-'+type);
       const modern=manager.classList.contains('v2-queues-page');
       const fileIcon=modern?el('span','v2-queue-file-icon'):fallback();
       if(modern){if(window.ywdFileIcons)window.ywdFileIcons.render(fileIcon,job.fileName,type,fallback);else fileIcon.append(fallback());}
       const name=filenameLabel('span','queue-import-name',job.fileName), status=el('small','queue-import-status',displayStatus(job));
       name.title=job.fileName;
       const detail=el('small','queue-import-reason',description);
       detail.id='queue-import-reason-'+job.id;status.id='queue-import-status-'+job.id;
       check.setAttribute('aria-describedby',status.id+' '+detail.id);
       label.append(check,fileIcon,name,status,detail);item.append(label);rows.append(item);
       check.onchange=()=>{
         if(check.checked&&importSelection.size>=importLimit){
           importFeedback.textContent='Select up to '+importLimit+' downloads at a time.';
         }else{
           check.checked?importSelection.add(job.id):importSelection.delete(job.id);
           importFeedback.textContent='';
         }
         updateImport();
       };
     }
     importList.replaceChildren(rows);
     updateImport();
     if(!resetScroll)importList.scrollTop=scrollTop;
     if(focused) ([...importList.querySelectorAll('input:not(:disabled)')].find(x=>x.value===focused)||importSearch).focus({preventScroll:true});
   }
   if(resetScroll)importList.scrollTop=0;
   updateImport();
 }
 function moveImportPage(delta){
   importPage+=delta;if(api?.QueueImportPage)loadRemoteImport();else drawImport(true);
   // Keep keyboard focus usable after the first or last page disables its arrow.
   if(document.activeElement===document.body||document.activeElement?.disabled)
     (delta>0?importPrev:importNext).focus();
 }
 importPrev.onclick=()=>moveImportPage(-1);
 importNext.onclick=()=>moveImportPage(1);
 importSearch.oninput=()=>{
   importFeedback.textContent='';importPage=0;
   if(api?.QueueImportPage){
     clearTimeout(importRemoteTimer);++importRequest;importRemote=null;pageCount=0;importRemoteLoading=true;
     drawImport(true);importRemoteTimer=setTimeout(loadRemoteImport,100);
   }else drawImport(true);
 };
 importClear.onclick=()=>{importSelection.clear();importFeedback.textContent='';updateImport();importSearch.focus()};
 importSelect.onchange=()=>{
   importFeedback.textContent='';
   for(const id of pageEligible){
     if(!importSelect.checked){importSelection.delete(id);continue}
     if(importSelection.has(id))continue;
     if(importSelection.size>=importLimit){
       importFeedback.textContent='Select up to '+importLimit+' downloads at a time.';
       break;
     }
     importSelection.add(id);
   }
   updateImport();
 };
 function resetImports(){
   if(importScan!==null)cancelAnimationFrame(importScan);
   importScan=null;importSnapshot=null;importModel=null;importRendered=null;importMatches=[];importQuery='';
   ++importRequest;clearTimeout(importRemoteTimer);importRemote=null;importRemoteLoading=false;
   importSelection.clear();importQueueID='';importPage=0;pageCount=0;
   // Drop even this bounded page so reopening cannot show stale controls.
   importKey='';importList.replaceChildren();
 }
 function closeImports(){
   if(importPanel.open)importPanel.close();
   resetImports();
 }
 function scanImports(destination){
   if(importScan!==null||(importSnapshot?.version===jobsVersion&&importSnapshot?.queues===available))return;
   const snapshot={jobs,queues:available,version:jobsVersion}, queues=new Map(available.map(q=>[q.id,q]));
   const selectedRows=new Set(), candidates=[];
   let index=0;
   const scan=()=>{
     const end=Math.min(snapshot.jobs.length,index+scanChunk);
     for(;index<end;index++){
       const job=snapshot.jobs[index];
       if(job.status==='completed')continue;
       candidates.push(importRow(job,destination,queues.get(job.queueId)));
     }
     if(index<snapshot.jobs.length){importScan=requestAnimationFrame(scan);return}
     importSnapshot=snapshot;importScan=null;importModel=candidates;
     // Validate against the finished model; selection may have changed mid-scan.
     if(importSelection.size)for(const row of candidates)if(!row.reason&&importSelection.has(row.job.id))selectedRows.add(row.job.id);
     for(const id of importSelection)if(!selectedRows.has(id))importSelection.delete(id);
     drawImport();
     // A progress update may have arrived while scanning; coalesce to the latest snapshot.
     const next=available.find(q=>q.id===importQueueID);
     if(next&&importPanel.open)scanImports(next);
   };
   importScan=requestAnimationFrame(scan);
 }
 async function loadRemoteImport(){
   const dest=available.find(q=>q.id===importQueueID);
   if(!dest||!importPanel.open)return;
   const id=++importRequest, key=nextImportKey(), oldPage=importRemote;
   importRemoteLoading=true;drawImport(oldPage?.key!==key);
   try {
     const result=await call('QueueImportPage',currentImportQuery(),importPage);
     if(id!==importRequest||!importPanel.open)return;
     const last=Math.max(0,Math.ceil(result.total/pageSize)-1);
     if(importPage>last){importPage=last;void loadRemoteImport();return}
     const queues=new Map(available.map(q=>[q.id,q]));
     importRemote={key,total:result.total,rows:result.items.map(job=>importRow(job,dest,queues.get(job.queueId)))};
     for(const row of importRemote.rows)if(row.reason)importSelection.delete(row.job.id);
   }catch(error){
     if(id!==importRequest||!importPanel.open)return;
     importFeedback.textContent=error?.message||String(error);
   }finally{
     if(id===importRequest&&importPanel.open){
       importRemoteLoading=false;drawImport();
     }
   }
 }
 function renderImport(q){
   importButton.disabled=busy||!q||!api?.AssignQueue||!!q.scheduledAt;
   importButton.title=q?.scheduledAt?'Clear the one-time schedule before adding downloads':'Import from downloads already in the app';
   if(!importPanel.open)return;
   const destination=available.find(x=>x.id===importQueueID);
   if(!destination){if(!busy)closeImports();return;}
   const name='Into “'+destination.name+'”', target=byId('queue-import-target');
   if(target.dataset.name!==name){target.dataset.name=name;target.textContent=name}
   updateImport();if(!api?.QueueImportPage)scanImports(destination);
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
 let memberRows=[], openMemberMenu=null;
 function closeMemberMenu(restore=false){
   const menu=openMemberMenu;if(!menu)return;openMemberMenu=null;
   try{menu.popup.hidePopover?.()}catch{}
   menu.trigger.setAttribute('aria-expanded','false');
   menu.popup.hidden=true;menu.actions.append(menu.popup);
   if(restore&&menu.trigger.isConnected)menu.trigger.focus({preventScroll:true});
 }
 function positionMemberMenu(){
   const menu=openMemberMenu;if(!menu)return;
   const box=menu.trigger.getBoundingClientRect(), popup=menu.popup.getBoundingClientRect(), viewport=manager.getBoundingClientRect();
   const leftLimit=Math.max(8,viewport.left+8), rightLimit=Math.min(innerWidth-8,viewport.right-8);
   const upper=Math.max(8,viewport.top+8), lower=Math.min(innerHeight-8,viewport.bottom-8);
   if(box.bottom<=upper||box.top>=lower){closeMemberMenu();return;}
   const left=getComputedStyle(manager).direction==='rtl'?box.left:box.right-popup.width;
   const top=box.bottom+popup.height+4<=lower?box.bottom+4:box.top-popup.height-4;
   menu.popup.style.left=Math.max(leftLimit,Math.min(rightLimit-popup.width,left))+'px';
   menu.popup.style.top=Math.max(upper,Math.min(lower-popup.height,top))+'px';
 }
 function showMemberMenu(menu){
   if(openMemberMenu===menu){closeMemberMenu(true);return;}
   closeMemberMenu();if(busy)return;
   openMemberMenu=menu;manager.append(menu.popup);menu.popup.hidden=false;
   menu.trigger.setAttribute('aria-expanded','true');
   // Prefer the browser top layer so the list's independent scrollbar cannot
   // clip the action menu. Position the same menu as a fixed fallback.
   try{menu.popup.showPopover()}catch{menu.popup.removeAttribute('popover');}
   positionMemberMenu();
   (menu.popup.querySelector('button:not(:disabled)')||menu.popup).focus({preventScroll:true});
 }
 document.addEventListener('pointerdown',event=>{
   if(openMemberMenu&&!openMemberMenu.popup.contains(event.target)&&!openMemberMenu.trigger.contains(event.target))closeMemberMenu();
 },true);
 manager.addEventListener('focusin',event=>{
   if(openMemberMenu&&!openMemberMenu.popup.contains(event.target)&&!openMemberMenu.trigger.contains(event.target))closeMemberMenu();
 });
 manager.addEventListener('keydown',event=>{
   if(event.key==='Escape'&&openMemberMenu){event.preventDefault();event.stopPropagation();closeMemberMenu(true);}
 },true);
 manager.addEventListener('scroll',()=>{if(openMemberMenu)positionMemberMenu()},true);
 window.addEventListener('resize',positionMemberMenu);
 manager.addEventListener('close',()=>closeMemberMenu());
 members.closest('table').querySelector('thead th:last-child').textContent='Actions';
 function renderMembers(q,downloads){
   const key=JSON.stringify([q?.id,downloads.map(j=>[j.id,j.fileName])]);
   let refocus=null;
   if(key!==memberKey){
     memberKey=key;
     const focused=document.activeElement?.closest('#queue-jobs button')||openMemberMenu?.trigger;
     if(focused)refocus=[focused.dataset.job,focused.dataset.move];
     closeMemberMenu();
     memberRows=downloads.map((job,i)=>{
       const row=el('tr'), name=el('th','queue-file-name'), size=el('td'), status=el('td','queue-file-status');
       const eta=el('td'), actionCell=el('td'), actions=el('div','queue-member-actions');
       name.scope='row';const type=fileType(job.fileName);
       const modern=manager.classList.contains('v2-queues-page');
       const fallback=()=>icon(type==='other'?'file':'file-'+type);
       const glyph=el('span',modern?'v2-queue-file-icon':'queue-file-icon'),title=filenameLabel('span','',job.fileName);
       glyph.setAttribute('aria-hidden','true');
       if(window.ywdFileIcons)window.ywdFileIcons.render(glyph,job.fileName,type,fallback);else glyph.append(fallback());
       if(modern){
         const grip=el('span','v2-queue-grip');grip.append(icon('grip'));grip.setAttribute('aria-hidden','true');
         const info=el('span','v2-queue-member-label');info.append(title);
         const source=el('small','v2-queue-member-domain');
         try{source.textContent=new URL(job.url).hostname}catch{}
         source.dir='ltr';if(source.textContent)info.append(source);
         name.append(grip,glyph,info);
       }else {
         // The filename and its volume suffix are one line next to one
         // native file icon, rather than a separate full-width flex block.
         const info=el('span','original-queue-member-label');info.append(glyph,title);name.append(info);
       }
       const controls=[];
       row.dataset.queueMember=job.id;
       for(const [delta,direction,atEnd] of [[-1,'up',i===0],[1,'down',i===downloads.length-1]]){
         const button=el('button','secondary-btn');button.type='button';button.append(icon(delta<0?'arrow-up':'arrow-down'));
         button.dataset.job=job.id;button.dataset.move=String(delta);button.dataset.end=String(atEnd);
         button.setAttribute('aria-label',`Move ${job.fileName} ${direction}`);
         button.title=`Move download ${direction}`;button.onclick=()=>{closeMemberMenu();void moveMember(q.id,job.id,delta);};
         actions.append(button);controls.push(button);
       }
       const remove=el('button','secondary-btn');remove.type='button';remove.append(icon('minus'));remove.dataset.job=job.id;remove.dataset.move='remove';
       remove.setAttribute('aria-label',`Remove ${job.fileName} from queue`);remove.title='Remove from queue (keep the download)';
       remove.onclick=()=>{closeMemberMenu();void run(manager,async()=>{
         await call('RemoveFromQueue',[job.id]);await refreshFromBackend();
         setFeedback(manager,'Removed from this queue. Files and progress kept.');
       }).then(()=>{const next=memberRows[Math.min(i,memberRows.length-1)];(next?.menu?.trigger||next?.controls?.find(b=>!b.disabled)||selectedQueueButton()).focus({preventScroll:true});});};
       remove.classList.add('queue-member-remove');
       actions.append(remove);
       let menu=null;
       if(modern){
         const popup=el('div','queue-member-popover');popup.id='queue-member-action-'+i;
         popup.setAttribute('popover','manual');popup.hidden=true;popup.tabIndex=-1;
         popup.setAttribute('role','group');popup.setAttribute('aria-label','Queue file actions: '+job.fileName);
         for(const [button,label] of [[controls[0],'Move up'],[controls[1],'Move down'],[remove,'Remove from queue']])button.append(el('span','',label));
         popup.append(...actions.children);
         const trigger=el('button','secondary-btn queue-member-menu-trigger');
         trigger.type='button';trigger.append(icon('more'));trigger.title='Queue file actions';trigger.dataset.job=job.id;trigger.dataset.move='menu';
         trigger.setAttribute('aria-label','Queue file actions: '+job.fileName);
         trigger.setAttribute('aria-expanded','false');trigger.setAttribute('aria-controls',popup.id);
         menu={trigger,popup,actions};trigger.onclick=()=>showMemberMenu(menu);actions.append(trigger,popup);
       }
       actionCell.append(actions);
       row.append(name,size,status,eta,actionCell);
       return {row,size,status,eta,controls,remove,menu};
     });
     members.replaceChildren(...memberRows.map(x=>x.row));
     if(!downloads.length){
       const row=el('tr'),empty=el('td','queue-file-empty');
       const content=el('div','queue-file-empty-content'),glyph=el('span','queue-file-empty-icon');
       glyph.append(icon('queue'));glyph.setAttribute('aria-hidden','true');
       content.append(glyph,el('span','',q?'No downloads in this queue yet.':'Choose a queue to see its downloads.'));
       empty.append(content);empty.colSpan=5;row.append(empty);members.append(row);
     }
   }
   const etas=downloads.map(job=>job.status==='queued'&&job.queueRetryAt&&!job.queueHeld?'in '+formatDelay(job.queueRetryAt):job.total>0&&!job.queueHeld?formatETA(job):'—');
   const hasETA=etas.some(value=>value!=='—');
   members.closest('table').classList.toggle('queue-no-eta',!hasETA);
   members.querySelector('.queue-file-empty')?.setAttribute('colspan',hasETA?'5':'4');
   for(const [i,job] of downloads.entries()){
     const row=memberRows[i];
     row.row.draggable=!busy&&downloads.length>1&&typeof api?.MoveQueueJob==='function';
     const progress=job.status==='downloading'&&job.total>0?` · ${percent(job)}%`:'';
     const eta=etas[i];
     const text=[formatSize(job.total),displayStatus(job)+progress,eta];
     for(const [j,cell] of [row.size,row.status,row.eta].entries())if(cell.textContent!==text[j])cell.textContent=text[j];
     for(const button of row.controls){
       const boundary=button.dataset.end==='true';button.disabled=busy||boundary||!api?.MoveQueueJob;
       const caption=boundary?(button.dataset.move==='-1'?'Already first in the queue':'Already last in the queue'):(button.dataset.move==='-1'?'Move download up':'Move download down');
       if(button.dataset.tooltip!==caption){button.dataset.tooltip=caption;button.title=caption;}
     }
     row.remove.disabled=busy||job.status==='downloading'||!api?.RemoveFromQueue;
     if(row.menu)row.menu.trigger.disabled=busy||[...row.controls,row.remove].every(control=>control.disabled);
     row.status.title=job.error||'';
     if(manager.classList.contains('v2-queues-page'))row.status.dataset.status=job.queueHeld?'held':job.status;
   }
   if(refocus)focusMember(...refocus);
 }
 function focusMember(id,delta){
   const candidates=[...members.querySelectorAll('button')].filter(b=>b.dataset.job===id&&!b.disabled&&!b.closest('[hidden]'));
   (candidates.find(b=>b.dataset.move===String(delta))||candidates.find(b=>b.dataset.move==='menu')||candidates[0]||selectedQueueButton()).focus();
 }
 async function moveMember(queueID,jobID,delta){
   await run(manager,async()=>{
     await call('MoveQueueJob',queueID,jobID,delta);
     await refreshFromBackend();
     setFeedback(manager,'Queue order saved. Active downloads continue.');
   });
   focusMember(jobID,delta);
 }
 // Original keeps the table and keyboard move controls; pointer reorder uses
 // the same persisted backend operation as V2. Limit this listener to Original
 // because the modern interface already provides its own drag affordance.
 let originalDrag='';
 const originalRow=event=>event.target.closest?.('[data-queue-member]');
 const clearOriginalDrag=()=>{originalDrag='';members.querySelectorAll('[data-original-drop]').forEach(row=>delete row.dataset.originalDrop);};
 const originalDropSide=(event,row)=>event.clientY<row.getBoundingClientRect().top+row.getBoundingClientRect().height/2?'before':'after';
 members.addEventListener('dragstart',event=>{
   if(modernWorkspace())return;
   const source=originalRow(event);
   if(!source?.draggable||event.target.closest?.('button')){event.preventDefault();return;}
   originalDrag=source.dataset.queueMember;
   event.dataTransfer.setData('text/plain',originalDrag);event.dataTransfer.effectAllowed='move';
 });
 members.addEventListener('dragover',event=>{
   if(modernWorkspace()||!originalDrag)return;
   const target=originalRow(event);
   if(!target||target.dataset.queueMember===originalDrag)return;
   event.preventDefault();event.dataTransfer.dropEffect='move';
   members.querySelectorAll('[data-original-drop]').forEach(row=>delete row.dataset.originalDrop);
   target.dataset.originalDrop=originalDropSide(event,target);
 });
 members.addEventListener('drop',event=>{
   if(modernWorkspace()||!originalDrag)return;
   const target=originalRow(event), source=originalDrag;
   const side=target&&originalDropSide(event,target);
   clearOriginalDrag();
   if(!target||source===target.dataset.queueMember)return;
   event.preventDefault();
   manager.dispatchEvent(new CustomEvent('ywd:reorder-queue',{detail:{source,target:target.dataset.queueMember,side}}));
 });
 members.addEventListener('dragend',clearOriginalDrag);
 manager.addEventListener('ywd:reorder-queue',event=>{
   if(busy||!api?.MoveQueueJob)return;
   const q=currentQueue(), {source,target,side}=event.detail||{};
   if(!q||!source||!target||source===target)return;
   const ordered=[...members.querySelectorAll('[data-queue-member]')].map(row=>row.dataset.queueMember);
   const from=ordered.indexOf(source),anchor=ordered.indexOf(target);
   if(from<0||anchor<0||!['before','after'].includes(side))return;
   const to=anchor-(from<anchor?1:0)+(side==='after'?1:0);
   if(to===from)return;
   void run(manager,async()=>{
     try{
       const delta=Math.sign(to-from);
       for(let n=0;n<Math.abs(to-from);n++)await call('MoveQueueJob',q.id,source,delta);
       setFeedback(manager,'Queue order saved. Active downloads continue.');
     }finally{await refreshFromBackend()}
   });
 });
 importButton.onclick=()=>{
   const q=currentQueue();
   if(!q||q.scheduledAt||busy||importPanel.open)return;
   resetImports();importQueueID=q.id;importFeedback.textContent='';importSearch.value='';
   importPanel.showModal();
   renderImport(q);if(api?.QueueImportPage)void loadRemoteImport();else drawImport(true);
   importSearch.focus();
 };
 importClose.onclick=importCancel.onclick=()=>{if(!busy)closeImports()};
 importPanel.addEventListener('cancel',e=>{if(busy)e.preventDefault()});
 importPanel.addEventListener('close',()=>{
   resetImports();
   if(manager.open)(importButton.disabled?selectedQueueButton():importButton).focus();
 });
 importSave.onclick=async()=>{
   if(busy||importSave.disabled)return;
   const ids=[...importSelection], queueId=importQueueID;
   const pauseActive=!!api?.QueueImportPage||jobs.some(j=>j.status==='downloading'&&importSelection.has(j.id));
   busy=true;importFeedback.textContent='';renderManager();
   try{
     await call('AssignQueue',{ids,queueId,queueName:'',concurrency:1,pauseActive});
     closeImports();
     setFeedback(manager,'Downloads imported. They wait for the queue to start.');
     try{await refreshFromBackend()}
     catch{setFeedback(manager,'Downloads imported. Reopen Queues to refresh the list.')}
   }catch(error){
     importFeedback.textContent=error?.message||String(error);
     if(api?.QueueImportPage)void loadRemoteImport();
   }
   finally{
     busy=false;renderManager();
     if(importPanel.open)(importSave.disabled?importCancel:importSave).focus();
     else if(manager.open)(importButton.disabled?selectedQueueButton():importButton).focus();
   }
 };

 const assignName=byId('assignment-name'), assignChoices=byId('assignment-queues');
 const limitPicker=byId('queue-limit'), limitSave=byId('queue-save-limit');
 const limitDown=byId('queue-limit-down'),limitUp=byId('queue-limit-up');
 let appWideQueueLimit=3;
 const effectiveQueueLimit=q=>q?.concurrency||appWideQueueLimit;
 let assignIDs=[], assignTrigger=null, assignAnchor=null, closeAssignmentParent=null, shownLimitKey='', dirtyLimit=false;

 let available = [], jobs = [], jobsVersion = 0, selectedQueue = '', busy = false, companionHasState = false;
 let taking = false, pendingBrowserLinks = [], pendingBrowserCapture=null;
 const setFeedback = (dialog, message) => byId('queue-feedback').textContent = message;
 const localFormat = new Intl.DateTimeFormat(undefined,{dateStyle:'medium',timeStyle:'short'});
 byId('queue-timezone').textContent=scheduleZone;

 function option(value,label) { const item = document.createElement('option'); item.value=value; item.textContent=label; return item }
 function renderManager() {
   const q=available.find(x=>x.id===managerPicker.value);
   const downloads=q?jobs.filter(j=>j.queueId===q.id).reverse().sort((a,b)=>(a.queuePosition||0)-(b.queuePosition||0)):[];
   const waiting=downloads.filter(j=>j.queueHeld).length;
   const paused=downloads.filter(j=>!j.queueHeld&&['paused','error'].includes(j.status)).length;
   // StopQueue clears every occurrence and holds all released queued/active
   // members. Clear schedule is distinct: it does not stop running transfers.
   const active=downloads.some(j=>!j.queueHeld&&j.status==='downloading');
   const released=downloads.some(j=>!j.queueHeld&&j.status==='queued');
   const scheduled=!!(q?.scheduledAt||q?.stopAt||q?.weeklySchedule);
   const canStop=active||released;
   const limitKey=q ? q.id+':'+(q.concurrency||0) : '';
   if(limitKey!==shownLimitKey||(!dirtyLimit&&q&&limitPicker.valueAsNumber!==effectiveQueueLimit(q))) {
     shownLimitKey=limitKey;dirtyLimit=false;limitPicker.value=String(effectiveQueueLimit(q));
   }
   limitControl.hidden=!q||!api?.SetQueueConcurrency;
   limitPicker.disabled=busy||!q;
   const picked=limitPicker.valueAsNumber, valid=Number.isInteger(picked)&&picked>=1&&picked<=8;
   limitSave.disabled=busy||!q||!dirtyLimit||!valid;
   limitDown.disabled=busy||!q||(valid&&picked<=1);
   limitUp.disabled=busy||!q||(valid&&picked>=8);
   const appLimit=appWideQueueLimit;
   const limitHelp=byId('queue-global-limit'),capHelp=byId('queue-global-cap');
   const limited=valid&&picked>appLimit;
   limitHelp.textContent=`App-wide limit: ${appLimit} simultaneous downloads.`;
   capHelp.hidden=!limited;
   limitPicker.setAttribute('aria-describedby',limited?'queue-global-limit queue-global-cap':'queue-global-limit');
   capHelp.classList.toggle('v2-limit-warning',limited);

   renderQueueList();
   work.hidden=!q;byId('queue-footer').hidden=!q;
   const toolbar=manager.querySelector('.v2-queue-files-toolbar');
   if(modernWorkspace()&&toolbar&&!toolbar.contains(importButton))toolbar.append(importButton);
   byId('queue-list-title').hidden=!q||compactOriginal();queueList.hidden=!q||modernWorkspace()||compactOriginal();
   const empty=available.length===0;
   manager.classList.toggle('empty-queues',empty);
   byId('queue-empty-intro').hidden=!empty;
   newQueue.classList.toggle('primary-btn',empty);
   newQueue.classList.toggle('secondary-btn',!empty);
   if(companionHasState)queueCompanion?.syncCompact(empty);
   byId('queue-selected-name').textContent=q?.name||'No queue selected';
   byId('queue-selected-name').title=q?.name||'';
   const persian=document.documentElement.lang==='fa';
   byId('queue-summary').textContent=q&&persian?
     `${waiting} در انتظار · ${paused ? paused+" متوقف یا ناموفق · " : ""}${downloads.length} کل`:q?`${waiting} waiting · ${paused ? paused+" paused or failed · " : ""}${downloads.length} total`:'Choose an existing queue or create a new one.';
   if(manager.classList.contains('v2-queues-page')){
     let indicator=byId('v2-queue-operating-state');
     if(!indicator){
       indicator=el('span','v2-queue-operating-state');
       indicator.id='v2-queue-operating-state';
       byId('queue-summary').after(indicator);
     }
     indicator.hidden=!q||!(active||released||scheduled);
     indicator.dataset.status=active?'active':'scheduled';
     const label=active?'Downloading':released?'Queued':persian?'زمان‌بندی‌شده':'Scheduled';
     if(indicator.dataset.label!==label){
       indicator.dataset.label=label;
       indicator.replaceChildren(icon(active?'active':'calendar-clock'),el('span','',label));
     }
   }
   renderMembers(q,downloads);
   renderImport(q);
   hydrateSchedule(q);renderRetry(q);
   updateScheduleMode();
   const committedSchedule=scheduleDisplay(q);
   if(savedValue.dataset.caption!==committedSchedule){savedValue.dataset.caption=committedSchedule;savedValue.textContent=committedSchedule;}
   const clear=byId('queue-clear'), start=byId('queue-start'), stop=byId('queue-stop');
   clear.disabled=busy||!scheduled||!(api?.ScheduleQueueWindow||api?.ScheduleQueue);
   start.disabled=busy||!api?.StartQueue||!(waiting||paused);
   stop.disabled=busy||!api?.StopQueue||!canStop;
   // A pending schedule is not an active transfer. Keep the two actions
   // distinct; only Stop has the combined stop-and-clear semantics.
   const stopLabel=canStop&&scheduled?'Stop and clear schedule':'Stop queue';
   if(stop.dataset.caption!==stopLabel){stop.dataset.caption=stopLabel;stop.querySelector('span').textContent=stopLabel;}
   stop.title=canStop?'Pause this queue and clear its schedule':'No running or released downloads. Use Clear schedule to disable a schedule.';
   start.dataset.cleanCaption=modernWorkspace()?'Start queue':paused?'Start / resume selected queue':'Start selected queue';
   start.hidden=canStop;stop.hidden=!canStop;
   stop.classList.toggle('primary-btn',canStop);
   stop.classList.toggle('secondary-btn',!canStop);
   start.classList.toggle('primary-btn',!canStop);
   start.classList.toggle('secondary-btn',canStop);
   byId('queue-schedule-settings').disabled=busy||!q;
   scheduleMode.disabled=!api?.ScheduleQueueWeekly;
   updateScheduleDraft();
   endEnabled.disabled=busy||!api?.ScheduleQueueWindow;

   newQueue.disabled=busy||!api?.CreateQueue;
   newQueue.hidden=modernWorkspace()&&!empty;
 }
 function sync(next) {
   // The independent native scheduler receives a narrow read-only State
   // payload and does not run the main app's settings bootstrap.
   const observedLimit=next.settings?.concurrency;
   if(Number.isInteger(observedLimit)&&observedLimit>=1&&observedLimit<=8)appWideQueueLimit=observedLimit;
   const nextQueues=next.queues||[], nextJobs=next.items||[];
   if (JSON.stringify(available) !== JSON.stringify(nextQueues)) {
     available=nextQueues.map(queue=>({...queue}));
     if(manager.open){selectedQueue=available.some(q=>q.id===selectedQueue)?selectedQueue:available[0]?.id||'';managerPicker.value=selectedQueue}
     if (assignment.open) renderAssignment();
   }
   state.queues=nextQueues;
   jobs=nextJobs;jobsVersion++;
   if (manager.open) renderManager();
   window.ywdQueueOverview?.render();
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
     const n=jobs.filter(item=>item.queueId===q.id).length;
     const count=el('small','',String(n));count.setAttribute('aria-hidden','true');
     destination.append(icon('folder'),document.createTextNode(q.name),count);
     destination.disabled=!!q.scheduledAt;
     if(destination.disabled)destination.title='Clear its one-time start before moving downloads here.';
     destination.onclick=()=>void assign(q.id);
     return destination;
   }));
 }
 function positionAssignment(){
   if(!assignment.open||!assignAnchor)return;
   const parent=assignTrigger?.closest('#download-context');
   const gap=6, margin=6;
   const parentWidth=parent?.getBoundingClientRect().width||assignAnchor.width;
   const space=innerWidth-parentWidth-gap-2*margin;
   assignment.style.width=space>=146?Math.min(282,space)+'px':'';
   const rect=assignment.getBoundingClientRect();
   const sideBySide=space>=146;
   let bounds=assignAnchor;
   if(isV2()&&sideBySide){
     const current=parent?.getBoundingClientRect()||assignAnchor;
     const preferLeft=getComputedStyle(assignment).direction==='rtl';
     const leftRoom=current.left-gap-margin;
     const rightRoom=innerWidth-current.right-gap-margin;
     const left=preferLeft?leftRoom>=rect.width||rightRoom<rect.width:rightRoom<rect.width&&leftRoom>=rect.width;
     if(leftRoom>=rect.width||rightRoom>=rect.width){
       const trigger=assignTrigger?.getBoundingClientRect();
       assignment.style.left=(left?current.left-gap-rect.width:current.right+gap)+'px';
       assignment.style.top=Math.max(margin,Math.min(trigger?.top??current.top,innerHeight-rect.height-margin))+'px';
       return;
     }
   }
   if(parent&&sideBySide){
     const x=Math.max(margin,Math.min(assignAnchor.left,innerWidth-parentWidth-gap-rect.width-margin));
     parent.style.left=x+'px';
     bounds=parent.getBoundingClientRect();
   }
   const trigger=assignTrigger?.getBoundingClientRect();
   const x=sideBySide?bounds.right+gap:Math.max(margin,Math.min(bounds.left,innerWidth-rect.width-margin));
   const y=sideBySide?(trigger?.height?trigger.top+trigger.height/2-24:bounds.top):
     bounds.bottom+gap+rect.height+margin<=innerHeight?bounds.bottom+gap:bounds.top-rect.height-gap;
   assignment.style.left=x+'px';
   assignment.style.top=Math.max(margin,Math.min(y,innerHeight-rect.height-margin))+'px';
 }
 if(typeof ResizeObserver==='function')new ResizeObserver(positionAssignment).observe(assignment);
 window.addEventListener('resize',positionAssignment);
 byId('assignment-create').onclick=()=>{
   byId('assignment-new-fields').hidden=false;byId('assignment-create').hidden=true;
   assignName.required=true;positionAssignment();assignName.focus();
 };
 window.openYwdQueueAssignment = (ids, invoker, anchor, closeParent) => {
   if (busy||document.querySelector('dialog[open]:not(.v2-queues-page)')||!Array.isArray(ids)||!ids.length) return;
   if (!api?.AssignQueue) {report('Queue assignment is available in the installed desktop app.');return;}
   assignIDs=[...new Set(ids)];assignTrigger=invoker;assignAnchor=anchor;closeAssignmentParent=closeParent;
   assignTrigger?.setAttribute('aria-expanded','true');
   assignment.classList.toggle('is-anchored',!!anchor);
   byId('assignment-feedback').textContent='';
   renderAssignment(true);
   assignment.style.left=assignment.style.top='';
   const scope=byId('assignment-heading').querySelector('span');
   scope.textContent=(document.documentElement.lang==='fa'?'افزودن به صف':'Add to queue')+' ('+assignIDs.length+')';
   assignment.showModal();positionAssignment();
   (assignChoices.querySelector('button:not(:disabled)')||(!available.length?byId('assignment-create'):byId('assignment-close')))?.focus();
   void refreshFromBackend().catch(error=>{if(assignment.open)byId('assignment-feedback').textContent=error?.message||String(error)});
 };
 byId('assignment-close').onclick=()=>{if(!busy)assignment.close()};
 assignment.addEventListener('cancel',e=>{if(busy)e.preventDefault()});
 assignment.addEventListener('click',e=>{if(e.target===assignment&&!busy)assignment.close()});
 assignment.addEventListener('keydown',e=>{
   const back=isV2()&&getComputedStyle(assignment).direction==='rtl'?'ArrowRight':'ArrowLeft';
   if(e.key===back&&!e.target.matches('input')&&!busy){e.preventDefault();assignment.close()}
 });
 assignment.addEventListener('close',()=>{
   const invoker=assignTrigger, closeParent=closeAssignmentParent;
   invoker?.removeAttribute('aria-expanded');
   assignTrigger=assignAnchor=closeAssignmentParent=null;
   if(closeParent)closeParent();
   else if(invoker?.isConnected)invoker.focus();
 });
 async function assign(id){
   if(busy||!assignIDs.length||(!id&&available.length))return;
   busy=true;
   const controls=[...assignment.querySelectorAll('button,input')];
   const flags=controls.map(c=>c.disabled);controls.forEach(c=>c.disabled=true);
   try {
     selectedQueue=await call('AssignQueue',{ids:assignIDs,queueId:id,queueName:id?'':assignName.value.trim(),concurrency:1,pauseActive:true});
     assignment.close();
     report('Downloads added to the queue. Open Queues to start them.');
     try{await refreshFromBackend()}catch{report('Downloads added. Reopen Queues to refresh the list.')}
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
     renderManager();syncDialogSelects(dialog);
   }
 }
 async function refreshFromBackend() {
   const next=await call('State');
   companionHasState=!!queueCompanion;
   sync(next);
 }
 async function openManager(id='',options={}) {
   if(busy||document.querySelector('dialog[open]:not(#queues-dialog)'))return;
   if(manager.open){
     // The always-visible V2 queue rail must switch the current page in place.
     if(id&&available.some(q=>q.id===id))selectQueue(id,options.tab==='schedule'?()=>showTab(0):null);
     else if(options.tab==='schedule')showTab(0);
     return;
   }
   selectedQueue=id||selectedQueue;
   toggleCreate(false);
   closeImports();
   scheduleKey='';toggleCalendar(false);showTab(options.tab==='schedule'?0:1);
   setFeedback(manager,'');
   managerPicker.value=available.some(q=>q.id===selectedQueue)?selectedQueue:'';
   overviewBack.hidden=!!queueCompanion||!(originalInline||modernWorkspace());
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
 function nextLocalDay(day) {
   const next=new Date(day+'T12:00');
   next.setDate(next.getDate()+1);
   return dateText(next);
 }
 function explicitStopDay(){
   return !scheduleMode.checked&&startEnabled.checked&&endEnabled.checked&&scheduleDate.value?stopDay:'';
 }
 function distinctDays(){return !!explicitStopDay()&&stopDay>scheduleDate.value}
 function onceWindow(day,clock,stop) {
   // Explicit dates are policy, not suggestions: reject DST gaps instead of
   // silently advancing a user-selected date. Overnight windows share a start day.
   const windowFor=day=>[
     clock?localInstant(day,clock):null,
     stop?localInstant(explicitStopDay()||(clock&&stop<clock?nextLocalDay(day):day),stop):null
   ];
   if(day){
     const [start,end]=windowFor(day);
     if(start&&end&&end<=start)throw new Error(document.documentElement.lang==='fa'?'زمان پایان باید بعد از شروع باشد.':'Stop must follow start.');
     return [start,end];
   }
   const now=new Date();
   let candidate=dateText(now);
   // The unambiguous next valid window may be a day later at a DST gap.
   for(let i=0;i<4;i++,candidate=nextLocalDay(candidate)){
     let window;
     try {window=windowFor(candidate)}catch(_){continue}
     if((window[0]||window[1])>now)return window;
   }
   throw new Error('No upcoming local time was found. Check the calendar and clock.');
 }
 // Native inbox integrations may only open review, never select or submit rows.
 window.reviewDownloadLinks = async urls => {
   if(!Array.isArray(urls)||!urls.length||urls.length>200||!urls.every(u=>typeof u==='string'&&u.length<=8192&&!/[\r\n]/.test(u))) return false;
   if(busy||document.querySelector('dialog[open]:not(.v2-queues-page)'))return false;
   if(urls.length===1&&typeof window.openYwdSingleLink==='function'&&await window.openYwdSingleLink(urls[0])!==false)return true;
   if(busy||document.querySelector('dialog[open]:not(.v2-queues-page)'))return false;
   return typeof window.openYwdBrowserBatch==='function'&&await window.openYwdBrowserBatch(urls);
 };
 window.runtime?.EventsOn?.('downloads:review-links',window.reviewDownloadLinks);
 async function takeBrowserLinks() {
   if(taking||busy||document.querySelector('dialog[open]:not(.v2-queues-page)')||(!api?.TakeBrowserLinks&&!api?.TakeBrowserReview))return;
   taking=true;
   try {
     if(!pendingBrowserCapture&&api.TakeBrowserReview){const capture=await api.TakeBrowserReview();if(capture?.id)pendingBrowserCapture={...capture,requestId:capture.id,links:[capture.url]};}
     if(pendingBrowserCapture&&!busy&&!document.querySelector('dialog[open]:not(.v2-queues-page)')){
       const incoming=pendingBrowserCapture;
       if(incoming.mode==='automatic'&&api.ConfirmBrowserCapture){
        try{const accepted=await api.ConfirmBrowserCapture(incoming.requestId,{automatic:true});if(['desktop','browser','cancelled'].includes(accepted?.state)){pendingBrowserCapture=null;return}}catch(_){/* Explicit desktop review is the safe recovery path. */}
       }
       if(await window.openYwdCapturedLink?.(incoming)){pendingBrowserCapture=null;try{await api.ShowBrowserReview?.()}catch(_){}return;}
     }
     if (api.TakeBrowserLinks&&!pendingBrowserLinks.length) pendingBrowserLinks=(await api.TakeBrowserLinks())||[];
     // A regular dialog might have opened while awaiting the native inbox.
     // Keep the dequeued item in memory rather than dropping it in that race.
     if(pendingBrowserLinks.length&&!busy&&!document.querySelector('dialog[open]:not(.v2-queues-page)')){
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
 if(api?.TakeBrowserLinks||api?.TakeBrowserReview){
   setInterval(takeBrowserLinks,1500);
   window.addEventListener('focus',takeBrowserLinks);
   void takeBrowserLinks();
 }
 let openingWindow=false;
 async function openScheduler(id=''){
   if(!queueCompanion&&window.ywdDesignV2Queues)return window.ywdDesignV2Queues.open(typeof id==='string'?id:'');
   if(!queueCompanion&&api?.OpenQueueScheduler){
     if(openingWindow)return;
     openingWindow=true;
     try {
       if(await api.OpenQueueScheduler(typeof id==='string'?id:'',document.documentElement.dataset.theme||'classic',document.documentElement.lang||'en'))return;
     } catch (_) { /* Native window failed to launch; keep the inline scheduler available. */ }
     finally {openingWindow=false}
   }
   await openManager(id);
 }
 window.openYwdQueues=openScheduler;
 window.openYwdQueuesInline=openManager;
 let originalInline = false;
 window.ywdOriginalQueuePage = {
   async open(id,options={}){
     if(manager.open&&!originalInline)manager.close();
     if(!originalInline){
       document.querySelector('.main').append(manager);
       manager.classList.add('queue-original-page');
       manager.setAttribute('role','region');
       manager.showModal=()=>manager.show();
       manager.querySelector('[data-queue-dismiss]').hidden=true;
       originalInline=true;
     }
     return openManager(id,options);
   },
   close(){if(originalInline&&manager.open)manager.close();}
 };
 byId('open-named-queues').onclick=()=>window.ywdQueueOverview?.open();
 const overviewBack=byId('queue-overview-back');
 const leavePrompt=el('dialog','queue-dialog');
 leavePrompt.id='v3-queue-leave-prompt';
 leavePrompt.setAttribute('aria-labelledby','v3-queue-leave-heading');
 leavePrompt.innerHTML='<div class="dialog-content"><h3 id="v3-queue-leave-heading">Unsaved schedule changes</h3><p class="queue-note">Save changes for this queue before returning to the overview?</p><div class="dialog-buttons"><button type="button" class="secondary-btn" data-leave="cancel">Cancel</button><button type="button" class="secondary-btn" data-leave="discard">Discard</button><button type="button" class="primary-btn" data-leave="save">Save schedule</button></div></div>';
 document.body.append(leavePrompt);
 // The same confirmation protects Back, sidebar navigation and other
 // main-shell routes. Preserve other queues' in-session drafts; only the
 // currently displayed queue is saved or discarded by this prompt.
 let pendingLeave=null, leaveFocus=null;
 const requestLeave=(navigate,returnFocus=null,targetID='')=>{
   if(!manager.open||!currentQueue())return false;
   if(busy||leavePrompt.open)return true;
   if(savedScheduleDraft===scheduleDraftKey())return false;
   pendingLeave=navigate;leaveFocus=returnFocus||(()=>document.activeElement);
   // Capture the real invoker now; a modal's active element is not its invoker.
   if(!returnFocus){const prior=document.activeElement;leaveFocus=()=>prior;}
   const target=available.find(q=>q.id===targetID);
   leavePrompt.querySelector('p').textContent=target?'Save changes for '+currentQueue().name+' before switching to '+target.name+'?':'Save changes for '+currentQueue().name+' before leaving the queue?';
   leavePrompt.querySelector('[data-leave=save]').disabled=byId('queue-set').disabled;
   leavePrompt.showModal();leavePrompt.querySelector('[data-leave=cancel]').focus();
   return true;
 };
 window.ywdQueueRequestLeave=requestLeave;
 const leaveAction=()=>{rememberQueueDraft();window.ywdQueueOverview?.open(true);};
 overviewBack.onclick=()=>{if(!requestLeave(leaveAction))leaveAction();};
 const cancelLeave=()=>{
   pendingLeave=null;leavePrompt.close();
   const focus=leaveFocus?.();if(focus?.isConnected)focus.focus({preventScroll:true});
 };
 leavePrompt.querySelector('[data-leave=cancel]').onclick=cancelLeave;
 leavePrompt.addEventListener('cancel',e=>{e.preventDefault();cancelLeave()});
 leavePrompt.querySelector('[data-leave=discard]').onclick=()=>{
   const q=currentQueue(),navigate=pendingLeave;pendingLeave=null;
   draftByQueue.delete(q?.id);scheduleKey='';hydrateSchedule(q);leavePrompt.close();
   navigate?.();
 };
 leavePrompt.querySelector('[data-leave=save]').onclick=async()=>{
   const navigate=pendingLeave;pendingLeave=null;leavePrompt.close();
   await byId('queue-set').onclick();
   if(savedScheduleDraft===scheduleDraftKey())navigate?.();
   else {const focus=leaveFocus?.();if(focus?.isConnected)focus.focus({preventScroll:true});}
 };
 overviewBack.hidden=!!queueCompanion;
 manager.querySelectorAll('[data-queue-dismiss]').forEach(button=>button.onclick=()=>{if(!busy)manager.close()});
 manager.addEventListener('cancel',e=>{if(busy)e.preventDefault()});
 if(queueCompanion){
   manager.addEventListener('close',()=>void queueCompanion.close());
   let syncing=false;
   window.ywdStartupReady.then(()=>queueCompanion.startup()).then(async id=>{
     await openManager(id);
     const refresh=async()=>{
       if(!manager.open||busy||syncing)return;
       syncing=true;
       try{await refreshFromBackend()}
       catch(error){setFeedback(manager,error?.message||String(error));}
       finally{syncing=false;}
     };
     window.addEventListener('focus',refresh);
     setInterval(refresh,2000);
   }).catch(error=>{document.body.append(el('p','queue-note',error?.message||'Queue scheduler is unavailable.'));});
 }
 byId('queue-stop').onclick=()=>run(manager,async()=>{
   const q=currentQueue();
   const count=await call('StopQueue',managerPicker.value);
   await refreshFromBackend();
   setFeedback(manager,(count?`Paused ${count} download${count===1?'':'s'}. `:'')+(q?.scheduledAt||q?.stopAt||q?.weeklySchedule?'Schedule cleared. ':'')+'Partial data kept.');
 });
 byId('queue-start').onclick=()=>run(manager,async()=>{
   const changed=savedScheduleDraft!==scheduleDraftKey(), q=currentQueue();
   if(changed)manualOperationDraft={id:q.id,draft:readScheduleDraft()};
   try{
     const started=await call('StartQueue',q.id);
     await refreshFromBackend();
     const weekly=available.find(x=>x.id===q.id)?.weeklySchedule;
     setFeedback(manager,`${started} download${started===1?'':'s'} released.`+(weekly?' The weekly schedule is still enabled.':'')+(changed?' Unsaved schedule changes were not applied.':''));
   }finally{manualOperationDraft=null;}
 });
 byId('queue-set').onclick=()=>run(manager,async()=>{
   const savedQueue=managerPicker.value;
   const clock=startEnabled.checked?scheduleTime.value:'';
   const stop=endEnabled.checked?endTime.value:'';
   if(!startEnabled.checked&&!endEnabled.checked){
     await call(api?.ScheduleQueueWindow?'ScheduleQueueWindow':'ScheduleQueue',savedQueue,...(api?.ScheduleQueueWindow?['','']:['']));
     draftByQueue.delete(savedQueue);scheduleKey='';await refreshFromBackend();setFeedback(manager,'Schedule cleared. Held downloads will not start automatically.');return;
   }
   if((startEnabled.checked&&!clock)||(endEnabled.checked&&!stop))throw new Error('Enter a valid HH:mm time.');
   if(clock&&stop&&clock===stop&&!distinctDays())throw new Error('Choose a different stop time.');
   if(scheduleMode.checked){
     const weekdays=dayInputs.filter(x=>x.checked).map(x=>Number(x.value));
     if(!weekdays.length)throw new Error('Choose at least one weekday.');
     await call('ScheduleQueueWeekly',managerPicker.value,{localTime:clock,endLocalTime:stop,weekdays,timeZone:scheduleTimeZone()});
     draftByQueue.delete(savedQueue);scheduleKey='';await refreshFromBackend();setFeedback(manager,'Weekly schedule saved.');
   }else{
     const [start,end]=onceWindow(scheduleDate.value,clock,stop);
     if(api?.ScheduleQueueWindow)await call('ScheduleQueueWindow',managerPicker.value,start?.toISOString()||'',end?.toISOString()||'');
     else if(start&&!end)await call('ScheduleQueue',managerPicker.value,start.toISOString());
     else throw new Error('Stop scheduling requires the latest desktop app.');
     draftByQueue.delete(savedQueue);scheduleKey='';await refreshFromBackend();
     setFeedback(manager,'Schedule saved.');
   }
 });
 const clearPrompt=el('dialog','queue-dialog');clearPrompt.id='queue-clear-prompt';
 clearPrompt.setAttribute('aria-labelledby','queue-clear-heading');
 clearPrompt.innerHTML='<div class="dialog-content"><h3 id="queue-clear-heading">Clear schedule?</h3><p class="queue-note"></p><div class="dialog-buttons"><button type="button" class="secondary-btn" data-clear="cancel">Cancel</button><button type="button" class="primary-btn" data-clear="confirm">Clear schedule</button></div></div>';
 document.body.append(clearPrompt);
 let pendingClear=null,clearInvoker=null;
 const cancelClear=()=>{pendingClear=null;clearPrompt.close();clearInvoker?.focus({preventScroll:true});};
 clearPrompt.querySelector('[data-clear=cancel]').onclick=cancelClear;
 clearPrompt.addEventListener('cancel',e=>{e.preventDefault();cancelClear()});
 clearPrompt.querySelector('[data-clear=confirm]').onclick=async()=>{
   const action=pendingClear,invoker=clearInvoker;pendingClear=null;clearPrompt.close();
   await action?.();const focus=invoker&&!invoker.disabled?invoker:selectedQueueButton();
   focus?.focus({preventScroll:true});
 };
 window.ywdConfirmClearQueueSchedule=(queue,action,invoker)=>{
   if(!queue||busy||clearPrompt.open)return;
   pendingClear=action;clearInvoker=invoker;
   clearPrompt.querySelector('p').textContent='Remove the saved schedule for '+queue.name+'? Running downloads continue. Waiting downloads will not start automatically.';
   clearPrompt.showModal();clearPrompt.querySelector('[data-clear=cancel]').focus();
 };
 byId('queue-clear').onclick=()=>{
   const q=currentQueue();if(!q)return;
   window.ywdConfirmClearQueueSchedule(q,()=>run(manager,async()=>{
     if(api?.ScheduleQueueWindow)await call('ScheduleQueueWindow',q.id,'','');
     else await call('ScheduleQueue',q.id,'');
     draftByQueue.delete(q.id);scheduleKey='';await refreshFromBackend();
     setFeedback(manager,'Schedule cleared. Held downloads will not start automatically.');
   }),byId('queue-clear'));
 };

})();
