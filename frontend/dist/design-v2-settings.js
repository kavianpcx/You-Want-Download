'use strict';
(() => {
 const root=document.documentElement;
 const by=id=>document.getElementById(id);
 const node=(tag,text,classes)=>{const e=document.createElement(tag);if(text)e.textContent=text;if(classes)e.className=classes;return e};
 const button=(copy,fn,classes='secondary-btn')=>{const b=node('button',copy,classes);b.type='button';b.addEventListener('click',fn);return b};
 const languageOrder=['fa','es','tr','ar','fr','de','ja','ko','zh-Hans'];
 const newCopy={
 'Interface design':['طراحی رابط','Diseño de interfaz','Arayüz tasarımı','تصميم الواجهة','Interface','Oberfläche','画面デザイン','인터페이스 디자인','界面设计'],
 'Original':['اصلی','Original','Orijinal','الأصلي','Original','Original','オリジナル','기존 디자인','原版'],
 'Version 2':['نسخهٔ ۲','Versión 2','Sürüm 2','الإصدار ٢','Version 2','Version 2','バージョン 2','버전 2','版本 2'],
 'Try Design Version 2':['امتحان طراحی نسخهٔ ۲','Probar diseño versión 2','Tasarım Sürüm 2’yi dene','جرّب تصميم الإصدار ٢','Essayer le design Version 2','Design Version 2 testen','デザイン バージョン 2 を試す','디자인 버전 2 사용해 보기','试用第二版设计'],
 'Back to Original design':['بازگشت به طراحی اصلی','Volver al diseño original','Orijinal tasarıma dön','العودة إلى التصميم الأصلي','Revenir au design original','Zum Originaldesign zurück','元のデザインに戻す','기존 디자인으로 돌아가기','恢复原版设计'],
 'Apply and restart':['اعمال و راه‌اندازی دوباره','Aplicar y reiniciar','Uygula ve yeniden başlat','تطبيق وإعادة التشغيل','Appliquer et redémarrer','Anwenden und neu starten','適用して再起動','적용 후 다시 시작','应用并重启'],
 'Search settings':['جستجوی تنظیمات','Buscar ajustes','Ayarlarda ara','البحث في الإعدادات','Rechercher un réglage','Einstellungen suchen','設定を検索','설정 검색','搜索设置'],
 'Keep':['نگه‌داشتن','Conservar','Koru','احتفاظ','Conserver','Behalten','保持','유지','保留'],
 'Revert':['بازگردانی','Revertir','Geri al','تراجع','Annuler','Zurücksetzen','元に戻す','되돌리기','还原'],
 'No settings found':['تنظیمی پیدا نشد','No se encontraron ajustes','Ayar bulunamadı','لم يتم العثور على إعدادات','Aucun réglage trouvé','Keine Einstellungen gefunden','設定が見つかりません','검색 결과 없음','找不到设置'],
 'Change interface design?':['طراحی رابط تغییر کند؟','¿Cambiar el diseño?','Arayüz tasarımı değişsin mi?','هل تريد تغيير تصميم الواجهة؟','Changer le design ?','Oberfläche wechseln?','画面デザインを変更しますか？','디자인을 바꾸시겠어요?','更换界面设计？'],
 'Manage startup, clipboard, browser and language preferences.':['تنظیم راه‌اندازی، کلیپ‌بورد، مرورگر و زبان.','Configura el inicio, el portapapeles, el navegador y el idioma.','Başlangıç, pano, tarayıcı ve dil ayarlarını yönet.','اضبط بدء التشغيل والحافظة والمتصفح واللغة.','Gérez le démarrage, le presse-papiers, le navigateur et la langue.','Start, Zwischenablage, Browser und Sprache einstellen.','起動、クリップボード、ブラウザー、言語を設定します。','시작, 클립보드, 브라우저 및 언어를 설정합니다.','管理启动、剪贴板、浏览器和语言设置。'],
 'Advanced':['پیشرفته','Avanzado','Gelişmiş','متقدم','Avancé','Erweitert','詳細','고급','高级'],
 'Files':['فایل‌ها','Archivos','Dosyalar','الملفات','Fichiers','Dateien','ファイル','파일','文件'],
 'Network':['شبکه','Red','Ağ','الشبكة','Réseau','Netzwerk','ネットワーク','네트워크','网络'],
 };
 function local(s){return window.ywdDesignV2LocaleCopy?.[root.lang]?.get(s)||newCopy[s]?.[languageOrder.indexOf(root.lang)]||s}
 function labels(){
  document.querySelectorAll('[data-v2-copy]').forEach(e=>{
   const text=local(e.dataset.v2Copy);
   if(e instanceof HTMLInputElement){e.placeholder=text;e.setAttribute('aria-label',text)} else if(e.textContent!==text)e.textContent=text;
  });
 }
 function own(e,s){e.dataset.v2Copy=s;return e}
 function showPicker(target,api) {
   const d=node('dialog',null,'v2-switch-dialog');
   d.setAttribute('aria-labelledby','v2-switch-title');
   const title=own(node('h2','Change interface design?'),'Change interface design?');title.id='v2-switch-title';
   const choice=own(node('p'),target==='v2'?'Version 2':'Original'), message=node('p',null,'v2-switch-error');
   message.setAttribute('role','alert');
   const foot=node('div',null,'v2-switch-actions');
   const cancel=button('Cancel',()=>d.close());
   const apply=own(button('Apply and restart',async()=>{
    cancel.disabled=apply.disabled=true;message.textContent='';
    try{if(typeof hasSettingsDraft==='function'&&hasSettingsDraft())throw new Error('Save or discard Settings changes before switching designs.');
      if(!api?.ApplyInterfaceDesign)throw new Error('Design switching requires the desktop app.');
      await api.ApplyInterfaceDesign(target);
    }catch(error){message.textContent=error?.message||String(error);cancel.disabled=apply.disabled=false;}
   },'primary-btn'),'Apply and restart');
   d.addEventListener('cancel',e=>{if(apply.disabled)e.preventDefault()});
   d.addEventListener('close',()=>d.remove(),{once:true});
   foot.append(cancel,apply);d.append(title,choice,message,foot);document.body.append(d);labels();d.showModal();cancel.focus();
 }
 function install(){
  if(!by('appearance-settings')||window.ywdQueueCompanion||window.ywdPropertiesCompanion)return;
  const existing=by('v2-design-picker'); if(existing){if(root.dataset.interfaceDesign!=='v2'||document.querySelector('.v2-settings-nav'))return; existing.remove();document.querySelector('.v2-update-design')?.remove();}
  const api=window.go?.main?.App, v2=root.dataset.interfaceDesign==='v2';
  for(let i=0;i<languageOrder.length;i++){const map=window.ywdDesignV2LocaleCopy?.[languageOrder[i]]||window.ywdLocaleCopy?.[languageOrder[i]];if(map)for(const [key,names] of Object.entries(newCopy))if(!map.has(key))map.set(key,names[i])}
  const choice=node('fieldset',null,'appearance-field');choice.id='v2-design-picker';
  choice.append(own(node('legend','Interface design'),'Interface design'));
  const options=node('div',null,'v2-interface-options');
  for(const [key,caption] of [['original','Original'],['v2','Version 2']]){
    const b=button('',()=>showPicker(key,api),'secondary-btn v2-design-option');
    const art=node('span',null,'v2-design-art v2-design-art-'+key);art.setAttribute('aria-hidden','true');
    const current=(v2?'v2':'original')===key;
    b.setAttribute('aria-pressed',String(current));if(current)b.disabled=true;
    b.append(art,own(node('span',caption),caption));options.append(b);
  }
  choice.append(options);
  if(v2)choice.append(own(button('Back to Original design',()=>showPicker('original',api)),'Back to Original design'));
  by('appearance-settings').prepend(choice);
  const update=node('section',null,'update-card v2-update-design');const copy=node('div',null,'update-copy');
  copy.append(own(node('h2',v2?'Interface design':'Try Design Version 2'),v2?'Interface design':'Try Design Version 2'));
  copy.append(own(button(v2?'Back to Original design':'Try Design Version 2',()=>showPicker(v2?'original':'v2',api)),v2?'Back to Original design':'Try Design Version 2'));
  update.append(copy);by('updates-screen').append(update);
  labels();new MutationObserver(labels).observe(root,{attributes:true,attributeFilter:['lang']});
  if(!v2){if(api?.InterfaceDesign)originalAppearance();return;}
  modernSettings();
 }
 function originalAppearance(){
  const tabs=document.querySelector('.setting-tabs'), container=by('settings-scroll'), panel=by('appearance-settings');
  if(!tabs||!container||!panel||tabs.querySelector('[data-settings-tab="appearance"]'))return;
  const section=node('div',null,'setting-group');section.dataset.settingGroup='appearance';section.hidden=true;
  const tab=own(node('button','Appearance','settings-tab'),'Appearance');
  tab.type='button';tab.dataset.settingsTab='appearance';tab.setAttribute('role','tab');tab.setAttribute('aria-selected','false');
  tabs.querySelector('[data-settings-tab="general"]').after(tab);
  if(document.readyState!=='loading'&&typeof window.ywdStartupReady!=='undefined')tab.addEventListener('click',()=>showSettingsTab('appearance'));
  section.append(panel);container.append(section);labels();
 }
 function modernSettings(){
  const tabs=document.querySelector('.setting-tabs'), container=by('settings-scroll'), form=by('settings-form');
  const group=k=>container.querySelector('[data-setting-group="'+k+'"]');
  const tab=k=>tabs.querySelector('[data-settings-tab="'+k+'"]');
  const styleSettings=by('appearance-settings');
  const currentAppearance=tab('appearance');
  const a=group('appearance')||node('div',null,'setting-group');a.dataset.settingGroup='appearance';a.hidden=true;container.append(a);a.append(styleSettings);
  const nav=node('div',null,'v2-settings-nav');tabs.before(nav);nav.append(tabs);
  const search=own(node('input'),'Search settings');search.type='search';nav.prepend(search);
  const missing=own(node('p','No settings found','v2-settings-no-results'),'No settings found');missing.hidden=true;container.append(missing);
  if(!currentAppearance){
   const appearance=own(node('button','Appearance','settings-tab'),'Appearance');
   appearance.type='button';appearance.dataset.settingsTab='appearance';appearance.setAttribute('role','tab');appearance.setAttribute('aria-selected','false');
   tab('general').after(appearance);
  }
  own(tab('save'),'Files');own(tab('proxy'),'Network');
  for(const [key,name] of [['general','settings'],['appearance','eye'],['downloads','download'],['save','folder'],['proxy','link']]){
   const item=tab(key), label=node('span',item.textContent), svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
   if(item.dataset.v2Copy){own(label,item.dataset.v2Copy);delete item.dataset.v2Copy;}
   svg.setAttribute('aria-hidden','true');
   const use=document.createElementNS('http://www.w3.org/2000/svg','use');use.setAttribute('href','#i-'+name);svg.append(use);item.replaceChildren(svg,label);
  }
  tab('connection').hidden=true;
  const initialShow=showSettingsTab;
  const heading=node('h2',null,'v2-settings-section-title'), subtitle=node('p',null,'v2-settings-section-subtitle');
  const sectionHeader=node('header',null,'v2-settings-section-header');sectionHeader.append(heading,subtitle);
  container.before(sectionHeader);
  const descriptions={
   general:'Manage startup, clipboard, browser and language preferences.',
   appearance:'Preview a look, then save to keep it.',
   downloads:'Settings apply to new downloads.',
   save:'Temporary parts and finished downloads go in the chosen folder.',
   proxy:'Proxy settings apply to future or resumed downloads, not transfers already in progress.'
  };
  let section='general';
  function paintSection(){heading.textContent=tab(section)?.textContent||'Settings';subtitle.textContent=local(descriptions[section]||'');}
  showSettingsTab=function(name){section=name==='connection'?'proxy':name;const result=initialShow(section);paintSection();return result};
  new MutationObserver(paintSection).observe(root,{attributes:true,attributeFilter:['lang']});
  paintSection();
  const controls=id=>{const item=by(id);return item.closest('.setting-card')};
  group('downloads').prepend(controls('settings-segments'));
  group('proxy').append(...group('connection').children);
  const advanced=node('details',null,'v2-settings-advanced');advanced.append(own(node('summary','Advanced'),'Advanced'),controls('settings-retries'));group('downloads').append(advanced);
  const nativeLanguages=by('appearance-language');
  const hidden=node('div');hidden.hidden=true;hidden.append(...nativeLanguages.querySelectorAll('label'));nativeLanguages.append(hidden);
  nativeLanguages.hidden=true;
  const language=node('select');language.id='v2-settings-language';language.setAttribute('aria-label','App language');language.setAttribute('data-native-select','');
  for(const field of hidden.querySelectorAll('input')){const opt=node('option',field.parentElement.querySelector('span').textContent);opt.value=field.value;opt.lang=field.value;language.append(opt)}
  language.value=root.lang;
  language.addEventListener('change',()=>{const field=[...hidden.querySelectorAll('input')].find(x=>x.value===language.value);if(field){field.checked=true;field.dispatchEvent(new Event('change',{bubbles:true}));void saveSettings();}});
  const languageRow=node('div',null,'setting-card');const instructions=node('div',null,'setting-info');instructions.append(node('h2','App language'),node('p','Change the interface language.'));languageRow.append(instructions,language);group('general').append(languageRow);
  new MutationObserver(()=>{language.value=root.lang}).observe(root,{attributes:true,attributeFilter:['lang']});
  const themeActions=node('div',null,'v2-switch-actions');themeActions.append(own(button('Revert',()=>{window.ywdAppearance?.discard();showSettingsDraft()}),'Revert'),own(button('Keep',()=>void saveSettings(),'primary-btn'),'Keep'));
  styleSettings.querySelector('fieldset.appearance-field:not(#v2-design-picker)').append(themeActions);
  const proxy=by('settings-proxy'), proxyDraft=proxy.cloneNode();proxyDraft.id='v2-proxy-draft';proxyDraft.dir='ltr';
  proxy.hidden=true;proxy.after(proxyDraft);proxyDraft.value=proxy.value;
  const mode=by('settings-network-mode');
  const refreshProxy=()=>{if(document.activeElement!==proxyDraft)proxyDraft.value=proxy.value;
   const opt=mode.querySelector('[value=combine]');if(opt){opt.disabled=Boolean(proxy.value.trim());mode.dispatchEvent(new Event('ywd:select-refresh'));}
  };
  proxyDraft.after(button('Apply',async ()=>{
   proxyDraft.setCustomValidity('');const value=proxyDraft.value.trim();
   if(value){
    try{const u=new URL(value);if(!['http:','https:','socks5:'].includes(u.protocol)||!u.hostname||u.username||u.password)throw Error();}
    catch{proxyDraft.setCustomValidity('Enter an HTTP, HTTPS or SOCKS5 URL without credentials.');proxyDraft.reportValidity();proxyDraft.setCustomValidity('');return;}
   }
   const old=proxy.value, oldMode=mode.value;proxy.value=value;
   if(value&&mode.value==='combine')mode.value='system';
   if(!(await saveSettings())){proxy.value=old;mode.value=oldMode;}
   if(document.activeElement!==proxyDraft)proxyDraft.value=proxy.value;
   refreshProxy();
  },'primary-btn'));
  proxyDraft.addEventListener('input',()=>proxyDraft.setCustomValidity(''));
  const speed=by('settings-speed-limit'), speedControl=node('div',null,'v2-speed-control'), speedToggle=node('input');speedToggle.type='checkbox';speedToggle.setAttribute('aria-label','Speed limit per file');
  const speedLabel=node('label','KiB/s','v2-speed-label');speedLabel.prepend(speedToggle);
  speed.before(speedControl);speedControl.append(speed,speedLabel);
  let speedPrevious=64;
  const speedSync=()=>{speedToggle.checked=Number(speed.value)>0;speed.disabled=!speedToggle.checked;};
  speedToggle.addEventListener('change',()=>{
   if(!speedToggle.checked&&Number(speed.value)>=64)speedPrevious=Number(speed.value);
   speed.value=String(speedToggle.checked?speedPrevious:0);speedSync();
  });
  speed.addEventListener('change',()=>{speed.setCustomValidity(Number(speed.value)!==0&&Number(speed.value)<64?'Set at least 64 KiB/s.':'');if(!speed.checkValidity())speed.reportValidity();speedSync()});
  speed.addEventListener('input',()=>speed.setCustomValidity(''));
  const filter=()=>{
    const query=search.value.trim().toLocaleLowerCase();
    sectionHeader.hidden=Boolean(query);
    let any=false;
    for(const panel of container.querySelectorAll('[data-setting-group]')){
     const label=tab(panel.dataset.settingGroup)?.textContent||'';
     if(query&&panel.dataset.settingGroup==='downloads'&&((advanced.textContent+' '+label).toLocaleLowerCase().includes(query)))advanced.open=true;
     if(query){panel.hidden=panel.dataset.settingGroup==='connection';}
     for(const row of panel.querySelectorAll('.setting-card,.appearance-field,.setting-foot')){
      const hidden=!!query&&!((row.textContent+' '+label).toLocaleLowerCase().includes(query));
      row.classList.toggle('v2-settings-search-hide',hidden);
      if(!hidden&&!row.hidden&&!panel.hidden)any=true;
     }
    }
    missing.hidden=!query||any;
    if(!query){const selected=tabs.querySelector('.selected');initialShow(selected?.dataset.settingsTab||'general')}
  };
  search.addEventListener('input',filter);
  tabs.addEventListener('click',e=>{if(e.target.closest('[data-settings-tab]')&&search.value){search.value='';filter();}});
  let saveTimer=0;
  const deferSave=()=>{
    clearTimeout(saveTimer);
    saveTimer=setTimeout(()=>{if(!form.matches(':invalid')&&typeof hasSettingsDraft==='function'&&hasSettingsDraft()&&!window.ywdAppearance?.dirty())void saveSettings();},180);
  };
  form.addEventListener('change',e=>{if(e.target!==proxyDraft&&!e.target.matches('[name=app-theme], [name=app-language]'))deferSave()});
  for(const id of ['choose-download-dir','choose-programs-dir','auto-adapters'])by(id)?.addEventListener('click',()=>{const watchId=id==='choose-download-dir'?'settings-download-dir':'settings-programs-dir';if(id==='auto-adapters'){deferSave();return;}const before=by(watchId).value;const since=Date.now();const task=setInterval(()=>{if(by(watchId).value!==before){clearInterval(task);deferSave()}else if(Date.now()-since>60000)clearInterval(task)},200)});
  const screen=by('settings-screen');new MutationObserver(()=>{if(!screen.hidden){speedSync();refreshProxy();}}).observe(screen,{attributes:true,attributeFilter:['hidden']});
  for(const [id,glyph] of [
   ['start-on-sign-in','power'],['settings-autopaste','clipboard'],['browser-ext-setup','link'],
   ['v2-settings-language','globe'],['settings-segments','sliders'],['settings-concurrency','queue'],
   ['settings-retries','update'],['settings-speed-limit','active'],['settings-download-dir','folder'],
   ['settings-separate-programs','file-programs'],['settings-programs-dir','folder'],
   ['v2-proxy-draft','link'],['settings-network-mode','sliders']
  ]){
   const control=by(id), row=control?.closest('.setting-card');
   if(!row)continue;
   const icon=document.createElementNS('http://www.w3.org/2000/svg','svg');
   icon.setAttribute('class','v2-setting-row-icon');icon.setAttribute('aria-hidden','true');
   const use=document.createElementNS('http://www.w3.org/2000/svg','use');
   const available=by('i-'+glyph)?glyph:glyph==='power'?'play':'link';
   use.setAttribute('href','#i-'+available);icon.append(use);row.prepend(icon);
   const toggled=row.querySelector('input[type="checkbox"]');
   if(toggled){row.classList.add('v2-setting-toggle-row');toggled.setAttribute('role','switch');}
  }
  speedSync();refreshProxy();labels();paintSection();
 }
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',install,{once:true});
 else install();
 window.addEventListener('ywd:design-v2',install);
 window.addEventListener('ywd:interface-ready',install);
 window.ywdInstallDesignV2Settings=install;
})();
