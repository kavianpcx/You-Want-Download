'use strict';
(()=>{
 const root=document.documentElement;
 const by=id=>document.getElementById(id);
 // Extend the shared localization catalog only in this isolated companion.
 const copy=[
   ['Unknown','نامشخص','Desconocido','Bilinmiyor','غير معروف','Inconnue','Unbekannt','不明','알 수 없음','未知'],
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
   return true;
 }
 function primary(text,busy){if(label) label.textContent=busy?'Adding…':text}
 function localize(model){
   if(model.design==='v2'&&model.language)window.ywdSetLanguage?.(model.language);
 }
 window.ywdNativeReviewV2={setup,primary,localize};
})();
