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
 // The logical projection never writes or mutates raw engine records.
 let knownJobs=[], projected=[], suppressedChildren=new Set(), sources=new Map(), request=0;
 let refreshTimer=null,inflight=null,scopeActive=false,scopeGeneration=0,detail=null,detailID=null;const busyMediaJobs=new Set();
 const libraryView=()=>['all','downloading','queued','paused','completed','error'].includes(view);
 const parentStatus=j=>j.state==='completed'&&j.receipt?'completed':j.state==='cancelled'?'cancelled':['failed','interrupted'].includes(j.state)||j.state==='completed'?'error':j.state==='paused'?'paused':j.state==='waiting'?'queued':'downloading';
 const phase=j=>j.state==='paused'&&j.totalBytes>0&&j.downloadedBytes===j.totalBytes?'Ready to process':j.state==='processing'?({'merging':'Combining','converting':'Converting','verifying':'Checking output'}[j.progress?.state]||'Processing'):j.state==='committing'?'Checking output':j.state==='completed'&&!j.receipt?'Output verification unavailable':stateText(j.state);
 function updateProjection(jobs){
  const before=JSON.stringify(projected);
  suppressedChildren=new Set();sources=new Map();let rawByID=null;
  projected=jobs.map(j=>{
   const verified=[];
   for(const c of j.children||[]){if(!c.id||!c.state)continue;if(!rawByID)rawByID=new Map(state.items.map(i=>[i.id,i]));const raw=rawByID.get(c.id);if(!raw?.publicMedia||raw.mediaIdentity!==c.identity)continue;suppressedChildren.add(c.id);verified.push({child:c,raw});}
   sources.set(j.id,verified);
   const completed=parentStatus(j)==='completed',processing=['processing','committing'].includes(j.state),filename=(j.destination||'').split(/[\\/]/).pop()||j.title||'Media output';
   return {id:'media-output:'+j.id,mediaOutput:j.id,mediaPhase:phase(j),mediaCanRetry:!!j.canRetry,mediaCanCancel:!!j.canCancel,fileName:filename,title:j.title,url:j.source||'',target:j.destination||'',directory:(j.destination||'').slice(0,-filename.length),status:parentStatus(j),total:completed?(j.receipt?.sizeBytes||j.outputBytes||0):processing?0:(j.totalBytes||0),downloaded:completed?(j.receipt?.sizeBytes||j.outputBytes||0):processing?0:(j.downloadedBytes||0),speed:processing?0:verified.reduce((n,x)=>n+(x.raw.status==='downloading'?(x.raw.speed||0):0),0),error:j.error||'',createdAt:j.createdAt,completedAt:completed?j.updatedAt:null};
  });
  return before!==JSON.stringify(projected);
 }
 window.ywdMediaParentSuppressChild=item=>suppressedChildren.has(item.id);
 window.ywdMediaLogicalItems=()=>projected;
 window.ywdMediaParentCount=()=>0;
 window.ywdMediaLogicalCount=()=>0;
 function refreshJobs(){
  if(!libraryView()||!api?.ListMediaJobs)return Promise.resolve();
  clearTimeout(refreshTimer);if(inflight)return inflight;const generation=scopeGeneration;
  inflight=(async()=>{try{const jobs=await call('ListMediaJobs')||[];if(generation!==scopeGeneration||!libraryView())return;knownJobs=jobs;if(updateProjection(jobs)&&libraryView()){renderList();window.ywdDesignV2UpdateShell?.()}if(detail?.open)paintDetail();}catch(e){if(detail?.open)detail.querySelector('[role=status]').textContent=err(e)}finally{inflight=null;if(libraryView()&&(generation!==scopeGeneration||knownJobs.some(j=>activeStates.has(j.state))))refreshTimer=setTimeout(refreshJobs,650)}})();
  return inflight;
 }
 window.ywdMediaParentsUpdate=()=>{const active=libraryView();if(updateProjection(knownJobs)&&detail?.open)paintDetail();if(active&&!scopeActive){scopeActive=true;void refreshJobs()}else if(!active&&scopeActive){scopeActive=false;++scopeGeneration;clearTimeout(refreshTimer)}};
 window.ywdMediaJobsView=()=>{window.ywdMediaParentsUpdate();if(libraryView())void refreshJobs()};
 new MutationObserver(()=>{if(updateProjection(knownJobs)&&libraryView())renderList()}).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
 window.ywdMediaJobAction=async(item,method)=>{const j=knownJobs.find(x=>x.id===item.mediaOutput);if(!j||busyMediaJobs.has(j.id)||!['OpenMediaJobOutput','RetryMediaJob','CancelMediaJob','OpenMediaJobSources'].includes(method))return;if(method==='RetryMediaJob'&&!j.canRetry||method==='CancelMediaJob'&&!j.canCancel||method==='OpenMediaJobOutput'&&parentStatus(j)!=='completed')return;busyMediaJobs.add(j.id);const selector='[data-id="media-output:'+j.id+'"] .row-transfer',control=document.querySelector(selector);control?.setAttribute('aria-disabled','true');try{await call(method,j.id);++scopeGeneration;if(inflight)await inflight;await refreshJobs()}catch(e){report(err(e),'error')}finally{busyMediaJobs.delete(j.id);document.querySelector(selector)?.removeAttribute('aria-disabled')}};
 function paintDetail(){
  const j=knownJobs.find(x=>x.id===detailID);if(!j||!detail)return;
  detail.querySelector('h2').textContent=j.title||'Media output';const body=detail.querySelector('.media-output-detail-body');
  if(body.querySelector('.media-output-organization')?.contains(document.activeElement))return;
  const signature=JSON.stringify([j.id,j.state,j.progress,j.error,j.receipt,window.ywdNextManualCollection?.(),sources.get(j.id)?.map(x=>[x.child.state,x.child.downloadedBytes,x.raw.status])]);if(signature===body.dataset.rendered)return;body.dataset.rendered=signature;
  const sourcesOpen=body.querySelector('.media-output-sources')?.open===true;
  body.replaceChildren(n('p',phase(j)),n('p',j.destination||''));if(j.error)body.append(n('p',j.error));
  if(j.receipt)body.append(n('p','Output: '+formatSize(j.receipt.sizeBytes||j.outputBytes)));
  const disclosure=n('details');disclosure.className='media-output-sources';disclosure.open=sourcesOpen;disclosure.append(n('summary','Source transfers'));
  for(const {child:c,raw} of sources.get(j.id)||[])disclosure.append(n('p',[raw.fileName||c.name,stateText(c.state),formatSize(c.downloadedBytes??raw.downloaded??0)+' / '+formatSize(c.expectedBytes??raw.total??0)].filter(Boolean).join(' · ')));
  if(j.sourceDirectory)disclosure.append(b('Open retained source folder',()=>window.ywdMediaJobAction({mediaOutput:j.id},'OpenMediaJobSources')));
  body.append(disclosure);
  const actions=detail.querySelector('.media-output-detail-actions');actions.replaceChildren();if(parentStatus(j)==='completed')actions.append(b('Open output',()=>window.ywdMediaJobAction({mediaOutput:j.id},'OpenMediaJobOutput'),true));else if(j.canRetry)actions.append(b('Continue processing',()=>window.ywdMediaJobAction({mediaOutput:j.id},'RetryMediaJob'),true));if(j.canCancel)actions.append(b('Cancel job',()=>window.ywdMediaJobAction({mediaOutput:j.id},'CancelMediaJob')));
  const record=projected.find(x=>x.mediaOutput===j.id);
  if(record){
   const organize=n('details');organize.className='media-output-organization';organize.append(n('summary','Organize download'));
   if(api?.SetCollectionItems&&window.ywdNextAssignCollection)organize.append(b('Add to collection…',()=>{detail.close();void window.ywdNextAssignCollection([record])}));
   if(api?.SetCollectionItems&&window.ywdNextManualCollection?.())organize.append(b('Remove from collection',()=>{detail.close();void window.ywdNextRemoveCollectionItems([record])}));
   if(api?.SetDownloadTags&&window.ywdNextEditTags)organize.append(b('Add tags…',()=>{detail.close();window.ywdNextEditTags([record])}));
   if(api?.SetDownloadCategory)organize.append(b('Set category…',()=>{detail.close();const d=n('dialog');d.className='next-dialog';const input=n('input');const feedback=n('p');feedback.setAttribute('role','status');const save=b('Save category',async()=>{if(save.disabled)return;save.disabled=true;try{await call('SetDownloadCategory',[record.id],input.value.trim());d.close();report('Category saved.')}catch(e){feedback.textContent=err(e);save.disabled=false}},true);d.append(n('h2','Download category'),field('Category (empty clears it)',input),feedback,save,b('Cancel',()=>d.close()));document.body.append(d);d.addEventListener('close',()=>d.remove(),{once:true});d.showModal()}));
   if(organize.children.length>1)body.append(organize);
  }

 }
 window.ywdMediaJobDetails=item=>{detailID=item.mediaOutput;if(!detail){detail=n('dialog');detail.className='media-output-detail';const title=n('h2'),body=n('div'),actions=n('div'),feedback=n('p'),close=b('Close',()=>detail.close());body.className='media-output-detail-body';actions.className='media-output-detail-actions';feedback.setAttribute('role','status');detail.append(title,body,feedback,actions,close);document.body.append(detail)}const body=detail.querySelector('.media-output-detail-body');body.replaceChildren();delete body.dataset.rendered;paintDetail();if(!detail.open)detail.showModal()};
 // Keep processing configuration available contextually, never via a Media route.
 function mountTools(){const page=document.querySelector('[data-setting-group="downloads"]')||document.querySelector('#settings-form');if(!page||!api?.MediaProcessingTools||document.querySelector('#next-media-processing-tools'))return;const container=n('details');container.className='next-tools';container.id='next-media-processing-tools';const info=n('div');container.append(n('summary','Media processing tools'),n('p','Choose trusted local FFmpeg and ffprobe executables used only for selected processing.'),info);async function tools(){try{const entries=await call('MediaProcessingTools')||[];info.replaceChildren();for(const kind of ['ffmpeg','ffprobe']){const tool=entries.find(x=>x.kind===kind);const row=n('div');row.className='next-actions';row.append(n('span',kind+(tool?.version?' '+tool.version:' · Not configured')),b('Choose '+kind,async()=>{try{await call('ChooseMediaProcessingTool',kind);await tools()}catch(e){report(err(e),'error')}}));info.append(row)}}catch(e){info.textContent=err(e)}}container.ontoggle=()=>{if(container.open)void tools()};page.append(container)}
 setTimeout(()=>{mountTools();window.ywdMediaParentsUpdate()},0);
 window.ywdMediaProcessingDraft=async(token,formatID,artworkAvailable=false)=>{
  const seq=++request;const output=document.querySelector('#next-media-results');if(!output||!api?.MediaProcessingChoices||!token||!formatID)return;
  const old=output.querySelector('#next-media-process-options');if(old)old.remove();
  const direct=document.querySelector('#next-media-download');if(!direct)return;(direct.closest('.next-media-split')||direct).hidden=false;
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
   enable.onchange=()=>{config.hidden=!enable.checked;(direct.closest('.next-media-split')||direct).hidden=enable.checked;if(enable.checked)void previewName()};
   select.onchange=()=>void previewName();const folderControl=document.querySelector('#next-media-folder');folderControl?.addEventListener('ywd:destination-update',()=>{if(enable.checked&&box.isConnected)void previewName()});
   config.append(preview,msg,start);box.append(toggle,config);output.insertBefore(box,direct.closest('.next-media-confirm')||direct);
  }catch(_){/* Optional processing is unavailable; the original direct workflow remains usable. */}
 };

})();
