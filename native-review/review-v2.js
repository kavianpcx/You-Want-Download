'use strict';
(()=>{
 const root=document.documentElement;
 const by=id=>document.getElementById(id);
 // Extend the shared localization catalog only in this isolated companion.
 const copy=[
   ['Search in links','جست‌وجو در پیوندها','Buscar enlaces','Bağlantılarda ara','البحث في الروابط','Rechercher des liens','Links durchsuchen','リンクを検索','링크 검색','搜索链接'],
   ['Import settings','تنظیمات وارد کردن','Ajustes de importación','İçe aktarma ayarları','إعدادات الاستيراد','Paramètres d’importation','Importeinstellungen','インポート設定','가져오기 설정','导入设置'],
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

 let label;
 function setup(model){
   if(model.design!=='v2')return false;
   root.dataset.interfaceDesign='v2';
   const cancel=document.createElement('span');cancel.textContent='Cancel';by('cancel').append(cancel);
   label=document.createElement('span');by('primary').append(label);
   by('directory').dir='ltr';
   const main=document.querySelector('main');
   main.querySelector('h1').textContent='Import from browser';
   const controls=document.querySelector('.review-options');
   const filters=controls.querySelector('.review-filters');
   const list=document.querySelector('.review-list');
   const footer=main.querySelector('footer');
   const dock=document.createElement('section');dock.className='v2-review-dock';
   const title=document.createElement('h2');title.textContent='Import settings';
   dock.append(title,controls);
   const toolbar=document.createElement('div');toolbar.className='v2-review-toolbar';
   const query=document.createElement('input');query.type='search';query.id='review-search';
   query.placeholder='Search in links';query.setAttribute('aria-label','Search in links');
   toolbar.append(filters,query);
   list.before(toolbar);
   list.after(dock);
   const feedback=document.createElement('div');feedback.className='v2-review-feedback';
   feedback.append(by('feedback'),by('duplicate-actions'));footer.before(feedback);
   const state=document.createElement('p');state.id='review-empty';state.hidden=true;
   state.textContent='No matching links';list.querySelector('section').append(state);
   const subtotal=document.createElement('span');subtotal.className='v2-review-subtotal';subtotal.setAttribute('aria-live','polite');footer.prepend(subtotal);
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
   if(model.design==='v2'&&model.language)window.ywdSetLanguage?.(model.language);
 }
 window.ywdNativeReviewV2={setup,primary,localize};
})();
