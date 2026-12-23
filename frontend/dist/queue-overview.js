'use strict';
(()=>{
 const screen=$('queue-overview-screen'),list=$('queue-overview-list'), form=$('queue-overview-create');
 const name=$('queue-overview-name'),create=$('queue-overview-new'),feedback=$('queue-overview-feedback');
 const cards=new Map(), copy=new WeakMap();
 const lang=()=>document.documentElement.lang||'en';
 const fa=()=>lang()==='fa';
 let formatDate, dateLocale;
 let scroll=0,last='',editing='',pending=false;
 const set=(el,value)=>{if(copy.get(el)!==value){copy.set(el,value);el.textContent=value}};
 const available=()=>state.queues||[];
 const jobsNeeded=()=>state.items||[];
 const knownSize=n=>Number.isFinite(n)&&n>0;
 const operation=(method,...args)=>{if(!api?.[method])throw new Error("Queue action unavailable");return api[method](...args);};
 const local=date=>{const time=new Date(date);if(!Number.isFinite(time.getTime()))return '';
   if(lang()!==dateLocale){dateLocale=lang();formatDate=new Intl.DateTimeFormat(dateLocale,{dateStyle:'medium',timeStyle:'short'});}
   return formatDate.format(time);};
 function closeMenus(before){
   for(const node of list.querySelectorAll('details[open]'))if(node!==before)node.open=false;
 }
 function showForm(q){
   editing=q?.id||'';
   name.value=q?.name||'';
   set(form.querySelector('[type=submit] span'),q?'Rename':'Create');
   form.hidden=false;create.setAttribute('aria-expanded','true');set(feedback,'');name.focus();
   if(q)name.select();
 }
 function hideForm(focus=true){
   form.hidden=true;name.value='';editing='';create.setAttribute('aria-expanded','false');
   if(focus)create.focus();
 }
 async function refresh(){
   window.syncNamedQueueState(await operation('State'));
   window.ywdDesignV2UpdateShell?.();
 }
 function open(back=false){
   switchView('queue-overview',()=>{
     render();
     screen.scrollTop=scroll;
     const target=back&&cards.get(last)?.button;
     (target||$('queue-overview-title')).focus({preventScroll:true});
   });
 }
 function detail(id){
   if(!available().some(q=>q.id===id))return;
   closeMenus();scroll=screen.scrollTop;last=id;
   if(isV2())return window.ywdDesignV2Queues?.open(id);
   switchView('queues',()=>window.ywdOriginalQueuePage?.open(id));
 }
 function makeCard(id){
   const item=el('li','queue-overview-card'), button=el('button','queue-overview-card-open');
   button.type='button';button.onclick=()=>detail(id);
   const upper=el('span','queue-card-upper'),glyph=el('span','queue-card-icon');
   glyph.append(icon('folder'));const title=el('bdi','queue-card-name');title.dataset.noTranslate='true';upper.append(glyph,title);
   const stats=el('span','queue-card-stats'),status=el('span','queue-card-status'),schedule=el('span','queue-card-schedule');
   const track=el('span','queue-card-progress'),bar=el('span');track.append(bar);track.setAttribute('aria-hidden','true');
   button.append(upper,stats,status,schedule,track);
   const menu=el('details','queue-card-menu'), toggle=el('summary');toggle.append(icon('more'));
   menu.append(toggle);const actions=el('div','queue-card-menu-items');
   function action(label,fn){
     const b=el('button','',label);b.type='button';b.onclick=()=>{menu.open=false;fn()};actions.append(b);return b;
   }
   const rename=action('Rename queue',()=>{const q=available().find(q=>q.id===id);if(q)showForm(q)});
   const start=action('Start queue',()=>manage('StartQueue',id));
   const stop=action('Stop queue',()=>manage('StopQueue',id));
   const clear=action('Clear schedule',()=>window.ywdConfirmClearQueueSchedule?.(available().find(q=>q.id===id),()=>api?.ScheduleQueueWindow?manage('ScheduleQueueWindow',id,'',''):manage('ScheduleQueue',id,''),toggle));
   action('Open queue',()=>detail(id));
   // Reuse the established deletion confirmation and its ownership behavior.
   const remove=action('Delete queue',()=>window.ywdConfirmQueueOverviewDelete?.(id,toggle));
   menu.append(actions);toggle.onclick=()=>closeMenus(menu);
   let menuOrigin=toggle;
   function openActions(event){
     event.preventDefault();closeMenus(menu);menuOrigin=button;
     menu.open=true;actions.querySelector('button:not(:disabled)')?.focus();
   }
   button.addEventListener('contextmenu',openActions);
   button.addEventListener('keydown',e=>{
     if(e.key==='ContextMenu'||(e.shiftKey&&e.key==='F10'))openActions(e);
   });
   toggle.addEventListener('click',()=>{menuOrigin=toggle});
   menu.addEventListener('keydown',e=>{
     if(e.key==='Escape'){e.preventDefault();menu.open=false;menuOrigin.focus();}
   });
   // The only queue can be managed directly without opening a second
   // tiny menu. Keep the action a sibling of the navigation button.
   const primary=el('button','secondary-btn queue-card-primary');
   primary.type='button';primary.hidden=true;
   item.append(button,menu,primary);
   return {item,button,title,stats,status,schedule,track,bar,toggle,rename,start,stop,clear,remove,primary};
 }
 async function manage(method,id,...args){
   if(pending||!api?.[method])return;
   pending=true;
   try{await operation(method,id,...args);await refresh();}
   catch{set(feedback,'Could not update the queue. Try again.');}
   finally{pending=false;render();}
 }
 function render(){
   if(screen.hidden)return;
   const queues=available(), ids=new Set(queues.map(q=>q.id)), totals=new Map();
   for(const job of jobsNeeded()){
     if(!ids.has(job.queueId))continue;
     let data=totals.get(job.queueId);
     if(!data)totals.set(job.queueId,data={count:0,total:0,unique:0,allKnown:true,active:false,speed:0,queued:false,held:false,paused:false,done:0});
     data.count++;data.allKnown&&=knownSize(job.total);
     if(knownSize(job.total)){data.total+=job.total;data.unique+=job.status==='completed'?job.total:Math.min(job.total,Math.max(0,job.downloaded||0));}
     if(job.status==='downloading'&&!job.queueHeld){data.active=true;data.speed+=Math.max(0,job.speed||0);}
     data.held||=!!job.queueHeld;data.queued||=job.status==='queued'&&!job.queueHeld;
     data.paused||=job.status==='paused';data.failed||=job.status==='error';data.done+=Number(job.status==='completed');
   }
   for(const [id,card] of cards)if(!ids.has(id)){card.item.remove();cards.delete(id);}
   let cursor=list.firstElementChild;
   for(const q of queues){
     const id=q.id;
     if(!cards.has(id))cards.set(id,makeCard(id));
     const c=cards.get(id), d=totals.get(id)||{count:0}, weekly=q.weeklySchedule;
     const weeklyTime=local(weekly?.nextAt);
     const next=weekly?.localTime?weeklyTime:local(q.scheduledAt);
     const stopAt=weekly&&!weekly.localTime?weeklyTime:local(q.stopAt), tim=next||stopAt;
     set(c.title,q.name);
     const accessibleName=(fa()?'باز کردن صف: ':'Open queue: ')+q.name;
     if(c.button.getAttribute('aria-label')!==accessibleName)c.button.setAttribute('aria-label',accessibleName);
     if(c.title.title!==q.name)c.title.title=q.name;
     set(c.stats,(fa()?new Intl.NumberFormat('fa').format(d.count)+' فایل':d.count===1?'1 file':d.count+' files')+(d.count&&d.allKnown?' · '+formatSize(d.total):''));
     let status='Empty';
     if(d.active)status='Downloading';
     else if(d.queued)status='Queued';
     else if(tim||weekly)status='Scheduled';
     else if(d.held)status='Waiting to start';
     else if(d.failed)status='Failed';
     else if(d.paused)status='Paused';
     else if(d.count&&d.count===d.done)status='Completed';
     else if(d.count)status='Idle';
     set(c.status,status+(d.active&&d.speed?' · '+formatSpeed(d.speed):''));
     c.status.dataset.active=String(!!d.active);
     set(c.schedule,tim?(next?(fa()?'شروع بعدی: ':'Next start: '):(fa()?'توقف بعدی: ':'Next stop: '))+tim:weekly?'Weekly schedule':'');
     c.schedule.hidden=!c.schedule.textContent;
     const show=!!d.active&&d.allKnown&&d.total>0;
     c.track.hidden=!show;
     if(show){
       const pct=Math.max(0,Math.min(100,Math.floor(100*d.unique/d.total)));
       c.bar.style.inlineSize=pct+'%';
       c.track.setAttribute('aria-label',pct+'%');
       c.track.removeAttribute('aria-hidden');
       c.track.setAttribute('role','img');
     }
     const menuName=(fa()?'عملیات صف: ':'Queue actions: ')+q.name;
     if(c.toggle.getAttribute('aria-label')!==menuName)c.toggle.setAttribute('aria-label',menuName);
     c.rename.disabled=pending||!api?.RenameQueue;
     c.remove.disabled=pending||!api?.DeleteQueue;
     c.start.disabled=pending||!api?.StartQueue||!(d.held||d.paused||d.failed);
     c.stop.disabled=pending||!api?.StopQueue||!(d.active||d.queued);
     c.clear.disabled=pending||!(api?.ScheduleQueueWindow||api?.ScheduleQueue)||!(q.scheduledAt||q.stopAt||weekly);
     const running=!!(d.active||d.queued), canStart=!!(d.held||d.paused||d.failed);
     const direct=running?'StopQueue':canStart?'StartQueue':'';
     const primaryText=running?(q.scheduledAt||q.stopAt||weekly?'Stop and clear schedule':'Stop queue'):d.paused&&!d.held?'Resume queue':'Start queue';
     c.primary.hidden=queues.length!==1||!direct;
     c.primary.disabled=pending||!api?.[direct];
     set(c.primary,primaryText);
     c.primary.onclick=()=>manage(direct,id);
     if(cursor!==c.item)list.insertBefore(c.item,cursor);else cursor=cursor.nextElementSibling;
   }
   $('queue-overview-empty').hidden=queues.length!==0;
   create.disabled=pending||!api?.CreateQueue;
 }
 create.onclick=()=>form.hidden?showForm():hideForm();
 $('queue-overview-cancel').onclick=()=>hideForm();
 form.onsubmit=async e=>{
   e.preventDefault();if(pending)return;
   const value=name.value.trim();if(!value){name.focus();return;}
   const prior=editing;pending=true;
   const submit=form.querySelector('button[type=submit]');submit.disabled=true;
   try{
     if(prior)await operation('RenameQueue',prior,value);else await operation('CreateQueue',value,1);
     await refresh();hideForm(false);(cards.get(prior)?.button||create).focus();
   }catch{set(feedback,'Could not save the queue. Check the name and try again.');}
   finally{pending=false;submit.disabled=false;render();}
 };
 document.addEventListener('click',e=>{if(!e.target.closest?.('.queue-card-menu'))closeMenus();});
 new MutationObserver(render).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
 window.ywdQueueOverview={open,render,refresh};
})();
