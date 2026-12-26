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
 const smartViews=node('section','next-smart-views');smartViews.className='next-smart-views';
 const smartHeading=node('h2','','Smart views');const builtins=node('div','next-built-in-views');builtins.className='next-built-in-views';
 smartViews.append(smartHeading,text('',document.documentElement.lang==='fa'?'نماها دانلودهای موجود را فیلتر می‌کنند. قوانین برای دانلودهای جدید هستند.':'Views filter existing downloads. Smart rules set options for new downloads.'),builtins);smartViews.hidden=true;
 const create=button('next-collection-create','New collection',()=>editCollection(),true);
 const collectionInfo=text('next-collection-summary','');collectionInfo.setAttribute('role','status');
 const collectionActions=node('div');collectionActions.className='next-actions';collectionActions.append(create);
 cols.append(collectionActions,collectionInfo,list,smartViews);
 const failure=e=>String(e?.message||e||'Operation failed');
 const error=failure;
 const call=async(method,...args)=>{if(typeof api?.[method]!=='function')throw new Error('Available in the installed application.');return api[method](...args)};
 const friendlyModes={'video-audio':'Video + Audio','audio-only':'Audio only','video-only':'Video only'};
 // Extend existing locale catalogue, not a second language implementation.
 for(const [lang,pair] of Object.entries({fa:['حفظ فایل اصلی','{n} قطعه'],ar:['الاحتفاظ بالملف الأصلي','{n} مقطع'],es:['Conservar archivo original','{n} pistas'],tr:['Orijinal dosyayı sakla','{n} parça'],fr:['Conserver le fichier original','{n} titres'],de:['Originaldatei behalten','{n} Titel'],ja:['元のファイルを保持','{n} 曲'],ko:['원본 파일 유지','{n} 트랙'],zh:['保留原始文件','{n} 首曲目']})){
  const map=window.ywdNextLocaleCopy?.[lang];map?.set('Keep original file',pair[0]);map?.set('{n} tracks',pair[1])
 }
 let serial=0, busy=false, result=null, savedToken='', selectedMode='', selectedFormat='', directories='', collections=[], lastScope='', traffic=null,preferredPreset=null,presetApply=null,playlistDraft=null,playlistReview=[];
 let inlineReview=null,preparedProcessing=[],submittingSingle=false;
 const durationLabel=value=>{const seconds=Math.floor(value);return Number.isFinite(seconds)&&seconds>0?(seconds>=3600?Math.floor(seconds/3600)+':'+String(Math.floor(seconds/60)%60).padStart(2,'0'):Math.floor(seconds/60))+':'+String(seconds%60).padStart(2,'0'):''};
 const safeArtwork=value=>typeof value==='string'&&value.length<=2_800_000&&/^data:image\/(?:png|jpeg|webp);base64,[A-Za-z0-9+/=]+$/.test(value);
 const capabilityHeading=info=>{
  const usable=info.source!=='spotify'&&((Array.isArray(info.formats)&&info.formats.some(f=>f.downloadable&&!f.processingRequired))||preparedProcessing.length>0);
  if(info.source==='spotify'&&!usable)return info.status==='temporarily-unavailable'?'Source unavailable':'Source details';
  if(['playlist','album','collection'].includes(info.kind)&&info.items?.length)return 'Review items';
  if(info.status==='requires-authorized-access')return 'Access required';
  if(info.status==='temporarily-unavailable')return 'Source unavailable';
  if(!usable)return info.kind==='webpage'?'No downloadable file found':'Review source';
  return info.kind==='audio'?'Save audio':info.kind==='video'?'Save video':'Review media';
 };
 // A dedicated scrolling body keeps the next action visible even when the user
 // expands advanced settings. Do not rely on a nested sticky footer.
 function arrangeMediaReview(footer){
  if(!inlineReview)return;
  const body=node('div','next-media-review-body');
  for(const child of [...output.children])if(child!==footer)body.append(child);
  output.replaceChildren(body,footer);output.classList.add('next-media-reviewed');
 }

 function stop(message='',cancelResolution=true){
  if(output.contains(status))output.before(status);delete status.dataset.timingConflict;disposeMediaRails();
  playlistDraft?.disconnect?.();playlistDraft=null;
  serial++;busy=false;presetApply=null;result=null;savedToken='';preparedProcessing=[];output.hidden=true;output.classList.remove('next-media-reviewed');output.replaceChildren();analyze.className='next-primary';analyze.hidden=false;analyze.disabled=false;cancel.hidden=true;
  sourceRow.hidden=false;if(message)status.textContent=message;
  if(cancelResolution&&typeof api?.CancelMediaResolution==='function')return Promise.resolve(api.CancelMediaResolution()).catch(()=>{});
  return Promise.resolve();
 }
 function isMedia(info){return Boolean(info&&(['video','audio','playlist','album','collection','live','restricted'].includes(info.kind)||(info.kind==='webpage'&&info.source==='wikimedia'))&&info.source!=='direct')}
 function recovery(info,collection){
  const fa=document.documentElement.lang==='fa',tr=(en,ir)=>fa?ir:en;
  const messages={
   missing:'ابزار تأییدشدهٔ yt-dlp فعال نیست. پس از راه‌اندازی دوباره بررسی کنید. دانلودی آغاز نشده است.',
   access:'دسترسی محدود است. وضعیت را در منبع اصلی بررسی کنید.',
   rate:'تعداد درخواست‌ها بیش از حد است. کمی بعد دوباره تلاش کنید.',
   unsupported:'این پیوند پشتیبانی نمی‌شود. منبع اصلی را باز کنید.',
   timeout:'زمان بررسی تمام شد. اتصال را بررسی و دوباره تلاش کنید.',
   dns:'نام میزبان پیدا نشد. تنظیمات DNS را بررسی کنید.',
   tls:'اتصال امن برقرار نشد. ساعت و گواهی‌های سیستم را بررسی کنید.',
   proxy:'اتصال به پراکسی ناموفق بود. تنظیمات شبکه را بررسی کنید.',
   incompatible:'ابزار فعلی سازگار نیست. نسخهٔ تأییدشده را بررسی کنید.',
   'no-formats':'قالب مناسبی پیدا نشد. منبع اصلی را بررسی کنید.',
   runtime:'ابزار خطای محیط اجرا یا چالش سایت را گزارش داد. اجرای جاوااسکریپت و اجزای راه دور غیرفعال است.',
   launch:'اجرای yt-dlp ممکن نشد. مجوز و معماری فایل را بررسی کنید.',
   invalid:'اطلاعات کامل نیست. ابزار را بررسی کنید.',
   'resolver-failed':'بررسی پیوند ممکن نشد. منبع را بررسی کنید یا بعداً دوباره تلاش کنید.'
  };
  if(!Object.hasOwn(messages,info.diagnostic))return;
  const code=info.diagnostic;
  status.textContent=fa?messages[code]:info.message;
  const block=node('div','next-media-recovery');
  if(['youtube','youtube-music'].includes(info.source)){
   block.append(text('',tr('YouTube support is limited. Setup does not guarantee available formats.','پشتیبانی از یوتیوب محدود است. راه‌اندازی ابزار وجود قالب قابل دانلود را تضمین نمی‌کند.')));
  }
  if(['missing','launch','incompatible','invalid'].includes(code)){
   const setup=button('next-review-setup',tr('Review setup','بررسی راه‌اندازی'),()=>{
    const components=$('next-media-components');
    if(!components)return;
    const marker=document.createComment('media settings'),opened=components.open;
    const d=node('dialog','next-source-setup');d.className='next-dialog';
    d.setAttribute('aria-label',setup.textContent);
    const close=button('',tr('Back to link','بازگشت به پیوند'),()=>d.close());
    components.before(marker);d.append(close,components);document.body.append(d);
    components.open=true;
    d.addEventListener('close',()=>{marker.replaceWith(components);components.open=opened;d.remove();setup.focus()},{once:true});
    d.showModal();
   },true);
   setup.disabled=!$('next-media-components');
   block.append(setup,button('next-use-local',tr('Choose installed extractor','انتخاب ابزار نصب‌شده'),async()=>{
    const sequence=serial;
    try{if(await call('ChooseMediaExtractor')&&sequence===serial)inspect(collection)}
    catch{if(sequence===serial)status.textContent=tr('Could not select yt-dlp. Review setup.','انتخاب ابزار ممکن نشد. راه‌اندازی را بررسی کنید.')}
   }));
  }
  const details=node('details'),safe=node('code','','YWD / '+code+(Number.isInteger(info.exitCode)?' / exit '+info.exitCode:''));
  safe.dir='ltr';safe.tabIndex=0;safe.style.userSelect='text';
  details.append(node('summary','',tr('Diagnostic details','جزئیات عیب‌یابی')),safe);
  block.append(details);output.append(block);
 }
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
   result=reply.result;result.reviewCollection=collection;savedToken=reply.token||'';status.textContent=result.message||({
     'verified-downloadable':'Media found. Choose an available format.',
     'metadata-only':'Metadata only. No permitted downloadable media is available.',
     'partial-support':'Some actions are unavailable for this source.',
     'temporarily-unavailable':'Source temporarily unavailable.',
     'requires-authorized-access':'This content requires authorized access.',
     unsupported:'Unsupported source.'
   }[result.status]||'Inspection complete.');
   if(result.kind==='direct-file'){if(inlineReview){restoreInline();return}output.replaceChildren(button('next-media-direct','Open Add URL',()=>openDirect(raw),true));output.hidden=false}else{
    const token=savedToken;
    if(token&&result.formats?.some(f=>f.downloadable)&&typeof api?.MediaProcessingChoices==='function'&&typeof api?.StartMediaProcessing==='function'){
     status.textContent='Checking output options…';preparedProcessing=await processingFormats(result,token,()=>current===serial&&savedToken===token);
     if(current!==serial||savedToken!==token)return;
    }
    renderMedia();
   }
  }catch(e){if(current===serial)status.textContent=error(e)}
  finally{if(current===serial){busy=false;analyze.disabled=false;cancel.hidden=true;output.querySelector('#next-media-folder')?.dispatchEvent(new Event('input'))}}
 }
 async function processingFormats(info,token,valid){
  const formats=info.formats.filter(f=>f.downloadable&&!f.processingRequired);
  // The backend verifies each candidate against its real pinned tools. Cap the
  // review lookup work and prioritize one representative for each mode/quality.
  const unique=new Map();for(const f of formats){const key=[f.mode,f.height,f.audioBitrateKbps||f.bitrateKbps,f.extension,f.videoCodec,f.audioCodec].join('|');if(!unique.has(key)||f.recommended)unique.set(key,f)}
  const candidates=[...unique.values()].slice(0,32),out=[];
  for(let i=0;i<candidates.length;i+=4){if(!valid())return [];const group=await Promise.all(candidates.slice(i,i+4).map(async f=>{try{return [f,await call('MediaProcessingChoices',token,f.id)]}catch{return [f,[]]}}));if(!valid())return [];
   for(const [f,choices] of group)for(const choice of choices||[]){if(!['audio-only','video-only','merge'].includes(choice.mode)||!choice.outputFormat)continue;
    const mode=choice.mode==='merge'?'video-audio':choice.mode,audioSource=choice.audioFormatId?formats.find(x=>x.id===choice.audioFormatId):null;
    const audioBitrate=mode==='audio-only'?(f.audioBitrateKbps||(f.mode==='audio-only'?f.bitrateKbps:0)):audioSource?.audioBitrateKbps||audioSource?.bitrateKbps;
    out.push({...f,id:'processed:'+f.id+':'+choice.mode+':'+choice.outputFormat+':'+(choice.audioFormatId||''),mode,extension:choice.outputFormat,height:mode==='audio-only'?0:f.height,width:mode==='audio-only'?0:f.width,fps:mode==='audio-only'?0:f.fps,audioBitrateKbps:audioBitrate||0,bitrateKbps:mode==='audio-only'?audioBitrate||0:f.bitrateKbps,sizeBytes:choice.mode==='merge'&&f.sizeBytes&&audioSource?.sizeBytes?f.sizeBytes+audioSource.sizeBytes:0,sizeEstimated:true,recommended:false,canHold:false,processingRequired:true,process:{formatId:f.id,audioFormatId:choice.audioFormatId||'',mode:choice.mode,outputFormat:choice.outputFormat},label:choice.outputFormat.toUpperCase()+' · '+(choice.mode==='merge'?'Combine streams':choice.mode==='audio-only'?'Convert audio':'Copy video only')});
   }
  }return out;
 }
 function reviewNext(){if(!playlistReview.length){status.textContent='Collection review finished.';return}urlInput.value=playlistReview[0].url;void inspect()}
 function disposeMediaRails(){for(const rail of output.querySelectorAll('.next-choice-rail'))rail.ywdDisconnect?.();output.ywdDisconnectMetric?.();delete output.ywdDisconnectMetric}
 function renderMedia(restoredPlaylist=null,restoredConfig=null){
  disposeMediaRails();if(output.contains(status))output.before(status);
  output.classList.remove('next-media-reviewed');output.replaceChildren();output.hidden=false;
  // Inspection is the primary action only before a result. Editing/pasting a new URL restores it.
  analyze.className='next-button';analyze.hidden=true;if(inlineReview){sourceRow.hidden=true;inlineReview.heading.textContent=result.diagnostic==='missing'?(document.documentElement.lang==='fa'?'راه‌اندازی ابزار رسانه':'Set up media inspection'):capabilityHeading(result);inlineReview.description.textContent='';}
  const meta=node('div');meta.className='next-media-meta';const thumb=node('div');thumb.className='next-thumbnail';
  const mediaRevision=serial,mediaIdentity=result,mediaToken=savedToken;const currentArt=()=>mediaRevision===serial&&mediaIdentity===result&&mediaToken===savedToken&&thumb.isConnected;
  const collectionKind=['playlist','album','collection'].includes(result.kind),audioKind=result.kind==='audio'||result.source==='spotify',videoKind=['video','live'].includes(result.kind)||result.formats?.some(f=>f.mode==='video-audio'||f.mode==='video-only');
  // Spotify album/playlist are metadata-only sources, not downloadable
  // collection enumerations. Preserve their complete square artwork and
  // use the compact source identity rather than a widescreen video frame.
  const spotifyMetadata=result.source==='spotify';
  output.classList.toggle('p11-single-media',!collectionKind||spotifyMetadata);output.classList.toggle('p13-spotify-metadata',spotifyMetadata);
  if(audioKind&&(!collectionKind||spotifyMetadata)){meta.classList.add('next-audio-meta');thumb.classList.add('next-audio-art')}
  // Reserve the known media shape before decoding a vetted embedded image.
  // Obvious malformed headers need no reserved art. A later decode failure
  // keeps the reserved geometry for this review so focus/footer cannot jump.
  function validArtHeader(value){
   if(!safeArtwork(value))return false;
   try{const mime=value.slice(0,value.indexOf(';')),raw=atob(value.slice(value.indexOf(',')+1,value.indexOf(',')+1+24));return mime==='data:image/png'?raw.startsWith('\x89PNG\r\n\x1a\n'):mime==='data:image/jpeg'?raw.startsWith('\xff\xd8\xff'):raw.startsWith('RIFF')&&raw.slice(8,12)==='WEBP'}catch{return false}
  }
  const expectsArt=validArtHeader(result.thumbnail);
  function missingArt(reason){
   thumb.replaceChildren();thumb.classList.remove('p11-art-loading');thumb.dataset.artState='unavailable';thumb.dataset.artReason=reason||'not-provided-by-resolver';
   if(!expectsArt){meta.classList.add('next-media-fallback');thumb.classList.add('next-media-no-art')}
   thumb.setAttribute('aria-label','Artwork unavailable');
   const kind=collectionKind?'collection':audioKind?'audio':videoKind?'video':'unknown';
   thumb.dataset.artKind=kind;
   // Semantic, neutral line icons; never imply that missing art is genuine.
   const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
   svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('aria-hidden','true');svg.setAttribute('fill','none');svg.setAttribute('stroke','currentColor');svg.setAttribute('stroke-width','1.5');svg.setAttribute('stroke-linecap','round');svg.setAttribute('stroke-linejoin','round');
   const path=document.createElementNS(svg.namespaceURI,'path');path.setAttribute('d',({video:'M3 5h18v14H3z M3 9h18 M3 15h18 M7 5v4 M17 5v4 M7 15v4 M17 15v4',audio:'M9 18V5l11-2v13 M9 18a3 2 0 1 1-3-2h3 M20 16a3 2 0 1 1-3-2h3',collection:'M4 3h16v13H4z M7 19h14 M10 22h12 M8 7h8 M8 11h8',unknown:'M7 3h7l4 4v14H7z M14 3v5h4 M10 12h5 M10 16h5'})[kind]);svg.append(path);thumb.append(svg);
  }
  const duration=durationLabel(result.durationSeconds);
  // Decode only the backend-vetted embedded bytes, never a remote URL. Broken
  // artwork collapses to the same neutral tile without delaying format controls.
  missingArt(result.thumbnail?'embedded-image-header-rejected':'not-provided-by-resolver');
  if(expectsArt){
   thumb.setAttribute('aria-label','Artwork loading');thumb.dataset.artState='loading';thumb.dataset.artReason='awaiting-decode';thumb.classList.add('p11-art-loading');
   const imageData=result.thumbnail,img=node('img');img.alt='';img.decoding='async';
   img.addEventListener('load',()=>{if(!currentArt())return;if(img.naturalWidth<1||img.naturalHeight<1||img.naturalWidth*img.naturalHeight>16_000_000){missingArt('decoded-dimensions-rejected');return}meta.classList.remove('next-media-fallback');thumb.classList.remove('next-media-no-art','p11-art-loading');thumb.removeAttribute('aria-label');thumb.dataset.artState='loaded';delete thumb.dataset.artReason;thumb.replaceChildren(img)});
   img.addEventListener('error',()=>{if(currentArt())missingArt('decode-error')});img.src=imageData;
  }

  const info=node('div');info.className='next-media-identity';const title=node('h2','',result.title||(result.diagnostic==='missing'?'yt-dlp':result.source==='spotify'?({audio:'Track details unavailable',episode:'Episode details unavailable',playlist:'Playlist details unavailable',album:'Album details unavailable'}[result.kind]||'Media details unavailable'):capabilityHeading(result)));if(result.title)title.dataset.noTranslate='';title.title=title.textContent;title.setAttribute('dir','auto');title.tabIndex=0;
  const services={youtube:'YouTube','youtube-music':'YouTube Music',spotify:'Spotify',soundcloud:'SoundCloud',vimeo:'Vimeo',tiktok:'TikTok',dailymotion:'Dailymotion',twitch:'Twitch',bandcamp:'Bandcamp','internet-archive':'Internet Archive',wikimedia:'Wikimedia Commons',web:'Web',direct:'Direct file'};
  const creatorParts=[result.creator,result.album].filter(Boolean);
  const bylineParts=[services[result.source]||result.source].filter(Boolean);
  const creator=node('p','',creatorParts.join(' · '));creator.className='p11-media-creator';creator.dir='auto';creator.dataset.noTranslate='';creator.title=creator.textContent;creator.hidden=!creatorParts.length;
  const byline=text('','');byline.classList.add('p11-media-source');
  for(const [i,piece] of [...bylineParts,duration].filter(Boolean).entries()){if(i)byline.append(document.createTextNode(' · '));const value=node('bdi','',piece);value.dir='ltr';value.dataset.noTranslate='';byline.append(value)}
  if(result.kind==='live'&&!duration){if(byline.childElementCount)byline.append(document.createTextNode(' · '));byline.append(node('span','','Live'))}
  info.append(title,creator,byline);
  if(spotifyMetadata&&collectionKind&&Number.isSafeInteger(result.collectionCount)&&result.collectionCount>0){
   const count=text('','');count.classList.add('p13-spotify-count');const words=window.ywdNextLocaleCopy?.[document.documentElement.lang?.split('-')[0]];const label=words?.get('{n} tracks')||'{n} tracks';count.textContent=label.replace('{n}',new Intl.NumberFormat(document.documentElement.lang||'en').format(result.collectionCount));info.append(count)
  }
  meta.append(thumb,info);output.append(meta);
  if(result.canResolveCollection&&!result.items?.length){
   const context=node('div');context.className='next-media-context';context.setAttribute('role','radiogroup');context.setAttribute('aria-label','Media scope');
   const single=button('next-media-this-video','This video',()=>{}),count=Number(result.collectionCount)||0,playlist=button('next-media-collection',count>0?'Playlist ('+count+')':'Playlist',()=>inspect(true));
   single.setAttribute('role','radio');single.setAttribute('aria-checked','true');playlist.setAttribute('role','radio');playlist.setAttribute('aria-checked','false');
   single.tabIndex=0;playlist.tabIndex=-1;
   context.addEventListener('keydown',e=>{if(!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','Home','End'].includes(e.key))return;e.preventDefault();const choosePlaylist=e.key==='End'||(e.key!=='Home'&&document.activeElement===single);(choosePlaylist?playlist:single).focus();if(choosePlaylist)inspect(true)});
   context.append(single,playlist);output.append(context)
  }
  if(result.items?.length){
   // Page only the actual returned items; respect the bounded review budget
   // and do not silently discard hidden choices.
   const collection=result,collectionToken=savedToken,pageSize=25,reviewLimit=1000;
   playlistDraft={result:collection,token:collectionToken,selected:new Set(restoredPlaylist?.selected||[]),filter:restoredPlaylist?.filter||''};
   const selected=playlistDraft.selected;
   const search=node('input','next-media-items-search');search.placeholder='Search collection';search.setAttribute('aria-label','Search collection');search.value=playlistDraft.filter;
   const entries=node('ul','next-media-items');entries.className='next-media-items';entries.setAttribute('aria-label','Collection items');
   const summary=text('next-media-items-summary','');summary.setAttribute('role','status');summary.dataset.noTranslate='';summary.tabIndex=-1;
   const details=text('next-media-enumeration-summary','');details.dataset.noTranslate='';
   const all=node('input');all.type='checkbox';const allCaption=node('span');
   const allLabel=node('label');allLabel.className='next-confirm-row';allLabel.append(all,allCaption);
   // Exact links, not display IDs, identify selected items. Repeated playlist
   // entries with the same link cannot create duplicate backend batch jobs.
   const seen=new Set(),items=collection.items.map((item,index)=>{const repeat=Boolean(item.url&&seen.has(item.url));if(item.url)seen.add(item.url);return {item,index,repeat}});
   const allowed=r=>Boolean(r.item.url&&!r.repeat&&!['private','premium_only','subscriber_only','needs_auth','unavailable'].includes(String(r.item.availability||'').toLowerCase()));
   // Small, complete collections can go straight to the shared item review
   // inside Add URL. Inspection only: the batch resolver never admits jobs
   // until the user explicitly confirms. For larger/truncated or partly
   // unavailable enumerations first keep the bounded selection list. Eagerly
   // resolving hundreds of provider items would be costly and erase source
   // ordinals for unavailable or repeated rows.
   if(!restoredPlaylist&&inlineReview&&collectionToken&&items.length<=pageSize&&(!collection.collectionCount||collection.collectionCount===items.length)&&!collection.collectionTruncated&&items.every(allowed)&&api?.StartMediaBatch&&window.ywdMediaBatchOpen){
    const links=items.map(r=>r.item.url),source=urlInput.value,directory=inlineReview.directory,context=inlineReview.context||{};
    finishInline(true,'',true);
    if(window.ywdMediaBatchOpen(links,collectionToken,{...context,name:collection.title,total:collection.collectionCount,directory,focusedURL:links[0]}))return;
    if(mountInline(source,context)){result=collection;savedToken=collectionToken;renderMedia({selected:[],filter:''})}return;
   }
   const words={
    en:['Previous page','Next page','Select this page','Clear selection','{s} selected · {h} off this page · {a}–{b} of {m}','{e} inspected · {u} unavailable · {t} total reported','Total not reported','Partial enumeration','No matching items','Repeated link','Select up to 1000 items for review and explicit batch confirmation. Total size is unknown until item inspection.'],
    fa:['صفحه قبل','صفحه بعد','انتخاب این صفحه','پاک کردن انتخاب','{s} انتخاب‌شده · {h} خارج از صفحه · {a} تا {b} از {m}','{e} بررسی‌شده · {u} در دسترس نیست · {t} کل گزارش‌شده','تعداد کل گزارش نشده','فهرست ناقص','نتیجه‌ای یافت نشد','پیوند تکراری','تا ۱۰۰۰ مورد برای بازبینی انتخاب کنید. هر دانلود به تأیید صریح نیاز دارد. حجم کل تا بررسی موارد نامشخص است.'],
    ar:['الصفحة السابقة','الصفحة التالية','تحديد هذه الصفحة','مسح التحديد','{s} محددة · {h} خارج الصفحة · {a}–{b} من {m}','{e} مفحوصة · {u} غير متاحة · {t} الإجمالي المبلغ عنه','لم يبلّغ عن الإجمالي','تعداد جزئي','لا نتائج مطابقة','رابط مكرر','حدد حتى ١٠٠٠ عنصراً للمراجعة. يتطلب كل تنزيل تأكيداً صريحاً. الحجم الكلي غير معلوم حتى فحص العناصر.'],
    es:['Página anterior','Página siguiente','Seleccionar esta página','Borrar selección','{s} seleccionados · {h} fuera de esta página · {a}–{b} de {m}','{e} inspeccionados · {u} no disponibles · {t} total informado','Total no informado','Enumeración parcial','Sin coincidencias','Enlace repetido','Seleccione hasta 1000 elementos para revisar. Cada descarga requiere confirmación explícita. El tamaño total no se conoce hasta inspeccionar los elementos.'],
    tr:['Önceki sayfa','Sonraki sayfa','Bu sayfayı seç','Seçimi temizle','{s} seçili · {h} bu sayfa dışında · {a}–{b}/{m}','{e} incelendi · {u} kullanılamıyor · {t} bildirilen toplam','Toplam bildirilmedi','Kısmi liste','Eşleşme yok','Tekrarlanan bağlantı','İnceleme için en çok 1000 öğe seçin. Her indirme açık onay gerektirir. Öğeler incelenene kadar toplam boyut bilinmez.'],
    fr:['Page précédente','Page suivante','Sélectionner cette page','Effacer la sélection','Affichage {a}–{b} sur {m} résultats · {s}/1000 sélectionnés · {h} hors page','{e} inspectés · {u} indisponibles · {t} total annoncé','Total non indiqué','Énumération partielle','Aucun résultat','Lien répété','Sélectionnez jusqu’à 1000 éléments à examiner. Chaque téléchargement exige une confirmation explicite. La taille totale reste inconnue avant inspection.'],
    de:['Vorherige Seite','Nächste Seite','Diese Seite auswählen','Auswahl löschen','{s} ausgewählt · {h} außerhalb der Seite · {a}–{b} von {m}','{e} geprüft · {u} nicht verfügbar · {t} gemeldete Gesamtzahl','Gesamtzahl nicht gemeldet','Teilliste','Keine Treffer','Wiederholter Link','Bis zu 1000 Elemente zur Prüfung auswählen. Jeder Download erfordert eine Bestätigung. Die Gesamtgröße ist vor der Prüfung unbekannt.'],
    ja:['前のページ','次のページ','このページを選択','選択を解除','{s} 件選択 · ページ外 {h} 件 · {m} 件中 {a}–{b} 件','{e} 件を確認 · {u} 件利用不可 · 報告総数 {t}','総数未報告','一部のみ取得','一致する項目がありません','重複リンク','一度に最大1000件を確認できます。ダウンロードには明示的な確認が必要です。項目確認まで合計サイズは不明です。'],
    ko:['이전 페이지','다음 페이지','이 페이지 선택','선택 지우기','{s}개 선택 · 페이지 밖 {h}개 · {m}개 중 {a}–{b}','{e}개 확인 · {u}개 사용 불가 · 보고된 전체 {t}개','전체 수 미보고','부분 목록','일치 항목 없음','중복 링크','한 번에 최대 1000개를 검토합니다. 다운로드마다 명시적 확인이 필요합니다. 항목 검토 전 전체 크기는 알 수 없습니다.'],
    'zh-Hans':['上一页','下一页','选择此页','清除选择','已选 {s} · 页外 {h} 项 · {a}–{b}/{m}','已检查 {e} 项 · {u} 项不可用 · 报告总数 {t}','未报告总数','部分枚举','没有匹配项','重复链接','每次最多选择 1000 项进行审核。每个下载都需要明确确认。检查项目之前总大小未知。']
   };
   const lang=()=>words[document.documentElement.lang]||words.en;
   const copy=(i,values={})=>{let v=lang()[i];for(const [k,n] of Object.entries(values))v=v.replace('{'+k+'}',()=>new Intl.NumberFormat(document.documentElement.lang).format(n));return v};
   let pageIndex=restoredPlaylist?.pageIndex||0,focusedURL=restoredPlaylist?.focusedURL||'',focusedOrdinal=restoredPlaylist?.focusedOrdinal||0,lastSelectedIndex=-1,displayed=[],matches=[],mountedRows=[];
   const previous=button('next-media-items-previous','',()=>changePage(-1)),next=button('next-media-items-next','',()=>changePage(1));
   const clear=button('next-media-items-clear','',()=>{selected.clear();syncSelection()});
   const selectLoaded=button('next-media-items-all-loaded','Select all available',()=>{for(const r of items.filter(allowed)){if(selected.size>=reviewLimit)break;selected.add(r.item.url)}syncSelection()});
   const reveal=button('next-media-items-reveal','Reveal selected',()=>{search.value='';const first=items.findIndex(r=>allowed(r)&&selected.has(r.item.url));pageIndex=Math.max(0,Math.floor(first/pageSize));renderPage();entries.scrollTop=0;entries.querySelector('input:checked')?.focus()});
   for(const e of [previous,next,clear])e.dataset.noTranslate='';
   const info=text('next-media-review-limit','');info.dataset.noTranslate='';
   // The page controls live in their own measured grid row; selection
   // commands never share the pager or the scrolling list.
   const pageActions=node('nav','next-playlist-pager');pageActions.setAttribute('aria-label','Collection pages');
   const pageIndicator=text('next-playlist-page-indicator','');pageIndicator.dataset.noTranslate='';pageIndicator.setAttribute('aria-live','polite');
   pageActions.append(previous,pageIndicator,next);
   const selectionActions=node('div','next-playlist-selection-actions');selectionActions.append(selectLoaded,clear);
   const selectionToggle=button('next-playlist-selection-toggle','More',()=>{const open=selectionToggle.getAttribute('aria-expanded')!=='true';selectionToggle.setAttribute('aria-expanded',String(open));selectionActions.classList.toggle('is-open',open)});
   selectionToggle.setAttribute('aria-expanded','false');selectionToggle.setAttribute('aria-controls',selectionActions.id);selectionToggle.setAttribute('aria-label','More selection actions');
   const closeSelectionDisclosure=e=>{if(e.key==='Escape'&&selectionToggle.getAttribute('aria-expanded')==='true'&&selectionToggle.offsetParent){e.preventDefault();e.stopPropagation();selectionToggle.setAttribute('aria-expanded','false');selectionActions.classList.remove('is-open');selectionToggle.focus({preventScroll:true})}};
   selectionToggle.addEventListener('keydown',closeSelectionDisclosure);selectionActions.addEventListener('keydown',closeSelectionDisclosure);
   const chrome=node('div','next-playlist-chrome'),toolbar=node('div','next-playlist-toolbar'),selectionBar=node('div','next-playlist-selection');
   const more=node('div','next-playlist-more');more.append(selectionToggle,selectionActions);
   toolbar.append(search,more);selectionBar.append(allLabel,summary,reveal);
   selectionActions.addEventListener('click',e=>{if(e.target.closest('button:not(:disabled)')){selectionToggle.setAttribute('aria-expanded','false');selectionActions.classList.remove('is-open');selectionToggle.focus({preventScroll:true})}});
   const closeMoreOutside=e=>{if(!more.contains(e.target)){selectionToggle.setAttribute('aria-expanded','false');selectionActions.classList.remove('is-open')}};
   output.addEventListener('pointerdown',closeMoreOutside);
   if(inlineReview&&collection.title){inlineReview.heading.textContent=collection.title;meta.querySelector('h2')?.setAttribute('hidden','');if(meta.classList.contains('next-media-fallback')&&!collection.creator&&!collection.album)meta.hidden=true}
   chrome.append(meta,toolbar,selectionBar,details,info);
   if(collection.status==='verified-downloadable'&&!collection.message)status.textContent='';
   const extraCopy={
    en:['Previous','Next','Page {p} of {n}','Selection actions','Search collection','Select all available','Reveal selected','Select visible','Source unavailable'],
    fa:['قبلی','بعدی','صفحه {p} از {n}','عملیات انتخاب','جستجوی مجموعه','انتخاب همه موارد موجود','نمایش موارد انتخاب‌شده','انتخاب موارد نمایان','منبع در دسترس نیست'],
    ar:['السابق','التالي','الصفحة {p} من {n}','إجراءات التحديد','البحث في المجموعة','تحديد جميع العناصر المتاحة','إظهار العناصر المحددة','تحديد العناصر الظاهرة','المصدر غير متاح'],
    es:['Anterior','Siguiente','Página {p} de {n}','Acciones de selección','Buscar colección','Seleccionar todos disponibles','Mostrar seleccionados','Seleccionar visibles','Fuente no disponible'],
    tr:['Önceki','Sonraki','Sayfa {p}/{n}','Seçim işlemleri','Koleksiyonda ara','Tüm kullanılabilirleri seç','Seçilenleri göster','Görünenleri seç','Kaynak kullanılamıyor'],
    fr:['Précédent','Suivant','Page {p} sur {n}','Actions de sélection','Rechercher dans la collection','Tout sélectionner','Afficher les éléments sélectionnés','Sélectionner les éléments visibles','Source indisponible'],
    de:['Zurück','Weiter','Seite {p} von {n}','Auswahlaktionen','Sammlung durchsuchen','Alle verfügbaren auswählen','Ausgewählte anzeigen','Sichtbare auswählen','Quelle nicht verfügbar'],
    ja:['前へ','次へ','{n} ページ中 {p} ページ','選択操作','コレクションを検索','利用可能な項目を全選択','選択した項目を表示','表示中の項目を選択','ソースが利用できません'],
    ko:['이전','다음','{n} 페이지 중 {p}','선택 작업','컬렉션 검색','사용 가능한 항목 모두 선택','선택 항목 표시','표시된 항목 선택','소스 사용 불가'],
    'zh-Hans':['上一页','下一页','第 {p} 页，共 {n} 页','选择操作','搜索集合','选择全部可用项','显示所选项','选择可见项','来源不可用']
   };
   const playlistCopy=(i,values={})=>{let v=(extraCopy[document.documentElement.lang]||extraCopy.en)[i];for(const [k,n] of Object.entries(values))v=v.replace('{'+k+'}',()=>new Intl.NumberFormat(document.documentElement.lang).format(n));return v};
   for(const e of [search,pageIndicator,selectionToggle,selectLoaded,reveal])e.dataset.noTranslate='';
   let playlistBody=null,geometryObserver=null,geometryFrame=0;
   // Focus the actual row in the actual scrolling viewport, allowing the
   // outer body to scroll only in the short-height fallback.
   function revealKeyboardTarget(target){
    if(!target||!target.isConnected)return;
    const scroller=playlistBody?.classList.contains('next-playlist-short')?playlistBody:entries;
    const box=target.closest('.next-playlist-row')?.getBoundingClientRect()||target.getBoundingClientRect(),clip=scroller.getBoundingClientRect(),scale=clip.height/(scroller.offsetHeight||clip.height||1),inset=4*scale;
    if(box.top<clip.top+inset)scroller.scrollTop-=(clip.top+inset-box.top)/scale;
    else if(box.bottom>clip.bottom-inset)scroller.scrollTop+=(box.bottom-clip.bottom+inset)/scale;
   }
   // Tab and pointer focus can also bring a row into view; use the
   // same row-sized reveal as arrow/Home/End navigation.
   entries.addEventListener('focusin',event=>{const target=event.target;if(target.closest('.next-playlist-row'))requestAnimationFrame(()=>{if(document.activeElement===target)revealKeyboardTarget(target)})});
   function refreshGeometry(){
    if(!playlistBody?.isConnected)return;
    const css=getComputedStyle(playlistBody),padding=parseFloat(css.paddingBlockStart||'0')+parseFloat(css.paddingBlockEnd||'0'),gap=parseFloat(css.rowGap||'0');
    // Compare measured space with an actual row, not with English text
    // heights. First collapse secondary controls, then fall back to a
    // single scrolling content plane if a complete row cannot fit.
    const rowSize=entries.querySelector('.next-playlist-row')?.offsetHeight||parseFloat(getComputedStyle(entries).getPropertyValue('--playlist-row-size'))||44;
    const desiredRows=Math.min(Math.max(1,displayed.length),2);
    const collapse=playlistBody.clientHeight<rowSize*desiredRows+chrome.offsetHeight+pageActions.offsetHeight+padding+gap*2+8;
    playlistBody.classList.toggle('next-playlist-secondary-collapsed',collapse);
    const space=playlistBody.clientHeight-chrome.offsetHeight-pageActions.offsetHeight-padding-gap*2;
    playlistBody.classList.toggle('next-playlist-short',space<rowSize*desiredRows+8);
    const focus=document.activeElement;if(focus&&entries.contains(focus))revealKeyboardTarget(focus);
   }
   function scheduleGeometry(){cancelAnimationFrame(geometryFrame);geometryFrame=requestAnimationFrame(refreshGeometry)}
   function setupPlaylistGeometry(){
    playlistBody=output.querySelector('#next-media-review-body');
    if(!playlistBody)return;
    // Size on initial collection extent, not the changing search result
    // count. A fixed *preferred* block size remains flexible via the outer
    // form's max-height and the inner grid's minmax(0, 1fr) list track.
    const css=getComputedStyle(playlistBody),padding=parseFloat(css.paddingBlockStart||'0')+parseFloat(css.paddingBlockEnd||'0'),gap=parseFloat(css.rowGap||'0'),size=parseFloat(getComputedStyle(entries).getPropertyValue('--playlist-row-size'))||44;
    const mounted=[...entries.querySelectorAll('.next-playlist-row')].slice(0,7);
    const rowHeight=mounted.length?Math.max(size,...mounted.map(e=>e.offsetHeight)):size;
    playlistBody.style.blockSize=(chrome.offsetHeight+pageActions.offsetHeight+padding+gap*2+Math.min(items.length,7)*rowHeight+8)+'px';
    geometryObserver=new ResizeObserver(scheduleGeometry);for(const element of [playlistBody,chrome,pageActions])geometryObserver.observe(element);
    document.fonts?.ready.then(scheduleGeometry);scheduleGeometry();
   }
   const getMatches=()=>{const q=search.value.trim().toLowerCase();return items.filter(({item})=>[item.title,item.creator,item.album].join(' ').toLowerCase().includes(q))};
   function openSelectedReview(chosen){
    if(result!==collection||savedToken!==collectionToken||!chosen.length||chosen.length>reviewLimit)return;
    if(api?.StartMediaBatch&&window.ywdMediaBatchOpen&&collectionToken){const links=chosen.map(i=>i.url),metadata={name:collection.title,total:collection.collectionCount};const directory=inlineReview?.directory,context=inlineReview?.context,source=urlInput.value;
     const snapshot={selected:[...selected],filter:search.value,pageIndex,focusedURL,focusedOrdinal,scroll:entries.scrollTop};
     if(inlineReview)finishInline(true,'',true);if(!window.ywdMediaBatchOpen(links,collectionToken,{...metadata,directory,...context,focusedURL:links.includes(focusedURL)?focusedURL:links[0],returnToCollection:true,onBack:()=>restorePlaylist(source,context||{},collection,collectionToken,snapshot)}))restorePlaylist(source,context||{},collection,collectionToken,snapshot);return}
    playlistReview=chosen.map(i=>({url:i.url,title:i.title}));reviewNext()
   }
   const review=button('next-media-review-items','Review selected items',()=>openSelectedReview(items.filter(allowed).filter(r=>selected.has(r.item.url)).map(r=>r.item)),true);
   function syncSelection(){
    const visibleAllowed=displayed.filter(allowed),current=visibleAllowed.filter(r=>selected.has(r.item.url)).length,hidden=selected.size-current;
    for(const [row,check] of mountedRows){const chosen=selected.has(row.item.url)&&allowed(row);check.checked=chosen;check.disabled=!allowed(row)||!chosen&&selected.size>=reviewLimit}
    all.checked=visibleAllowed.length>0&&current===visibleAllowed.length;all.indeterminate=current>0&&!all.checked;
    all.disabled=!visibleAllowed.length||(!all.checked&&selected.size+visibleAllowed.length-current>reviewLimit);
    clear.disabled=selected.size===0;review.disabled=selected.size===0||selected.size>reviewLimit;selectLoaded.disabled=items.filter(allowed).every(r=>selected.has(r.item.url));reveal.hidden=hidden===0;const localNumber=new Intl.NumberFormat(document.documentElement.lang).format(hidden);reveal.textContent=document.documentElement.lang==='en'?'Show '+localNumber+' hidden':document.documentElement.lang==='fa'?'نمایش '+localNumber+' پنهان':document.documentElement.lang==='ar'?'إظهار '+localNumber+' مخفية':playlistCopy(6);review.textContent='Review selected items';
    summary.textContent=copy(4,{a:matches.length?pageIndex*pageSize+1:0,b:pageIndex*pageSize+displayed.length,m:matches.length,s:selected.size,h:hidden});
   }
   function focusPlaylistRow(row,control='identity'){
    const index=matches.findIndex(r=>r.index===row.index);if(index<0)return;
    focusedURL=row.item.url||'';focusedOrdinal=row.index+1;
    const targetPage=Math.floor(index/pageSize);if(pageIndex!==targetPage){pageIndex=targetPage;renderPage()}
    for(const e of entries.querySelectorAll('.next-playlist-identity'))e.setAttribute('aria-current',String(e.closest('li')?.dataset.ordinal===String(row.index+1)));
    const li=entries.querySelector('li[data-ordinal="'+(row.index+1)+'"]'),target=control==='checkbox'&&!li?.querySelector('input')?.disabled?li?.querySelector('input'):li?.querySelector('.next-playlist-identity');
    target?.focus({preventScroll:true});revealKeyboardTarget(target);requestAnimationFrame(()=>{if(document.activeElement===target)revealKeyboardTarget(target)})
   }
   function keyboardPlaylist(e,row){
    if(!['Home','End','ArrowDown','ArrowUp',' '].includes(e.key))return;
    const control=e.target.matches('input')?'checkbox':'identity';
    if(e.key===' '&&control==='identity'){e.preventDefault();if(!allowed(row))return;const choose=!selected.has(row.item.url);const range=e.shiftKey&&lastSelectedIndex>=0?matches.filter(r=>r.index>=Math.min(lastSelectedIndex,row.index)&&r.index<=Math.max(lastSelectedIndex,row.index)&&allowed(r)):[row];for(const r of range)choose?selected.add(r.item.url):selected.delete(r.item.url);lastSelectedIndex=row.index;syncSelection();return}
    if(e.key===' ')return;
    e.preventDefault();const index=matches.findIndex(r=>r.index===row.index);const nextIndex=e.key==='Home'?0:e.key==='End'?matches.length-1:Math.max(0,Math.min(matches.length-1,index+(e.key==='ArrowDown'?1:-1)));if(matches[nextIndex])focusPlaylistRow(matches[nextIndex],control);
   }
   function renderPage(){
    matches=getMatches();const maxPage=Math.max(0,Math.ceil(matches.length/pageSize)-1);pageIndex=Math.min(maxPage,Math.max(0,pageIndex));
    displayed=matches.slice(pageIndex*pageSize,pageIndex*pageSize+pageSize);mountedRows=[];entries.replaceChildren();
    previous.textContent=playlistCopy(0);previous.setAttribute('aria-label',copy(0));next.textContent=playlistCopy(1);next.setAttribute('aria-label',copy(1));clear.textContent=copy(3);
    entries.setAttribute('aria-label',({'fa':'موارد مجموعه','ar':'عناصر المجموعة'}[document.documentElement.lang]||'Collection items'));pageActions.setAttribute('aria-label',({'fa':'صفحه‌های مجموعه','ar':'صفحات المجموعة'}[document.documentElement.lang]||'Collection pages'));pageIndicator.textContent=playlistCopy(2,{p:pageIndex+1,n:maxPage+1});selectionToggle.textContent=({'fa':'بیشتر','ar':'المزيد','es':'Más','tr':'Daha fazla','fr':'Plus','de':'Mehr','ja':'その他','ko':'더보기','zh-Hans':'更多'}[document.documentElement.lang]||'More');selectionToggle.setAttribute('aria-label',({'fa':'عملیات بیشتر انتخاب','ar':'المزيد من إجراءات التحديد'}[document.documentElement.lang]||'More selection actions'));search.placeholder=playlistCopy(4);search.setAttribute('aria-label',playlistCopy(4));selectLoaded.textContent=playlistCopy(5);reveal.textContent=playlistCopy(6);
    allCaption.textContent=maxPage?copy(2):search.value.trim()?playlistCopy(7):playlistCopy(5);all.setAttribute('aria-label',allCaption.textContent);info.textContent=collection.collectionTruncated?'Collection is incomplete. Only loaded items can be selected.':api?.StartMediaBatch?'':'Sequential inspection is required in this build. You can cancel at any time.';info.hidden=!info.textContent;selectLoaded.hidden=maxPage===0&&!search.value.trim();
    const enumerated=collection.enumeratedCount||items.length,unavailable=Math.max(items.filter(r=>!allowed(r)).length,collection.unavailableCount||0),reported=collection.collectionCount||0;
    const complete=reported&&reported===enumerated&&!collection.collectionTruncated;
    details.textContent=complete?(unavailable?copy(5,{e:enumerated,u:unavailable,t:reported}).split(' · ')[1]:''):(reported?copy(5,{e:enumerated,u:unavailable,t:reported}):copy(5,{e:enumerated,u:unavailable,t:0}).split(' · ').slice(0,2).join(' · ')+' · '+copy(6))+(collection.collectionTruncated?' · '+copy(7):'');
    details.hidden=!details.textContent;
    for(const row of displayed){
     const item=row.item,li=node('li'),check=node('input');check.type='checkbox';const itemTitle=item.title||({'fa':'مورد رسانه‌ای','ar':'عنصر وسائط'}[document.documentElement.lang]||'Media item');check.setAttribute('aria-label',({'fa':'انتخاب ','ar':'تحديد '}[document.documentElement.lang]||'Select ')+itemTitle);li.className='next-playlist-row';li.dataset.ordinal=String(row.index+1);li.dataset.entryId=item.id||('entry-'+(row.index+1));li.addEventListener('keydown',e=>keyboardPlaylist(e,row));
     const checkTarget=node('label');checkTarget.className='next-playlist-check';checkTarget.append(check);
     check.addEventListener('click',event=>{if(event.shiftKey&&lastSelectedIndex>=0){for(const r of matches.filter(r=>r.index>=Math.min(lastSelectedIndex,row.index)&&r.index<=Math.max(lastSelectedIndex,row.index)&&allowed(r))){if(check.checked&&selected.size<reviewLimit)selected.add(r.item.url);else if(!check.checked)selected.delete(r.item.url)}}lastSelectedIndex=row.index});
     check.addEventListener('change',()=>{if(check.checked&&allowed(row)&&selected.size<reviewLimit)selected.add(item.url);else if(!check.checked)selected.delete(item.url);syncSelection()});
     const art=node('span');art.className='next-playlist-art';art.append(icon('download-library'));art.setAttribute('aria-hidden','true');
     // Playlist entries are bounded to their mounted page; display only already
     // vetted data artwork. Do not fetch full manifests or remote images per item.
     if(safeArtwork(item.thumbnail)){const img=node('img');img.alt='';img.loading='lazy';img.decoding='async';img.addEventListener('load',()=>{if(img.naturalWidth*img.naturalHeight<=16_000_000&&art.isConnected)art.replaceChildren(img)});img.src=item.thumbnail}
     const identity=node('button','');identity.type='button';identity.className='next-playlist-identity';identity.setAttribute('aria-current',String(focusedOrdinal===row.index+1||!focusedOrdinal&&focusedURL===item.url&&!row.repeat));
     const ordinalText=new Intl.NumberFormat(document.documentElement.lang,{useGrouping:false}).format(row.index+1);const title=node('strong','',ordinalText+'. '+itemTitle);title.dataset.noTranslate='';title.title=itemTitle;title.dir='auto';title.setAttribute('aria-label',ordinalText+'. '+itemTitle);
     const sub=node('span','',item.creator||item.album||'');sub.dataset.noTranslate='';sub.dir='auto';sub.hidden=!sub.textContent;identity.append(title,sub);identity.addEventListener('click',()=>focusPlaylistRow(row));li.append(checkTarget,art,identity);
     if(item.durationSeconds>0){const duration=text('',durationLabel(item.durationSeconds));duration.className='next-playlist-duration';duration.dataset.noTranslate='';li.append(duration)}
     if(allowed(row)){const menu=node('details');menu.className='next-playlist-actions';const trigger=node('summary','','⋯');trigger.setAttribute('aria-label','Item actions');menu.append(trigger,button('','Review this item',()=>{focusedURL=item.url;focusedOrdinal=row.index+1;menu.open=false;openSelectedReview([item])}));menu.addEventListener('toggle',()=>{if(menu.open)requestAnimationFrame(()=>revealKeyboardTarget(trigger))});menu.addEventListener('keydown',e=>{if(e.key==='Escape'&&menu.open){e.preventDefault();e.stopPropagation();menu.open=false;trigger.focus({preventScroll:true})}});li.append(menu)}
     else if(row.repeat){const label=text('',copy(9));label.dataset.noTranslate='';li.append(label)}
     else{const unavailable=text('',playlistCopy(8));unavailable.dataset.noTranslate='';li.append(unavailable)}entries.append(li);mountedRows.push([row,check])
    }
    if(!displayed.length){const empty=node('li','',copy(8));empty.dataset.noTranslate='';empty.className='next-playlist-empty';empty.append(button('','Clear filter',()=>{search.value='';playlistDraft.filter='';pageIndex=0;renderPage();search.focus({preventScroll:true})}));entries.append(empty)}
    previous.disabled=pageIndex===0;next.disabled=pageIndex===maxPage;pageActions.hidden=maxPage===0;search.hidden=items.length<=8;syncSelection();scheduleGeometry()
   }
   function changePage(delta){const active=document.activeElement;pageIndex+=delta;renderPage();entries.scrollTop=0;if(active.disabled)summary.focus({preventScroll:true})}
   search.addEventListener('input',()=>{playlistDraft.filter=search.value;pageIndex=0;renderPage();entries.scrollTop=0});
   search.addEventListener('keydown',e=>{if(e.key==='Escape'&&search.value){e.preventDefault();e.stopPropagation();search.value='';playlistDraft.filter='';pageIndex=0;renderPage();entries.scrollTop=0;search.focus({preventScroll:true})}});
   all.addEventListener('change',()=>{
    const available=displayed.filter(allowed),pending=available.filter(r=>!selected.has(r.item.url));
    if(all.checked&&selected.size+pending.length<=reviewLimit){for(const r of available)selected.add(r.item.url)}
    else if(!all.checked){for(const r of available)selected.delete(r.item.url)}
    syncSelection()
   });
   // Language changes affect only these labels; disconnect when the inspected
   // collection is replaced so obsolete drafts never repaint a new result.
   const observer=new MutationObserver(()=>{if(!entries.isConnected||result!==collection){observer.disconnect();geometryObserver?.disconnect();return}const active=document.activeElement,ordinal=Number(active?.closest('.next-playlist-row')?.dataset.ordinal||0),control=active?.matches('input')?'checkbox':'identity';renderPage();const row=items.find(r=>r.index+1===ordinal);if(row)focusPlaylistRow(row,control)});
   observer.observe(document.documentElement,{attributes:true,attributeFilter:['lang']});playlistDraft.disconnect=()=>{observer.disconnect();geometryObserver?.disconnect();cancelAnimationFrame(geometryFrame);output.removeEventListener('pointerdown',closeMoreOutside)};
   const footer=node('div');footer.className='next-media-confirm';footer.append(button('','Cancel',()=>inlineReview?finishInline(false):switchView('all')),review);
   output.append(chrome,entries,pageActions,footer);renderPage();arrangeMediaReview(footer);setupPlaylistGeometry();
   if(restoredPlaylist){requestAnimationFrame(()=>{entries.scrollTop=restoredPlaylist.scroll||0;const target=entries.querySelector('[aria-current=true]');target?.focus({preventScroll:true});revealKeyboardTarget(target)})}
  }
  if(playlistReview.length&&!result.items?.length){output.append(text('',playlistReview.length+' items remain to review, including this item.'),button('','Skip this item',()=>{playlistReview.shift();reviewNext()}),button('','Cancel collection review',()=>{playlistReview=[];status.textContent='Collection review canceled.'}))}

  const formats=result.source==='spotify'?[]:[...(Array.isArray(result.formats)?result.formats.filter(f=>f.downloadable&&!f.processingRequired):[]),...preparedProcessing];
  if(!formats.length){
   if(result.items?.length)return;
   if(result.source==='spotify')status.textContent=result.status==='temporarily-unavailable'?'Metadata temporarily unavailable; audio downloading is not supported.':'Audio downloading is not supported for this source.';
   else if(result.kind==='webpage'&&result.status!=='requires-authorized-access'&&result.status!=='temporarily-unavailable')status.textContent='No downloadable file found.';
   const footer=node('div');footer.className='next-media-confirm';
   if(result.source==='spotify'){footer.classList.add('p13-spotify-actions');output.append(status)}
   recovery(result,Boolean(result.reviewCollection));
   if(result.status==='temporarily-unavailable'||result.diagnostic==='missing')footer.append(button('next-media-retry',document.documentElement.lang==='fa'?'بررسی دوباره':'Retry inspection',()=>inspect(Boolean(result.reviewCollection)),!$('next-review-setup')));
   if(result.source==='spotify')footer.append(button('next-media-review-close','Close',()=>inlineReview?finishInline(false):switchView('all')));
   if(savedToken)footer.append(button('next-media-source',result.source==='spotify'?'Open in Spotify':result.kind==='webpage'?'Open page':'Open original source',async()=>{try{await call('OpenMediaSource',savedToken)}catch(e){status.textContent=error(e)}},result.status!=='temporarily-unavailable'&&!$('next-review-setup')));
   output.append(footer);arrangeMediaReview(footer);return;
  }
  if(['verified-downloadable','partial-support'].includes(result.status))status.textContent='';
  const modes=[...new Set(formats.map(f=>f.mode))];selectedMode=modes.includes('video-audio')?'video-audio':modes[0];
  const mode=select('next-media-mode',modes.map(m=>[m,friendlyModes[m]||m]));mode.value=selectedMode;
  const fmt=select('next-media-format',[]);fmt.dir='ltr';const recommendation=select('next-media-quality-preference',[]);const size=text('next-media-size','');const formatDetails=text('next-media-format-details','');formatDetails.dir='ltr';const nameTemplate=node('input','next-media-name-template');nameTemplate.placeholder='{title}.{ext}';nameTemplate.value='';const filenamePreview=text('next-media-filename-preview','');const priority=select('next-media-priority',[['normal','Normal'],['high','High'],['low','Low']]);const folder=node('input','next-media-folder');folder.type='text';folder.dir='ltr';folder.value=inlineReview?.directory||directories||state.settings.downloadDirectory||'';
  let exactFilename='',nameValid=true,timingMode='now';if(restoredConfig){selectedMode=modes.includes(restoredConfig.mode)?restoredConfig.mode:selectedMode;mode.value=selectedMode;folder.value=restoredConfig.folder;nameTemplate.value=restoredConfig.template;priority.value=restoredConfig.priority}const selected=()=>formats.find(x=>x.id===selectedFormat);
  const outputBitrate=select('next-media-output-bitrate',[['0','Encoder default'],['128','128 kbps'],['192','192 kbps'],['256','256 kbps'],['320','320 kbps']]);outputBitrate.dir='ltr';const includeMeta=node('input');includeMeta.type='checkbox';includeMeta.checked=true;const embedArt=node('input');embedArt.type='checkbox';
  const processRequest=()=>({...selected()?.process,directory:chosenFolder(),namingTemplate:nameTemplate.value.trim(),priority:priority.value,audioBitrateKbps:Number(outputBitrate.value)||0,includeMetadata:includeMeta.checked,embedArtwork:embedArt.checked&&!artField.hidden});
  const canHold=()=>{const f=formats.find(x=>x.id===selectedFormat);try{const u=new URL(urlInput.value);return typeof api?.HoldResolvedMedia==='function'&&result.source==='wikimedia'&&u.hostname==='commons.wikimedia.org'&&!u.search&&!u.hash&&f?.canHold===true&&f.downloadable&&!f.processingRequired&&f.sizeBytes>0}catch{return false}};
  const organization=window.ywdFolderOrganization?.make(()=>folder.value.trim(),()=>exactFilename,()=>{changed();syncDestination()});
  const chosenFolder=()=>organization?.value()??folder.value.trim();
  const validFolder=()=>organization?.valid()??true;
  // Processing reads the already reviewed destination from the same input instance.
  folder.ywdChosenDirectory=chosenFolder;folder.ywdDirectoryValid=validFolder;
  function syncDestination(){organization?.render();folder.title=folder.value;const shown=chosenFolder(),segments=shown.split(/[\\/]+/).filter(Boolean);folderDisplay.replaceChildren();const tail=segments.slice(-2).join(' / ');folderDisplay.append(icon('folder'));if(segments.length>2){const volume=/^[A-Za-z]:/.test(shown)?segments[0]+' / ':shown.startsWith('\\\\')?'\\\\'+segments[0]+' / ':'';const prefix=node('span','',volume+'… / ');prefix.className='next-media-folder-prefix';folderDisplay.append(prefix)}const suffix=node('span','',tail||shown);suffix.className='next-media-folder-tail';folderDisplay.append(suffix);folderDisplay.title=shown;folder.title=shown;if(pathRow?.ywdDisclosure){const summary=pathRow.ywdDisclosure.querySelector('summary');summary.textContent=organization.mode.value==='direct'?'Folder organization':('Folder organization: '+(validFolder()?chosenFolder():'Invalid subfolder'));summary.title=chosenFolder()}dl.disabled=busy||!selectedFormat||!nameValid||!validFolder()||(timingMode==='list'&&!canHold());folder.dispatchEvent(new Event('ywd:destination-update'))}
  const dl=button('next-media-download','Download now',async()=>{
   if(!savedToken||!selectedFormat||busy||submittingSingle||!nameValid||!validFolder()||(timingMode==='list'&&!canHold()))return;
   const owner=inlineReview,token=savedToken;let locked=[];submittingSingle=true;busy=true;dl.disabled=true;
   if(owner){const body=output.querySelector('#next-media-review-body');if(body)body.inert=true;locked=[owner.back,owner.dialog.querySelector('[data-paste-dismiss]'),output.querySelector('#next-media-review-close')].filter(Boolean);for(const b of locked)b.disabled=true;owner.dialog.setAttribute('aria-busy','true')}
   try{const f=selected();const id=f?.process?(await call('StartMediaProcessing',savedToken,processRequest()))?.id:timingMode==='list'?await call('HoldResolvedMedia',savedToken,selectedFormat,chosenFolder(),nameTemplate.value.trim(),priority.value):typeof api?.AddResolvedMediaWithOptions==='function'?await call('AddResolvedMediaWithOptions',savedToken,selectedFormat,chosenFolder(),nameTemplate.value.trim(),priority.value):await call('AddResolvedMedia',savedToken,selectedFormat,chosenFolder());if(!id)throw Error('Download was not added.');if(f?.process)void window.ywdMediaParentsUpdate?.();const context=owner?.context;if(owner!==inlineReview||token!==savedToken){report('Media download added to your downloads.');return}stop('Media download added.');report('Media download added to your downloads.');if(context?.onAccepted){restoreInline();context.onAccepted(id);return}if(inlineReview)finishInline(false);if(playlistReview.length){playlistReview.shift();if(playlistReview.length){busy=false;reviewNext()}else status.textContent='Collection review finished.'}else switchView('all')}
   catch(e){if(owner!==inlineReview||token!==savedToken)return;const message=error(e);const duplicate=/^YWD_DUPLICATE:([0-9a-f]{32}|-)$/.exec(message);status.textContent=duplicate?'A download with this media identity or filename already exists. Choose a different quality, filename, or explicitly keep another copy.':message;dl.disabled=false;
    if(duplicate&&!selected()?.process&&timingMode==='now'&&typeof api?.KeepResolvedMediaCopy==='function'){
     document.querySelector('#next-media-duplicate')?.remove();const prompt=node('div','next-media-duplicate');prompt.className='next-rule-confirm';
     prompt.append(button('','Skip',()=>prompt.remove()),button('','Keep a separate copy',async()=>{if(busy||!nameValid||!validFolder())return;busy=true;try{const id=await call('KeepResolvedMediaCopy',savedToken,selectedFormat,chosenFolder(),nameTemplate.value.trim(),priority.value);if(!id)throw Error('Download was not added.');const context=inlineReview?.context;stop('Media download added.');if(context?.onAccepted){restoreInline();context.onAccepted(id);return}if(inlineReview)finishInline(false);switchView('all')}catch(e){status.textContent=error(e)}finally{busy=false}},true));
     if(duplicate[1]!=='-')prompt.append(button('','Open existing download',()=>switchView('all',()=>{selectOnly(duplicate[1]);renderList()})));
     (output.querySelector('#next-media-review-body')||output).append(prompt);
    }
   }
   finally{submittingSingle=false;for(const b of locked)b.disabled=false;owner?.dialog.removeAttribute('aria-busy');if(owner===inlineReview&&token===savedToken){busy=false;const body=output.querySelector('#next-media-review-body');if(body)body.inert=false;syncDestination()}}
  },true);
  const browse=button('next-media-browse','Change',async()=>{const token=savedToken;try{const path=await call('ChooseDirectory');if(path&&token===savedToken&&folder.isConnected){changed();folder.value=path;directories=path;syncDestination()}}catch(e){status.textContent=error(e)}});
  const previousByMode=new Map();if(restoredConfig)previousByMode.set(restoredConfig.mode,restoredConfig.format);
  // Page complete choices instead of scrolling a strip of partially clipped
  // text. Page widths come from the actual localized, font-settled buttons;
  // hidden choices become visible through the dedicated previous/next targets,
  // or through keyboard navigation across the entire radio group.
  function choiceRail(id,title,options,value,choose){
   const group=node('div',id);group.className='next-choice-rail';group.setAttribute('role','radiogroup');group.setAttribute('aria-label',title);
   if(options.length===1){const readonly=node('span','',options[0][1]);readonly.className='next-choice-static';if(/^\d/.test(options[0][1]))readonly.dir='ltr';group.append(readonly);return group}
   const optionsRail=node('div');optionsRail.className='next-choice-options';group.append(optionsRail);
   const items=[];for(const [v,caption] of options){const b=button('',caption,()=>{const focused=document.activeElement===b;choose(v);if(focused)document.querySelector('#'+id+' [role=radio][aria-checked=true]')?.focus({preventScroll:true})});b.dataset.value=v;if(/^\d/.test(caption))b.dir='ltr';b.setAttribute('role','radio');b.setAttribute('aria-checked',String(v===value));b.tabIndex=v===value?0:-1;items.push(b);optionsRail.append(b)}
   const chosenIndex=Math.max(0,options.findIndex(([v])=>v===value));
   let pages=[[0,items.length]],pageIndex=0,layoutWidth=-1,drag=null,suppressClick=false,disposed=false;
   const previous=button('','‹',()=>movePage(-1)),next=button('','›',()=>movePage(1));previous.className=next.className='next-choice-scroll';previous.setAttribute('aria-label','Previous options');next.setAttribute('aria-label','Next options');group.prepend(previous);group.append(next);previous.hidden=next.hidden=true;
   const rtl=()=>getComputedStyle(group).direction==='rtl';
   const pageFor=index=>Math.max(0,pages.findIndex(([a,b])=>index>=a&&index<b));
   function showPage(index){
    pageIndex=Math.max(0,Math.min(pages.length-1,index));const [first,last]=pages[pageIndex];
    const focused=items.indexOf(document.activeElement);
    const pinned=chosenIndex<first||chosenIndex>=last;
    for(const [i,b] of items.entries()){const pin=pinned&&i===chosenIndex;b.hidden=(i<first||i>=last)&&!pin;b.style.order=pin?'-1':'';b.classList.toggle('next-choice-pinned',pin);b.tabIndex=i===chosenIndex?0:-1}
    previous.hidden=next.hidden=pages.length===1;
    previous.setAttribute('aria-disabled',String(pageIndex===0));next.setAttribute('aria-disabled',String(pageIndex===pages.length-1));
    previous.textContent=rtl()?'›':'‹';next.textContent=rtl()?'‹':'›';
    optionsRail.scrollLeft=0;group.dataset.firstChoice=String(first);group.dataset.lastChoice=String(last-1);group.dataset.pageCount=String(pages.length);
    // Keep an active keyboard target if a deliberate arrow/drag page change
    // puts a previously focused choice outside the page.
    if(focused>=0&&items[focused].hidden)items[chosenIndex]?.focus({preventScroll:true});
   }
   function movePage(delta){if(drag?.active)return;showPage(pageIndex+delta)}
   function layout(force=false){
    if(disposed||!group.isConnected||!group.clientWidth)return;const width=group.clientWidth;
    if(!force&&width===layoutWidth)return;
    const active=items.indexOf(document.activeElement);
    layoutWidth=width;group.classList.add('next-choice-measuring');previous.hidden=next.hidden=true;
    items.forEach(b=>{b.hidden=false;b.classList.remove('next-choice-long','next-choice-pinned');b.style.maxInlineSize='';b.style.order=''});optionsRail.style.minHeight='';
    // Measuring mode removes flex growth, so natural text widths (not the
    // residual V2 segment allocation) decide whether arrows are necessary.
    const sizes=items.map(b=>Math.ceil(b.getBoundingClientRect().width)),style=getComputedStyle(optionsRail);
    const gap=parseFloat(style.columnGap)||0,padding=(parseFloat(style.paddingLeft)||0)+(parseFloat(style.paddingRight)||0);
    const total=sizes.reduce((a,b)=>a+b,0)+gap*(sizes.length-1)+padding;
    pages=[[0,items.length]];
    if(total>width+.25){
     previous.hidden=next.hidden=false;
     const available=Math.max(1,optionsRail.clientWidth-padding-1);
     // If the current choice is outside the browsed page, keep that
     // actual selected chip pinned first. Reserve its width on every other
     // page; users never lose sight of what will be downloaded.
     const selectedWidth=Math.min(sizes[chosenIndex],Math.max(1,Math.floor(available*.48)));
     const otherCapacity=Math.max(1,available-selectedWidth-gap);
     const widths=sizes.map((size,i)=>{const max=i===chosenIndex?selectedWidth:otherCapacity;if(size>max){items[i].style.maxInlineSize=max+'px';items[i].classList.add('next-choice-long')}return Math.min(size,max)});
     let first=0,used=0;pages=[];
     for(let i=0;i<items.length;i++){
      const size=widths[i],proposed=used+(i>first?gap:0)+size;
      const pin=chosenIndex<first||chosenIndex>i?selectedWidth+gap:0;
      if(i>first&&proposed+pin>available){pages.push([first,i]);first=i;used=0}
      used+=(i>first?gap:0)+size;
     }
     pages.push([first,items.length]);
     // Reserving wrapped localized labels can otherwise change rail height
     // when browsing pages; measure the tallest actual option once.
     const block=(parseFloat(style.paddingTop)||0)+(parseFloat(style.paddingBottom)||0);optionsRail.style.minHeight=Math.ceil(Math.max(...items.map(b=>b.getBoundingClientRect().height))+block)+'px';
    }
    group.classList.remove('next-choice-measuring');group.classList.toggle('next-choice-paged',pages.length>1);showPage(pageFor(chosenIndex));
    if(active>=0&&document.activeElement!==items[chosenIndex])items[chosenIndex].focus({preventScroll:true});
   }
   // Size and language changes re-measure real labels. Dispose on replacement
   // so old rails cannot retain stale UI state or continue observing the DOM.
   const observer=typeof ResizeObserver==='function'?new ResizeObserver(()=>layout()):null;observer?.observe(group);
   const locale=new MutationObserver(()=>layout(true));locale.observe(document.documentElement,{attributes:true,attributeFilter:['dir','lang']});
   const labels=new MutationObserver(()=>{requestAnimationFrame(()=>layout(true))});items.forEach(b=>labels.observe(b,{characterData:true,childList:true,subtree:true}));
   const fontsLoaded=()=>layout(true);document.fonts?.addEventListener?.('loadingdone',fontsLoaded);document.fonts?.ready?.then(fontsLoaded);
   group.ywdDisconnect=()=>{disposed=true;observer?.disconnect();locale.disconnect();labels.disconnect();document.fonts?.removeEventListener?.('loadingdone',fontsLoaded)};
   group.ywdLayout=()=>layout(true);
   optionsRail.addEventListener('keydown',e=>{const i=items.indexOf(e.target);if(i<0||!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','Home','End'].includes(e.key))return;e.preventDefault();const step=e.key==='ArrowRight'?(rtl()?-1:1):e.key==='ArrowLeft'?(rtl()?1:-1):e.key==='ArrowDown'?1:-1;const target=e.key==='Home'?0:e.key==='End'?items.length-1:(i+step+items.length)%items.length;choose(options[target][0]);document.querySelector('#'+id+' [role=radio][aria-checked=true]')?.focus({preventScroll:true})});
   optionsRail.addEventListener('wheel',e=>{if(pages.length>1&&(e.shiftKey||Math.abs(e.deltaX)>Math.abs(e.deltaY))&&(e.deltaX||e.deltaY)){e.preventDefault();movePage((e.deltaX||e.deltaY)>0?(rtl()?-1:1):(rtl()?1:-1))}},{passive:false});
   optionsRail.addEventListener('pointerdown',e=>{if(e.button!==0||pages.length<=1)return;drag={id:e.pointerId,x:e.clientX,y:e.clientY,start:pageIndex,active:false}});
   optionsRail.addEventListener('pointermove',e=>{if(!drag||drag.id!==e.pointerId)return;const dx=e.clientX-drag.x,dy=e.clientY-drag.y;if(!drag.active){if(Math.abs(dy)>8&&Math.abs(dy)>Math.abs(dx)){drag=null;return}if(Math.abs(dx)<=5||Math.abs(dx)<Math.abs(dy))return;drag.active=true;optionsRail.setPointerCapture(e.pointerId);optionsRail.classList.add('dragging')}const distance=rtl()?dx:-dx;const steps=Math.sign(distance)*Math.ceil(Math.abs(distance)/Math.max(80,optionsRail.clientWidth*.6));showPage(drag.start+steps);e.preventDefault()});
   const finishDrag=e=>{if(!drag||drag.id!==e.pointerId)return;suppressClick=drag.active;drag=null;optionsRail.classList.remove('dragging');if(optionsRail.hasPointerCapture(e.pointerId))optionsRail.releasePointerCapture(e.pointerId);if(suppressClick)setTimeout(()=>{suppressClick=false},0)};
   optionsRail.addEventListener('pointerup',finishDrag);optionsRail.addEventListener('pointercancel',finishDrag);optionsRail.addEventListener('pointerleave',()=>{if(drag&&!drag.active)drag=null});
   optionsRail.addEventListener('click',e=>{if(suppressClick){e.preventDefault();e.stopImmediatePropagation();suppressClick=false}},true);
   requestAnimationFrame(()=>layout(true));return group;
  }
  const contentsHost=node('div'),qualityHost=node('div'),formatHost=node('div');
  const fixedOutput=node('p','','');fixedOutput.className='p11-media-fixed-output';fixedOutput.hidden=true;info.append(fixedOutput);
  const isolatedValue=(value)=>{const span=node('bdi','',value);span.dir='ltr';span.dataset.noTranslate='';return span};
  const currentChoices=()=>formats.filter(f=>f.mode===selectedMode);
  const qualityKey=f=>f.process?.mode==='audio-only'?'Convert':f.mode==='audio-only'?(f.audioBitrateKbps?String(Math.round(f.audioBitrateKbps))+' kbps':f.bitrateKbps?String(Math.round(f.bitrateKbps))+' kbps':'Source quality'):(f.height?f.height+'p'+(f.fps>30?' · '+f.fps+' fps':''):'Source quality');
  let chosenQuality='',choiceRevision=0;const expandedQualities=new Set();let qualityMode='';const changed=()=>{choiceRevision++};
  function replaceRail(host,rail){host.firstElementChild?.ywdDisconnect?.();host.replaceChildren(rail);rail.ywdLayout?.()}
  const refreshRails=()=>{
   const options=currentChoices(),f=options.find(x=>x.id===selectedFormat);if(!f)return;exactToggle.hidden=options.length<=1;if(exactToggle.hidden){exactField.hidden=true;qualityField.hidden=false;formatField.hidden=false;exactToggle.textContent='Choose exact stream'}
   const recs=(result.recommendations||[]).filter(r=>r.mode===selectedMode&&options.some(x=>x.id===r.formatId));
   // The recommendation kinds are aliases to frozen, eligible format IDs,
   // not extra qualities or a dynamic Auto policy (metadata.go). A selected
   // saved preset still resolves to its exact ID; derive the corresponding
   // quality from that ID rather than changing the stream.
   const qualityOptions=[...new Map(options.map(x=>[qualityKey(x),qualityKey(x)])).entries()].sort(([a],[b])=>(parseFloat(a)||0)-(parseFloat(b)||0));
   const oneQuality=qualityOptions.length===1;
   chosenQuality=qualityKey(f);
   const subset=options.filter(x=>qualityKey(x)===chosenQuality);
   const publisherOriginal=x=>result.source==='wikimedia'&&x.id==='original'&&!x.process&&recs.some(r=>r.kind==='original'&&r.formatId===x.id);
   const extKey=x=>String(x.extension||'').toUpperCase()||'Original stream';
   const operation=x=>x.process?x.process.mode:'original';
   // Preserve the actual representations even when two choices share a
   // container name. Show the operation/codec only where needed to disambiguate.
   const formatKey=x=>extKey(x)+'|'+operation(x)+'|'+(x.process?'':(x.videoCodec||'')+'|'+(x.audioCodec||'')+'|'+(x.audioLanguage||''))+(publisherOriginal(x)?'|publisher-original':'');
   const labelsFor=new Map();for(const x of subset){if(labelsFor.has(formatKey(x)))continue;const ext=extKey(x),same=subset.filter(y=>extKey(y)===ext&&formatKey(y)!==formatKey(x));let caption=ext;
    if(same.length){const otherOperation=same.some(y=>operation(y)!==operation(x));if(otherOperation)caption+=' · '+(x.process?(x.process.mode==='merge'?'Combine':x.process.mode==='video-only'?'Video stream':'Convert'):'Original');const sameOperation=same.some(y=>operation(y)===operation(x));if(sameOperation){const codec=[x.videoCodec,x.audioCodec,x.audioLanguage].filter(Boolean).join(' / ');if(codec)caption+=' · '+codec}}
    if(publisherOriginal(x))caption='Keep original file';
    labelsFor.set(formatKey(x),caption);
   }
   const formatOptions=[...labelsFor];
   contentsField.hidden=modes.length===1;
   qualityField.hidden=oneQuality||!exactField.hidden;
   formatField.hidden=subset.length===1||!exactField.hidden;
   fixedOutput.replaceChildren();
   const fixed=[];const concreteRecommendation=recs.find(r=>r.kind==='recommended'&&r.formatId===selectedFormat);
   if(modes.length===1)fixed.push({label:friendlyModes[selectedMode]||selectedMode});
   if(oneQuality)fixed.push({label:qualityKey(f),numeric:/^\d/.test(qualityKey(f))});
   if(subset.length===1){
    if(publisherOriginal(f)){fixed.push({label:'Keep original file'});fixed.push({label:extKey(f),numeric:true});if(f.sizeBytes>0)fixed.push({label:formatSize(f.sizeBytes),numeric:true})}
    else fixed.push({label:formatOptions[0][1],numeric:true})
   }if(concreteRecommendation&&formatOptions.length===1)fixed.push({label:'Recommended'});
   for(const [i,x] of fixed.entries()){if(i)fixedOutput.append(document.createTextNode(' · '));fixedOutput.append(x.numeric?isolatedValue(x.label):node('span','',x.label))}
   fixedOutput.hidden=!fixed.length;grid.classList.toggle('p11-static-grid',contentsField.hidden&&qualityField.hidden&&formatField.hidden);
   replaceRail(contentsHost,choiceRail('next-media-contents-choices','Media type',modes.map(m=>[m,friendlyModes[m]||m]),selectedMode,v=>{changed();previousByMode.set(selectedMode,selectedFormat);selectedMode=v;mode.value=v;chosenQuality='';pick()}));
   const oldQualityList=qualityHost.querySelector('#next-media-quality-choices');
   const lastScroll=qualityMode===selectedMode?(oldQualityList?.scrollTop||0):0;
   qualityMode=selectedMode;
   const qualities=node('div');
   qualities.id='next-media-quality-choices';
   qualities.classList.toggle('quality-expanded',expandedQualities.has(selectedMode));
   qualities.setAttribute('role','radiogroup');
   qualities.setAttribute('aria-label',document.documentElement.lang==='fa'?'کیفیت':'Quality');
   for(const [value] of qualityOptions.slice().reverse()){
    const row=node('label'),radio=node('input');
    radio.type='radio';radio.name='review-quality';radio.value=value;
    radio.checked=value===chosenQuality;
    const eligible=options.filter(x=>qualityKey(x)===value);
    const target=eligible.find(x=>x.id===selectedFormat)||eligible.find(x=>formatKey(x)===formatKey(f))||eligible.find(x=>x.recommended)||eligible[0];
    row.append(radio,isolatedValue(value),isolatedValue([...new Set(eligible.map(extKey))].join(' / ')));
    row.append(target.sizeBytes>0?isolatedValue((target.sizeEstimated?'≈ ':'')+formatSize(target.sizeBytes)):node('span','','Size unknown'));
    radio.onchange=()=>{
     if(!radio.checked)return;
     changed();selectedFormat=fmt.value=target.id;updateSize();refreshRails();
     const checked=qualityHost.querySelector('input:checked');
     checked?.focus({preventScroll:true});
     checked?.closest('label')?.scrollIntoView({block:'nearest',inline:'nearest'});
    };
    qualities.append(row);
   }
   const more=button('next-media-more-qualities',expandedQualities.has(selectedMode)?'Fewer qualities':'More qualities',()=>{
    const expanded=!expandedQualities.has(selectedMode);
    if(expanded)expandedQualities.add(selectedMode);else expandedQualities.delete(selectedMode);
    qualities.classList.toggle('quality-expanded',expanded);
    more.setAttribute('aria-expanded',String(expanded));
    more.textContent=expanded?'Fewer qualities':'More qualities';
    if(!expanded)qualities.querySelector('input:checked')?.closest('label')?.scrollIntoView({block:'nearest',inline:'nearest'});
   });
   more.className='next-media-more-qualities';
   more.hidden=qualityOptions.length<=3;
   more.setAttribute('aria-controls',qualities.id);
   more.setAttribute('aria-expanded',String(expandedQualities.has(selectedMode)));
   qualityHost.replaceChildren(qualities,more);
   qualities.scrollTop=lastScroll;
   requestAnimationFrame(()=>{if(!qualities.isConnected)return;const row=qualities.querySelector('input:checked')?.closest('label');if(row){const r=row.getBoundingClientRect(),q=qualities.getBoundingClientRect();if(r.bottom>q.bottom)qualities.scrollTop+=r.bottom-q.bottom+2;else if(r.top<q.top)qualities.scrollTop-=q.top-r.top+2;}});
   const picker=node('select');
   picker.id='next-media-container-choices';picker.dataset.nativeSelect='';
   picker.setAttribute('aria-label',document.documentElement.lang==='fa'?'قالب فایل':'Format');
   for(const stream of subset){
    const sourceCodecs=[selectedMode!=='audio-only'&&stream.videoCodec,selectedMode!=='video-only'&&stream.audioCodec]
     .filter(codec=>codec&&codec!=='none').join(' / ');
    const fa=document.documentElement.lang==='fa';
    const codecs=sourceCodecs&&stream.process?(fa?'منبع ':'Source ')+sourceCodecs:sourceCodecs;
    const output=stream.process?.mode==='audio-only'?(fa?'تبدیل به ':'Convert to ')+extKey(stream):extKey(stream);
    const caption=[output,publisherOriginal(stream)?(document.documentElement.lang==='fa'?'فایل اصلی':'Keep original file'):'',codecs,selectedMode!=='video-only'&&stream.audioLanguage,
      stream.sizeBytes>0?(stream.sizeEstimated?'≈ ':'')+formatSize(stream.sizeBytes):''].filter(Boolean).join(' · ');
    const duplicate=Array.from(picker.options).some(o=>o.text===caption);
    picker.add(new Option(duplicate?caption+' · #'+(picker.length+1):caption,stream.id));
   }
   picker.value=selectedFormat;
   picker.onchange=()=>{
    if(!subset.some(x=>x.id===picker.value))return;
    changed();selectedFormat=fmt.value=picker.value;updateSize();refreshRails();
    formatHost.querySelector('.select-trigger')?.focus();
   };
   formatHost.replaceChildren(picker);themeSelect(picker);
  };
  function pick(){const options=currentChoices();fmt.replaceChildren(...options.map(f=>new Option((f.recommended?'Recommended · ':'')+(f.label||[f.height?f.height+'p':'',f.extension].filter(Boolean).join(' ')),f.id)));const recs=(result.recommendations||[]).filter(r=>r.mode===selectedMode&&options.some(f=>f.id===r.formatId));preferenceField.hidden=true;recommendation.replaceChildren(new Option('Manual format',''),...recs.map(r=>new Option(({recommended:'Recommended compatible',compatible:'Compatible original',original:'Original stream','best-quality':'Best available'}[r.kind]||r.kind),r.formatId)));const recommended=recs.find(r=>r.kind==='recommended');const remembered=previousByMode.get(selectedMode);if(remembered&&options.some(f=>f.id===remembered))fmt.value=remembered;else if(recommended){fmt.value=recommended.formatId;recommendation.value=recommended.formatId}else{const native=options.find(f=>!f.process);if(native)fmt.value=native.id}selectedFormat=fmt.value;updateSize();refreshRails()}
  let namingSequence=0;
  function updateName(){const token=savedToken,current=++namingSequence;if(typeof api?.[selected()?.process?'PreviewMediaProcessingFilename':'PreviewMediaFilename']!=='function'){filenamePreview.textContent='Filename is determined from the source.';exactFilename='';nameValid=true;syncDestination();return}nameValid=false;exactFilename='';filenamePreview.textContent='Checking filename…';filenamePreview.removeAttribute('data-no-translate');filenamePreview.removeAttribute('title');syncDestination();Promise.resolve(selected()?.process?call('PreviewMediaProcessingFilename',token,processRequest()):call('PreviewMediaFilename',token,selectedFormat,nameTemplate.value.trim())).then(name=>{if(current===namingSequence&&token===savedToken&&filenamePreview.isConnected){filenamePreview.textContent=name;filenamePreview.setAttribute('data-no-translate','');exactFilename=name;filenamePreview.title=name;nameValid=true;syncDestination()}}).catch(e=>{if(current===namingSequence&&token===savedToken&&filenamePreview.isConnected){filenamePreview.textContent=error(e);exactFilename='';nameValid=false;syncDestination()}})}
  // Keep the entire numeric/unit or codec run in its own LTR isolation.
  // Localized templates may put the value before or after their caption;
  // the existing locale catalogue decides the natural sentence order.
  function renderSizeCaption(f){
   const locale=(document.documentElement.lang||'en').split('-')[0];
   const words=window.ywdNextLocaleCopy?.[locale];
   const addTemplate=(key,token,value)=>{
    const template=words?.get(key)||key,parts=template.split('{'+token+'}');
    for(const [i,part] of parts.entries()){if(i)size.append(isolatedValue(value));if(part)size.append(document.createTextNode(part))}
   };
   size.replaceChildren();size.dataset.noTranslate='';
   if(f?.sizeBytes){
    const value=formatSize(f.sizeBytes);
    if(f.sizeEstimated||f.processingRequired)addTemplate('Estimated size: {size}','size',value);
    else size.append(isolatedValue(value));
   }else size.append(document.createTextNode(words?.get('Size unknown')||'Size unknown'));
   if(f?.process){
    size.append(document.createTextNode(' · '));
    if(f.process.mode==='audio-only')addTemplate('Converts to {format}','format',f.extension.toUpperCase());
    else {const key=f.process.mode==='merge'?'Combines video and audio':'Copies video stream';size.append(document.createTextNode(words?.get(key)||key))}
   }
  }
  const metricLocale=new MutationObserver(()=>renderSizeCaption(selected()));
  metricLocale.observe(document.documentElement,{attributes:true,attributeFilter:['lang','dir']});
  output.ywdDisconnectMetric=()=>metricLocale.disconnect();
  function updateSize(){
   const stream=selected();
   let metric=info.querySelector('.review-metric');
   if(!metric){metric=node('span');metric.className='review-metric';byline.append(metric)}
   metric.replaceChildren(stream?.sizeBytes>0?isolatedValue((stream.sizeEstimated?'≈ ':'')+formatSize(stream.sizeBytes)):node('span','','Size unknown'));
   if(inlineReview)inlineReview.heading.textContent=selectedMode==='audio-only'?'Save audio':selectedMode==='video-only'?'Save video only':'Save video';updateTiming();document.querySelector('#next-media-duplicate')?.remove();const f=formats.find(x=>x.id===selectedFormat);renderSizeCaption(f);processFields.hidden=!f?.process;bitrateField.hidden=!f?.process||f.process.mode!=='audio-only'||['flac','wav'].includes(f.extension);if(bitrateField.hidden)outputBitrate.value='0';artField.hidden=!f?.process||f.process.mode!=='audio-only'||!['mp3','m4a'].includes(f.extension)||!safeArtwork(result.thumbnail);if(artField.hidden)embedArt.checked=false;formatDetails.textContent=[f?.height?f.height+'p':'',f?.fps?f.fps+' fps':'',f?.extension?.toUpperCase(),f?.videoCodec,f?.audioCodec,f?.audioLanguage,f?.audioBitrateKbps?f.audioBitrateKbps+' kbps':f?.bitrateKbps?f.bitrateKbps+' kbps':''].filter(Boolean).join(' · ');if(f?.process)formatDetails.textContent='Source codecs: '+[f.videoCodec,f.audioCodec].filter(Boolean).join(' · ')+' · Output: '+f.extension.toUpperCase();dl.disabled=!selectedFormat||typeof api?.[f?.process?'PreviewMediaProcessingFilename':'PreviewMediaFilename']==='function';updateName()}
  mode.addEventListener('change',()=>{changed();previousByMode.set(selectedMode,selectedFormat);selectedMode=mode.value;chosenQuality='';pick()});fmt.addEventListener('change',()=>{changed();selectedFormat=fmt.value;recommendation.value='';chosenQuality='';updateSize();refreshRails()});recommendation.addEventListener('change',()=>{changed();if(recommendation.value){fmt.value=recommendation.value;selectedFormat=fmt.value;chosenQuality='';updateSize();refreshRails()}});
  const grid=node('div');grid.className='next-media-choice-grid';const preferenceField=label('Format preference',recommendation);preferenceField.hidden=true;mode.hidden=true;const contentsField=label('Contents',contentsHost),qualityField=node('div'),formatField=label('Format',formatHost);qualityField.className='next-field';qualityField.append(node('span','','Quality'),qualityHost);grid.append(contentsField,qualityField,formatField,mode);const pathRow=node('div');pathRow.className='next-path next-media-destination';const folderWrap=node('div');folderWrap.className='next-media-folder-wrap';const folderDisplay=node('div');folderDisplay.className='next-media-folder-display';folderDisplay.setAttribute('aria-hidden','true');folderDisplay.dir='ltr';folderWrap.append(folder,folderDisplay);const folderLabel=label('Save to',folderWrap);folder.id='next-media-folder';folderLabel.htmlFor=folder.id;pathRow.append(folderLabel,browse);folder.addEventListener('input',event=>{if(event.isTrusted)changed();syncDestination()});
  const advanced=node('details');advanced.className='next-tools';advanced.id='next-media-advanced';const technical=node('details');technical.className='next-media-technical';technical.append(node('summary','','Technical details'),formatDetails);const exactField=label('Exact stream',fmt);exactField.id='next-media-exact-field';const exactToggle=button('next-media-exact-toggle','Choose exact stream',()=>{const exact=exactField.hidden;exactField.hidden=!exact;qualityField.hidden=exact;formatField.hidden=exact;exactToggle.textContent=exact?'Use automatic selection':'Choose exact stream';if(exact)fmt.focus();else{chosenQuality='';refreshRails()}});exactField.hidden=true;const processFields=node('div','next-media-process-fields');processFields.className='next-media-process-options';const bitrateField=label('Output bitrate (does not improve source quality)',outputBitrate),metaField=label('Include available audio or video metadata',includeMeta),artField=label('Embed available cover artwork',embedArt);metaField.classList.add('next-media-check-field');artField.classList.add('next-media-check-field');processFields.append(bitrateField,metaField,artField);advanced.append(node('summary','','More options'),preferenceField,exactToggle,exactField,label('Naming template (optional)',nameTemplate),label('Priority',priority),processFields,technical);filenamePreview.classList.add('next-media-output-name');filenamePreview.dir='ltr';
  const fileRow=node('div');fileRow.className='p11-media-filename';const rename=button('next-media-rename','Rename',()=>{advanced.open=true;nameTemplate.focus()});fileRow.append(filenamePreview,rename);
  if(organization){const disclosure=node('details');disclosure.className='next-tools';disclosure.append(node('summary','','Folder organization'),organization.row,button('next-media-copy-folder','Copy folder path',()=>void copyPropertyValue(chosenFolder())));pathRow.ywdDisclosure=disclosure}
  if(result.subtitleLanguages?.length){advanced.append(text('', 'Source subtitle metadata: '+result.subtitleLanguages.map(x=>[x.language||x.code,x.automatic?'automatic':'provided'].filter(Boolean).join(' · ')).join(', ')+'. Subtitle download and embedding are unavailable in this candidate.'))}
  if(result.chapters?.length){advanced.append(text('',result.chapters.length+' source chapters identified. Chapter-range export is unavailable.'))}nameTemplate.addEventListener('input',()=>{changed();document.querySelector('#next-media-duplicate')?.remove();dl.disabled=true;updateName()});const footer=node('div');footer.className='next-media-confirm';const timing=node('details');timing.className='next-media-timing';const trigger=node('summary','','▾');trigger.setAttribute('aria-label','Choose download timing');const timingOptions=node('div');timingOptions.className='next-media-timing-menu';const nowOption=button('','Download now',()=>{timingMode='now';changed();updateTiming();syncDestination();timing.open=false;dl.focus()}),holdOption=button('','Add to list',()=>{if(canHold()){timingMode='list';changed();updateTiming();syncDestination();timing.open=false;dl.focus()}}),queueOption=button('','Add to queue',()=>{});queueOption.disabled=true;queueOption.title='Delayed media queue requires a verified durable source plan.';const timingReason=text('next-media-timing-reason','');timingOptions.append(nowOption,holdOption,queueOption,timingReason);timing.append(trigger,timingOptions);function updateTiming(){const holdAvailable=canHold();holdOption.disabled=!holdAvailable;holdOption.title=holdAvailable?'Save for manual start':'Unavailable: this source cannot be safely resolved again at start.';timingReason.textContent=holdAvailable?'Scheduled media is not supported for this source.':'Deferred or scheduled media is unavailable for this source.';if(!holdAvailable&&timingMode==='list'){status.dataset.timingConflict='true';status.textContent='This format cannot be started later. Choose Download now explicitly or select a format that supports Add to list.'}else if(status.dataset.timingConflict){delete status.dataset.timingConflict;status.textContent=''}timing.hidden=!holdAvailable&&timingMode==='now';if(timing.hidden)timing.open=false;dl.textContent=timingMode==='list'?'Add to list':'Download now';}const split=node('div');split.className='next-media-split';split.append(dl,timing);footer.append(size,button('next-media-review-close','Cancel',()=>inlineReview?finishInline(false):switchView('all')),split);const destination=node('section');destination.className='p11-media-destination';destination.append(pathRow,fileRow);if(pathRow.ywdDisclosure)destination.append(pathRow.ywdDisclosure);output.append(grid,destination,advanced,footer);arrangeMediaReview(footer);pick();
  presetApply=async p=>{
   if(!p||!savedToken)return;const token=savedToken,revision=choiceRevision;
   try{const id=await call('MatchMediaPreset',token,p);if(token!==savedToken||revision!==choiceRevision||!fmt.isConnected)return;
    const candidate=formats.find(f=>f.id===id);if(!candidate)throw Error('Preset does not match an available stream.');
    selectedMode=candidate.mode;mode.value=selectedMode;pick();fmt.value=id;selectedFormat=id;chosenQuality='';refreshRails();
    nameTemplate.value=p.namingTemplate||'';if(p.directory&&!inlineReview?.directory)folder.value=p.directory;updateSize();status.textContent='Preset '+p.name+' applied to an available source format. Review and confirm.'
   }catch(e){if(token===savedToken)status.textContent=error(e)+'. Review the current options.'}
  };
  if(!restoredConfig){const explicit=preferredPreset;preferredPreset=null;if(explicit)presetApply(explicit);else if(api?.ListMediaPresets){const token=savedToken,revision=choiceRevision;void call('ListMediaPresets').then(data=>{if(token!==savedToken||revision!==choiceRevision||!fmt.isConnected)return;const preset=data?.presets?.find(p=>p.id===data.defaultId);if(preset)presetApply?.(preset)}).catch(()=>{})}}
  if(api?.MediaProcessingTools&&api?.ChooseMediaProcessingTool&&preparedProcessing.length===0){
   const setup=node('details');setup.className='next-media-technical';setup.append(node('summary','','Optional processing tools'));const setupStatus=text('','Select trusted installed FFmpeg and ffprobe to enable compatible processing.');setup.append(setupStatus);
   for(const kind of ['ffmpeg','ffprobe'])setup.append(button('','Choose '+kind,async()=>{const token=savedToken;try{const path=await call('ChooseMediaProcessingTool',kind);if(!path||token!==savedToken)return;const found=await processingFormats(result,token,()=>token===savedToken);if(token!==savedToken)return;if(!found.length){setupStatus.textContent='Compatible processing is not yet available.';return}const prior={mode:selectedMode,format:selectedFormat,folder:folder.value,template:nameTemplate.value,priority:priority.value};preparedProcessing=found;renderMedia(null,prior)}catch(e){if(token===savedToken)setupStatus.textContent=error(e)}}));advanced.append(setup);
  }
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
 function restoreInline(preserveResolution=false){
  if(!inlineReview)return;const previous=inlineReview;inlineReview=null;
  stop('',!preserveResolution);previous.dialog.classList.remove('next-inline-media');previous.form.classList.remove('next-inline-media-form');
  previous.back?.remove();previous.region.remove();media.prepend(sourceRow,status,output);
  previous.heading.textContent=previous.headingText;previous.description.textContent=previous.descriptionText;
  if(previous.dialog.open)requestAnimationFrame(()=>document.querySelector('#add-url')?.focus());
 }
 function finishInline(returnToLinks=false,acceptedID='',preserveResolution=false){
  const dialog=inlineReview?.dialog,context=inlineReview?.context;if(!dialog)return;restoreInline(preserveResolution);
  if(acceptedID&&context?.onAccepted){context.onAccepted(acceptedID);return}
  if(!returnToLinks&&dialog.open)dialog.close();
 }
 window.ywdFinishInlineMedia=finishInline;
 window.ywdResetClosedInlineMedia=()=>Boolean(inlineReview&&!inlineReview.dialog.open&&(restoreInline(),true));
 $('add-dialog')?.addEventListener('close',window.ywdResetClosedInlineMedia);$('add-dialog')?.addEventListener('cancel',e=>{if(submittingSingle){e.preventDefault();e.stopImmediatePropagation()}},true);
 function mountInline(raw,context={}){
   const dialog=$('add-dialog'),form=$('add-form');if(!dialog?.open||!form||submittingSingle)return false;
   if(inlineReview)restoreInline();
   const heading=$('dialog-heading'),description=$('paste-heading-description');
   const region=node('section','next-inline-media-region');region.setAttribute('aria-label','Media configuration');
   const back=button('next-inline-media-back','Edit link',()=>finishInline(true));
   region.append(sourceRow,status,output);form.append(region);form.querySelector('.paste-heading')?.insertBefore(back,form.querySelector('.paste-heading [data-paste-dismiss]'));
   inlineReview={dialog,form,region,back,heading,description,headingText:heading.textContent,descriptionText:description.textContent,directory:$('add-directory')?.value.trim(),context};
   dialog.classList.add('next-inline-media');form.classList.add('next-inline-media-form');heading.textContent='Review media';description.textContent='';urlInput.value=raw;back.focus();return true;
 }
 function restorePlaylist(raw,context,collection,token,snapshot){if(mountInline(raw,context)){result=collection;savedToken=token;busy=false;status.textContent='';renderMedia(snapshot)}}
 async function route(raw,valid,context={}){
  if(typeof api?.ClassifyLink!=='function')return false;
  try{const classified=await call('ClassifyLink',raw);if(!valid()||!isMedia(classified))return false;
   if(inlineReview&&urlInput.value===raw)return true;
   if(!mountInline(raw,context))return false;
   void inspect();return true
  }catch(_){return false}
 }
 window.ywdApplyMediaPreset=p=>{if(presetApply)presetApply(p);else preferredPreset=p};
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
  try{const manual=await call('ListCollections')||[];let virtual=[],tags=[],categories=[];if(api?.ListVirtualCollections)virtual=await call('ListVirtualCollections')||[];if(api?.ListDownloadTags)tags=(await call('ListDownloadTags')||[]).map(t=>({...t,id:'tag:'+t.name,kind:'tag'}));if(api?.ListDownloadCategories)categories=(await call('ListDownloadCategories')||[]).map(t=>({...t,id:'category:'+t.name,kind:'category'}));collections=[...manual,...virtual,...tags,...categories];collectionInfo.textContent='';paintCollections()}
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
  const isOwned=c=>c.kind==='manual'||c.kind==='smart';
  const userCollections=collections.filter(isOwned), otherViews=collections.filter(c=>!isOwned(c));
  smartViews.hidden=!otherViews.length;
  if(!userCollections.length){const p=text('', 'No collections yet. Create one to organize your downloads.');p.classList.add('next-collection-empty');list.append(p)}
  const lanePositions=new Map([[list,0],[builtins,0]]);
  for(let i=0;i<collections.length;i++){
   const c=collections[i], lane=isOwned(c)?list:builtins,position=lanePositions.get(lane);lanePositions.set(lane,position+1);let entry=collectionCards.get(c.id);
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
   entry.article.classList.toggle('next-built-in-row',lane===builtins);
   if(lane.children[position]!==entry.article)lane.insertBefore(entry.article,lane.children[position]||null);
  }
  positionCollectionMenu();refreshCollectionCounts();
 }
 const collectionMembership=new WeakMap();
 function matchesCollection(c,item){if(c.kind!=='smart'){let ids=collectionMembership.get(c);if(!ids){ids=new Set(c.jobIds);collectionMembership.set(c,ids)}return ids.has(item.id)};const r=c.rule||{},statuses=r.statuses||[],types=r.fileTypes||[],needle=(r.query||'').toLowerCase();return (!statuses.length||statuses.includes(item.status)||(statuses.includes('waiting')&&(item.queueHeld||item.status==='queued'||item.status==='paused')))&&(!types.length||types.includes(fileType(item.fileName)))&&(!needle||[item.fileName,item.title,item.url].join(' ').toLowerCase().includes(needle))}
 function refreshCollectionCounts(){if(lastScope!=='collections')return;const jobs=logicalDownloads();for(const c of collections){const target=collectionCards.get(c.id)?.count;if(target){const n=jobs.filter(item=>matchesCollection(c,item)).length;const value=({smart:'Smart collection',manual:'Manual collection',virtual:'Built-in view',tag:'Tag',category:'Category'}[c.kind]||c.kind)+' · '+(historyTotalsUnknown()?'…':n)+(n===1?' file':' files');if(target.textContent!==value)target.textContent=value}}}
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
  const kinds=node('fieldset');kinds.className='collection-kinds';kinds.append(node('legend','','Type'));
  for(const opt of type.options){
   const radio=node('input');radio.type='radio';radio.name='collection-kind';radio.checked=opt.selected;radio.disabled=type.disabled;
   radio.onchange=()=>{type.value=opt.value;sync()};
   const choice=node('label');choice.append(radio,node('span','',opt.textContent),node('small','',opt.value==='manual'?'Choose entries yourself':'Filter existing downloads automatically'));kinds.append(choice);
  }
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
  form.append(node('h2','',existing?'Edit collection':'New collection'),label('Name',name),kinds,statusField,fileField,queryField,msg,row);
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
 let trafficRequest=0;
 async function loadTraffic(){const request=++trafficRequest;try{const next=await call('TrafficState');if(request!==trafficRequest)return false;traffic=next;mode.value=traffic.mode==='boost'?'maximum':traffic.mode;mode.hidden=false;mode.title='Future transfers · '+traffic.effectiveConcurrency+' concurrent files';themeSelect(mode);renderTrafficProfiles();return true}catch(_){return false}}
 const profileRegion=node('div','next-traffic-profiles');profileRegion.className='next-traffic-profiles';
 let refreshTrafficProfiles=null;
 function renderTrafficProfiles(){
  if(!traffic?.profiles)return;
  const wrap=document.querySelector(isV2()?'[data-setting-group="proxy"]':'[data-setting-group="connection"]');if(!wrap)return;
  if(profileRegion.parentElement!==wrap)wrap.append(profileRegion);
  if(refreshTrafficProfiles){refreshTrafficProfiles();window.ywdRenderTimedTraffic?.(profileRegion,traffic);return;}
  profileRegion.append(node('h2','','Bandwidth and traffic modes'),
   text('', 'Profiles apply to future transfers and never exceed your configured manual limits. Existing transfers are not interrupted.'),
   text('next-traffic-save-scope','Saving limits does not switch the active traffic mode or save general preferences.'));
  const current=text('next-traffic-active-profile','');current.setAttribute('role','status');
  const effective=node('div','next-traffic-effective');effective.setAttribute('role','status');
  const profileEdit=select('next-traffic-profile-edit',[['custom','Custom limits'],['background','Background limits']]);profileEdit.value='custom';
  profileRegion.append(current,effective,label('Edit limits',profileEdit));
  const fieldsSpec=[['concurrency','Concurrent files',1,8],['connections','Connections per file',1,64],
   ['speedLimitKiB','Per-file ceiling (KiB/s; 0 = unlimited)',0,1048576]];
  const keys=['custom','background'],groups={},inputs={};
  const committed={};let busy=false;
  const snapshot=fields=>Object.fromEntries(Object.entries(fields).map(([name,i])=>[name,i.type==='checkbox'?i.checked:Number(i.value)]));
  const fromSettings=cfg=>Object.fromEntries([...fieldsSpec.map(([name])=>[name,Number(cfg[name])]),['adaptive',Boolean(cfg.adaptive)]]);
  const dirty=key=>JSON.stringify(snapshot(inputs[key]))!==JSON.stringify(committed[key]);
  for(const key of keys){
   const group=node('fieldset');group.className='next-profile';group.append(node('legend','',key==='background'?'Background limits':'Custom limits'));
   const cfg=traffic.profiles[key];inputs[key]={};groups[key]=group;committed[key]=fromSettings(cfg);
   for(const [field,title,min,max] of fieldsSpec){const input=node('input');input.type='number';input.min=min;input.max=max;input.step=1;input.required=true;input.value=cfg[field];
    if(field==='speedLimitKiB')input.addEventListener('input',()=>input.setCustomValidity(Number(input.value)>0&&Number(input.value)<64?'Use 0 or at least 64 KiB/s.':''));
    inputs[key][field]=input;group.append(label(title,input));
   }
   const adaptive=node('input');adaptive.type='checkbox';adaptive.checked=Boolean(cfg.adaptive);inputs[key].adaptive=adaptive;
   group.append(label('Use adaptive connections within cap',adaptive));profileRegion.append(group);
  }
  const msg=text('next-traffic-feedback','');msg.setAttribute('role','status');
  const save=button('next-traffic-apply','Save custom limits',async()=>{
   const key=profileEdit.value;
   if(save.disabled||busy||!Object.values(inputs[key]).every(i=>i.reportValidity()))return;
   const draft=snapshot(inputs[key]);const profiles={...committed,[key]:draft};
   busy=true;update();msg.textContent='Saving…';
   try{await call('SetTrafficProfiles',profiles);committed[key]=draft;msg.textContent='Traffic limits saved.';await loadTraffic()}
   catch(e){msg.textContent=error(e)}finally{busy=false;update()}
  },true);
  const update=()=>{
   const key=profileEdit.value;
   for(const k of keys){groups[k].hidden=k!==key;for(const i of Object.values(inputs[k]))i.disabled=busy;}
   profileEdit.disabled=busy;profileEdit.dispatchEvent(new Event('ywd:select-refresh'));
   save.disabled=busy||!dirty(key)||!Object.values(inputs[key]).every(i=>i.checkValidity());
   const saveCopy=key==='background'?'Save background limits':'Save custom limits';
   if(save.dataset.scope!==key){save.dataset.scope=key;save.textContent=saveCopy}
   const activeMode=modeChoices.find(([id])=>id===(traffic.mode==='boost'?'maximum':traffic.mode))?.[1]||'Balanced';
   const currentCopy='Current traffic mode: '+activeMode;
   if(current.dataset.mode!==activeMode){current.dataset.mode=activeMode;current.textContent=currentCopy}
   window.ywdRenderEffectiveTraffic?.(effective,traffic);
  };
  profileEdit.addEventListener('change',()=>{msg.textContent='';update()});
  for(const key of keys)groups[key].addEventListener('input',()=>{msg.textContent='';update()});
  profileRegion.append(msg,save);
  refreshTrafficProfiles=()=>{
   if(!busy)for(const key of keys){const changed=dirty(key);committed[key]=fromSettings(traffic.profiles[key]);if(!changed)for(const [field,i] of Object.entries(inputs[key])){if(i.type==='checkbox')i.checked=committed[key][field];else i.value=committed[key][field]}}
   update();
  };
  update();window.ywdRenderTimedTraffic?.(profileRegion,traffic);
 }
 window.ywdRefreshTrafficState=loadTraffic;
 const trafficNote=node('div','next-traffic-note');trafficNote.className='next-traffic-note';trafficNote.hidden=true;
 const trafficNoteCopy=node('span');trafficNoteCopy.setAttribute('role','status');
 const trafficDismiss=button('','Dismiss',()=>hideTrafficNote());trafficNote.append(trafficNoteCopy,trafficDismiss);
 document.querySelector('.main').append(trafficNote);
 let trafficTimer=0;
 function hideTrafficNote(){clearTimeout(trafficTimer);trafficNote.hidden=true;}
 function showTrafficNote(message,failed=false){clearTimeout(trafficTimer);trafficNoteCopy.textContent=message;trafficNote.hidden=Boolean(document.querySelector('dialog[open]:not(.v2-queues-page)'));if(!failed)trafficTimer=setTimeout(hideTrafficNote,4000);}
 trafficNote.addEventListener('focusin',()=>clearTimeout(trafficTimer));trafficNote.addEventListener('focusout',e=>{if(!trafficNote.contains(e.relatedTarget))trafficTimer=setTimeout(hideTrafficNote,4000)});
 new MutationObserver(()=>{if(document.querySelector('dialog[open]:not(.v2-queues-page)'))hideTrafficNote()}).observe(document.body,{subtree:true,attributes:true,attributeFilter:['open']});
 mode.addEventListener('change',async()=>{if(mode.disabled)return;mode.disabled=true;const before=traffic?.mode||'balanced';try{await call('SetTrafficMode',mode.value);await loadTraffic();showTrafficNote('Traffic mode applies to future transfers. Active transfers are unchanged.')}catch(e){mode.value=before;showTrafficNote(error(e),true)}finally{mode.disabled=false;if(mode.isConnected)syncCustomSelect(mode)}});
 function mountTraffic(){
  let parent=document.querySelector('.v2-global-status');
  const nativeFooter=document.querySelector('.bottom-row');
  if(!parent&&root.dataset.interfaceDesign!=='v2'&&nativeFooter){parent=nativeFooter;nativeFooter.classList.add('next-original-status');document.querySelector('.main').append(nativeFooter)}
  const control=mode.closest('.select-control')||mode;
  if(parent&&control.parentElement!==parent){parent.append(control);void loadTraffic()}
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
  if(next==='collections'){heading.textContent='Collections';desc.textContent='Collections organize existing downloads without moving or deleting files.';void loadCollections()}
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
