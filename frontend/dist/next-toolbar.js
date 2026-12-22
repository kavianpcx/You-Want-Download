'use strict';
(()=>{
 if(!document.querySelector('.main')||queueCompanion||propertiesCompanion)return;
 const key='ywd-original-toolbar-v1';
 const defaults=()=>({transfer:true,speed:true}),load=()=>{try{const p=JSON.parse(localStorage.getItem(key)||'null');return p?{transfer:p.transfer!==false,speed:p.speed!==false}:defaults()}catch{return defaults()}};
 let prefs=load(),initialized=false;
 function apply(){document.querySelector('.action-strip .transfer-actions')?.classList.toggle('next-toolbar-hidden',!prefs.transfer);$('global-speed')?.classList.toggle('next-toolbar-hidden',!prefs.speed)}
 function mount(){if(initialized||document.documentElement.dataset.interfaceDesign==='v2')return;initialized=true;apply();
  const menu=document.querySelector('[data-command="search"]')?.parentElement;if(!menu)return;
  const entry=document.createElement('button');entry.type='button';entry.id='next-toolbar-customize';const caption=document.createElement('span');caption.textContent='Customize toolbar…';entry.append(icon('sliders'),caption);entry.addEventListener('click',()=>{const opener=entry.closest('details')?.querySelector('summary')||entry;document.querySelectorAll('.menu[open]').forEach(x=>x.open=false);open(opener)});menu.append(entry);
 }
 function open(opener){const dialog=document.createElement('dialog');dialog.id='next-toolbar-dialog';dialog.className='next-dialog';dialog.setAttribute('aria-labelledby','next-toolbar-title');const heading=document.createElement('h2');heading.id='next-toolbar-title';heading.textContent='Customize Original toolbar';const info=document.createElement('p');info.textContent='Add URL remains visible. Hidden transfer commands are still available in the Downloads menu and file context menu.';dialog.append(heading,info);
  const draft={...prefs},inputs={};for(const [id,title] of [['transfer','Pause and resume controls'],['speed','Current speed in toolbar']]){const row=document.createElement('label');row.className='next-confirm-row';const check=document.createElement('input');check.type='checkbox';check.checked=draft[id];inputs[id]=check;check.onchange=()=>{draft[id]=check.checked;refresh()};row.append(check,document.createTextNode(title));dialog.append(row)}
  const actions=document.createElement('div');actions.className='next-actions';
  const button=(label,fn)=>{const b=document.createElement('button');b.type='button';b.className='next-button';b.textContent=label;b.onclick=fn;return b};
  const feedback=document.createElement('p');feedback.setAttribute('role','status');feedback.hidden=true;
  const reset=button('Reset',()=>{Object.assign(draft,defaults());for(const id of Object.keys(inputs))inputs[id].checked=draft[id];refresh()});
  const save=button('Apply',()=>{try{localStorage.setItem(key,JSON.stringify(draft));prefs={...draft};apply();dialog.close()}catch{feedback.hidden=false;feedback.textContent='Could not save toolbar preferences.'}});save.className='next-primary';
  function refresh(){save.disabled=Object.keys(draft).every(id=>draft[id]===prefs[id]);reset.disabled=Object.keys(draft).every(id=>draft[id]===defaults()[id]);feedback.hidden=true;}
  actions.append(reset,button('Cancel',()=>dialog.close()),save);dialog.append(feedback,actions);document.body.append(dialog);dialog.addEventListener('close',()=>{dialog.remove();if(opener?.isConnected)opener.focus({preventScroll:true})});refresh();dialog.showModal()
 }
 Promise.resolve(window.ywdStartupReady).then(mount).catch(()=>{});
})();
