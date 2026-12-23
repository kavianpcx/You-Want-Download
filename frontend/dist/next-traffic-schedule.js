/* Weekly local-clock per-file ceiling; no restarts and no aggregate-wire claim. */
(() => {
 'use strict';
 const api=()=>window.go?.main?.App;
 const el=(tag,caption)=>{const n=document.createElement(tag);if(caption)n.textContent=caption;return n};
 const label=(title,input)=>{const n=el('label');n.append(el('span',title),input);return n};
 const timeString=minute=>String(Math.floor(minute/60)).padStart(2,'0')+':'+String(minute%60).padStart(2,'0');
 const minuteValue=value=>{const m=/^([01]\d|2[0-3]):([0-5]\d)$/.exec(value);return m?Number(m[1])*60+Number(m[2]):-1};
 const dayNames=['Sunday','Monday','Tuesday','Wednesday','Thursday','Friday','Saturday'];
 // The engine reports the effective global per-file ceiling and its limiting
 // sources. Do not estimate an existing transfer's instantaneous rate, or let
 // an unsaved profile/schedule draft masquerade as an applied limit.
 const reasons={manual:'Configured limit',custom:'Custom limits',background:'Background limits',timed:'Timed ceiling'};
 window.ywdRenderEffectiveTraffic=(panel,state)=>{
  const raw=state?.effectiveSpeedLimitKiB;
  const cap=Number(raw);
  if(raw==null||!Number.isFinite(cap)||cap<0){panel.hidden=true;return}
  panel.hidden=false;
  const sources=Array.isArray(state.effectiveSpeedLimitSources)?state.effectiveSpeedLimitSources.filter(s=>reasons[s]):[];
  const stamp=JSON.stringify([cap,sources]);
  if(panel.dataset.ceiling===stamp)return;
  panel.dataset.ceiling=stamp;
  const heading=el('span','Effective ceiling at last check (future transfers):');
  const value=el('strong',cap===0?'Unlimited':cap+' KiB/s');if(cap>0){value.dataset.noTranslate='';value.dir='ltr'}
  const line=el('p');line.append(heading,document.createTextNode(' '),value);
  panel.replaceChildren(line);
  if(cap>0&&sources.length){
   const reason=el('p');reason.append(el('span','Limited by:'),document.createTextNode(' '));
   sources.forEach((source,index)=>{if(index)reason.append(document.createTextNode(' + '));reason.append(el('span',reasons[source]))});
   panel.append(reason)
  }
 };
 const shape=s=>s?.enabled?{enabled:true,startMinute:s.startMinute,endMinute:s.endMinute,weekdays:[...s.weekdays].sort((a,b)=>a-b),speedLimitKiB:s.speedLimitKiB}:{enabled:false,startMinute:0,endMinute:0,weekdays:[],speedLimitKiB:0};
 let panel,committed,dirty=false,busy=false,enabled,start,end,limit,days,form,save,feedback,active,values,fieldset;
 const read=()=>shape({enabled:enabled.checked,startMinute:minuteValue(start.value),endMinute:minuteValue(end.value),weekdays:days.flatMap((d,i)=>d.checked?[i]:[]),speedLimitKiB:Number(limit.value)});
 const update=()=>{
  const v=read();values.hidden=fieldset.hidden=!enabled.checked;for(const n of [start,end,limit,...days])n.disabled=busy||!enabled.checked;
  enabled.disabled=busy;
  start.setCustomValidity(enabled.checked&&v.startMinute===v.endMinute&&v.startMinute!==-1?'Choose distinct start and end times.':'');
  start.setAttribute('aria-invalid',String(enabled.checked&&!start.checkValidity()));
  end.setAttribute('aria-invalid',String(enabled.checked&&!end.checkValidity()));
  days[0].setCustomValidity(enabled.checked&&!v.weekdays.length?'Select at least one weekday.':'');
  dirty=JSON.stringify(v)!==JSON.stringify(committed);
  save.disabled=busy||!dirty||![enabled,start,end,limit,...days].every(n=>n.checkValidity());
 };
 const sync=s=>{
  if(dirty||busy)return;
  committed=shape(s);enabled.checked=committed.enabled;
  start.value=timeString(committed.enabled?committed.startMinute:22*60);
  end.value=timeString(committed.enabled?committed.endMinute:6*60);
  limit.value=String(committed.enabled?committed.speedLimitKiB:512);
  days.forEach((d,i)=>d.checked=committed.enabled?committed.weekdays.includes(i):true);update();
 };
 window.ywdRenderTimedTraffic=(parent,state)=>{
  if(!state?.schedule||typeof api()?.SetTrafficSchedule!=='function')return;
  if(!panel){
   panel=el('section');panel.id='next-traffic-schedule';panel.className='next-timed-traffic';
   const title=el('h3','Timed per-file ceiling');title.id='next-traffic-schedule-title';panel.setAttribute('aria-labelledby',title.id);
   const detail=el('p','Clock boundaries apply during supported active transfers. Schedule edits apply to new transfer attempts. Overnight times use the selected starting weekday and local time.');
   form=el('div');form.className='next-timed-form';
   enabled=el('input');enabled.type='checkbox';enabled.id='next-traffic-schedule-enabled';
   const clock=(id)=>{
    const f=el('input');f.type='text';f.id=id;f.className='queue-clock-field';f.required=true;f.dir='ltr';f.inputMode='numeric';f.maxLength=5;f.placeholder='HH:mm';f.pattern='([01][0-9]|2[0-3]):[0-5][0-9]';
    f.addEventListener('keydown',e=>{const value=minuteValue(f.value);if(value<0||!['ArrowUp','ArrowDown'].includes(e.key))return;e.preventDefault();f.value=timeString(Math.max(0,Math.min(1439,value+(e.key==='ArrowUp'?1:-1)*(e.shiftKey?15:1))));f.dispatchEvent(new Event('input',{bubbles:true}))});
    return f;
   };
   start=clock('next-traffic-schedule-start');end=clock('next-traffic-schedule-end');
   limit=el('input');limit.type='number';limit.min='64';limit.max='1048576';limit.step='1';limit.required=true;limit.id='next-traffic-schedule-limit';
   values=el('div');values.className='next-timed-fields';values.append(label('Start time',start),label('End time',end),label('Per-file ceiling (KiB/s)',limit));
   fieldset=el('fieldset');fieldset.className='next-timed-days';fieldset.append(el('legend','Starting weekdays'));
   days=dayNames.map((day,i)=>{const input=el('input');input.type='checkbox';input.id='next-traffic-weekday-'+i;input.setAttribute('aria-label',day);const target=label(day.slice(0,3),input);target.title=day;fieldset.append(target);return input});
   active=el('p');active.className='next-timed-status';active.setAttribute('role','status');
   feedback=el('p');feedback.id='next-traffic-schedule-feedback';feedback.setAttribute('role','status');
   save=el('button','Apply timed ceiling');save.type='button';save.id='next-traffic-schedule-apply';save.className='primary-btn';save.disabled=true;
   form.append(label('Enable weekly ceiling',enabled),values,fieldset,active,feedback,save);
   form.addEventListener('input',()=>{feedback.textContent='';update()});
   save.addEventListener('click',async e=>{
    e.preventDefault();if(busy||!dirty||![enabled,start,end,limit,...days].every(n=>n.reportValidity()))return;
    const draft=read();busy=true;update();feedback.textContent='Saving…';
    try{
     await api().SetTrafficSchedule(draft);committed=draft;dirty=false;feedback.textContent='Timed ceiling saved.';
     try{if(window.ywdRefreshTrafficState){if(!await window.ywdRefreshTrafficState())throw Error('Refresh failed');}else{const next=await api().TrafficState();window.ywdRenderTimedTraffic(parent,next)}}
     catch(_){active.textContent='Saved; current ceiling status could not be refreshed.';}
    }catch(err){feedback.textContent=String(err?.message||err||'Could not save timed ceiling.')}
    finally{busy=false;update()}
   });
   panel.append(title,detail,form);
  }
  if(panel.parentElement!==parent)parent.append(panel);
  const cap=Number(state.scheduledSpeedLimitKiB||0);
  active.textContent=cap>0?'At last check, scheduled ceiling: '+cap+' KiB/s per file.':'At last check, no timed ceiling applied.';
  sync(state.schedule);
 };
})();
