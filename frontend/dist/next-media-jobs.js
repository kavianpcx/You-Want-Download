'use strict';
(()=>{
 if(!document.querySelector('.main')||queueCompanion||propertiesCompanion)return;
 const n=(tag,text='')=>{const x=document.createElement(tag);if(text)x.textContent=text;return x};
 const b=(text,action,primary=false)=>{const x=n('button',text);x.type='button';x.className=primary?'next-primary':'next-button';x.onclick=action;return x};
 const field=(title,x)=>{const l=n('label');l.className='next-field';l.append(n('span',title),x);return l};
 const call=async(method,...args)=>{if(!api?.[method])throw Error('Available in the installed application.');return api[method](...args)};
 const err=e=>e?.message||String(e);
 let refreshTimer=null,request=0,container=null,jobList=null,jobFeedback=null;
 async function refreshJobs(){
  if(!jobList||view!=='media')return;clearTimeout(refreshTimer);
  try{
   const jobs=await call('ListMediaJobs')||[];paintJobs(jobs);
   if(jobs.some(j=>['preparing','waiting','downloading','processing','committing','cancelling'].includes(j.state)))refreshTimer=setTimeout(refreshJobs,650);
  }catch(e){jobFeedback.textContent=err(e)}
 }
 function paintJobs(jobs){
  jobList.replaceChildren();if(!jobs.length){jobList.append(n('p','No media processing jobs.'));return}
  for(const j of jobs){const card=n('article');card.className='next-component-card next-media-job';const title=n('strong',j.title||'Media job');title.dataset.noTranslate='';const state=n('p',j.state);state.className='next-job-state';card.append(title,state);
   if(j.totalBytes>0&&['waiting','downloading','paused'].includes(j.state)){const track=n('progress');track.value=Math.min(j.totalBytes,j.downloadedBytes||0);track.max=j.totalBytes;track.setAttribute('aria-label','Source transfer progress');card.append(track,n('p',formatSize(j.downloadedBytes||0)+' / '+formatSize(j.totalBytes)+' · Source transfers'))}
   if(['processing','committing'].includes(j.state)){const track=n('progress');track.setAttribute('aria-label','Processing media');card.append(track,n('p',[j.progress?.message,j.progress?.bytes?formatSize(j.progress.bytes):'',j.progress?.durationSeconds?Math.round(j.progress.durationSeconds)+' seconds processed':''].filter(Boolean).join(' · ')||'Processing verified source data…'))}
   if(j.error){const reason=n('p',j.error);reason.className='next-job-error';reason.dataset.noTranslate='';card.append(reason)}
   const location=n('p',j.destination||'');location.dataset.noTranslate='';location.className='next-muted';card.append(location);
   if(j.state==='completed'&&j.receipt){const result=n('p',formatSize(j.receipt.sizeBytes)+' · Output verified');card.append(result)}
   const actions=n('div');actions.className='next-actions';
   if(j.canCancel||['waiting','downloading','paused','processing','preparing'].includes(j.state))actions.append(b('Cancel job',async()=>{try{await call('CancelMediaJob',j.id);await refreshJobs()}catch(e){jobFeedback.textContent=err(e)}}));
   if(j.canRetry)actions.append(b('Retry job',async()=>{try{await call('RetryMediaJob',j.id);await refreshJobs()}catch(e){jobFeedback.textContent=err(e)}}));
   if(j.state==='completed'&&j.receipt)actions.append(b('Open output',async()=>{try{await call('OpenMediaJobOutput',j.id)}catch(e){jobFeedback.textContent=err(e)}}));
   card.append(actions);jobList.append(card)
  }
 }
 async function mount(){if(container||!api?.ListMediaJobs)return;const panel=document.querySelector('#next-media-panel');if(!panel)return;
  container=n('details');container.className='next-tools';container.id='next-media-jobs';container.open=true;const head=n('summary','Media jobs');jobList=n('div');jobList.id='next-media-jobs-list';jobFeedback=n('p');jobFeedback.setAttribute('role','status');
  container.append(head,jobFeedback,b('Refresh jobs',refreshJobs),jobList);panel.append(container);
  const toolPanel=n('details');toolPanel.className='next-tools';toolPanel.id='next-media-processing-tools';const toolInfo=n('div');
  async function tools(){try{const info=await call('MediaProcessingTools')||[];toolInfo.replaceChildren();for(const kind of ['ffmpeg','ffprobe']){const tool=info.find(i=>i.kind===kind);const row=n('div');row.className='next-actions';row.append(n('span',kind+(tool?.version?' '+tool.version:' · Not configured')),b('Choose '+kind,async()=>{try{await call('ChooseMediaProcessingTool',kind);await tools()}catch(e){jobFeedback.textContent=err(e)}}));toolInfo.append(row)}}catch(e){toolInfo.textContent=err(e)}}
  toolPanel.append(n('summary','Media processing tools'),n('p','Choose trusted local FFmpeg and ffprobe executables. They are used only for explicitly selected media processing.'),toolInfo);toolPanel.ontoggle=()=>{if(toolPanel.open)void tools()};panel.append(toolPanel);
 }
 window.ywdMediaJobsView=next=>{if(next==='media'){void mount().then(refreshJobs)}else clearTimeout(refreshTimer)};
 window.ywdMediaProcessingDraft=async(token,formatID)=>{
  const seq=++request;const output=document.querySelector('#next-media-results');if(!output||!api?.MediaProcessingChoices||!token||!formatID)return;
  const old=output.querySelector('#next-media-process-options');if(old)old.remove();
  const direct=document.querySelector('#next-media-download');if(!direct)return;direct.hidden=false;
  try{
   const choices=await call('MediaProcessingChoices',token,formatID);if(seq!==request||!choices?.length||!direct.isConnected)return;
   const box=n('div');box.id='next-media-process-options';box.className='next-rule-confirm';
   const enable=n('input');enable.type='checkbox';enable.setAttribute('aria-label','Process downloaded media');const toggle=n('label');toggle.className='next-confirm-row';toggle.append(enable,n('span','Process downloaded media'));
   const select=n('select');select.dataset.nativeSelect='';select.id='next-media-process-choice';for(const [i,c] of choices.entries())select.append(new Option(c.description||c.mode+' · '+c.outputFormat.toUpperCase(),String(i)));
   const config=n('div');config.hidden=true;config.append(field('Processing output',select));
   const preview=n('p');preview.dataset.noTranslate='';const msg=n('p');msg.setAttribute('role','status');const start=b('Download and process',async()=>{
    if(start.disabled)return;start.disabled=true;const choice=choices[Number(select.value)],folder=document.querySelector('#next-media-folder')?.value.trim()||'',template=document.querySelector('#next-media-name-template')?.value.trim()||'',priority=document.querySelector('#next-media-priority')?.value||'normal';
    try{const j=await call('StartMediaProcessing',token,{formatId:formatID,audioFormatId:choice.audioFormatId||'',mode:choice.mode,outputFormat:choice.outputFormat,directory:folder,namingTemplate:template,priority,audioBitrateKbps:0});if(!j?.id)throw Error('Media job was not created.');msg.textContent='Media job added. Output is completed only after real processing and verification.';enable.disabled=true;select.disabled=true;start.hidden=true;await refreshJobs()}catch(e){msg.textContent=err(e);start.disabled=false}
   },true);
   async function previewName(){const choice=choices[Number(select.value)];try{preview.textContent=await call('PreviewMediaProcessingFilename',token,{formatId:formatID,audioFormatId:choice.audioFormatId||'',mode:choice.mode,outputFormat:choice.outputFormat,directory:document.querySelector('#next-media-folder')?.value.trim()||'',namingTemplate:document.querySelector('#next-media-name-template')?.value.trim()||'',priority:document.querySelector('#next-media-priority')?.value||'normal',audioBitrateKbps:0});start.disabled=false}catch(e){preview.textContent=err(e);start.disabled=true}}
   enable.onchange=()=>{config.hidden=!enable.checked;direct.hidden=enable.checked;if(enable.checked)void previewName()};
   select.onchange=()=>void previewName();
   config.append(preview,msg,start);box.append(toggle,config);output.insertBefore(box,direct);
  }catch(_){/* Optional processing is unavailable; the original direct workflow remains usable. */}
 };
 setTimeout(()=>void mount(),0);
})();
