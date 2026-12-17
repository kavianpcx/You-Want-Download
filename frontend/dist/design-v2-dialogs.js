'use strict';
(()=>{
 const root=document.documentElement;
 const by=id=>document.getElementById(id);
 function activate(){
   if(root.dataset.interfaceDesign!=='v2'||root.classList.contains('queue-companion-window')||root.classList.contains('properties-companion-window'))return;
   const add=by('add-form');
   if(add&&!add.querySelector('.v2-add-scroll')){
     const head=add.querySelector('.paste-heading'),foot=add.querySelector('.paste-footer');
     const scroll=document.createElement('div');scroll.className='v2-add-scroll';
     const afterHead=[...add.children].filter(child=>child!==head&&child!==foot);
     foot.before(scroll);scroll.append(...afterHead);
   }
   const manager=by('queues-dialog'),main=document.querySelector('.main');
   if(!manager||!main||manager.classList.contains('v2-queues-page'))return;
   manager.classList.add('v2-queues-page');
   manager.setAttribute('role','region');
   manager.showModal=()=>manager.show();
   main.append(manager);
   const schedulePane=by('queue-schedule-panel'),filesPane=by('queue-files-panel');
   const selectHeading=(id,label,pane)=>{
     const h=document.createElement('h3');
     h.id=id;h.className='v2-queue-section-title';h.textContent=label;
     pane.prepend(h);
   };
   selectHeading('v2-queue-schedule-heading','Schedule & settings',schedulePane);
   selectHeading('v2-queue-files-heading','Files in the queue',filesPane);
   schedulePane.before(filesPane);
   const splitLayout=matchMedia('(min-width:1100px)'), compactLayout=matchMedia('(max-width:1099px) and (max-height:690px)');
   const reposition=()=>{
     const split=splitLayout.matches;
     const limit=manager.querySelector('.queue-limit-control');
     const actions=by('queue-schedule-actions');
     // This initializer can precede queues.js. Do not insert placeholder text
     // when the scheduler's live control has not been constructed yet.
     if(limit&&limit.parentElement!==schedulePane)by('queue-retry-settings').before(limit);
     const target=split||compactLayout.matches?schedulePane:by('queue-footer');
     if(actions.parentElement!==target){
       const focused=actions.contains(document.activeElement)?document.activeElement:null;
       if(split)schedulePane.append(actions);
       else if(compactLayout.matches)by('queue-current').after(actions);
       else by('queue-stop').parentElement.before(actions);
       focused?.focus({preventScroll:true});
     }
     for(const [pane,heading,tab] of [[schedulePane,'v2-queue-schedule-heading','queue-tab-schedule'],[filesPane,'v2-queue-files-heading','queue-tab-files']]){
       pane.setAttribute('role',split?'region':'tabpanel');
       pane.setAttribute('aria-labelledby',split?heading:tab);
     }
   };
   splitLayout.addEventListener('change',reposition);
   compactLayout.addEventListener('change',reposition);
   reposition();

   const dismiss=manager.querySelector('[data-queue-dismiss]');
   if(dismiss)dismiss.hidden=true;
   manager.querySelector('.scheduler-header')?.append(by('queue-new'));
   const queueLink=by('open-named-queues');
   let wantCreate=false, drag=null;
   const page={
     open(id='',options={}){
       if(!options.routed){
         window.ywdDesignV2QueueTarget=id;
         if(window.ywdDesignV2Navigate)return window.ywdDesignV2Navigate('queues');
       }
       queueLink?.setAttribute('aria-current','page');
       queueLink?.classList.add('selected');
       reposition();
       const queued=window.openYwdQueuesInline?.(id);
       if(wantCreate){wantCreate=false;Promise.resolve(queued).then(()=>{if(manager.open)by('queue-new')?.click()});}
       return queued;
     },
     close(){
       if(manager.open)manager.close();
       queueLink?.classList.remove('selected');queueLink?.removeAttribute('aria-current');
     },
     create(){if(manager.open&&!by('queue-new').disabled)by('queue-new').click();else{wantCreate=true;page.open()}}
   };
   window.ywdDesignV2Queues=page;
   const rowAt=e=>e.target.closest?.('[data-queue-member]');
   const clearMarker=()=>manager.querySelectorAll('[data-v2-drop]').forEach(row=>delete row.dataset.v2Drop);
   const clearDrag=()=>{drag=null;clearMarker()};
   const dropSide=(e,row)=>e.clientY<row.getBoundingClientRect().top+row.getBoundingClientRect().height/2?'before':'after';
   manager.addEventListener('dragstart',e=>{
     const row=rowAt(e);
     if(!row?.draggable||e.target.closest('button,input,select')){e.preventDefault();return;}
     drag=row.dataset.queueMember;e.dataTransfer.setData('text/plain',drag);e.dataTransfer.effectAllowed='move';
   });
   manager.addEventListener('dragover',e=>{
     const row=rowAt(e);
     if(!drag||!row?.draggable||row.dataset.queueMember===drag){clearMarker();return;}
     e.preventDefault();e.dataTransfer.dropEffect='move';
     if(row.dataset.v2Drop!==dropSide(e,row)){clearMarker();row.dataset.v2Drop=dropSide(e,row);}
   });
   manager.addEventListener('drop',e=>{
     const row=rowAt(e);
     if(!drag||!row?.draggable)return;
     e.preventDefault();
     manager.dispatchEvent(new CustomEvent('ywd:reorder-queue',{detail:{source:drag,target:row.dataset.queueMember,side:dropSide(e,row)}}));
     clearDrag();
   });
   manager.addEventListener('dragend',clearDrag);
   const timeline=document.createElement('div');timeline.className='v2-queue-timeline';timeline.setAttribute('aria-hidden','true');
   timeline.innerHTML='<div class="v2-timeline-track"></div><div class="v2-timeline-labels"><span>00:00</span><span>06:00</span><span>12:00</span><span>18:00</span><span>24:00</span></div>';
   const schedule=by('queue-schedule-settings');
   schedule?.querySelector('.scheduler-window')?.after(timeline);
   const syncTimeline=()=>{
     const clock=(id)=>[...by(id).querySelectorAll('select')].map(select=>Number(select.value));
     const from=clock('queue-start-clock'),to=clock('queue-end-clock');
     const start=(from[0]*60+from[1])/14.4,end=(to[0]*60+to[1])/14.4;
     const begin=by('queue-start-enabled').checked,finish=by('queue-end-enabled').checked;
     const spans=begin&&finish?(end<=start?[[start,100],[0,end]]:[[start,end]]):begin?[[start,100]]:finish?[[0,end]]:[];
     timeline.hidden=spans.some(span=>span.some(v=>!Number.isFinite(v)));
     const track=timeline.firstElementChild;
     track.replaceChildren(...spans.map(([a,b])=>{
       const item=document.createElement('span');item.style.left=a+'%';item.style.width=(b-a)+'%';return item;
     }));
     for(const [enabled,value,kind] of [[begin,start,'start'],[finish,end,'stop']]){
       if(!enabled||!Number.isFinite(value))continue;
       const marker=document.createElement('i');marker.className='v2-timeline-marker';
       marker.dataset.marker=kind;marker.style.left=Math.max(0,Math.min(100,value))+'%';
       track.append(marker);
     }
   };
   schedule?.addEventListener('change',syncTimeline);
   if(schedule) new MutationObserver(syncTimeline).observe(by('queue-summary'),{subtree:true,characterData:true,childList:true});
   const startClock=by('queue-start-clock'), endClock=by('queue-end-clock');
   for(const clock of [startClock,endClock])if(clock)new MutationObserver(syncTimeline).observe(clock,{subtree:true,childList:true});
   syncTimeline();
 }
 window.addEventListener('ywd:design-v2',activate,{once:true});
 if(root.dataset.interfaceDesign==='v2')activate();
})();
