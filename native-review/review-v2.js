'use strict';
(()=>{
 const root=document.documentElement;
 const by=id=>document.getElementById(id);
 // Extend the shared localization catalog only in this isolated companion.
 const copy=[
   ['Search in links','جست‌وجو در پیوندها','Buscar enlaces','Bağlantılarda ara','البحث في الروابط','Rechercher des liens','Links durchsuchen','リンクを検索','링크 검색','搜索链接'],
   ['Import settings','تنظیمات وارد کردن','Ajustes de importación','İçe aktarma ayarları','إعدادات الاستيراد','Paramètres d’importation','Importeinstellungen','インポート設定','가져오기 설정','导入设置'],
   ['Filters','فیلترها','Filtros','Filtreler','عوامل التصفية','Filtres','Filter','フィルター','필터','筛选'],
   ['Select all visible','انتخاب همهٔ موارد قابل مشاهده','Seleccionar todos los visibles','Görünenlerin tümünü seç','تحديد جميع الروابط الظاهرة','Sélectionner tous les liens visibles','Alle sichtbaren auswählen','表示中のリンクをすべて選択','표시된 링크 모두 선택','选择所有可见链接'],
   ['Hide HTML and web pages','پنهان کردن صفحه‌های وب و HTML','Ocultar HTML y páginas web','HTML ve web sayfalarını gizle','إخفاء صفحات الويب وHTML','Masquer le HTML et les pages web','HTML und Webseiten ausblenden','HTML とウェブページを非表示','HTML과 웹 페이지 숨기기','隐藏 HTML 和网页'],
   ['Hide folder and navigation links','پنهان کردن پیوندهای پوشه و پیمایش','Ocultar enlaces de navegación y carpetas','Klasör ve gezinme bağlantılarını gizle','إخفاء روابط المجلدات والتنقل','Masquer les liens de dossiers et de navigation','Ordner- und Navigationslinks ausblenden','フォルダー・ナビゲーションリンクを非表示','폴더와 탐색 링크 숨기기','隐藏文件夹和导航链接'],
   ['Queued files wait until you start the queue.','فایل‌های صف تا زمان راه‌اندازی صف منتظر می‌مانند.','Los archivos esperan hasta que inicies la cola.','Dosyalar, kuyruğu başlatana kadar bekler.','تنتظر الملفات حتى تبدأ قائمة الانتظار.','Les fichiers attendent que vous démarriez la file.','Dateien warten, bis Sie die Warteschlange starten.','ファイルはキューを開始するまで待機します。','파일은 대기열을 시작할 때까지 기다립니다.','文件会等待您启动队列。'],
   ['{n} parts','{n} بخش','{n} partes','{n} parça','{n} أجزاء','{n} parties','{n} Teile','{n} パーツ','{n}개 파트','{n} 个分卷'],
   ['Type','نوع','Tipo','Tür','النوع','Type','Typ','種類','유형','类型'],
   ['Use saved folders','استفاده از پوشه‌های ذخیره‌شده','Usar carpetas guardadas','Kayıtlı klasörleri kullan','استخدام المجلدات المحفوظة','Utiliser les dossiers enregistrés','Gespeicherte Ordner verwenden','保存済みフォルダーを使用','저장된 폴더 사용','使用已保存的文件夹'],
   ['Custom folder for this download only.','پوشه سفارشی فقط برای این دانلود.','Carpeta personalizada solo para esta descarga.','Yalnız bu indirme için özel klasör.','مجلد مخصص لهذا التنزيل فقط.','Dossier personnalisé pour ce téléchargement uniquement.','Eigener Ordner nur für diesen Download.','このダウンロードのみのカスタムフォルダー。','이 다운로드에만 사용할 사용자 지정 폴더입니다.','仅为此次下载使用自定义文件夹。'],
   ['{n} link detected','{n} پیوند شناسایی‌شده','{n} enlace detectado','{n} bağlantı algılandı','{n} رابط مكتشف','{n} lien détecté','{n} Link erkannt','{n} 件のリンクを検出','감지된 링크 {n}개','检测到 {n} 个链接'],
   ['{n} link visible','{n} پیوند قابل مشاهده','{n} enlace visible','{n} bağlantı görünür','{n} رابط ظاهر','{n} lien visible','{n} sichtbarer Link','{n} 件のリンクを表示','표시된 링크 {n}개','显示 {n} 个链接'],
   ['{n} links detected','{n} پیوند شناسایی‌شده','{n} enlaces detectados','{n} bağlantı algılandı','{n} روابط مكتشفة','{n} liens détectés','{n} Links erkannt','{n} 件のリンクを検出','감지된 링크 {n}개','检测到 {n} 个链接'],
   ['{n} links visible','{n} پیوند قابل مشاهده','{n} enlaces visibles','{n} bağlantı görünür','{n} روابط ظاهرة','{n} liens visibles','{n} sichtbare Links','{n} 件のリンクを表示','표시된 링크 {n}개','显示 {n} 个链接'],
   ['{n} link hidden','{n} پیوند پنهان','{n} enlace oculto','{n} bağlantı gizli','{n} رابط مخفي','{n} lien masqué','{n} ausgeblendeter Link','{n} 件のリンクを非表示','숨겨진 링크 {n}개','隐藏 {n} 个链接'],
   ['{n} links hidden','{n} پیوند پنهان','{n} enlaces ocultos','{n} bağlantı gizli','{n} روابط مخفية','{n} liens masqués','{n} ausgeblendete Links','{n} 件のリンクを非表示','숨겨진 링크 {n}개','隐藏 {n} 个链接'],
   ['{n} selected · {n} unknown size','{n} انتخاب‌شده · اندازهٔ {n} مورد نامشخص','{n} seleccionados · {n} de tamaño desconocido','{n} seçili · {n} bilinmeyen boyut','{n} محددة · {n} مجهولة الحجم','{n} sélectionnés · taille inconnue pour {n}','{n} ausgewählt · {n} mit unbekannter Größe','{n} 件選択 · {n} 件のサイズ不明','{n}개 선택 · {n}개 크기 알 수 없음','已选择 {n} 项 · {n} 项大小未知'],
   ['{n} hidden selected','{n} پیوند پنهان انتخاب‌شده','{n} ocultos seleccionados','{n} gizli bağlantı seçili','{n} رابط مخفي محدد','{n} liens masqués sélectionnés','{n} ausgeblendete Links ausgewählt','{n} 件の非表示リンクを選択','숨겨진 링크 {n}개 선택','已选择 {n} 个隐藏链接'],
   ['No links selected','پیوندی انتخاب نشده','Ningún enlace seleccionado','Bağlantı seçilmedi','لم يتم تحديد روابط','Aucun lien sélectionné','Keine Links ausgewählt','リンクが選択されていません','선택된 링크 없음','未选择链接'],
   ['No matching links','پیوند مطابقی پیدا نشد','No hay coincidencias','Eşleşen bağlantı yok','لا توجد روابط مطابقة','Aucun lien correspondant','Keine passenden Links','一致するリンクなし','일치하는 링크 없음','没有匹配的链接'],
   ['Unknown','نامشخص','Desconocido','Bilinmiyor','غير معروف','Inconnue','Unbekannt','不明','알 수 없음','未知'],
   ['Import from browser','وارد کردن از مرورگر','Importar del navegador','Tarayıcıdan içe aktar','استيراد من المتصفح','Importer du navigateur','Aus Browser importieren','ブラウザーから取り込む','브라우저에서 가져오기','从浏览器导入'],
   ['Review browser downloads','بررسی دانلودهای مرورگر','Revisar descargas del navegador','Tarayıcı indirmelerini incele','مراجعة تنزيلات المتصفح','Vérifier les téléchargements du navigateur','Browser-Downloads prüfen','ブラウザーのダウンロードを確認','브라우저 다운로드 검토','查看浏览器下载'],
   ['Choose what to start now or hold in a queue.','انتخاب کن چه فایل‌هایی همین حالا یا از صف دانلود شوند.','Elige qué iniciar ahora o dejar en cola.','Şimdi başlatılacak veya kuyruğa alınacak dosyaları seç.','اختر ما تريد بدءه الآن أو إضافته إلى قائمة الانتظار.','Choisissez quoi démarrer ou mettre en file d’attente.','Wähle Dateien zum Starten oder Einreihen aus.','今すぐ開始するか、キューに追加するファイルを選んでください。','지금 시작하거나 대기열에 넣을 파일을 선택하세요.','选择立即下载或加入队列的文件。'],
   ['Download from','منبع دانلود','Origen','Kaynak','المصدر','Source','Quelle','ダウンロード元','다운로드 출처','下载来源'],
   ['Show and select','نمایش و انتخاب','Mostrar y seleccionar','Göster ve seç','العرض والتحديد','Afficher et sélectionner','Anzeigen und auswählen','表示と選択','표시 및 선택','显示和选择'],
 ];
 const languageKeys=['fa','es','tr','ar','fr','de','ja','ko','zh-Hans'];
 const catalog={...window.ywdDesignV2LocaleCopy};
 for(const [i,language] of languageKeys.entries()){
   const map=catalog[language]||new Map();
   for(const row of copy)map.set(row[0],row[i+1]);
   catalog[language]=map;
 }
 window.ywdDesignV2LocaleCopy=catalog;

 const svgPath=(path)=>{
   const icon=document.createElementNS('http://www.w3.org/2000/svg','svg');
   icon.setAttribute('viewBox','0 0 24 24');icon.setAttribute('aria-hidden','true');
   const stroke=document.createElementNS(icon.namespaceURI,'path');stroke.setAttribute('d',path);icon.append(stroke);
   return icon;
 };
 let label,reviewLanguage='en',numberFormat=new Intl.NumberFormat('en');
 function count(key,n){
   const pattern=catalog[reviewLanguage]?.get(key)||key;
   return pattern.replaceAll('{n}',numberFormat.format(n));
 }
 function setup(model){
   if(model.design!=='v2')return false;
   reviewLanguage=catalog[model.language]?model.language:'en';
   numberFormat=new Intl.NumberFormat(reviewLanguage);
   root.dataset.interfaceDesign='v2';
   const cancel=by('cancel').querySelector('.review-action-caption');
   label=by('primary').querySelector('.review-action-caption');
   by('directory').dir='ltr';
   const main=document.querySelector('main');
   main.querySelector('h1').textContent='Import from browser';
   const controls=document.querySelector('.review-options');
   const filters=controls.querySelector('.review-filters');
   const list=document.querySelector('.review-list');
   const footer=main.querySelector('footer');
   const dock=document.createElement('section');dock.className='v2-review-dock';
   const title=document.createElement('h2');title.textContent='Import settings';
   const dockHeading=document.createElement('div');dockHeading.className='v2-review-dock-heading';
   dockHeading.append(svgPath('M4 7h16M4 17h16M8 4v6m8 4v6'),title);
   dock.append(dockHeading,controls);
   const destination=dock.querySelector('.destination');
   const heading=destination.querySelector('strong');
   const destinationLine=document.createElement('div');destinationLine.className='v2-review-destination-line';
   destinationLine.append(destination.querySelector('#directory'),destination.querySelector('#folder'));
   destination.replaceChildren(heading,destinationLine);
   for(const cell of list.querySelectorAll('#review-loading td'))cell.colSpan=4;
   const toolbar=document.createElement('div');toolbar.className='v2-review-toolbar';
   const query=document.createElement('input');query.type='search';query.id='review-search';
   query.placeholder='Search in links';query.setAttribute('aria-label','Search in links');
   const search=document.createElement('div');search.className='v2-review-search-wrap';
   search.append(svgPath('M21 21l-4.3-4.3M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0Z'),query);
   const filterToggle=document.createElement('button');filterToggle.type='button';filterToggle.className='v2-review-filter-toggle';
   filters.id='v2-review-filters';
   const filterText=document.createElement('span');filterText.textContent='Filters';
   filterToggle.append(svgPath('M4 5h16l-6 7v5l-4 2v-7z'),filterText);
   filterToggle.setAttribute('aria-controls',filters.id);
   filterToggle.setAttribute('aria-expanded','false');
   const compact=matchMedia('(max-width:760px)');
   const single=root.dataset.reviewMode==='single';
   dock.id='v2-review-dock';
   const dockToggle=document.createElement('button');dockToggle.type='button';dockToggle.className='v2-review-settings-toggle';
   const dockText=document.createElement('span');dockText.textContent='Import settings';
   dockToggle.append(svgPath('M4 7h16M4 17h16M8 4v6m8 4v6'),dockText);
   dockToggle.setAttribute('aria-controls',dock.id);dockToggle.setAttribute('aria-expanded','false');
   const setPanel=(name,restore=false)=>{
     const was=toolbar.dataset.panel;
     toolbar.dataset.panel=name;
     main.dataset.reviewPanel=name;
     filterToggle.setAttribute('aria-expanded',String(name==='filters'));
     dockToggle.setAttribute('aria-expanded',String(name==='settings'));
     if(restore)(was==='filters'?filterToggle:dockToggle).focus();
   };
   const toggle=(name,element)=>{
     const open=toolbar.dataset.panel!==name;
     setPanel(open?name:'');
     if(open)element.querySelector('input:not(:disabled),button:not(:disabled)')?.focus({preventScroll:true});
   };
   filterToggle.onclick=()=>toggle('filters',filters);
   dockToggle.onclick=()=>toggle('settings',dock);
   compact.addEventListener('change',()=>{
     if(single)return;
     const focusLost=compact.matches&&(dock.contains(document.activeElement)||filters.contains(document.activeElement));
     if(focusLost){
       const trigger=dock.contains(document.activeElement)?dockToggle:filterToggle;
       setPanel(trigger===dockToggle?'settings':'filters');
     }else {
       const trigger=document.activeElement;
       setPanel('');
       if(!compact.matches&&trigger===dockToggle)(dock.querySelector('button:not(:disabled)')||query).focus();
       if(!compact.matches&&trigger===filterToggle)(filters.querySelector('input:not(:disabled)')||query).focus();
     }
   });
   document.addEventListener('pointerdown',event=>{
     if(single||!compact.matches||!toolbar.dataset.panel)return;
     // Pointer events originating in a customizable select picker are retargeted to its select.
     if(!toolbar.contains(event.target)&&!dock.contains(event.target))setPanel('');
   },true);
   document.addEventListener('focusin',event=>{
     if(single||!compact.matches||!toolbar.dataset.panel)return;
     const panel=toolbar.dataset.panel==='settings'?dock:filters;
     const trigger=panel===dock?dockToggle:filterToggle;
     if(!panel.contains(event.target)&&event.target!==trigger)setPanel('');
   });
   document.addEventListener('keydown',event=>{
     if(event.key!=='Escape')return;
     // Escape should dismiss the native picker before it can cancel the import.
     if(CSS.supports('selector(:open)')&&document.querySelector('#queue-picker:open,#capture-priority:open,.review-folder-options select:open')){
       event.stopImmediatePropagation();return;
     }
     if(compact.matches&&toolbar.dataset.panel){
       event.preventDefault();event.stopImmediatePropagation();setPanel('',true);
     }
   },true);
   toolbar.append(filterToggle,filters,search,dockToggle);
   list.before(toolbar);
   list.after(dock);
   const feedback=document.createElement('div');feedback.className='v2-review-feedback';
   feedback.append(by('feedback'),by('duplicate-actions'));footer.before(feedback);
   const state=document.createElement('p');state.id='review-empty';state.hidden=true;
   state.textContent='No matching links';list.querySelector('section').append(state);
   const summary=document.createElement('div');summary.className='v2-review-summary';
   const subtotal=document.createElement('span');subtotal.className='v2-review-subtotal';subtotal.setAttribute('aria-live','polite');
   summary.append(subtotal);
   footer.querySelector('.review-selection').append(summary);
   const windowControls=document.createElement('button');windowControls.type='button';
   windowControls.className='v2-review-close';windowControls.title='Close';
   windowControls.setAttribute('aria-label','Close');
   windowControls.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 6 12 12M18 6 6 18"/></svg>';
   windowControls.onclick=()=>by('cancel').disabled?null:by('cancel').click();
   main.querySelector('header').append(windowControls);
   const selection=by('visible-count').parentElement;
   selection.classList.add('v2-review-live');

   return true;
 }
 function primary(text,busy){if(label) label.textContent=busy?'Adding…':text}
 function localize(model){
   if(model.language)window.ywdSetLanguage?.(model.language);
 }
 window.ywdNativeReviewV2={setup,primary,localize,count};
})();
