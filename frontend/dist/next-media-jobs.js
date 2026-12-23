'use strict';
(()=>{
 if(!document.querySelector('.main')||queueCompanion||propertiesCompanion)return;
 const n=(tag,text='')=>{const x=document.createElement(tag);if(text)x.textContent=text;return x};
 const b=(text,action,primary=false)=>{const x=n('button',text);x.type='button';x.className=primary?'next-primary':'next-button';x.onclick=action;return x};
 const field=(title,x)=>{const l=n('label');l.className='next-field';l.append(n('span',title),x);return l};
 const call=async(method,...args)=>{if(!api?.[method])throw Error('Available in the installed application.');return api[method](...args)};
 const err=e=>e?.message||String(e);
 const activeStates=new Set(['preparing','waiting','downloading','processing','committing','cancelling']);
 const states={
  // Actual persisted states, not guessed progress. Preserve recognizable status
  // even where a translation pack does not currently contain media-job labels.
  preparing:['Preparing','در حال آماده‌سازی','جارٍ التحضير','Preparando','Hazırlanıyor','Préparation','Wird vorbereitet','準備中','준비 중','正在准备'],
  waiting:['Waiting','در انتظار','في الانتظار','En espera','Bekliyor','En attente','Wartet','待機中','대기 중','等待中'],
  downloading:['Downloading','در حال دانلود','جارٍ التنزيل','Descargando','İndiriliyor','Téléchargement','Wird heruntergeladen','ダウンロード中','다운로드 중','正在下载'],
  processing:['Processing','در حال پردازش','جارٍ المعالجة','Procesando','İşleniyor','Traitement','Wird verarbeitet','処理中','처리 중','正在处理'],
  committing:['Finalizing','در حال ثبت خروجی','جارٍ تثبيت المخرجات','Finalizando','Tamamlanıyor','Finalisation','Wird abgeschlossen','確定中','완료 처리 중','正在完成'],
  cancelling:['Cancelling','در حال لغو','جارٍ الإلغاء','Cancelando','İptal ediliyor','Annulation','Wird abgebrochen','キャンセル中','취소 중','正在取消'],
  cancelled:['Cancelled','لغوشده','ملغى','Cancelado','İptal edildi','Annulé','Abgebrochen','キャンセル済み','취소됨','已取消'],
  paused:['Paused','متوقف‌شده','متوقف مؤقتًا','En pausa','Duraklatıldı','En pause','Pausiert','一時停止中','일시 정지','已暂停'],
  failed:['Failed','ناموفق','فشل','Fallido','Başarısız','Échec','Fehlgeschlagen','失敗','실패','失败'],
  completed:['Completed','کامل‌شده','مكتمل','Completado','Tamamlandı','Terminé','Abgeschlossen','完了','완료','已完成'],
  interrupted:['Interrupted','قطع‌شده','انقطع','Interrumpido','Kesintiye uğradı','Interrompu','Unterbrochen','中断','중단됨','已中断']
 };
 const languages=['en','fa','ar','es','tr','fr','de','ja','ko','zh-Hans'];
 const stateText=state=>(states[state]||[])[Math.max(0,languages.indexOf(document.documentElement.lang))]||states[state]?.[0]||'Unknown state';
 const sourceLabels={
  en:['Source transfer','Source downloaded','Source transfer paused','Waiting for source transfer','Output not processed. Retry job to continue.','Processing verified source data…'],
  fa:['انتقال منبع','منبع دانلود شد','انتقال منبع متوقف شده','در انتظار انتقال منبع','خروجی پردازش نشده است. برای ادامه دوباره تلاش کنید.','در حال پردازش داده‌های تأییدشدهٔ منبع…'],
  ar:['نقل المصدر','تم تنزيل المصدر','نقل المصدر متوقف مؤقتًا','في انتظار نقل المصدر','لم تتم معالجة المخرجات. أعد المحاولة للمتابعة.','جارٍ معالجة بيانات المصدر المتحققة…'],
  es:['Transferencia de origen','Origen descargado','Transferencia de origen en pausa','Esperando transferencia de origen','Salida sin procesar. Reintente para continuar.','Procesando datos de origen verificados…'],
  tr:['Kaynak aktarımı','Kaynak indirildi','Kaynak aktarımı duraklatıldı','Kaynak aktarımı bekleniyor','Çıktı işlenmedi. Devam etmek için yeniden deneyin.','Doğrulanmış kaynak verileri işleniyor…'],
  fr:['Transfert source','Source téléchargée','Transfert source en pause','En attente du transfert source','Sortie non traitée. Réessayez pour continuer.','Traitement des données source vérifiées…'],
  de:['Quellübertragung','Quelle heruntergeladen','Quellübertragung pausiert','Warte auf Quellübertragung','Ausgabe nicht verarbeitet. Zum Fortsetzen erneut versuchen.','Geprüfte Quelldaten werden verarbeitet…'],
  ja:['ソース転送','ソースのダウンロード済み','ソース転送を一時停止中','ソース転送を待機中','出力は未処理です。再試行して続行してください。','検証済みソースデータを処理中…'],
  ko:['원본 전송','원본 다운로드 완료','원본 전송 일시 정지','원본 전송 대기 중','출력이 처리되지 않았습니다. 다시 시도하여 계속하세요.','검증된 원본 데이터 처리 중…'],
  'zh-Hans':['源文件传输','源文件已下载','源文件传输已暂停','等待源文件传输','输出尚未处理。重试任务以继续。','正在处理已验证的源数据…']
 };
 const sourceCopy=i=>(sourceLabels[document.documentElement.lang]||sourceLabels.en)[i];
 const text=(node,value)=>{const s=String(value??'');if(node.textContent!==s)node.textContent=s};
 let refreshTimer=null,request=0,container=null,jobList=null,jobFeedback=null,historyEntry=null,historyCount=null,historySection=null,historyList=null,historyFeedback=null,historyDisclosure=null,historyCaption=null;
 let epoch=0,refreshSequence=0,inflight=null,knownJobs=[];
 const cards=new Map(),historyCards=new Map(),busy=new Set();
 let sourceTransfersVisible=false,suppressedChildren=new Set(),historyScopeActive=false;
 const mediaVisible=()=>view==='media'&&jobList?.isConnected;
 const libraryView=()=>['all','downloading','queued','paused','completed','error'].includes(view);
 const historyVisible=()=>libraryView()&&!window.ywdNextCollectionName?.()&&historySection?.isConnected;
 const visible=()=>mediaVisible()||libraryView();
 const parentStatus=j=>j.state==='completed'&&j.receipt?'completed':j.state==='cancelled'?'cancelled':['failed','interrupted'].includes(j.state)||j.state==='completed'?'error':['waiting','paused'].includes(j.state)?'queued':'downloading';
 function parentMatches(j){
  if(view!=='all'&&(view==='paused'?j.state!=='paused':parentStatus(j)!==view))return false;
  const filter=document.querySelector('#file-type-filter')?.value||'all';
  const file=j.destination||j.title||'';
  return (filter==='all'||fileType(file)===filter)&&([j.title,j.destination,j.source].filter(Boolean).join(' ').toLowerCase().includes(query||''));
 }
 // One logical job = one ordinary transfer OR one media-processing parent.
 // Exclude verified implementation children everywhere, including filters.
 window.ywdMediaParentSuppressChild=item=>suppressedChildren.has(item.id);
 window.ywdMediaParentCount=()=>historyVisible()&&!historySection.hidden?historyCards.size:0;
 window.ywdMediaLogicalCount=scope=>knownJobs.filter(j=>scope==='all'||(scope==='paused'?j.state==='paused':parentStatus(j)===scope)).length;

 const current=(e,s)=>visible()&&e===epoch&&s===refreshSequence;
 const syncHistory=jobs=>{if(historyEntry){historyEntry.hidden=!jobs.length;text(historyCount,jobs.length)}};
 function showError(e,origin){if(origin===epoch&&visible()){if(mediaVisible())text(jobFeedback,err(e));if(historyVisible())text(historyFeedback,err(e))}}
 function refreshJobs(){
  if(!visible())return Promise.resolve();
  clearTimeout(refreshTimer);
  // A concurrent action or navigation invalidates the old read. Never let a
  // stale snapshot repopulate the UI after the user leaves this workspace.
  if(inflight?.epoch===epoch&&inflight?.sequence===refreshSequence)return inflight.promise;
  // Do not launch parallel snapshots on view transition. Reject the old epoch
  // result and only then acquire a fresh snapshot for the current route.
  if(inflight)return inflight.promise.then(()=>visible()?refreshJobs():undefined);
  const e=epoch,s=++refreshSequence;
  const promise=(async()=>{
   try{
    const jobs=await call('ListMediaJobs')||[];
    if(!current(e,s))return;
    knownJobs=jobs;paintJobs(jobs);syncHistory(jobs);if(paintHistory(jobs))renderList();
    if(jobs.some(j=>activeStates.has(j.state)))refreshTimer=setTimeout(refreshJobs,650);
   }catch(error){if(current(e,s)){showError(error,e);if(paintHistory(knownJobs))renderList();refreshTimer=setTimeout(refreshJobs,1200)}}
   finally{if(inflight?.sequence===s)inflight=null}
  })();
  inflight={epoch:e,sequence:s,promise};
  return promise
 }
 function actionState(record){
  const j=record.job, pending=busy.has(j.id);
  for(const [key,allowed] of [['cancel',j.canCancel],['retry',j.canRetry],['sources',j.sourceDirectory],['output',j.state==='completed'&&j.receipt]]){
   const btn=record.buttons[key];btn.hidden=!allowed;
   btn.setAttribute('aria-disabled',String(pending||!allowed));
   btn.setAttribute('aria-busy',String(pending));
   btn.style.opacity=pending?'0.65':'';btn.style.cursor=pending?'wait':'';
  }
 }
 async function invoke(record,key,method){
  const j=record.job,btn=record.buttons[key];
  if(!visible()||busy.has(j.id)||btn.hidden||btn.getAttribute('aria-disabled')==='true')return;
  const origin=epoch;busy.add(j.id);actionState(record);
  // Keep the focused native button enabled while marking it aria-disabled;
  // our guarded handler blocks mouse, keyboard and programmatic repeats.
  // Disabling a focused HTML button would often force focus back to the body.
  const affectsState=key==='cancel'||key==='retry';
  if(affectsState){++refreshSequence;clearTimeout(refreshTimer)}
  try{await call(method,j.id)}
  catch(e){showError(e,origin)}
  finally{
   busy.delete(j.id);if(cards.get(j.id)===record||historyCards.get(j.id)===record)actionState(record);
   if(affectsState&&visible()){
    ++refreshSequence;clearTimeout(refreshTimer);await refreshJobs();
   }
  }
 }
 function createCard(j, compact=false){
  const card=n('article');card.className='next-component-card next-media-job'+(compact?' next-media-history-row':'');card.dataset.mediaJobId=j.id;
  const title=n('strong');title.dataset.noTranslate='';
  const state=n('p');state.className='next-job-state';state.dataset.noTranslate='';state.tabIndex=-1;
  const track=n('progress'),transfer=n('p'),processing=n('p');transfer.dataset.noTranslate='';processing.dataset.noTranslate='';
  const reason=n('p');reason.className='next-job-error';reason.dataset.noTranslate='';
  const location=n('p');location.dataset.noTranslate='';location.className='next-muted';location.dir='auto';
  const sourceDetails=n('ul');sourceDetails.className='next-media-readonly-sources';sourceDetails.hidden=true;sourceDetails.setAttribute('aria-label','Read-only source transfers');
  const result=n('p'),resultSize=n('span'),artwork=n('p','Cover artwork embedded'),metadata=n('p','Metadata included and checked');
  resultSize.dataset.noTranslate='';result.append(resultSize,n('span','Processed output checked'));
  const actions=n('div');actions.className='next-actions';
  const record={card,title,state,track,transfer,processing,reason,location,result,resultSize,artwork,metadata,buttons:{},job:j,sourceDetails};
  for(const [key,label,method] of [['cancel','Cancel job','CancelMediaJob'],['retry','Retry job','RetryMediaJob'],['sources',compact?'Source folder':'Open retained source folder','OpenMediaJobSources'],['output','Open output','OpenMediaJobOutput']]){
   const btn=b(label,()=>void invoke(record,key,method));record.buttons[key]=btn;actions.append(btn);
  }
  const diagnostics=n('details');diagnostics.className='next-media-diagnostics';diagnostics.append(n('summary','Output details'),location);if(compact){
   const identity=n('div');identity.className='next-media-history-identity';identity.append(title,state,transfer,processing,track,reason,result,sourceDetails);
   const utilities=n('div');utilities.className='next-media-history-actions';utilities.append(actions,diagnostics);card.append(identity,utilities);
  }else card.append(title,state,track,transfer,processing,reason,result,artwork,metadata,actions,diagnostics);
  return record
 }
 function updateCard(record,j){
  const focused=document.activeElement,wasFocused=record.card.contains(focused);
  record.job=j;text(record.title,j.title||'Media job');record.title.title=j.title||'Media job';record.state.dataset.state=j.state;text(record.state,j.state==='completed'&&!j.receipt?'Output verification unavailable':stateText(j.state));
  const sources=j.totalBytes>0&&['waiting','downloading','paused','processing','committing','interrupted','failed','cancelled'].includes(j.state),
        processing=['processing','committing'].includes(j.state);
  record.track.hidden=!sources&&!processing;record.transfer.hidden=!sources;record.processing.hidden=!processing;
  if(sources){
   const downloaded=Math.min(j.totalBytes,Math.max(0,j.downloadedBytes||0)),fullyTransferred=downloaded===j.totalBytes;
   const percentage=Math.floor(downloaded/j.totalBytes*100);
   const prefix=sourceCopy(fullyTransferred?1:j.state==='paused'?2:j.state==='waiting'?3:0);
   text(record.transfer,prefix+' · '+percentage+'% · '+formatSize(downloaded)+' / '+formatSize(j.totalBytes));
  }
  if(processing){
   // Post-processing is a different phase. The source-byte figure above is
   // not its percentage. Never draw a fabricated completed processing rail.
   record.track.removeAttribute('value');record.track.setAttribute('aria-label','Processing media');
   const p=j.progress||{},phase={'verifying-input':'Checking sources','merging':'Combining streams','converting':'Converting audio','verifying':'Verifying output','moving':'Moving verified output','completed':'Finalizing receipt'}[p.state];text(record.processing,[p.message||phase,p.bytes?formatSize(p.bytes):'',p.durationSeconds?Math.round(p.durationSeconds)+' seconds source duration':''].filter(Boolean).join(' · ')||sourceCopy(5))
  }else if(sources){
   record.track.max=j.totalBytes;record.track.value=Math.min(j.totalBytes,Math.max(0,j.downloadedBytes||0));
   record.track.setAttribute('aria-label','Source transfer progress');
  }
  if(j.state==='paused'&&j.totalBytes>0&&j.downloadedBytes===j.totalBytes){record.processing.hidden=false;text(record.processing,sourceCopy(4))}
  record.reason.hidden=!j.error;text(record.reason,j.error||'');text(record.location,j.destination||'');
  const complete=j.state==='completed'&&!!j.receipt;record.result.hidden=!complete;
  record.artwork.hidden=!complete||!j.receipt?.artworkEmbedded;record.metadata.hidden=!complete||!j.receipt?.metadataEmbedded;
  if(complete)text(record.resultSize,formatSize(j.receipt.sizeBytes)+' · ');
  actionState(record);
  // If a real transition removes the focused action, move focus deliberately
  // to the next available action or the card status instead of losing it.
  if(wasFocused&&focused.hidden){const next=Object.values(record.buttons).find(x=>!x.hidden&&x.getAttribute('aria-disabled')!=='true');(next||record.state).focus({preventScroll:true})}
 }
 const empty=n('p','No media processing jobs.');
 function paintJobs(jobs){
  if(!jobList)return;
  const ids=new Set(jobs.map(j=>j.id));
  for(const [id,record] of cards)if(!ids.has(id)){if(record.card.contains(document.activeElement))jobFeedback.focus({preventScroll:true});record.card.remove();cards.delete(id)}
  if(!jobs.length){if(!empty.isConnected)jobList.append(empty);return}empty.remove();
  // Only insert/reorder when truly necessary; never replace the whole list
  // during a progress tick. This preserves DOM identity, focus and scroll.
  let cursor=jobList.firstElementChild;
  for(const j of jobs){
   let record=cards.get(j.id);
   if(!record){record=createCard(j);cards.set(j.id,record)}
   if(record.card!==cursor){const focused=document.activeElement,inside=record.card.contains(focused);jobList.insertBefore(record.card,cursor);if(inside&&document.activeElement!==focused)focused.focus({preventScroll:true})}
   updateCard(record,j);cursor=record.card.nextElementSibling;
  }
 }

 // Source ownership is independently validated by Manager.viewLocked: a child
 // state is populated only when its engine record matches protected identity,
 // expected bytes, exact destination and job-owned directory. Verify the raw
 // snapshot's stable identity as well. Unknown, orphaned and unavailable
 // children always remain visible.
 function paintHistory(jobs){
  if(!historySection)return false;
  const before=[...suppressedChildren].sort().join('|'),beforeCount=historyCards.size;
  const beforeStates=historySection.dataset.states||'';
  suppressedChildren=new Set();
  // Ordinary-only histories need no index; build it only if a verified
  // media source could actually reference an engine record.
  let rawByID=null;
  const verifiedByParent=new Map();
  // Manager-provided child state exists only after verifying protected
  // identity, size, target and directory; corroborate identity in raw bridge.
  for(const j of jobs){
   const verified=[];
   for(const c of j.children||[]){
    if(!c.id||!c.state)continue;
    if(!rawByID)rawByID=new Map(state.items.map(i=>[i.id,i]));
    const raw=rawByID.get(c.id);
    if(!raw?.publicMedia||raw.mediaIdentity!==c.identity)continue;
    suppressedChildren.add(c.id);verified.push({child:c,raw});
   }
   verifiedByParent.set(j.id,verified);
  }
  const shown=historyVisible()?jobs.filter(parentMatches):[];
  const stateSignature=jobs.map(j=>j.id+':'+parentStatus(j)).sort().join('|');
  historySection.dataset.states=stateSignature;
  const ids=new Set(shown.map(j=>j.id));
  for(const [id,record] of historyCards)if(!ids.has(id)){if(record.card.contains(document.activeElement))historyDisclosure.focus({preventScroll:true});record.card.remove();historyCards.delete(id)}
  historySection.hidden=!shown.length;
  let cursor=historyList.firstElementChild,verifiedSourceCount=0;
  for(const j of shown){
   let record=historyCards.get(j.id);
   if(!record){record=createCard(j,true);historyCards.set(j.id,record)}
   if(record.card!==cursor)historyList.insertBefore(record.card,cursor);
   updateCard(record,j);cursor=record.card.nextElementSibling;
   const verified=verifiedByParent.get(j.id)||[];verifiedSourceCount+=verified.length;
   record.sourceDetails.hidden=!sourceTransfersVisible||!verified.length;
   if(!record.sourceDetails.hidden){
    const labels=verified.map(({child:c,raw})=>[raw.fileName||c.name,states[c.state]?stateText(c.state):c.state==='error'?'Failed':c.state,formatSize(c.downloadedBytes??raw.downloaded??0)+' / '+formatSize(c.expectedBytes??raw.total??0)].filter(Boolean).join(' · '));
    if(record.sourceDetails.dataset.signature!==JSON.stringify(labels)){
     record.sourceDetails.replaceChildren(...labels.map(label=>{const li=n('li',label);li.dataset.noTranslate='';li.title=label;return li}));
     record.sourceDetails.dataset.signature=JSON.stringify(labels);
    }
   }
  }
  text(historyCaption,shown.length+' media output'+(shown.length===1?'':'s')+' · '+verifiedSourceCount+' verified source transfer'+(verifiedSourceCount===1?'':'s')+' (technical, not counted as separate jobs)');
  historyDisclosure.hidden=!verifiedSourceCount;
  text(historyDisclosure,sourceTransfersVisible?'Hide source transfers':'Show source transfers');
  historyDisclosure.setAttribute('aria-expanded',String(sourceTransfersVisible));
  return beforeCount!==historyCards.size||before!==[...suppressedChildren].sort().join('|')||beforeStates!==stateSignature;
 }
 window.ywdMediaParentsUpdate=()=>{const active=Boolean(libraryView());const entered=active&&!historyScopeActive;historyScopeActive=active;paintHistory(knownJobs);if(entered&&!inflight)void refreshJobs()};
 function mountHistory(){
  const pane=document.querySelector('#downloads-screen'),table=pane?.querySelector('.table-wrap');if(!table)return;
  historySection=n('section');historySection.id='next-media-parent-history';historySection.hidden=true;historySection.setAttribute('aria-label','Processed media downloads');
  const head=n('div');head.className='next-media-parent-heading';const title=n('strong','Media outputs');historyCaption=n('span');historyCaption.className='next-muted';
  historyDisclosure=b('Show source transfers',()=>{sourceTransfersVisible=!sourceTransfersVisible;paintHistory(knownJobs);renderList()});historyDisclosure.setAttribute('aria-controls','next-media-parent-list');
  const identity=n('div');identity.append(title,historyCaption);head.append(identity,historyDisclosure);
  historyFeedback=n('p');historyFeedback.setAttribute('role','status');historyFeedback.className='next-media-parent-feedback';
  historyList=n('div');historyList.className='next-media-parent-list';historyList.id='next-media-parent-list';historySection.append(head,historyFeedback,historyList);table.before(historySection);
 }
 new MutationObserver(()=>{for(const r of [...cards.values(),...historyCards.values()])updateCard(r,r.job);paintHistory(knownJobs)}).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
 async function mount(){if(container||!api?.ListMediaJobs)return;const panel=document.querySelector('#next-media-panel');if(!panel)return;
  container=n('details');container.className='next-tools';container.id='next-media-jobs';container.open=true;const head=n('summary','Media jobs');jobList=n('div');jobList.id='next-media-jobs-list';jobFeedback=n('p');jobFeedback.setAttribute('role','status');
  jobFeedback.tabIndex=-1;const recovery=n('details');recovery.className='next-media-diagnostics';recovery.append(n('summary','Job status troubleshooting'),b('Refresh jobs',refreshJobs));container.append(head,jobFeedback,jobList,recovery);panel.append(container);historyEntry=b('',()=>switchView('media'));historyEntry.append(n('span','Media jobs'),n('span',' · '));historyCount=n('span');historyCount.dataset.noTranslate='';historyEntry.append(historyCount);historyEntry.id='next-media-history-entry';historyEntry.hidden=true;document.querySelector('#downloads-screen .action-strip')?.append(historyEntry);
  mountHistory();if(visible())void refreshJobs();else {const initialEpoch=epoch;void call('ListMediaJobs').then(jobs=>{if(initialEpoch===epoch&&!visible()){syncHistory(jobs||[]);knownJobs=jobs||[];paintHistory(knownJobs);renderCounts()}}).catch(()=>{})}
  const toolPanel=n('details');toolPanel.className='next-tools';toolPanel.id='next-media-processing-tools';const toolInfo=n('div');
  async function tools(){try{const info=await call('MediaProcessingTools')||[];toolInfo.replaceChildren();for(const kind of ['ffmpeg','ffprobe']){const tool=info.find(i=>i.kind===kind);const row=n('div');row.className='next-actions';row.append(n('span',kind+(tool?.version?' '+tool.version:' · Not configured')),b('Choose '+kind,async()=>{try{await call('ChooseMediaProcessingTool',kind);await tools()}catch(e){jobFeedback.textContent=err(e)}}));toolInfo.append(row)}}catch(e){toolInfo.textContent=err(e)}}
  toolPanel.append(n('summary','Media processing tools'),n('p','Choose trusted local FFmpeg and ffprobe executables. They are used only for explicitly selected media processing.'),toolInfo);toolPanel.ontoggle=()=>{if(toolPanel.open)void tools()};panel.append(toolPanel);
 }
 window.ywdMediaJobsView=next=>{++epoch;++refreshSequence;clearTimeout(refreshTimer);refreshTimer=null;paintHistory(knownJobs);if(next==='media'||['all','downloading','queued','paused','completed','error'].includes(next)){const e=epoch;void mount().then(()=>{if(epoch===e)void refreshJobs()})}};
 window.ywdMediaProcessingDraft=async(token,formatID,artworkAvailable=false)=>{
  const seq=++request;const output=document.querySelector('#next-media-results');if(!output||!api?.MediaProcessingChoices||!token||!formatID)return;
  const old=output.querySelector('#next-media-process-options');if(old)old.remove();
  const direct=document.querySelector('#next-media-download');if(!direct)return;direct.hidden=false;
  try{
   const choices=await call('MediaProcessingChoices',token,formatID);if(seq!==request||!choices?.length||!direct.isConnected)return;
   const box=n('div');box.id='next-media-process-options';box.className='next-rule-confirm';
   const enable=n('input');enable.type='checkbox';enable.setAttribute('aria-label','Process downloaded media');const toggle=n('label');toggle.className='next-confirm-row';toggle.append(enable,n('span','Process downloaded media'));
   const select=n('select');select.dataset.nativeSelect='';select.id='next-media-process-choice';for(const [i,c] of choices.entries())select.append(new Option(c.outputFormat.toUpperCase()+' · '+(c.description||c.mode)+(c.audioFormatId?' · Audio '+c.audioFormatId:''),String(i)));
   const config=n('div');config.hidden=true;config.append(field('Processing output',select));
   const bitrate=n('select');bitrate.dataset.nativeSelect='';for(const [v,t] of [['0','Encoder default'],['128','128 kbps'],['192','192 kbps'],['256','256 kbps'],['320','320 kbps']])bitrate.append(new Option(t,v));const bitrateField=field('Output bitrate (does not improve source quality)',bitrate);config.append(bitrateField);const metadata=n('input');metadata.type='checkbox';metadata.checked=true;const metadataLabel=n('label');metadataLabel.className='next-confirm-row';metadataLabel.append(metadata,n('span','Include available audio or video metadata'));const artwork=n('input');artwork.type='checkbox';const artworkLabel=n('label');artworkLabel.className='next-confirm-row';artworkLabel.append(artwork,n('span','Embed available cover artwork'));config.append(metadataLabel,artworkLabel);const preview=n('p');preview.dataset.noTranslate='';const msg=n('p');msg.setAttribute('role','status');let submitting=false;const start=b('Download and process',async()=>{
    if(submitting||start.disabled||document.querySelector('#next-media-folder')?.ywdDirectoryValid?.()===false)return;submitting=true;start.disabled=true;const choice=choices[Number(select.value)],folderControl=document.querySelector('#next-media-folder'),folder=folderControl?.ywdChosenDirectory?.()??folderControl?.value.trim()??'',template=document.querySelector('#next-media-name-template')?.value.trim()||'',priority=document.querySelector('#next-media-priority')?.value||'normal';
    try{const j=await call('StartMediaProcessing',token,{formatId:formatID,audioFormatId:choice.audioFormatId||'',mode:choice.mode,outputFormat:choice.outputFormat,directory:folder,namingTemplate:template,priority,audioBitrateKbps:Number(bitrate.value)||0,includeMetadata:metadata.checked,embedArtwork:artwork.checked&&!artworkLabel.hidden});if(!j?.id)throw Error('Media job was not created.');msg.textContent='Media job added. Output is completed only after real processing and verification.';enable.disabled=true;select.disabled=true;start.hidden=true;await refreshJobs();window.ywdFinishInlineMedia?.(false,j.id)}catch(e){msg.textContent=err(e);submitting=false;start.disabled=false}
   },true);
   let previewVersion=0;async function previewName(){const version=++previewVersion;start.disabled=true;const choice=choices[Number(select.value)];bitrateField.hidden=choice.mode!=='audio-only'||['flac','wav'].includes(choice.outputFormat);if(bitrateField.hidden)bitrate.value='0';artworkLabel.hidden=!artworkAvailable||choice.mode!=='audio-only'||!['mp3','m4a'].includes(choice.outputFormat);if(artworkLabel.hidden)artwork.checked=false;try{const name=await call('PreviewMediaProcessingFilename',token,{formatId:formatID,audioFormatId:choice.audioFormatId||'',mode:choice.mode,outputFormat:choice.outputFormat,directory:document.querySelector('#next-media-folder')?.ywdChosenDirectory?.()??document.querySelector('#next-media-folder')?.value.trim()??'',namingTemplate:document.querySelector('#next-media-name-template')?.value.trim()||'',priority:document.querySelector('#next-media-priority')?.value||'normal',audioBitrateKbps:0});if(version!==previewVersion||!box.isConnected)return;preview.textContent=name;start.disabled=submitting||document.querySelector('#next-media-folder')?.ywdDirectoryValid?.()===false}catch(e){if(version!==previewVersion||!box.isConnected)return;preview.textContent=err(e);start.disabled=true}}
   enable.onchange=()=>{config.hidden=!enable.checked;direct.hidden=enable.checked;if(enable.checked)void previewName()};
   select.onchange=()=>void previewName();const folderControl=document.querySelector('#next-media-folder');folderControl?.addEventListener('ywd:destination-update',()=>{if(enable.checked&&box.isConnected)void previewName()});
   config.append(preview,msg,start);box.append(toggle,config);output.insertBefore(box,direct.closest('.next-media-confirm')||direct);
  }catch(_){/* Optional processing is unavailable; the original direct workflow remains usable. */}
 };
 setTimeout(()=>void mount(),0);
})();
