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
   // Reserve a real footer outside the scroll viewport; a sticky element
   // inside the same scroller can cover the stop marker's hit target.
   const scheduleScroll=document.createElement('div');scheduleScroll.className='v2-queue-schedule-scroll';
   scheduleScroll.append(...schedulePane.children);schedulePane.append(scheduleScroll);
   selectHeading('v2-queue-files-heading','Files in the queue',filesPane);
   if(!filesPane.closest('.v2-queue-files-group'))schedulePane.before(filesPane);
   const splitLayout=matchMedia('(min-width:1100px)'), compactLayout=matchMedia('(max-width:1099px) and (max-height:690px)');
   const reposition=()=>{
     const split=splitLayout.matches;
     const limit=manager.querySelector('.queue-limit-control');
     const actions=by('queue-schedule-actions');
     // This initializer can precede queues.js. Do not insert placeholder text
     // when the scheduler's live control has not been constructed yet.
     if(limit&&limit.parentElement!==scheduleScroll)by('queue-advanced').before(limit);
     if(actions.parentElement!==schedulePane){
       const focused=actions.contains(document.activeElement)?document.activeElement:null;
       schedulePane.append(actions);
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

 }
 window.addEventListener('ywd:design-v2',activate,{once:true});
 if(root.dataset.interfaceDesign==='v2')activate();
})();
