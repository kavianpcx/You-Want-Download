'use strict';
(()=>{
 const root=document.documentElement;
 if(!document.querySelector('.main')||queueCompanion||propertiesCompanion)return;
 const node=(tag,id='',txt='')=>{const el=document.createElement(tag);if(id)el.id=id;if(txt)el.textContent=txt;return el};
 const button=(id,label,fn,primary=false)=>{const b=node('button',id,label);b.type='button';b.className=primary?'next-primary':'next-button';b.addEventListener('click',fn);return b};
 const label=(title,child)=>{const l=node('label','','');l.className='next-field';l.append(node('span','',title),child);return l};
 const select=(id,options)=>{const s=node('select',id);s.setAttribute('data-native-select','');for(const [v,t] of options)s.append(new Option(t,v));return s};
 const text=(id,txt)=>{const p=node('p',id,txt);p.className='next-muted';return p};
 const panel=node('section','next-screen');panel.hidden=true;panel.className='screen next-workspace';
 const heading=node('h1','next-heading');const desc=text('next-description','');panel.append(heading,desc);
 const media=node('div','next-media-panel');const cols=node('div','next-collections-panel');panel.append(media,cols);
 document.querySelector('.main').append(panel);
 const urlInput=node('input','next-media-url');urlInput.type='url';urlInput.dir='ltr';urlInput.autocomplete='off';urlInput.placeholder='https://…';
 const sourceField=label('Media URL',urlInput);const pasteLink=button('next-media-paste','Paste',async()=>{try{const copied=await call('Clipboard');if(copied){urlInput.value=String(copied).trim();stop('Ready to inspect this link.');urlInput.focus()}}catch(e){status.textContent=error(e)}});const sourceRow=node('div');sourceRow.className='next-path next-media-entry';sourceRow.append(sourceField,pasteLink);
 const status=text('next-media-status','Paste a media link to inspect its available formats.');status.setAttribute('role','status');status.setAttribute('aria-live','polite');
 const output=node('div','next-media-results');output.hidden=true;
 const extractor=text('next-media-extractor','Use an installed open-source media extractor where supported; no credentials or automatic tool downloads.');
 const chooseExtractor=button('next-media-choose-extractor','Choose installed extractor',async()=>{try{const path=await call('ChooseMediaExtractor');if(path){extractor.textContent='Selected extractor: '+path;extractor.title=path}}catch(e){status.textContent=error(e)}});
 const analyze=button('next-media-analyze','Inspect link',()=>inspect(),true);
 const cancel=button('next-media-cancel','Cancel',()=>stop('Inspection canceled.'));
 cancel.hidden=true;
 const bar=node('div');bar.className='next-actions next-media-inspect-actions';bar.append(analyze,cancel);sourceRow.append(bar);
 const tools=node('details');tools.className='next-tools';tools.append(node('summary','','Media source setup'),extractor,chooseExtractor,
 text('', 'Only authorized, accessible streams can be downloaded. Protected content is not extracted. Spotify is metadata-only where available.'));
 const supported=node('details');supported.className='next-tools';const services=node('div','next-service-catalog');supported.append(node('summary','','Source compatibility'),services);supported.addEventListener('toggle',async()=>{if(!supported.open||services.childElementCount)return;try{for(const entry of await call('MediaCatalog')){const line=node('p','','');line.append(node('strong','',entry.name+' · '),node('span','',entry.description));services.append(line)}}catch(e){services.textContent=error(e)}});media.append(sourceRow,status,output);const mediaSettings=document.querySelector('[data-setting-group=downloads]');(mediaSettings||media).append(tools,supported);
 const list=node('div','next-collections-list');list.className='next-collection-grid';
 const create=button('next-collection-create','New collection',()=>editCollection(),true);
 const collectionInfo=text('next-collection-summary','Collections organize existing downloads without moving or deleting files.');
 const collectionActions=node('div');collectionActions.className='next-actions';collectionActions.append(create);
 cols.append(collectionActions,collectionInfo,list);
 const failure=e=>String(e?.message||e||'Operation failed');
 const error=failure;
 const call=async(method,...args)=>{if(typeof api?.[method]!=='function')throw new Error('Available in the installed application.');return api[method](...args)};
 const friendlyModes={'video-audio':'Video + Audio','audio-only':'Audio only','video-only':'Video only'};
 let serial=0, busy=false, result=null, savedToken='', selectedMode='', selectedFormat='', directories='', collections=[], lastScope='', traffic=null,preferredPreset=null,presetApply=null,playlistDraft=null,playlistReview=[];
 let inlineReview=null;
 function stop(message=''){
  playlistDraft?.disconnect?.();playlistDraft=null;
  serial++;busy=false;presetApply=null;result=null;savedToken='';output.hidden=true;analyze.className='next-primary';analyze.hidden=false;analyze.disabled=false;cancel.hidden=true;
  sourceRow.hidden=false;if(message)status.textContent=message;
  if(typeof api?.CancelMediaResolution==='function')return Promise.resolve(api.CancelMediaResolution()).catch(()=>{});
  return Promise.resolve();
 }
 function isMedia(info){return Boolean(info&&(['video','audio','playlist','album','collection','live','restricted'].includes(info.kind)||(info.kind==='webpage'&&info.source==='wikimedia'))&&info.source!=='direct')}
 async function inspect(collection=false){
  const raw=urlInput.value.trim();if(!raw||busy)return;
  try{const u=new URL(raw);if(!['http:','https:'].includes(u.protocol)||u.username||u.password)throw Error()}catch{status.textContent='Enter a valid HTTP(S) URL.';urlInput.focus();return}
  // Keep the previous batch receipts available but collapse its form while reviewing a different URL.
  const previousBatch=$('next-media-batch');if(previousBatch)previousBatch.open=false;
  const canceled=stop();const current=++serial;busy=true;analyze.disabled=true;cancel.hidden=false;status.textContent='Identifying link…';
  try{
   await canceled;if(current!==serial)return;
   const classification=await call('ClassifyLink',raw);if(current!==serial)return;
   if(classification.kind==='direct-file'){if(inlineReview){restoreInline();return}status.textContent='Direct file found. Open regular Add URL to download without media inspection.';output.replaceChildren(button('next-media-direct','Open Add URL',()=>openDirect(raw),true));output.hidden=false;return}
   status.textContent='Retrieving media information…';
   const requested='media-'+Date.now()+'-'+current;
   const reply=await call(collection?'ResolveMediaCollection':'ResolveMedia',raw,requested);
   if(current!==serial||(!inlineReview&&lastScope!=='media'))return;
   result=reply.result;savedToken=reply.token||'';status.textContent=result.message||({
     'verified-downloadable':'Media found. Choose an available format.',
     'metadata-only':'Metadata only. No permitted downloadable media is available.',
     'partial-support':'Some actions are unavailable for this source.',
     'temporarily-unavailable':'Source temporarily unavailable.',
     'requires-authorized-access':'This content requires authorized access.',
     unsupported:'Unsupported source.'
   }[result.status]||'Inspection complete.');
   if(result.kind==='direct-file'){if(inlineReview){restoreInline();return}output.replaceChildren(button('next-media-direct','Open Add URL',()=>openDirect(raw),true));output.hidden=false}else renderMedia();
  }catch(e){if(current===serial)status.textContent=error(e)}
  finally{if(current===serial){busy=false;analyze.disabled=false;cancel.hidden=true}}
 }
 function reviewNext(){if(!playlistReview.length){status.textContent='Collection review finished.';return}urlInput.value=playlistReview[0].url;void inspect()}
 function renderMedia(){
  output.replaceChildren();output.hidden=false;
  // Inspection is the primary action only before a result. Editing/pasting a new URL restores it.
  analyze.className='next-button';analyze.hidden=true;if(inlineReview){sourceRow.hidden=true;const kind=['playlist','album','collection'].includes(result.kind)?'Review items':result.kind==='audio'?'Download audio':result.kind==='video'?'Download video':'Review media';inlineReview.heading.textContent=kind;inlineReview.description.textContent='';}
  const meta=node('div');meta.className='next-media-meta';const thumb=node('div');thumb.className='next-thumbnail';
  const collectionKind=['playlist','album','collection'].includes(result.kind),audioKind=result.kind==='audio'||result.source==='spotify',videoKind=['video','live'].includes(result.kind)||result.formats?.some(f=>f.mode==='video-audio'||f.mode==='video-only');
  if(audioKind&&!collectionKind){meta.classList.add('next-audio-meta');thumb.classList.add('next-audio-art')}
  if(/^data:image\/(?:png|jpeg|webp);base64,/.test(result.thumbnail||'')){
   const img=node('img');img.src=result.thumbnail;img.alt='Media thumbnail';thumb.append(img)
  }else{
   meta.classList.add('next-media-fallback');thumb.classList.add('next-media-no-art');thumb.setAttribute('aria-label','Artwork unavailable');
   const kind=collectionKind?'collection':audioKind?'audio':videoKind?'video':'unknown';
   thumb.dataset.artKind=kind;
   // Semantic, neutral line icons; never imply that missing art is genuine.
   const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
   svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('aria-hidden','true');svg.setAttribute('fill','none');svg.setAttribute('stroke','currentColor');svg.setAttribute('stroke-width','1.5');svg.setAttribute('stroke-linecap','round');svg.setAttribute('stroke-linejoin','round');
   const path=document.createElementNS(svg.namespaceURI,'path');path.setAttribute('d',({video:'M3 5h18v14H3z M10 9l5 3-5 3z',audio:'M9 18V5l11-2v13 M9 18a3 2 0 1 1-3-2h3 M20 16a3 2 0 1 1-3-2h3',collection:'M4 3h16v13H4z M7 19h14 M10 22h12 M10 7l5 3-5 3z',unknown:'M7 3h7l4 4v14H7z M14 3v5h4 M10 12h5 M10 16h5'})[kind]);svg.append(path);thumb.append(svg);
  }
  const info=node('div');info.className='next-media-identity';info.setAttribute('data-no-translate','');const title=node('h2','',result.title||'Media link');title.title=title.textContent;
  const services={youtube:'YouTube','youtube-music':'YouTube Music',spotify:'Spotify',soundcloud:'SoundCloud',vimeo:'Vimeo',dailymotion:'Dailymotion',twitch:'Twitch',bandcamp:'Bandcamp','internet-archive':'Internet Archive',wikimedia:'Wikimedia Commons',web:'Web',direct:'Direct file'};
  const seconds=Math.floor(result.durationSeconds);
  const duration=Number.isFinite(seconds)&&seconds>0?(seconds>=3600?Math.floor(seconds/3600)+':'+String(Math.floor(seconds/60)%60).padStart(2,'0'):Math.floor(seconds/60))+':'+String(seconds%60).padStart(2,'0'):'';
  const byline=text('',[result.creator,result.album,services[result.source]||result.source,duration].filter(Boolean).join(' · '));if(duration)byline.setAttribute('aria-label',[result.creator,result.album,services[result.source]||result.source,seconds+' seconds duration'].filter(Boolean).join(' · '));
  info.append(title,byline);
  meta.append(thumb,info);output.append(meta);
  if(result.canResolveCollection&&!result.items?.length)output.append(button('next-media-collection','Playlist',()=>inspect(true)));
  if(result.items?.length){
   // Page only the actual returned items; respect the bounded review budget
   // and do not silently discard hidden choices.
   const collection=result,collectionToken=savedToken,pageSize=25,reviewLimit=1000;
   playlistDraft={result:collection,token:collectionToken,selected:new Set(),filter:''};
   const selected=playlistDraft.selected;
   const search=node('input','next-media-items-search');search.placeholder='Search collection';search.setAttribute('aria-label','Search collection');
   const entries=node('ul','next-media-items');entries.className='next-media-items';
   const summary=text('next-media-items-summary','');summary.setAttribute('role','status');summary.dataset.noTranslate='';summary.tabIndex=-1;
   const details=text('next-media-enumeration-summary','');details.dataset.noTranslate='';
   const all=node('input');all.type='checkbox';const allCaption=node('span');allCaption.dataset.noTranslate='';
   const allLabel=node('label');allLabel.className='next-confirm-row';allLabel.append(all,allCaption);
   // Exact links, not display IDs, identify selected items. Repeated playlist
   // entries with the same link cannot create duplicate backend batch jobs.
   const seen=new Set(),items=collection.items.map((item,index)=>{const repeat=Boolean(item.url&&seen.has(item.url));if(item.url)seen.add(item.url);return {item,index,repeat}});
   const allowed=r=>Boolean(r.item.url&&!r.repeat&&!['private','premium_only','subscriber_only','needs_auth','unavailable'].includes(String(r.item.availability||'').toLowerCase()));
   const words={
    en:['Previous page','Next page','Select this page','Clear selection','Showing {a}–{b} of {m} matches · {s}/1000 selected · {h} off this page','{e} inspected · {u} unavailable · {t} total reported','Total not reported','Partial enumeration','No matching items','Repeated link','Select up to 1000 items for review and explicit batch confirmation. Total size is unknown until item inspection.'],
    fa:['صفحه قبل','صفحه بعد','انتخاب این صفحه','پاک کردن انتخاب','نمایش {a} تا {b} از {m} نتیجه · {s}/۱۰۰۰ انتخاب‌شده · {h} خارج از صفحه','{e} بررسی‌شده · {u} در دسترس نیست · {t} کل گزارش‌شده','تعداد کل گزارش نشده','فهرست ناقص','نتیجه‌ای یافت نشد','پیوند تکراری','تا ۱۰۰۰ مورد برای بازبینی انتخاب کنید. هر دانلود به تأیید صریح نیاز دارد. حجم کل تا بررسی موارد نامشخص است.'],
    ar:['الصفحة السابقة','الصفحة التالية','تحديد هذه الصفحة','مسح التحديد','عرض {a}–{b} من {m} نتيجة · {s}/١٠٠٠ محددة · {h} خارج الصفحة','{e} مفحوصة · {u} غير متاحة · {t} الإجمالي المبلغ عنه','لم يبلّغ عن الإجمالي','تعداد جزئي','لا نتائج مطابقة','رابط مكرر','حدد حتى ١٠٠٠ عنصراً للمراجعة. يتطلب كل تنزيل تأكيداً صريحاً. الحجم الكلي غير معلوم حتى فحص العناصر.'],
    es:['Página anterior','Página siguiente','Seleccionar esta página','Borrar selección','Mostrando {a}–{b} de {m} coincidencias · {s}/1000 seleccionados · {h} fuera de esta página','{e} inspeccionados · {u} no disponibles · {t} total informado','Total no informado','Enumeración parcial','Sin coincidencias','Enlace repetido','Seleccione hasta 1000 elementos para revisar. Cada descarga requiere confirmación explícita. El tamaño total no se conoce hasta inspeccionar los elementos.'],
    tr:['Önceki sayfa','Sonraki sayfa','Bu sayfayı seç','Seçimi temizle','{m} eşleşmeden {a}–{b} gösteriliyor · {s}/1000 seçili · {h} bu sayfa dışında','{e} incelendi · {u} kullanılamıyor · {t} bildirilen toplam','Toplam bildirilmedi','Kısmi liste','Eşleşme yok','Tekrarlanan bağlantı','İnceleme için en çok 1000 öğe seçin. Her indirme açık onay gerektirir. Öğeler incelenene kadar toplam boyut bilinmez.'],
    fr:['Page précédente','Page suivante','Sélectionner cette page','Effacer la sélection','Affichage {a}–{b} sur {m} résultats · {s}/1000 sélectionnés · {h} hors page','{e} inspectés · {u} indisponibles · {t} total annoncé','Total non indiqué','Énumération partielle','Aucun résultat','Lien répété','Sélectionnez jusqu’à 1000 éléments à examiner. Chaque téléchargement exige une confirmation explicite. La taille totale reste inconnue avant inspection.'],
    de:['Vorherige Seite','Nächste Seite','Diese Seite auswählen','Auswahl löschen','{a}–{b} von {m} Treffern · {s}/1000 ausgewählt · {h} außerhalb der Seite','{e} geprüft · {u} nicht verfügbar · {t} gemeldete Gesamtzahl','Gesamtzahl nicht gemeldet','Teilliste','Keine Treffer','Wiederholter Link','Bis zu 1000 Elemente zur Prüfung auswählen. Jeder Download erfordert eine Bestätigung. Die Gesamtgröße ist vor der Prüfung unbekannt.'],
    ja:['前のページ','次のページ','このページを選択','選択を解除','{m} 件中 {a}–{b} 件 · {s}/1000 件選択 · ページ外 {h} 件','{e} 件を確認 · {u} 件利用不可 · 報告総数 {t}','総数未報告','一部のみ取得','一致する項目がありません','重複リンク','一度に最大1000件を確認できます。ダウンロードには明示的な確認が必要です。項目確認まで合計サイズは不明です。'],
    ko:['이전 페이지','다음 페이지','이 페이지 선택','선택 지우기','{m}개 중 {a}–{b} 표시 · {s}/1000 선택 · 페이지 밖 {h}개','{e}개 확인 · {u}개 사용 불가 · 보고된 전체 {t}개','전체 수 미보고','부분 목록','일치 항목 없음','중복 링크','한 번에 최대 1000개를 검토합니다. 다운로드마다 명시적 확인이 필요합니다. 항목 검토 전 전체 크기는 알 수 없습니다.'],
    'zh-Hans':['上一页','下一页','选择此页','清除选择','显示 {m} 个匹配项中的 {a}–{b} · 已选 {s}/1000 · 页外 {h} 项','已检查 {e} 项 · {u} 项不可用 · 报告总数 {t}','未报告总数','部分枚举','没有匹配项','重复链接','每次最多选择 1000 项进行审核。每个下载都需要明确确认。检查项目之前总大小未知。']
   };
   const lang=()=>words[document.documentElement.lang]||words.en;
   const copy=(i,values={})=>{let v=lang()[i];for(const [k,n] of Object.entries(values))v=v.replace('{'+k+'}',()=>new Intl.NumberFormat(document.documentElement.lang).format(n));return v};
   let pageIndex=0,displayed=[],matches=[],mountedRows=[];
   const previous=button('next-media-items-previous','',()=>changePage(-1)),next=button('next-media-items-next','',()=>changePage(1));
   const clear=button('next-media-items-clear','',()=>{selected.clear();syncSelection()});
   for(const e of [previous,next,clear])e.dataset.noTranslate='';
   const info=text('next-media-review-limit','');info.dataset.noTranslate='';
   const pageActions=node('div');pageActions.className='next-actions';pageActions.append(previous,next,clear);
   const getMatches=()=>{const q=search.value.trim().toLowerCase();return items.filter(({item})=>[item.title,item.creator,item.album].join(' ').toLowerCase().includes(q))};
   const review=button('next-media-review-items','Review selected items',()=>{
    if(result!==collection||savedToken!==collectionToken||!selected.size||selected.size>reviewLimit)return;
    const chosen=items.filter(allowed).filter(r=>selected.has(r.item.url)).map(r=>r.item);
    if(api?.StartMediaBatch&&window.ywdMediaBatchOpen&&collectionToken){const links=chosen.map(i=>i.url),metadata={name:collection.title,total:collection.collectionCount};const directory=inlineReview?.directory,context=inlineReview?.context;if(inlineReview)finishInline(true);window.ywdMediaBatchOpen(links,collectionToken,{...metadata,directory,...context});return}
    playlistReview=chosen.map(i=>({url:i.url,title:i.title}));reviewNext()
   },true);
   function syncSelection(){
    const visibleAllowed=displayed.filter(allowed),current=visibleAllowed.filter(r=>selected.has(r.item.url)).length,hidden=selected.size-current;
    for(const [row,check] of mountedRows){const chosen=selected.has(row.item.url)&&allowed(row);check.checked=chosen;check.disabled=!allowed(row)||!chosen&&selected.size>=reviewLimit}
    all.checked=visibleAllowed.length>0&&current===visibleAllowed.length;all.indeterminate=current>0&&!all.checked;
    all.disabled=!visibleAllowed.length||(!all.checked&&selected.size+visibleAllowed.length-current>reviewLimit);
    clear.disabled=selected.size===0;review.disabled=selected.size===0||selected.size>reviewLimit;
    summary.textContent=copy(4,{a:matches.length?pageIndex*pageSize+1:0,b:pageIndex*pageSize+displayed.length,m:matches.length,s:selected.size,h:hidden});
   }
   function renderPage(){
    matches=getMatches();const maxPage=Math.max(0,Math.ceil(matches.length/pageSize)-1);pageIndex=Math.min(maxPage,Math.max(0,pageIndex));
    displayed=matches.slice(pageIndex*pageSize,pageIndex*pageSize+pageSize);mountedRows=[];entries.replaceChildren();
    previous.textContent=copy(0);next.textContent=copy(1);clear.textContent=copy(3);
    allCaption.textContent=copy(2);all.setAttribute('aria-label',copy(2));info.textContent=copy(10);
    const enumerated=collection.enumeratedCount||items.length,unavailable=Math.max(items.filter(r=>!allowed(r)).length,collection.unavailableCount||0),reported=collection.collectionCount||0;
    details.textContent=(reported?copy(5,{e:enumerated,u:unavailable,t:reported}):copy(5,{e:enumerated,u:unavailable,t:0}).split(' · ').slice(0,2).join(' · ')+' · '+copy(6))+(collection.collectionTruncated?' · '+copy(7):'');
    for(const row of displayed){
     const item=row.item,li=node('li'),check=node('input');check.type='checkbox';check.setAttribute('aria-label','Select '+(item.title||'Media item'));
     check.addEventListener('change',()=>{if(check.checked&&allowed(row)&&selected.size<reviewLimit)selected.add(item.url);else if(!check.checked)selected.delete(item.url);syncSelection()});
     const title=node('span','',(row.index+1)+'. '+(item.title||'Media item'));title.dataset.noTranslate='';title.title=item.title||'';li.append(check,title);
     if(item.durationSeconds>0)li.append(text('',Math.floor(item.durationSeconds/60)+' min '+Math.floor(item.durationSeconds%60)+' sec'));
     if(allowed(row))li.append(button('','Inspect item',()=>{urlInput.value=item.url;void inspect()}));
     else if(row.repeat){const label=text('',copy(9));label.dataset.noTranslate='';li.append(label)}
     else li.append(text('','Source unavailable'));entries.append(li);mountedRows.push([row,check])
    }
    if(!displayed.length){const empty=node('li','',copy(8));empty.dataset.noTranslate='';entries.append(empty)}
    previous.disabled=pageIndex===0;next.disabled=pageIndex===maxPage;previous.hidden=next.hidden=maxPage===0;search.hidden=items.length<=8;syncSelection()
   }
   function changePage(delta){const active=document.activeElement;pageIndex+=delta;renderPage();entries.scrollTop=0;if(active.disabled)summary.focus({preventScroll:true})}
   search.addEventListener('input',()=>{pageIndex=0;renderPage();entries.scrollTop=0});
   all.addEventListener('change',()=>{
    const available=displayed.filter(allowed),pending=available.filter(r=>!selected.has(r.item.url));
    if(all.checked&&selected.size+pending.length<=reviewLimit){for(const r of available)selected.add(r.item.url)}
    else if(!all.checked){for(const r of available)selected.delete(r.item.url)}
    syncSelection()
   });
   // Language changes affect only these labels; disconnect when the inspected
   // collection is replaced so obsolete drafts never repaint a new result.
   const observer=new MutationObserver(()=>{if(!entries.isConnected||result!==collection){observer.disconnect();return}renderPage()});
   observer.observe(document.documentElement,{attributes:true,attributeFilter:['lang']});playlistDraft.disconnect=()=>observer.disconnect();
   output.append(info,search,allLabel,summary,details,entries,pageActions,review);renderPage();
  }
  if(playlistReview.length&&!result.items?.length){output.append(text('',playlistReview.length+' items remain to review, including this item.'),button('','Skip this item',()=>{playlistReview.shift();reviewNext()}),button('','Cancel collection review',()=>{playlistReview=[];status.textContent='Collection review canceled.'}))}

  const formats=Array.isArray(result.formats)?result.formats.filter(f=>f.downloadable):[];
  if(!formats.length){
   if(result.status==='temporarily-unavailable')output.append(button('next-media-retry','Retry inspection',()=>inspect(),true))
   if(savedToken)output.append(button('next-media-source',result.source==='spotify'?'Open in Spotify':'Open original source',async()=>{try{await call('OpenMediaSource',savedToken)}catch(e){status.textContent=error(e)}}));
   return;
  }
  const modes=[...new Set(formats.map(f=>f.mode))];selectedMode=modes.includes('video-audio')?'video-audio':modes[0];
  const mode=select('next-media-mode',modes.map(m=>[m,friendlyModes[m]||m]));mode.value=selectedMode;
  const fmt=select('next-media-format',[]);const recommendation=select('next-media-quality-preference',[]);const size=text('next-media-size','');const formatDetails=text('next-media-format-details','');const nameTemplate=node('input','next-media-name-template');nameTemplate.placeholder='{title}.{ext}';nameTemplate.value='';const filenamePreview=text('next-media-filename-preview','');const priority=select('next-media-priority',[['normal','Normal'],['high','High'],['low','Low']]);const folder=node('input','next-media-folder');folder.type='text';folder.dir='ltr';folder.value=inlineReview?.directory||directories||state.settings.downloadDirectory||'';
  let exactFilename='',nameValid=true,timingMode='now';
  const canHold=()=>{const f=formats.find(x=>x.id===selectedFormat);try{const u=new URL(urlInput.value);return typeof api?.HoldResolvedMedia==='function'&&result.source==='wikimedia'&&u.hostname==='commons.wikimedia.org'&&!u.search&&!u.hash&&f?.canHold===true&&f.downloadable&&!f.processingRequired&&f.sizeBytes>0}catch{return false}};
  const organization=window.ywdFolderOrganization?.make(()=>folder.value.trim(),()=>exactFilename,()=>{syncDestination()});
  const chosenFolder=()=>organization?.value()??folder.value.trim();
  const validFolder=()=>organization?.valid()??true;
  // Processing reads the already reviewed destination from the same input instance.
  folder.ywdChosenDirectory=chosenFolder;folder.ywdDirectoryValid=validFolder;
  function syncDestination(){organization?.render();if(pathRow?.ywdDisclosure){const summary=pathRow.ywdDisclosure.querySelector('summary');summary.textContent=organization.mode.value==='direct'?'Folder organization':('Folder organization: '+(validFolder()?chosenFolder():'Invalid subfolder'));summary.title=chosenFolder()}dl.disabled=!selectedFormat||!nameValid||!validFolder();folder.dispatchEvent(new Event('ywd:destination-update'))}
  const dl=button('next-media-download','Download now',async()=>{
   if(!savedToken||!selectedFormat||busy||!nameValid||!validFolder())return;
   busy=true;dl.disabled=true;
   try{const id=timingMode==='list'?await call('HoldResolvedMedia',savedToken,selectedFormat,chosenFolder(),nameTemplate.value.trim(),priority.value):typeof api?.AddResolvedMediaWithOptions==='function'?await call('AddResolvedMediaWithOptions',savedToken,selectedFormat,chosenFolder(),nameTemplate.value.trim(),priority.value):await call('AddResolvedMedia',savedToken,selectedFormat,chosenFolder());if(!id)throw Error('Download was not added.');const context=inlineReview?.context;stop('Media download added.');report('Media download added to your downloads.');if(context?.onAccepted){restoreInline();context.onAccepted(id);return}if(inlineReview)finishInline(false);if(playlistReview.length){playlistReview.shift();if(playlistReview.length){busy=false;reviewNext()}else status.textContent='Collection review finished.'}else switchView('all')}
   catch(e){const message=error(e);const duplicate=/^YWD_DUPLICATE:([0-9a-f]{32}|-)$/.exec(message);status.textContent=duplicate?'A download with this media identity or filename already exists. Choose a different quality, filename, or explicitly keep another copy.':message;dl.disabled=false;
    if(duplicate&&timingMode==='now'&&typeof api?.KeepResolvedMediaCopy==='function'){
     document.querySelector('#next-media-duplicate')?.remove();const prompt=node('div','next-media-duplicate');prompt.className='next-rule-confirm';
     prompt.append(button('','Skip',()=>prompt.remove()),button('','Keep a separate copy',async()=>{if(busy||!nameValid||!validFolder())return;busy=true;try{const id=await call('KeepResolvedMediaCopy',savedToken,selectedFormat,chosenFolder(),nameTemplate.value.trim(),priority.value);if(!id)throw Error('Download was not added.');const context=inlineReview?.context;stop('Media download added.');if(context?.onAccepted){restoreInline();context.onAccepted(id);return}if(inlineReview)finishInline(false);switchView('all')}catch(e){status.textContent=error(e)}finally{busy=false}},true));
     if(duplicate[1]!=='-')prompt.append(button('','Open existing download',()=>switchView('all',()=>{selectOnly(duplicate[1]);renderList()})));
     output.append(prompt);
    }
   }
   finally{busy=false}
  },true);
  const browse=button('next-media-browse','Browse',async()=>{try{const path=await call('ChooseDirectory');if(path){folder.value=path;directories=path;syncDestination()}}catch(e){status.textContent=error(e)}});
  const previousByMode=new Map();
  function choiceRail(id,title,options,value,choose){
   const group=node('div',id);group.className='next-choice-rail';group.setAttribute('role','radiogroup');group.setAttribute('aria-label',title);
   const optionsRail=node('div');optionsRail.className='next-choice-options';group.append(optionsRail);
   const items=[];for(const [v,caption] of options){const b=button('',caption,()=>choose(v));b.dataset.value=v;b.setAttribute('role','radio');b.setAttribute('aria-checked',String(v===value));b.tabIndex=v===value?0:-1;items.push(b);optionsRail.append(b)}
   if(options.length===1){const readonly=node('span','',options[0][1]);readonly.className='next-choice-static';group.replaceChildren(readonly);return group}
   const scroll=(delta)=>optionsRail.scrollBy({left:delta,behavior:document.documentElement.classList.contains('reduced-motion')?'auto':'instant'});
   const previous=button('','‹',()=>scroll(-140)),next=button('','›',()=>scroll(140));previous.className=next.className='next-choice-scroll';previous.setAttribute('aria-label','Scroll options left');next.setAttribute('aria-label','Scroll options right');group.prepend(previous);group.append(next);
   function overflow(){const over=optionsRail.scrollWidth>optionsRail.clientWidth+2;previous.hidden=next.hidden=!over}
   requestAnimationFrame(overflow);if(typeof ResizeObserver==='function'){const observer=new ResizeObserver(()=>{if(!group.isConnected)observer.disconnect();else overflow()});observer.observe(optionsRail)}
   optionsRail.addEventListener('keydown',e=>{const i=items.indexOf(e.target);if(i<0||!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','Home','End'].includes(e.key))return;e.preventDefault();const rtl=getComputedStyle(group).direction==='rtl';const step=e.key==='ArrowRight'?(rtl?-1:1):e.key==='ArrowLeft'?(rtl?1:-1):e.key==='ArrowDown'?1:-1;const next=e.key==='Home'?0:e.key==='End'?items.length-1:(i+step+items.length)%items.length;choose(options[next][0]);requestAnimationFrame(()=>document.querySelector('#'+id+' [role=radio][aria-checked=true]')?.focus())});
   optionsRail.addEventListener('wheel',e=>{if(e.shiftKey&&e.deltaY){e.preventDefault();scroll(e.deltaY)}},{passive:false});
   requestAnimationFrame(()=>{const active=items.find(b=>b.dataset.value===value);if(active&&active.offsetLeft+active.offsetWidth>optionsRail.clientWidth)optionsRail.scrollLeft=active.offsetLeft});
   return group;
  }
  const contentsHost=node('div'),qualityHost=node('div'),formatHost=node('div');
  const currentChoices=()=>formats.filter(f=>f.mode===selectedMode);
  const qualityKey=f=>f.mode==='audio-only'?(f.audioBitrateKbps?String(f.audioBitrateKbps)+' kbps':f.bitrateKbps?String(f.bitrateKbps)+' kbps':'Source quality'):(f.height?f.height+'p'+(f.fps>30?' · '+f.fps+' fps':''):'Source quality');
  let chosenQuality='';
  const refreshRails=()=>{
   const options=currentChoices(),f=options.find(x=>x.id===selectedFormat);if(!f)return;
   const recs=(result.recommendations||[]).filter(r=>r.mode===selectedMode&&options.some(x=>x.id===r.formatId));
   const qualityOptions=[...new Map(options.map(x=>[qualityKey(x),qualityKey(x)])).entries()];const original=recs.find(r=>r.kind==='original');const best=recs.find(r=>r.kind==='best-quality');if(original)qualityOptions.unshift(['original','Original']);if(best)qualityOptions.unshift(['best','Best available']);
   if(!chosenQuality|| !qualityOptions.some(([key])=>key===chosenQuality))chosenQuality=qualityKey(f);
   const subset=chosenQuality==='original'?[options.find(x=>x.id===original?.formatId)].filter(Boolean):chosenQuality==='best'?[options.find(x=>x.id===best?.formatId)].filter(Boolean):options.filter(x=>qualityKey(x)===chosenQuality);
   const extensions=[...new Set(subset.map(x=>String(x.extension||'').toUpperCase()))];const formatOptions=extensions.map(ext=>[ext,ext||'Original stream']);
   contentsHost.replaceChildren(choiceRail('next-media-contents-choices','Media type',modes.map(m=>[m,friendlyModes[m]||m]),selectedMode,v=>{previousByMode.set(selectedMode,selectedFormat);selectedMode=v;mode.value=v;chosenQuality='';pick()}));
   qualityHost.replaceChildren(choiceRail('next-media-quality-choices','Quality',qualityOptions,chosenQuality,v=>{chosenQuality=v;const candidate=v==='original'?options.find(x=>x.id===original?.formatId):v==='best'?options.find(x=>x.id===best?.formatId):options.filter(x=>qualityKey(x)===v).find(x=>x.extension===f.extension)||options.find(x=>qualityKey(x)===v);if(!candidate)return;selectedFormat=candidate.id;fmt.value=candidate.id;updateSize();refreshRails()}));
   formatHost.replaceChildren(choiceRail('next-media-container-choices','Format',formatOptions,String(f.extension||'').toUpperCase(),v=>{const candidate=subset.find(x=>String(x.extension||'').toUpperCase()===v);if(!candidate)return;selectedFormat=candidate.id;fmt.value=candidate.id;updateSize();refreshRails()}));
  };
  function pick(){const options=currentChoices();fmt.replaceChildren(...options.map(f=>new Option((f.recommended?'Recommended · ':'')+(f.label||[f.height?f.height+'p':'',f.extension].filter(Boolean).join(' ')),f.id)));const recs=(result.recommendations||[]).filter(r=>r.mode===selectedMode&&options.some(f=>f.id===r.formatId));preferenceField.hidden=recs.length<2;recommendation.replaceChildren(new Option('Manual format',''),...recs.map(r=>new Option(({recommended:'Recommended compatible',compatible:'Compatible original',original:'Original stream','best-quality':'Best available'}[r.kind]||r.kind),r.formatId)));const recommended=recs.find(r=>r.kind==='recommended');const remembered=previousByMode.get(selectedMode);if(remembered&&options.some(f=>f.id===remembered))fmt.value=remembered;else if(recommended){fmt.value=recommended.formatId;recommendation.value=recommended.formatId}selectedFormat=fmt.value;updateSize();refreshRails()}
  let namingSequence=0;
  function updateName(){const token=savedToken,current=++namingSequence;if(typeof api?.PreviewMediaFilename!=='function'){filenamePreview.textContent='Filename is determined from the source.';exactFilename='';nameValid=true;syncDestination();return}nameValid=false;exactFilename='';syncDestination();Promise.resolve(call('PreviewMediaFilename',token,selectedFormat,nameTemplate.value.trim())).then(name=>{if(current===namingSequence&&token===savedToken){filenamePreview.textContent=name;filenamePreview.setAttribute('data-no-translate','');exactFilename=name;nameValid=true;syncDestination()}}).catch(e=>{if(current===namingSequence&&token===savedToken){filenamePreview.textContent=error(e);exactFilename='';nameValid=false;syncDestination()}})}
  function updateSize(){updateTiming();document.querySelector('#next-media-duplicate')?.remove();const f=formats.find(x=>x.id===selectedFormat);size.textContent=f?.sizeBytes?((f.sizeEstimated?'Approx. ':'Reported size: ')+formatSize(f.sizeBytes)):'Size unknown';formatDetails.textContent=[f?.height?f.height+'p':'',f?.fps?f.fps+' fps':'',f?.extension?.toUpperCase(),f?.videoCodec,f?.audioCodec,f?.audioLanguage,f?.audioBitrateKbps?f.audioBitrateKbps+' kbps':f?.bitrateKbps?f.bitrateKbps+' kbps':''].filter(Boolean).join(' · ');dl.disabled=!selectedFormat||typeof api?.PreviewMediaFilename==='function';updateName();if(savedToken&&selectedFormat)void window.ywdMediaProcessingDraft?.(savedToken,selectedFormat,Boolean(/^data:image\/(?:png|jpeg);base64,/.test(result.thumbnail||'')))}
  mode.addEventListener('change',()=>{previousByMode.set(selectedMode,selectedFormat);selectedMode=mode.value;chosenQuality='';pick()});fmt.addEventListener('change',()=>{selectedFormat=fmt.value;recommendation.value='';chosenQuality='';updateSize();refreshRails()});recommendation.addEventListener('change',()=>{if(recommendation.value){fmt.value=recommendation.value;selectedFormat=fmt.value;chosenQuality='';updateSize();refreshRails()}});
  const grid=node('div');grid.className='next-media-choice-grid';const preferenceField=label('Format preference',recommendation);mode.hidden=true;grid.append(label('Contents',contentsHost),label('Quality',qualityHost),label('Format',formatHost),mode);const pathRow=node('div');pathRow.className='next-path';pathRow.append(label('Save to',folder),browse);folder.addEventListener('input',syncDestination);
  const advanced=node('details');advanced.className='next-tools';advanced.append(node('summary','','More options'),preferenceField,label('Exact stream',fmt),label('Naming template (optional)',nameTemplate),label('Priority',priority));filenamePreview.classList.add('next-media-output-name');
  if(organization){const disclosure=node('details');disclosure.className='next-tools';disclosure.append(node('summary','','Folder organization'),organization.row);pathRow.ywdDisclosure=disclosure}
  if(result.subtitleLanguages?.length){advanced.append(text('', 'Source subtitle metadata: '+result.subtitleLanguages.map(x=>[x.language||x.code,x.automatic?'automatic':'provided'].filter(Boolean).join(' · ')).join(', ')+'. Subtitle download and embedding are unavailable in this candidate.'))}
  if(result.chapters?.length){advanced.append(text('',result.chapters.length+' source chapters identified. Chapter-range export is unavailable.'))}nameTemplate.addEventListener('input',()=>{document.querySelector('#next-media-duplicate')?.remove();dl.disabled=true;updateName()});const footer=node('div');footer.className='next-media-confirm';const timing=node('details');timing.className='next-media-timing';const trigger=node('summary','','▾');trigger.setAttribute('aria-label','Download timing');const timingOptions=node('div');timingOptions.className='next-media-timing-menu';const nowOption=button('','Download now',()=>{timingMode='now';updateTiming();timing.open=false;dl.focus()}),holdOption=button('','Add to list',()=>{if(canHold()){timingMode='list';updateTiming();timing.open=false;dl.focus()}}),queueOption=button('','Add to queue',()=>{});queueOption.disabled=true;queueOption.title='Delayed media queue requires a verified durable source plan.';timingOptions.append(nowOption,holdOption,queueOption);timing.append(trigger,timingOptions);function updateTiming(){const holdAvailable=canHold();holdOption.disabled=!holdAvailable;holdOption.title=holdAvailable?'Save for manual start':'Unavailable: this source cannot be safely resolved again at start.';if(!holdAvailable&&timingMode==='list'){timingMode='now';status.textContent='This format cannot be safely started later. Review Download now.'}dl.textContent=timingMode==='list'?'Add to list':'Download now';}const split=node('div');split.className='next-media-split';split.append(dl,timing);footer.append(size,button('next-media-review-close','Cancel',()=>inlineReview?finishInline(false):switchView('all')),split);output.append(grid,formatDetails,pathRow,filenamePreview);if(pathRow.ywdDisclosure)output.append(pathRow.ywdDisclosure);output.append(advanced,footer);pick();
  presetApply=async p=>{
   if(!p||!savedToken)return;const token=savedToken;
   try{const id=await call('MatchMediaPreset',token,p);if(token!==savedToken)return;
    const candidate=formats.find(f=>f.id===id);if(!candidate)throw Error('Preset does not match an available stream.');
    selectedMode=candidate.mode;mode.value=selectedMode;pick();fmt.value=id;selectedFormat=id;chosenQuality='';refreshRails();
    nameTemplate.value=p.namingTemplate||'';if(p.directory&&!inlineReview?.directory)folder.value=p.directory;updateSize();status.textContent='Preset '+p.name+' applied to an available source format. Review and confirm.'
   }catch(e){if(token===savedToken)status.textContent=error(e)+'. Review the current options.'}
  };
  if(preferredPreset)presetApply(preferredPreset);
  if(api?.PreviewMediaRules&&api?.ListMediaPresets){
   const rulesPreview=text('next-media-rule-preview','');const reviewRules=button('next-media-review-rules','Preview smart rules',async()=>{
    try{const decision=await call('PreviewMediaRules',savedToken);rulesPreview.textContent=(decision.matchedRuleNames||[]).join(', ')||'No matching rules';
     if(decision.queueId)rulesPreview.textContent+=' · Delayed media queues are unavailable for expiring direct links.';
     if(decision.destination&&!folder.value.trim())folder.placeholder=decision.destination;
     if(decision.priority)rulesPreview.textContent+=' · Suggested priority: '+decision.priority;
     if(decision.destination||decision.priority)rulesPreview.append(document.createElement('br'),button('','Apply suggested folder and priority',()=>{if(decision.destination){folder.value=decision.destination;syncDestination()}if(decision.priority)priority.value=decision.priority}));
     if(decision.presetId){const data=await call('ListMediaPresets');const chosen=data.presets?.find(p=>p.id===decision.presetId);if(chosen){rulesPreview.append(document.createElement('br'),button('','Apply compatible preset from rule',async()=>{await presetApply(chosen);if(decision.priority)priority.value=decision.priority}))}}
    }catch(e){rulesPreview.textContent=error(e)}
   });advanced.append(reviewRules,rulesPreview)
  }

 }
 async function openDirect(raw){
  switchView('all',()=>{void window.openPastedDownloads?.(false).then(()=>{const field=$('add-url');field.value=raw;field.dispatchEvent(new Event('input',{bubbles:true}));field.focus()})})
 }
 urlInput.addEventListener('input',()=>{playlistReview=[];stop('Ready to inspect this link.')});
 urlInput.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();void inspect()}});
 function restoreInline(){
  if(!inlineReview)return;const previous=inlineReview;inlineReview=null;
  stop();previous.dialog.classList.remove('next-inline-media');previous.form.classList.remove('next-inline-media-form');
  previous.region.remove();media.prepend(sourceRow,status,output);
  previous.heading.textContent=previous.headingText;previous.description.textContent=previous.descriptionText;
  if(previous.dialog.open)requestAnimationFrame(()=>document.querySelector('#add-url')?.focus());
 }
 function finishInline(returnToLinks=false,acceptedID=''){
  const dialog=inlineReview?.dialog,context=inlineReview?.context;if(!dialog)return;restoreInline();
  if(acceptedID&&context?.onAccepted){context.onAccepted(acceptedID);return}
  if(!returnToLinks&&dialog.open)dialog.close();
 }
 window.ywdFinishInlineMedia=finishInline;
 window.ywdResetClosedInlineMedia=()=>Boolean(inlineReview&&!inlineReview.dialog.open&&(restoreInline(),true));
 $('add-dialog')?.addEventListener('close',window.ywdResetClosedInlineMedia);
 async function route(raw,valid,context={}){
  if(typeof api?.ClassifyLink!=='function')return false;
  try{const classified=await call('ClassifyLink',raw);if(!valid()||!isMedia(classified))return false;
   const dialog=$('add-dialog'),form=$('add-form');if(!dialog?.open||!form)return false;
   if(inlineReview&&urlInput.value===raw)return true;
   if(inlineReview)restoreInline();
   const heading=$('dialog-heading'),description=$('paste-heading-description');
   const region=node('section','next-inline-media-region');region.setAttribute('aria-label','Media configuration');
   const back=button('next-inline-media-back','Edit link',()=>finishInline(true));
   region.append(back,sourceRow,status,output);form.append(region);
   inlineReview={dialog,form,region,heading,description,headingText:heading.textContent,descriptionText:description.textContent,directory:$('add-directory')?.value.trim(),context};
   dialog.classList.add('next-inline-media');form.classList.add('next-inline-media-form');
   heading.textContent='Review media';description.textContent='Choose an available format and destination.';
   urlInput.value=raw;back.focus();void inspect();return true
  }catch(_){return false}
 }
 window.ywdApplyMediaPreset=p=>{preferredPreset=p;if(presetApply)presetApply(p)};
 window.ywdNextInspectAdd=route;window.ywdOpenMediaReview=()=>window.openPastedDownloads?.(false);
 document.querySelector('#add-form')?.addEventListener('submit',e=>{if(inlineReview){e.preventDefault();e.stopImmediatePropagation()}},true);
 // A browser drag of an actual URL enters exactly the existing Add URL review.
 // Do not steal queue reordering, text editing, local files or ordinary navigation.
 document.addEventListener('dragover',e=>{
  if(e.dataTransfer?.types?.includes('text/uri-list')&&!document.querySelector('dialog[open]:not(.v2-queues-page)')&&!e.target.closest?.('input,textarea,[contenteditable]')){e.preventDefault();e.dataTransfer.dropEffect='copy'}
 });
 document.addEventListener('drop',e=>{
  if(!e.dataTransfer?.types?.includes('text/uri-list')||document.querySelector('dialog[open]:not(.v2-queues-page)')||e.target.closest?.('input,textarea,[contenteditable]'))return;
  e.preventDefault();const links=e.dataTransfer.getData('text/uri-list').split(/\r?\n/).map(x=>x.trim()).filter(x=>x&&!x.startsWith('#')).slice(0,200).filter(raw=>{try{const u=new URL(raw);return ['http:','https:'].includes(u.protocol)&&!u.username&&!u.password}catch{return false}});
  if(links.length)switchView('all',()=>{void window.openPastedDownloads?.(false).then(()=>{const field=$('add-url');field.value=links.join('\n');field.dispatchEvent(new Event('input',{bubbles:true}));field.focus()})})
 });

 window.ywdNextCheckBatch=async(links,valid)=>{
  if(typeof api?.ClassifyLinks!=='function')return {handled:false};
  const found=await call('ClassifyLinks',links);
  if(!valid())return {handled:true};
  const known=found.filter(isMedia);
  if(!known.length)return {handled:false};
  if(links.length===1)return {handled:await route(links[0],valid)};
  if(known.length===links.length&&api?.StartMediaBatch&&window.ywdMediaBatchOpen){return {handled:Boolean(window.ywdMediaBatchOpen(links,'',{directory:$('add-directory')?.value.trim()}))}}
  return {handled:Boolean(window.ywdMixedBatchOpen?.(links,{directory:$('add-directory')?.value.trim()})),message:undefined};
 };
 async function loadCollections(){
  try{const manual=await call('ListCollections')||[];let virtual=[],tags=[],categories=[];if(api?.ListVirtualCollections)virtual=await call('ListVirtualCollections')||[];if(api?.ListDownloadTags)tags=(await call('ListDownloadTags')||[]).map(t=>({...t,id:'tag:'+t.name,kind:'tag'}));if(api?.ListDownloadCategories)categories=(await call('ListDownloadCategories')||[]).map(t=>({...t,id:'category:'+t.name,kind:'category'}));collections=[...manual,...virtual,...tags,...categories];paintCollections()}
  catch(e){collectionInfo.textContent=error(e)}
 }
 // The list updates in-place by collection identity. An open management menu
 // cannot disappear because a catalogue refresh replaced its trigger.
 const collectionCards=new Map();let activeCollectionMenu=null;
 function collectionKindIcon(c){if(c.kind==='smart')return 'list-filter';if(c.kind==='tag')return 'link';if(c.kind==='category')return 'layers';if(c.kind==='virtual')return /recent|week|today|date|complete/i.test(c.name+' '+c.id)?'clock':/large|size/i.test(c.name+' '+c.id)?'archive':'download-library';return 'folder'}
 function closeCollectionMenu(restore=false){
  if(!activeCollectionMenu)return;const {entry,menu}=activeCollectionMenu;activeCollectionMenu=null;menu.remove();
  entry.trigger?.setAttribute('aria-expanded','false');
  if(restore&&entry.trigger?.isConnected&&!panel.hidden)entry.trigger.focus({preventScroll:true});
 }
 function positionCollectionMenu(){
  if(!activeCollectionMenu)return;const {entry,menu}=activeCollectionMenu,t=entry.trigger.getBoundingClientRect(),p=panel.getBoundingClientRect();
  if(panel.hidden||t.bottom<p.top||t.top>p.bottom){closeCollectionMenu();return}
  const rtl=getComputedStyle(entry.trigger).direction==='rtl',width=menu.offsetWidth,height=menu.offsetHeight;
  const left=rtl?t.left:t.right-width,above=t.top-height-4,below=t.bottom+4;
  menu.style.left=Math.max(8,Math.min(innerWidth-width-8,left))+'px';menu.style.top=Math.max(8,below+height<=innerHeight-8?below:above>=8?above:innerHeight-height-8)+'px';
 }
 function showCollectionMenu(entry){
  if(activeCollectionMenu?.entry===entry){closeCollectionMenu(true);return}closeCollectionMenu();
  const menu=node('div','next-active-collection-menu');menu.className='next-collection-menu-actions';menu.setAttribute('role','group');menu.setAttribute('aria-label','Collection actions: '+entry.collection.name);
  const action=(copy,fn)=>{const b=button('',copy,()=>{closeCollectionMenu(true);fn(entry.collection)});b.setAttribute('aria-label',copy+' collection: '+entry.collection.name);menu.append(b);return b};
  action('Edit',editCollection);action('Delete',deleteCollection);
  if(entry.collection.kind==='manual'){
   const add=button('','Add selected downloads',async()=>{const c=entry.collection,ids=[...selectedIds];if(!ids.length)return;closeCollectionMenu(true);try{await call('SetCollectionItems',c.id,ids,true);await loadCollections();report('Selected downloads added to collection.')}catch(e){collectionInfo.textContent=error(e)}});
   add.disabled=!selectedIds.size;add.title=add.disabled?'Select downloads in the library first.':'Add selected downloads to this collection';if(add.disabled)menu.append(text('','Select downloads in the library first.'));menu.append(add);
  }
  // Body overlay escapes both the grid and the scrolling workspace; the native
  // accessible controls retain their names and never sit below a clipped edge.
  document.body.append(menu);activeCollectionMenu={entry,menu};entry.trigger.setAttribute('aria-expanded','true');positionCollectionMenu();menu.querySelector('button').focus({preventScroll:true});
 }
 document.addEventListener('pointerdown',e=>{if(activeCollectionMenu&&!activeCollectionMenu.menu.contains(e.target)&&!activeCollectionMenu.entry.trigger.contains(e.target))closeCollectionMenu()},true);
 document.addEventListener('keydown',e=>{if(!activeCollectionMenu)return;if(e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();closeCollectionMenu(true);return}if(e.key==='Tab'&&!activeCollectionMenu.menu.contains(document.activeElement))closeCollectionMenu();else if(['ArrowDown','ArrowUp','Home','End'].includes(e.key)&&activeCollectionMenu.menu.contains(document.activeElement)){const buttons=[...activeCollectionMenu.menu.querySelectorAll('button:not(:disabled)')];const i=buttons.indexOf(document.activeElement);e.preventDefault();buttons[e.key==='Home'?0:e.key==='End'?buttons.length-1:(i+(e.key==='ArrowDown'?1:-1)+buttons.length)%buttons.length]?.focus()}},true);
 document.addEventListener('focusin',e=>{if(activeCollectionMenu&&!activeCollectionMenu.menu.contains(e.target)&&e.target!==activeCollectionMenu.entry.trigger)closeCollectionMenu()},true);
 panel.addEventListener('scroll',positionCollectionMenu,{passive:true});window.addEventListener('resize',positionCollectionMenu);
 function paintCollections(){
  const retained=new Set(collections.map(c=>c.id));
  for(const [id,entry] of collectionCards){if(retained.has(id))continue;if(activeCollectionMenu?.entry===entry)closeCollectionMenu();entry.article.remove();collectionCards.delete(id)}
  const empty=list.querySelector('.next-collection-empty');if(empty)empty.remove();
  if(!collections.length){const p=text('', 'No collections yet. Create one to organize your downloads.');p.classList.add('next-collection-empty');list.append(p);return}
  for(let i=0;i<collections.length;i++){
   const c=collections[i];let entry=collectionCards.get(c.id);
   if(!entry){
    const article=node('article');article.className='next-collection-card';
    entry={article,collection:c};const show=button('', 'View downloads',()=>openCollection(entry.collection));show.classList.add('next-collection-open');
    const title=node('h2');title.setAttribute('data-no-translate','');const count=text('','');count.dataset.collectionCount=c.id;
    const labelBlock=node('div');labelBlock.className='next-collection-label';labelBlock.append(title,count);show.replaceChildren(icon(collectionKindIcon(c)),labelBlock);article.append(show);
    entry.show=show;entry.title=title;entry.count=count;
    if(c.kind==='manual'||c.kind==='smart'){
     const trigger=button('','',()=>showCollectionMenu(entry));trigger.className='next-collection-menu';trigger.append(icon('more'));trigger.setAttribute('aria-expanded','false');trigger.setAttribute('aria-controls','next-active-collection-menu');article.append(trigger);entry.trigger=trigger;
    }
    collectionCards.set(c.id,entry)
   }
   entry.collection=c;entry.show.setAttribute('aria-label','View downloads: '+c.name);entry.show.title=c.name;entry.title.textContent=c.name;
   if(entry.trigger){entry.trigger.setAttribute('aria-label','Manage collection: '+c.name);entry.trigger.title='Manage '+c.name}
   if(c.explanation){if(!entry.explanation){entry.explanation=text('','');entry.explanation.classList.add('next-collection-explanation');entry.show.querySelector('.next-collection-label').append(entry.explanation)}entry.explanation.textContent=c.explanation}else if(entry.explanation){entry.explanation.remove();delete entry.explanation}
   // Do not reparent unchanged cards (which would disturb keyboard focus).
   if(list.children[i]!==entry.article)list.insertBefore(entry.article,list.children[i]||null);
  }
  positionCollectionMenu();refreshCollectionCounts();
 }
 const collectionMembership=new WeakMap();
 function matchesCollection(c,item){if(c.kind!=='smart'){let ids=collectionMembership.get(c);if(!ids){ids=new Set(c.jobIds);collectionMembership.set(c,ids)}return ids.has(item.id)};const r=c.rule||{},statuses=r.statuses||[],types=r.fileTypes||[],needle=(r.query||'').toLowerCase();return (!statuses.length||statuses.includes(item.status)||(statuses.includes('waiting')&&(item.queueHeld||item.status==='queued'||item.status==='paused')))&&(!types.length||types.includes(fileType(item.fileName)))&&(!needle||[item.fileName,item.title,item.url].join(' ').toLowerCase().includes(needle))}
 function refreshCollectionCounts(){if(lastScope!=='collections')return;for(const c of collections){const target=[...list.querySelectorAll('[data-collection-count]')].find(el=>el.dataset.collectionCount===c.id);if(target){const n=logicalDownloads().filter(item=>matchesCollection(c,item)).length;const value=({smart:'Smart collection',manual:'Manual collection',virtual:'Built-in view',tag:'Tag',category:'Category'}[c.kind]||c.kind)+' · '+(historyTotalsUnknown()?'…':n)+(n===1?' file':' files');if(target.textContent!==value)target.textContent=value}}}
 window.ywdNextRefreshCollections=refreshCollectionCounts;
 let collectionScope=null;
 const scopeTag=node('div','next-collection-scope');scopeTag.className='next-collection-scope';scopeTag.hidden=true;
 const scopeName=node('span');scopeName.dataset.noTranslate='';scopeTag.append(scopeName,button('next-collection-clear','Show all downloads',()=>{window.ywdNextClearCollection();switchView('all')}));
 $('downloads-screen').prepend(scopeTag);
 function syncCollectionView(visible=visibleDownloads()){
  const inCollection=Boolean(collectionScope&&view==='all');scopeTag.hidden=!inCollection;
  const heading=document.querySelector('.v2-download-heading');if(isV2()&&heading&&scopeTag.parentElement!==heading.parentElement)heading.after(scopeTag);
  if(inCollection){
   const label='Collection: '+collectionScope.name+' · '+(historyTotalsUnknown()?'…':new Intl.NumberFormat(document.documentElement.lang).format(visible.length))+(visible.length===1?' file':' files');
   if(scopeName.textContent!==label)scopeName.textContent=label;
   const title=$('page-title');if(title.textContent!==collectionScope.name)title.textContent=collectionScope.name;
   title.dataset.noTranslate='';title.title=collectionScope.name;
  }else if(view==='all'){
   const title=$('page-title');delete title.dataset.noTranslate;title.removeAttribute('title');
  }
  for(const name of ['all','collections']){
   const nav=document.querySelector('.nav-btn[data-view="'+name+'"]');if(!nav)continue;
   const current=inCollection?name==='collections':view===name;nav.classList.toggle('selected',current);if(current)nav.setAttribute('aria-current','page');else nav.removeAttribute('aria-current');
  }
 }
 window.ywdNextSyncCollectionView=syncCollectionView;
 function openCollection(c){collectionScope=c;scopeTag.hidden=false;selectOnly(null);switchView('all')}
 window.ywdNextCollectionMatches=item=>!collectionScope||matchesCollection(collectionScope,item);
 window.ywdNextCollectionName=()=>collectionScope?.name||'';
 window.ywdNextCollectionKind=()=>collectionScope?.kind||'';
 window.ywdNextRemoveCollectionItems=async jobs=>{if(!collectionScope||collectionScope.kind!=='manual')return;try{await call('SetCollectionItems',collectionScope.id,jobs.map(j=>j.id),false);const updated=(await call('ListCollections')).find(c=>c.id===collectionScope.id);if(updated)collectionScope=updated;selectOnly(null);renderList()}catch(e){report(error(e))}};
 window.ywdNextManualCollection=()=>collectionScope?.kind==='manual';
 window.ywdNextClearCollection=()=>{if(collectionScope){collectionScope=null;scopeTag.hidden=true;const title=$('page-title');delete title.dataset.noTranslate;title.removeAttribute('title');selectOnly(null)}};
 window.ywdNextPriority=jobs=>{
  const d=node('dialog');d.className='next-dialog';const choice=select('',[['high','High'],['normal','Normal'],['low','Low']]);choice.value=jobs.length===1?(jobs[0].priority||'normal'):'normal';
  const status=text('','Applies to eligible waiting jobs and future attempts. Active downloads are not interrupted.');
  const row=node('div');row.className='next-actions';row.append(button('','Cancel',()=>d.close()),button('','Apply priority',async()=>{try{await call('SetDownloadPriority',jobs.map(j=>j.id),choice.value);d.close();report('Download priority saved.')}catch(e){status.textContent=error(e)}},true));
  if(jobs.length===1&&typeof api?.StartDownloadFirst==='function'&&!jobs[0].queueHeld&&['queued','paused','error'].includes(jobs[0].status)){
   const job=jobs[0],scheduled=job.scheduledAt&&new Date(job.scheduledAt)>new Date();const override=node('input');override.type='checkbox';const confirmRow=node('label');confirmRow.className='next-confirm-row';confirmRow.append(override,node('span','','Start before the saved schedule'));const first=button('','Download first',async()=>{if(scheduled&&!override.checked)return;try{await call('StartDownloadFirst',job.id,Boolean(scheduled&&override.checked));d.close();report('Download first requested; active transfers are not interrupted.')}catch(e){status.textContent=error(e)}});if(scheduled){first.disabled=true;override.addEventListener('change',()=>first.disabled=!override.checked);row.append(confirmRow)}row.append(first);
  }
  d.append(node('h2','','Download priority'),label('Priority',choice),status,row);
  if(typeof api?.SetDownloadSpeedLimit==='function'){const limit=node('input');limit.type='number';limit.min=0;limit.max=1048576;limit.value=jobs.length===1?(jobs[0].speedLimitKiB||0):0;const controls=node('div');controls.className='next-actions';
   controls.append(button('','Apply per-file limit',async()=>{const v=Number(limit.value);if(!Number.isInteger(v)||v<0||v>1048576||(v>0&&v<64)){status.textContent='Use 0 (inherit) or 64–1048576 KiB/s.';return}try{await call('SetDownloadSpeedLimit',jobs.map(j=>j.id),v);status.textContent='Per-file limit saved for future transfer attempts.'}catch(e){status.textContent=error(e)}}));
   d.append(node('h2','','Per-file speed ceiling'),label('KiB/s (0 = inherit configured ceiling)',limit),controls)
  }document.body.append(d);d.addEventListener('close',()=>d.remove());d.showModal()
 };
 window.ywdNextEditTags=jobs=>{
  const d=node('dialog');d.className='next-dialog';const tags=node('input');tags.placeholder='Games, Work';const status=text('','Tags are labels only. Files and queues stay unchanged.');
  const row=node('div');row.className='next-actions';row.append(button('','Cancel',()=>d.close()),button('','Add tags',async()=>{try{await call('SetDownloadTags',jobs.map(j=>j.id),tags.value.split(',').map(x=>x.trim()).filter(Boolean),true);d.close();report('Tags saved.')}catch(e){status.textContent=error(e)}},true));
  d.append(node('h2','','Download tags'),label('Tags (comma separated)',tags),status,row);document.body.append(d);d.addEventListener('close',()=>d.remove());d.showModal()
 };
 window.ywdNextAssignCollection=async jobs=>{
  await loadCollections();const manuals=collections.filter(c=>c.kind==='manual');
  const d=node('dialog');d.className='next-dialog';const choice=select('',manuals.map(c=>[c.id,c.name]));
  const status=text('',manuals.length?'Selected downloads stay in their original locations.':'Create a manual collection first.');
  const row=node('div');row.className='next-actions';row.append(button('','Cancel',()=>d.close()));
  if(manuals.length)row.append(button('','Add to collection',async()=>{try{await call('SetCollectionItems',choice.value,jobs.map(j=>j.id),true);d.close();await loadCollections();report('Added to collection.')}catch(e){status.textContent=error(e)}},true));
  d.append(node('h2','','Add to collection'),label('Collection',choice),status,row);document.body.append(d);d.addEventListener('close',()=>d.remove());d.showModal()
 };
 function editCollection(existing){
  const dialog=node('dialog');dialog.className='next-dialog';const form=node('form');form.method='dialog';
  const name=node('input');name.required=true;name.maxLength=80;name.value=existing?.name||'';
  const type=select('',[['manual','Manual collection'],['smart','Smart collection']]);type.value=existing?.kind||'manual';type.disabled=Boolean(existing);
  const rule=select('',[['','Any status'],['downloading','Downloading'],['completed','Completed'],['error','Failed'],['waiting','Waiting or paused']]);rule.value=existing?.rule?.statuses?.[0]||'';
  const file=select('',[['','All types'],['archives','Archives'],['documents','Documents'],['images','Images'],['music','Music'],['programs','Programs'],['video','Video'],['other','Other']]);file.value=existing?.rule?.fileTypes?.[0]||'';
  const fileField=label('File type',file);
  const q=node('input');q.value=existing?.rule?.query||'';const queryField=label('Filename or URL contains',q);const statusField=label('Status',rule);
  const sync=()=>{statusField.hidden=queryField.hidden=fileField.hidden=type.value!=='smart'};type.addEventListener('change',sync);sync();
  const msg=text('','');msg.setAttribute('role','status');const save=button('','Save collection',async()=>{
   if(!form.reportValidity()||save.disabled)return;
   save.disabled=true;
   try{await call('SaveCollection',{id:existing?.id||'',name:name.value,kind:type.value,rule:{statuses:type.value==='smart'&&rule.value?[rule.value]:[],fileTypes:type.value==='smart'&&file.value?[file.value]:[],query:type.value==='smart'?q.value:''}});dialog.close();await loadCollections()}
   catch(e){msg.textContent=error(e);save.disabled=false}
  },true);
  const row=node('div');row.className='next-actions';row.append(button('','Cancel',()=>dialog.close()),save);
  form.append(node('h2','',existing?'Edit collection':'New collection'),label('Name',name),label('Type',type),statusField,fileField,queryField,msg,row);
  dialog.append(form);document.body.append(dialog);dialog.addEventListener('close',()=>dialog.remove());dialog.showModal();name.focus()
 }
 function deleteCollection(c){
  const origin=collectionCards.get(c.id)?.trigger;
  const d=node('dialog');d.className='next-dialog';const title=node('h2','next-delete-collection-title','Delete collection?');const name=text('',c.name);name.dataset.noTranslate='';d.setAttribute('aria-labelledby',title.id);d.append(title,name,text('','Downloaded files and download history are kept.'));
  const msg=text('','');msg.setAttribute('role','status');
  const row=node('div');row.className='next-actions';let deleted=false;
  const remove=button('','Delete collection',async()=>{if(remove.disabled)return;remove.disabled=true;cancel.disabled=true;try{await call('DeleteCollection',c.id);deleted=true;d.close();if(collectionScope?.id===c.id){window.ywdNextClearCollection();switchView('all')}await loadCollections();create.focus({preventScroll:true})}catch(e){msg.textContent=error(e);remove.disabled=false;cancel.disabled=false}});
  const cancel=button('','Cancel',()=>d.close());row.append(cancel,remove);d.append(msg,row);document.body.append(d);d.addEventListener('close',()=>{d.remove();if(!deleted&&origin?.isConnected)origin.focus({preventScroll:true})});d.showModal();cancel.focus()
 }
 const modeChoices=[['balanced','Balanced'],['maximum','Maximum'],['background','Background'],['custom','Custom']];
 const mode=select('next-traffic-mode',modeChoices);mode.title='Traffic mode for future transfers';mode.setAttribute('aria-label','Traffic mode');mode.hidden=true;
 async function loadTraffic(){try{traffic=await call('TrafficState');mode.value=traffic.mode==='boost'?'maximum':traffic.mode;mode.hidden=false;mode.title='Future transfers · '+traffic.effectiveConcurrency+' concurrent files';renderTrafficProfiles()}catch(_){}}
 const profileRegion=node('div','next-traffic-profiles');profileRegion.className='next-traffic-profiles';
 function renderTrafficProfiles(){if(!traffic?.profiles)return;const wrap=document.querySelector(isV2()?'[data-setting-group="proxy"]':'[data-setting-group="connection"]');if(!wrap)return;if(profileRegion.parentElement!==wrap)wrap.append(profileRegion);if(profileRegion.childElementCount){window.ywdRenderTimedTraffic?.(profileRegion,traffic);return;}
  profileRegion.append(node('h2','','Bandwidth and traffic modes'),text('', 'Profiles apply to future transfers and never exceed your configured manual limits. Existing transfers are not interrupted.'),text('next-traffic-save-scope','Each Apply saves only its own traffic settings, not general preferences.'));
  const inputs={};for(const key of ['background','custom']){const group=node('fieldset');group.className='next-profile';group.append(node('legend','',key==='background'?'Background limits':'Custom limits'));const cfg=traffic.profiles[key];inputs[key]={};
   for(const [field,title,min,max] of [['concurrency','Concurrent files',1,8],['connections','Connections per file',1,64],['speedLimitKiB','Per-file ceiling (KiB/s; 0 = unlimited)',0,1048576]]){const input=node('input');input.type='number';input.min=min;input.max=max;input.step=1;input.required=true;input.value=cfg[field];if(field==='speedLimitKiB')input.addEventListener('input',()=>input.setCustomValidity(Number(input.value)>0&&Number(input.value)<64?'Use 0 or at least 64 KiB/s.':''));inputs[key][field]=input;group.append(label(title,input))}const adaptive=node('input');adaptive.type='checkbox';adaptive.checked=Boolean(cfg.adaptive);inputs[key].adaptive=adaptive;group.append(label('Use adaptive connections within cap',adaptive));profileRegion.append(group)}
  const msg=text('next-traffic-feedback','');msg.setAttribute('role','status');
  profileRegion.append(msg,button('next-traffic-apply','Apply traffic limits',async()=>{if(Object.values(inputs).some(fields=>Object.values(fields).some(i=>!i.reportValidity())))return;try{const profiles=Object.fromEntries(Object.entries(inputs).map(([k,fields])=>[k,Object.fromEntries(Object.entries(fields).map(([n,i])=>[n,i.type==='checkbox'?i.checked:Number(i.value)]))]));await call('SetTrafficProfiles',profiles);msg.textContent='Traffic limits saved.';await loadTraffic()}catch(e){msg.textContent=error(e)}},true));
  window.ywdRenderTimedTraffic?.(profileRegion,traffic);
 }
 mode.addEventListener('change',async()=>{if(mode.disabled)return;mode.disabled=true;const before=traffic?.mode||'balanced';try{await call('SetTrafficMode',mode.value);await loadTraffic();report('Traffic mode applies to future transfers. Active transfers are unchanged.')}catch(e){mode.value=before;report(error(e))}finally{mode.disabled=false}});
 function mountTraffic(){
  let parent=document.querySelector('.v2-global-status');
  const nativeFooter=document.querySelector('.bottom-row');
  if(!parent&&root.dataset.interfaceDesign!=='v2'&&nativeFooter){parent=nativeFooter;nativeFooter.classList.add('next-original-status');document.querySelector('.main').append(nativeFooter)}
  if(parent&&mode.parentElement!==parent){parent.append(mode);void loadTraffic()}
 }
 window.ywdNextCommands=()=>[...(isV2()?[]:[{label:'Review a media link',group:'Downloads',run:()=>window.ywdOpenMediaReview()},{label:'Open Collections',group:'Library',run:()=>switchView('collections')}]),{label:'Create collection',group:'Library',run:()=>switchView('collections',()=>editCollection())},...modeChoices.map(([v,t])=>({label:'Traffic: '+t,group:'Traffic mode',run:()=>{mode.value=v;mode.dispatchEvent(new Event('change'))}})),...collections.map(c=>({label:c.name,group:'Collection',userData:true,run:()=>openCollection(c)})),...(state.queues||[]).map(q=>({label:q.name,group:'Queue',userData:true,run:()=>{if(isV2()){window.ywdDesignV2QueueTarget=q.id;switchView('queues')}else switchView('queues',()=>window.ywdOriginalQueuePage?.open(q.id))}}))];
 window.ywdNextNavigate=next=>{
  const prior=lastScope;lastScope=next;
  if(prior==='media'&&next!=='media'&&!inlineReview)stop();
  if(next==='settings')void loadTraffic();
  if(next!=='collections')closeCollectionMenu();if(next!=='all')window.ywdNextClearCollection();window.ywdMediaJobsView?.(next);
  panel.hidden=!['media','collections'].includes(next);panel.classList.toggle('active-screen',!panel.hidden);
  media.hidden=next!=='media';cols.hidden=next!=='collections';
  if(next==='media'){heading.textContent='Media';desc.textContent='Inspect a supported link and choose the media you are authorized to download.'}
  if(next==='collections'){heading.textContent='Collections';desc.textContent='Organize your library with manual or smart collections.';void loadCollections()}
  // Media and Collections share a scroll viewport. The previous workspace's
  // offset must not conceal the next workspace's heading and primary field.
  // Reset only on actual view transitions, never on refresh within a view.
  if(prior!==next&&!panel.hidden)panel.scrollTop=0;
 };
 document.querySelectorAll('.nav-btn[data-view]').forEach(b=>b.addEventListener('click',()=>window.ywdNextClearCollection(),true));
 // The interface-ready event may fire before these scripts load, or
 // while the native bridge is still resolving the saved interface.
 // Both boot paths are needed, but one boot must not request the entire
 // collection catalogue twice. Explicit navigation/edit refreshes below
 // intentionally remain independent of this boot-only guard.
 let bootCollectionsRequested=false;
 function mountInitial(){mountTraffic();if(!bootCollectionsRequested){bootCollectionsRequested=true;void loadCollections()}}
 window.addEventListener('ywd:interface-ready',mountInitial,{once:true});
 Promise.resolve(window.ywdStartupReady).then(mountInitial).catch(()=>{});
 // Original uses its own compact native-style command list. The View menu also
 // exposes it explicitly; shortcut knowledge is not required.
 function openOriginalCommands(source=document.activeElement){
  if(root.dataset.interfaceDesign==='v2'||document.querySelector('dialog[open]'))return;
  const d=node('dialog','next-original-command-palette');d.className='next-dialog';d.setAttribute('aria-labelledby','next-original-command-title');
  const heading=node('h2','next-original-command-title','Commands');
  const search=node('input');search.placeholder='Search commands or paste link';search.setAttribute('aria-label','Search commands or paste link');search.setAttribute('role','combobox');search.setAttribute('aria-expanded','true');search.setAttribute('aria-controls','next-original-command-options');search.setAttribute('aria-autocomplete','list');
  const options=node('div','next-original-command-options');options.className='next-command-list';options.setAttribute('role','listbox');options.setAttribute('aria-label','Commands');
  let active=0,entries=[],opener=source;
  const highlight=()=>{const rows=[...options.children];rows.forEach((b,i)=>b.setAttribute('aria-selected',String(i===active)));if(rows[active]){search.setAttribute('aria-activedescendant',rows[active].id);rows[active].scrollIntoView({block:'nearest'})}else search.removeAttribute('aria-activedescendant')};
  const execute=entry=>{if(!entry)return;opener=null;d.close();entry.run()};
  const localized=s=>String(window.ywdNextLocaleCopy?.[root.lang]?.get(s)||window.ywdTranslate?.(s)||s||'');
  const draw=()=>{
   const value=search.value.trim(),needle=value.toLocaleLowerCase();options.replaceChildren();
   const searchAll={label:'Search downloads',group:'Library',run:()=>switchView('all',()=>{
    window.ywdNextClearCollection?.();const filter=$('file-type-filter');filter.value='all';syncCustomSelect(filter);const field=$('search');field.value=value;field.dispatchEvent(new Event('input',{bubbles:true}));field.focus()
   })};
   const available=[searchAll,...window.ywdNextCommands(),{label:'Mini Mode',group:'Tools',run:()=>window.ywdMiniOpen?.()},{label:'Open queues',group:'Queue',run:()=>switchView('queue-overview')},{label:'Create queue',group:'Queue',run:()=>switchView('queue-overview',()=>document.querySelector('#queue-overview-new')?.click())},{label:'Settings',group:'Tools',run:()=>switchView('settings')}];
   let href='';try{const u=new URL(value);if(['http:','https:'].includes(u.protocol)&&!u.username&&!u.password)href=u.href}catch{}
   if(href)available.unshift({label:'Open link',group:'Add URL',run:()=>openDirect(href)});
   entries=available.filter(a=>!needle||a===searchAll||a.label==='Open link'||[a.label,a.group,...(a.userData?[]:[localized(a.label)]),localized(a.group)].some(x=>String(x||'').toLocaleLowerCase().includes(needle)));
   if(needle){entries=entries.filter(a=>a!==searchAll);entries.push(searchAll)}
   entries.forEach((entry,index)=>{const b=node('div','next-command-'+index);b.className='next-command-option';b.setAttribute('role','option');
    const caption=node('span','',entry.label);if(entry.userData)caption.setAttribute('data-no-translate','');b.append(caption,node('small','',entry.group||''));
    b.addEventListener('pointerdown',e=>e.preventDefault());b.addEventListener('click',()=>execute(entry));options.append(b)
   });active=0;highlight()
  };
  search.addEventListener('input',draw);search.addEventListener('keydown',e=>{if(!entries.length)return;if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();active=(active+(e.key==='ArrowDown'?1:-1)+entries.length)%entries.length;highlight()}else if(e.key==='Enter'){e.preventDefault();execute(entries[active])}});
  d.append(heading,search,options,button('','Close',()=>d.close()));document.body.append(d);d.addEventListener('close',()=>{d.remove();if(opener?.isConnected)opener.focus({preventScroll:true})});d.showModal();draw();search.focus()
 }
 function mountOriginalCommands(){
  if(root.dataset.interfaceDesign==='v2'||document.getElementById('next-original-command-open'))return;
  const parent=document.querySelector('[data-command="search"]')?.parentElement;if(!parent)return;
  const entry=node('button','next-original-command-open');entry.type='button';entry.append(icon('search'),node('span','','Commands'),node('kbd','','Ctrl+K'));entry.addEventListener('click',()=>{const menu=entry.closest('details');if(menu)menu.open=false;openOriginalCommands(menu?.querySelector('summary')||entry)});parent.append(entry)
 }
 Promise.resolve(window.ywdStartupReady).then(mountOriginalCommands).catch(()=>{});
 document.addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'&&root.dataset.interfaceDesign!=='v2'){const shown=document.getElementById('next-original-command-palette');if(shown?.open){e.preventDefault();shown.close()}else if(!document.querySelector('dialog[open]')){e.preventDefault();openOriginalCommands()}}});
})();
