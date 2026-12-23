'use strict';
(() => {
 const root=document.documentElement;
 const by=id=>document.getElementById(id);
 const sharedIcon=(name,fallback='settings')=>icon(by('i-'+name)?name:fallback);

 const node=(tag,text,classes)=>{const e=document.createElement(tag);if(text)e.textContent=text;if(classes)e.className=classes;return e};
 const button=(copy,fn,classes='secondary-btn')=>{const b=node('button',copy,classes);b.type='button';b.addEventListener('click',fn);return b};
 const languageOrder=['fa','es','tr','ar','fr','de','ja','ko','zh-Hans'];
 const newCopy={
 "Apply proxy":["اعمال پراکسی","Aplicar proxy","Proxy uygula","تطبيق الوكيل","Appliquer le proxy","Proxy anwenden","プロキシを適用","프록시 적용","应用代理"],
 "Example: socks5://127.0.0.1:1080":["مثال: socks5://127.0.0.1:1080","Ejemplo: socks5://127.0.0.1:1080","Örnek: socks5://127.0.0.1:1080","مثال: socks5://127.0.0.1:1080","Exemple : socks5://127.0.0.1:1080","Beispiel: socks5://127.0.0.1:1080","例: socks5://127.0.0.1:1080","예: socks5://127.0.0.1:1080","示例：socks5://127.0.0.1:1080"],
 "No custom proxy. System default uses proxy environment variables.":["پروکسی سفارشی تنظیم نشده است. حالت پیش‌فرض سیستم از متغیرهای محیطی پروکسی استفاده می‌کند.","Sin proxy personalizado. La configuración del sistema usa variables de entorno de proxy.","Özel proxy yok. Sistem varsayılanı proxy ortam değişkenlerini kullanır.","لا يوجد وكيل مخصص. يستخدم الوضع الافتراضي متغيرات بيئة الوكيل.","Aucun proxy personnalisé. Le mode système utilise les variables d’environnement du proxy.","Kein eigener Proxy. Die Systemeinstellung verwendet Proxy-Umgebungsvariablen.","カスタムプロキシなし。システム既定はプロキシ環境変数を使用します。","사용자 지정 프록시 없음. 시스템 기본값은 프록시 환경 변수를 사용합니다。","未设置自定义代理。系统默认使用代理环境变量。"],
 "Theme preview not saved.":["پیش‌نمایش پوسته ذخیره نشده است.","Vista previa del tema sin guardar.","Tema önizlemesi kaydedilmedi.","لم يُحفظ مظهر المعاينة.","Aperçu du thème non enregistré.","Designvorschau nicht gespeichert.","テーマのプレビューは未保存です。","테마 미리보기가 저장되지 않았습니다.","主题预览尚未保存。"],
 "Preview":["پیش‌نمایش","Vista previa","Önizleme","معاينة","Aperçu","Vorschau","プレビュー","미리보기","预览"],
 "Proxy changes not applied.":["تغییرات پروکسی اعمال نشده‌اند.","Cambios de proxy sin aplicar.","Proxy değişiklikleri uygulanmadı.","لم تُطبَّق تغييرات الوكيل.","Modifications proxy non appliquées.","Proxy-Änderungen nicht angewendet.","プロキシの変更は未適用です。","프록시 변경 사항이 적용되지 않았습니다.","代理更改尚未应用。"],
 "Read links from clipboard":["خواندن لینک‌ها از کلیپ‌بورد", "Leer enlaces del portapapeles", "Panodan bağlantıları oku", "قراءة الروابط من الحافظة", "Lire les liens du presse-papiers", "Links aus der Zwischenablage lesen", "クリップボードからリンクを読む", "클립보드에서 링크 읽기", "读取剪贴板中的链接"],
 "Reads copied links only when Add URL opens.":["لینک‌های کپی‌شده فقط هنگام باز کردن «افزودن لینک» خوانده می‌شوند.", "Lee los enlaces copiados solo al abrir Añadir URL.", "Kopyalanan bağlantıları yalnızca URL Ekle açıldığında okur.", "يقرأ الروابط المنسوخة فقط عند فتح «إضافة رابط».", "Lit les liens copiés uniquement à l’ouverture d’Ajouter une URL.", "Liest kopierte Links nur beim Öffnen von „URL hinzufügen“.", "「URL を追加」を開いたときだけコピー済みリンクを読みます。", "URL 추가를 열 때만 복사한 링크를 읽습니다.", "仅在打开“添加链接”时读取已复制的链接。"],
 "Send links from a supported Chromium browser.":["از مرورگرهای سازگار با کرومیوم لینک بفرستید.", "Envía enlaces desde un navegador Chromium compatible.", "Desteklenen bir Chromium tarayıcıdan bağlantı gönderin.", "أرسل الروابط من متصفح Chromium مدعوم.", "Envoyez des liens depuis un navigateur Chromium compatible.", "Links aus einem unterstützten Chromium-Browser senden.", "対応する Chromium ブラウザーからリンクを送信します。", "지원되는 Chromium 브라우저에서 링크를 보냅니다.", "从受支持的 Chromium 浏览器发送链接。"],
 'Interface design':['طراحی رابط','Diseño de interfaz','Arayüz tasarımı','تصميم الواجهة','Interface','Oberfläche','画面デザイン','인터페이스 디자인','界面设计'],
 'Original':['اصلی','Original','Orijinal','الأصلي','Original','Original','オリジナル','기존 디자인','原版'],
 'Version 2':['نسخهٔ ۲','Versión 2','Sürüm 2','الإصدار ٢','Version 2','Version 2','バージョン 2','버전 2','版本 2'],
 'Choose the layout you prefer.':['چیدمان دلخواهتان را انتخاب کنید.','Elige la distribución que prefieras.','Tercih ettiğin düzeni seç.','اختر التخطيط الذي تفضّله.','Choisissez la disposition qui vous convient.','Wähle die passende Anordnung.','お好みのレイアウトを選択します。','원하는 레이아웃을 선택하세요.','选择你喜欢的布局。'],
 'Classic layout with a menu bar and a compact download list.':['چیدمان کلاسیک با نوار منو و فهرست فشردهٔ دانلودها.','Diseño clásico con barra de menús y lista compacta.','Menü çubuğu ve kompakt liste içeren klasik düzen.','تخطيط كلاسيكي بشريط قوائم وقائمة تنزيلات مدمجة.','Interface classique avec barre de menus et liste compacte.','Klassische Ansicht mit Menüleiste und kompakter Downloadliste.','メニューバーとコンパクトな一覧を備えたクラシックな画面。','메뉴 막대와 간결한 다운로드 목록을 갖춘 클래식 화면.','带菜单栏和紧凑下载列表的经典布局。'],
 'New sidebar, grouped downloads, and a details panel.':['نوار کناری تازه، دانلودهای گروه‌بندی‌شده و پنل جزئیات.','Nueva barra lateral, descargas agrupadas y panel de detalles.','Yeni kenar çubuğu, gruplu indirmeler ve ayrıntı bölmesi.','شريط جانبي جديد وتنزيلات مجمّعة ولوحة تفاصيل.','Nouvelle barre latérale, téléchargements groupés et panneau de détails.','Neue Seitenleiste, gruppierte Downloads und Detailbereich.','新しいサイドバー、グループ表示、詳細パネル。','새 사이드바, 그룹화된 다운로드, 상세 정보 패널.','新增侧栏、分组下载列表和详细信息面板。'],
 'Default design':['طراحی پیش‌فرض','Diseño predeterminado','Varsayılan tasarım','التصميم الافتراضي','Interface par défaut','Standarddesign','既定のデザイン','기본 디자인','默认设计'],
 'In use':['در حال استفاده','En uso','Kullanımda','قيد الاستخدام','Actif','Aktiv','使用中','사용 중','使用中'],
 'The app will restart to apply this design.':['برنامه برای اعمال این طراحی دوباره راه‌اندازی می‌شود.','La aplicación se reiniciará para aplicar este diseño.','Bu tasarımı uygulamak için uygulama yeniden başlatılacak.','سيُعاد تشغيل التطبيق لتطبيق هذا التصميم.','L’application redémarrera pour appliquer cette interface.','Die App wird neu gestartet, um das Design anzuwenden.','適用するにはアプリが再起動します。','이 디자인을 적용하려면 앱이 다시 시작됩니다.','应用此设计时，程序将重新启动。'],
 'Try Design Version 2':['امتحان طراحی نسخهٔ ۲','Probar diseño versión 2','Tasarım Sürüm 2’yi dene','جرّب تصميم الإصدار ٢','Essayer le design Version 2','Design Version 2 testen','デザイン バージョン 2 を試す','디자인 버전 2 사용해 보기','试用第二版设计'],
 'Back to Original design':['بازگشت به طراحی اصلی','Volver al diseño original','Orijinal tasarıma dön','العودة إلى التصميم الأصلي','Revenir au design original','Zum Originaldesign zurück','元のデザインに戻す','기존 디자인으로 돌아가기','恢复原版设计'],
 'Apply and restart':['اعمال و راه‌اندازی دوباره','Aplicar y reiniciar','Uygula ve yeniden başlat','تطبيق وإعادة التشغيل','Appliquer et redémarrer','Anwenden und neu starten','適用して再起動','적용 후 다시 시작','应用并重启'],
 'Search settings':['جستجوی تنظیمات','Buscar ajustes','Ayarlarda ara','البحث في الإعدادات','Rechercher un réglage','Einstellungen suchen','設定を検索','설정 검색','搜索设置'],
 'Settings saved.':['تنظیمات ذخیره شد.','Ajustes guardados.','Ayarlar kaydedildi.','حُفظت الإعدادات.','Paramètres enregistrés.','Einstellungen gespeichert.','設定を保存しました。','설정을 저장했습니다.','设置已保存。'],
 'Keep':['نگه‌داشتن','Conservar','Koru','احتفاظ','Conserver','Behalten','保持','유지','保留'],
 'Revert':['بازگردانی','Revertir','Geri al','تراجع','Annuler','Zurücksetzen','元に戻す','되돌리기','还原'],
 'No settings found':['تنظیمی پیدا نشد','No se encontraron ajustes','Ayar bulunamadı','لم يتم العثور على إعدادات','Aucun réglage trouvé','Keine Einstellungen gefunden','設定が見つかりません','검색 결과 없음','找不到设置'],
 'Change interface design?':['طراحی رابط تغییر کند؟','¿Cambiar el diseño?','Arayüz tasarımı değişsin mi?','هل تريد تغيير تصميم الواجهة؟','Changer le design ?','Oberfläche wechseln?','画面デザインを変更しますか？','디자인을 바꾸시겠어요?','更换界面设计？'],
 'Manage startup, clipboard, browser and language preferences.':['تنظیم راه‌اندازی، کلیپ‌بورد، مرورگر و زبان.','Configura el inicio, el portapapeles, el navegador y el idioma.','Başlangıç, pano, tarayıcı ve dil ayarlarını yönet.','اضبط بدء التشغيل والحافظة والمتصفح واللغة.','Gérez le démarrage, le presse-papiers, le navigateur et la langue.','Start, Zwischenablage, Browser und Sprache einstellen.','起動、クリップボード、ブラウザー、言語を設定します。','시작, 클립보드, 브라우저 및 언어를 설정합니다.','管理启动、剪贴板、浏览器和语言设置。'],
 'Used only when Separate software installers is enabled.':['فقط با فعال بودن جداسازی نصب‌کننده‌ها استفاده می‌شود.','Solo se usa si separas los instaladores.','Yalnızca yükleyicileri ayırma açıkken kullanılır.','يُستخدم فقط عند تفعيل فصل ملفات التثبيت.','Utilisé uniquement si les installateurs sont séparés.','Wird nur bei separaten Installationsdateien verwendet.','インストーラーの分離が有効な場合のみ使用します。','설치 프로그램 분리가 켜졌을 때만 사용합니다.','仅在启用安装程序分离时使用。'],
 'HTTP, HTTPS or SOCKS5. Credentials are not stored.':['HTTP، HTTPS یا SOCKS5. نام کاربری و رمز ذخیره نمی‌شوند.'],
 'Proxy URL':['نشانی پراکسی'],
 'System default checks proxy environment variables when no URL is entered.':['در حالت پیش‌فرض سیستم، اگر نشانی وارد نشود، متغیرهای محیطی پراکسی بررسی می‌شوند.'],
 'Select System default routing before applying a proxy.':['قبل از اعمال پراکسی، مسیریابی پیش‌فرض سیستم را انتخاب کنید.'],
 'Enter an HTTP, HTTPS or SOCKS5 URL without credentials.':['یک نشانی HTTP، HTTPS یا SOCKS5 بدون نام کاربری یا رمز وارد کنید.'],
 'Adaptive connections':['اتصال‌های تطبیقی'],
 'Proxy configured; connection not verified.':['پراکسی تنظیم شده؛ اتصال تأیید نشده است.','Proxy configurado; conexión sin verificar.','Proxy ayarlandı; bağlantı doğrulanmadı.','تم ضبط الوكيل؛ لم يُتحقق من الاتصال.','Proxy configuré ; connexion non vérifiée.','Proxy konfiguriert; Verbindung nicht geprüft.','プロキシ設定済み。接続は未確認です。','프록시 구성됨. 연결은 확인되지 않았습니다.','已配置代理，连接未验证。'],
 'Increase':['افزایش','Aumentar','Artır','زيادة','Augmenter','Erhöhen','増やす','늘리기','增加'],
 'Decrease':['کاهش','Reducir','Azalt','خفض','Diminuer','Verringern','減らす','줄이기','减少'],
 'Update status':['وضعیت به‌روزرسانی','Estado de actualización','Güncelleme durumu','حالة التحديث','État de la mise à jour','Aktualisierungsstatus','更新の状態','업데이트 상태','更新状态'],
 'Official releases':['انتشارهای رسمی','Versiones oficiales','Resmî sürümler','الإصدارات الرسمية','Versions officielles','Offizielle Releases','公式リリース','공식 릴리스','官方版本'],
 'Read release notes and find manual downloads on GitHub.':['یادداشت‌های انتشار و دانلودهای دستی را در گیت‌هاب ببینید.','Consulta las notas de la versión y las descargas manuales en GitHub.','Sürüm notlarına ve elle indirme seçeneklerine GitHub’dan ulaşın.','اطّلع على ملاحظات الإصدار والتنزيلات اليدوية على GitHub.','Consultez les notes de version et les téléchargements manuels sur GitHub.','Versionshinweise und manuelle Downloads gibt es auf GitHub.','リリースノートと手動ダウンロードは GitHub で確認できます。','릴리스 노트와 수동 다운로드는 GitHub에서 확인하세요.','在 GitHub 上查看发行说明和手动下载。'],
 'Current version:':['نسخهٔ فعلی:','Versión actual:','Mevcut sürüm:','الإصدار الحالي:','Version actuelle :','Aktuelle Version:','現在のバージョン:','현재 버전:','当前版本：'],
 'Checking for updates':['در حال بررسی به‌روزرسانی‌ها','Buscando actualizaciones','Güncellemeler denetleniyor','جارٍ التحقق من التحديثات','Recherche de mises à jour','Updates werden geprüft','更新を確認中','업데이트 확인 중','正在检查更新'],
 'Newer than public release':['جدیدتر از انتشار عمومی','Más reciente que la versión pública','Genel sürümden daha yeni','أحدث من الإصدار العام','Plus récent que la version publique','Neuer als die öffentliche Version','公開版より新しい','공개 버전보다 최신','比公开版本更新'],
 'Up to date':['به‌روز است','Al día','Güncel','محدّث','À jour','Aktuell','最新です','최신 상태','已是最新'],
 'Update available':['به‌روزرسانی موجود است','Actualización disponible','Güncelleme mevcut','تحديث متاح','Mise à jour disponible','Update verfügbar','更新があります','업데이트 가능','有可用更新'],
 'Downloading update':['در حال دانلود به‌روزرسانی','Descargando actualización','Güncelleme indiriliyor','جارٍ تنزيل التحديث','Téléchargement de la mise à jour','Update wird geladen','更新をダウンロード中','업데이트 다운로드 중','正在下载更新'],
 'Verifying update':['در حال بررسی صحت به‌روزرسانی','Verificando actualización','Güncelleme doğrulanıyor','جارٍ التحقق من التحديث','Vérification de la mise à jour','Update wird verifiziert','更新を検証中','업데이트 확인 중','正在验证更新'],
 'Update verified':['به‌روزرسانی تأیید شد','Actualización verificada','Güncelleme doğrulandı','تم التحقق من التحديث','Mise à jour vérifiée','Update verifiziert','更新を検証済み','업데이트 검증 완료','更新已验证'],
 'Integrity checked':['صحت بسته بررسی شد','Integridad comprobada','Bütünlük kontrol edildi','تم التحقق من سلامة الحزمة','Intégrité vérifiée','Integrität geprüft','整合性確認済み','무결성 확인됨','已检查完整性'],
 'Could not check for updates':['بررسی به‌روزرسانی‌ها ممکن نبود','No se pudieron comprobar las actualizaciones','Güncellemeler denetlenemedi','تعذر التحقق من التحديثات','Impossible de vérifier les mises à jour','Updates konnten nicht geprüft werden','更新を確認できませんでした','업데이트를 확인할 수 없음','无法检查更新'],
 'Update failed':['به‌روزرسانی ناموفق بود','Error de actualización','Güncelleme başarısız','فشل التحديث','Échec de la mise à jour','Update fehlgeschlagen','更新に失敗しました','업데이트 실패','更新失败'],
 'Advanced':['پیشرفته','Avanzado','Gelişmiş','متقدم','Avancé','Erweitert','詳細','고급','高级'],
 'Files':['فایل‌ها','Archivos','Dosyalar','الملفات','Fichiers','Dateien','ファイル','파일','文件'],
 'Network':['شبکه','Red','Ağ','الشبكة','Réseau','Netzwerk','ネットワーク','네트워크','网络'],
 'Language':['زبان','Idioma','Dil','اللغة','Langue','Sprache','言語','언어','语言'],
 'Startup & behavior':['راه‌اندازی و رفتار','Inicio y comportamiento','Başlangıç ve davranış','بدء التشغيل والسلوك','Démarrage et comportement','Start und Verhalten','起動と動作','시작 및 동작','启动与行为'],
 'Browser integration':['اتصال مرورگر','Integración del navegador','Tarayıcı entegrasyonu','تكامل المتصفح','Intégration du navigateur','Browser-Integration','ブラウザー連携','브라우저 연동','浏览器集成'],
 'Transfer defaults':['پیش‌فرض‌های انتقال','Opciones de transferencia','Aktarım ayarları','إعدادات النقل','Réglages de transfert','Übertragungsvorgaben','転送の既定値','전송 기본값','传输默认设置'],
 'Download location':['محل دانلود','Ubicación de descarga','İndirme konumu','موقع التنزيل','Emplacement des téléchargements','Download-Speicherort','ダウンロード先','다운로드 위치','下载位置'],
 'Installer routing':['مسیر نصب‌کننده‌ها','Ubicación de instaladores','Yükleyici konumu','مسار ملفات التثبيت','Emplacement des installateurs','Speicherort für Installer','インストーラーの保存先','설치 프로그램 위치','安装程序保存位置'],
 'Network routing':['مسیریابی شبکه','Enrutamiento de red','Ağ yönlendirme','توجيه الشبكة','Routage réseau','Netzwerk-Routing','ネットワーク経路','네트워크 라우팅','网络路由'],
 'Proxy connection':['اتصال پراکسی','Conexión por proxy','Proxy bağlantısı','اتصال الوكيل','Connexion proxy','Proxy-Verbindung','プロキシ接続','프록시 연결','代理连接'],
 'Preview a look, then save to keep it.':['ظاهر را پیش‌نمایش کنید و برای نگه‌داشتن آن ذخیره کنید.','Previsualiza un aspecto y guárdalo para conservarlo.','Görünümü önizleyin ve korumak için kaydedin.','عاين المظهر ثم احفظه للاحتفاظ به.','Prévisualisez un thème, puis enregistrez-le.','Vorschau ansehen, dann zum Beibehalten speichern.','外観をプレビューし、保存して適用します。','테마를 미리 보고 저장해 적용하세요.','预览外观，然后保存以保留。'],
 };
 function local(s){return window.ywdDesignV2LocaleCopy?.[root.lang]?.get(s)||newCopy[s]?.[languageOrder.indexOf(root.lang)]||window.ywdLocaleCopy?.[root.lang]?.get(s)||s}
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
   const next=node('div',null,'v2-switch-target');
   const choice=own(node('strong'),target==='v2'?'Version 2':'Original');
   const copy=own(node('span',null,'v2-switch-note'),'The app will restart to apply this design.');
   const message=node('p',null,'v2-switch-error');
   copy.id='v2-switch-note';d.setAttribute('aria-describedby',copy.id);
   next.append(designPreview(target),choice);message.setAttribute('role','alert');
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
   foot.append(cancel,apply);d.append(title,next,copy,message,foot);document.body.append(d);labels();d.showModal();cancel.focus();
 }
 function swatchWindow(){
  const shell=node('span',null,'v2-mini-window');shell.setAttribute('aria-hidden','true');
  const top=node('span',null,'v2-mini-title');top.append(node('i'),node('i'),node('i'));
  const rail=node('span',null,'v2-mini-rail');rail.append(node('i'),node('i'),node('i'));
  const content=node('span',null,'v2-mini-content');
  const control=node('i',null,'v2-mini-control'), row=node('span',null,'v2-mini-row');
  row.append(node('i'),node('i'));content.append(control,row,row.cloneNode(true),row.cloneNode(true));
  shell.append(top,rail,content);return shell;
 }
 function designPreview(key){
  const art=node('span',null,'v2-design-art v2-design-art-'+key);art.setAttribute('aria-hidden','true');
  const scene=node('span',null,'v2-design-scene');
  const title=node('span',null,'v2-design-scene-title');
  title.append(node('i',null,'v2-design-scene-logo'),node('i',null,'v2-design-scene-search'),node('i',null,'v2-design-scene-controls'));
  const rail=node('span',null,'v2-design-scene-rail');
  for(let i=0;i<4;i++)rail.append(node('i'));
  const work=node('span',null,'v2-design-scene-work');
  const toolbar=node('span',null,'v2-design-scene-toolbar');toolbar.append(node('i'),node('i'),node('i'));
  const row=node('span',null,'v2-design-scene-row');
  row.append(node('i'),node('i'),node('i'),node('i'));work.append(toolbar,row,row.cloneNode(true),row.cloneNode(true));
  scene.append(title,rail,work);
  if(key==='v2'){
   const inspector=node('span',null,'v2-design-scene-inspector');inspector.append(node('i'),node('i'),node('i'));scene.append(inspector);
  }
  art.append(scene);return art;
 }
 function install(){
  if(!by('appearance-settings')||window.ywdQueueCompanion||window.ywdPropertiesCompanion)return;
  const existing=by('v2-design-picker'); if(existing){if(root.dataset.interfaceDesign!=='v2'||document.querySelector('.v2-settings-nav'))return; existing.remove();}
  const api=window.go?.main?.App, v2=root.dataset.interfaceDesign==='v2';
  for(let i=0;i<languageOrder.length;i++){const map=window.ywdDesignV2LocaleCopy?.[languageOrder[i]]||window.ywdLocaleCopy?.[languageOrder[i]];if(map)for(const [key,names] of Object.entries(newCopy))if(!map.has(key))map.set(key,names[i])}
  const choice=node('fieldset',null,'appearance-field');choice.id='v2-design-picker';
  choice.append(own(node('legend','Interface design'),'Interface design'));
  choice.append(own(node('p',null,'v2-design-intro'),'Choose the layout you prefer.'));
  const options=node('div',null,'v2-interface-options');
  for(const [key,caption,description] of [
   ['original','Original','Classic layout with a menu bar and a compact download list.'],
   ['v2','Version 2','New sidebar, grouped downloads, and a details panel.']
  ]){
    const b=button('',()=>showPicker(key,api),'secondary-btn v2-design-option');
    const current=(v2?'v2':'original')===key;
    const info=node('span',null,'v2-design-info'), heading=node('span',null,'v2-design-option-heading');
    const title=own(node('strong',caption),caption), help=own(node('span',null,'v2-design-help'),description);
    title.id='v2-design-name-'+key;help.id='v2-design-help-'+key;
    
    const badges=node('span',null,'v2-design-badges'), descriptions=[help.id];
    const addBadge=(copy,classes)=>{
     const badge=own(node('span',null,classes),copy);badge.id='v2-design-'+key+'-'+classes;badges.append(badge);descriptions.push(badge.id);
    };
    
    if(current)addBadge('In use','v2-design-active');
    b.setAttribute('aria-labelledby',title.id);b.setAttribute('aria-describedby',descriptions.join(' '));
    b.setAttribute('aria-pressed',String(current));if(current)b.disabled=true;
    heading.append(title);info.append(heading,help);if(badges.children.length)info.append(badges);
    b.append(designPreview(key),info);options.append(b);
  }
  choice.append(options);
  const appearance=by('appearance-settings');
  const paintThemeCards=()=>{
   const dirty=window.ywdAppearance?.themeDirty();
   const committed=window.ywdAppearance?.committedTheme();
   for(const field of appearance.querySelectorAll('input[name=app-theme]')){
    const name=field.parentElement;
    const caption=name.querySelector('.appearance-choice-caption');
    let marker=caption.querySelector('.theme-committed-marker');
    if(!marker){marker=own(node('small',null,'theme-committed-marker'),'In use');caption.append(marker);}
    marker.hidden=!dirty||field.value!==committed;
    let previewMarker=caption.querySelector('.theme-preview-marker');
    if(!previewMarker){previewMarker=own(node('small',null,'theme-preview-marker'),'Preview');caption.append(previewMarker);}
    previewMarker.hidden=!(dirty&&field.checked);
    name.classList.toggle('theme-previewed',Boolean(dirty&&field.checked));
   }
   appearance.classList.toggle('theme-preview-active',Boolean(dirty));
   labels();
  };
  window.addEventListener('ywd-appearance-state',paintThemeCards);paintThemeCards();
  for(const swatch of appearance.querySelectorAll('.appearance-swatch'))swatch.replaceChildren(swatchWindow());

  const clipboardInfo=by('settings-autopaste')?.closest('.setting-card')?.querySelector('.setting-info');
  if(clipboardInfo){
   own(clipboardInfo.querySelector('h2'),'Read URL from clipboard when adding');
   own(clipboardInfo.querySelector('p'),'Reads copied links only when Add URL opens.');
   clipboardInfo.closest('[data-setting-group]')?.querySelector('.setting-foot')?.remove();
  }
  const heading=by('appearance-heading');
  if(heading?.parentNode===appearance)heading.after(choice);else appearance.prepend(choice);
  labels();new MutationObserver(labels).observe(root,{attributes:true,attributeFilter:['lang']});
  if(!v2){if(api?.InterfaceDesign)originalAppearance();return;}
  modernSettings();modernUpdates();modernQueueWorkspace();
 }
 function modernUpdates(){
  const screen=by('updates-screen');
  if(!screen)return;
  const card=screen.querySelector('.update-card'), updateCopy=card?.querySelector('.update-copy');
  if(!updateCopy)return;
  const install=by('install-update'), check=by('check-update'), visit=by('visit-release');
  const statusMark=card.querySelector('.update-icon');
  const glyph=statusMark?.querySelector('use');
  const layout=node('div',null,'v2-updates-layout');
  const note=screen.querySelector('.update-hint');
  const release=node('section',null,'v2-update-releases'), releaseCopy=node('div');
  const releaseTitle=own(node('h2'),'Official releases');
  releaseTitle.id='v2-update-releases-heading';release.setAttribute('aria-labelledby',releaseTitle.id);
  release.append(sharedIcon('link'),releaseCopy);
  releaseCopy.append(releaseTitle,own(node('p'),'Read release notes and find manual downloads on GitHub.'));
  card.before(layout);layout.append(card,release);
  const installedTitle=updateCopy.querySelector('h2'), message=by('update-status');
  const installed=node('section',null,'v2-update-installed');
  const appMark=node('span',null,'v2-update-app-mark app-brand');appMark.setAttribute('aria-hidden','true');
  const appLogo=node('img');appLogo.src='application-brand.png';appLogo.alt='';appLogo.width=32;appLogo.height=32;appMark.append(appLogo);
  const project=node('div',null,'v2-update-project');project.append(node('strong','You Want Download'));
  if(installedTitle){const installedText=node('p');installedText.append(own(node('span','Current version:'),'Current version:'));const version=by('update-current');if(version){version.dir='ltr';installedText.append(version);}project.append(installedText);installedTitle.remove();}
  installed.append(appMark,project);card.prepend(installed);
  const title=node('h2',null,'v2-update-state-title'), versionBadge=node('span',null,'v2-update-version-badge');
  const titleRow=node('div',null,'v2-update-state-line');titleRow.append(title,versionBadge);
  const actions=updateCopy.querySelector('.update-buttons'), progress=by('update-progress');
  const header=node('div',null,'v2-updates-summary');
  if(message){
   message.before(header);
   const description=node('div',null,'v2-update-description');
   description.append(titleRow,message);
   if(statusMark)header.append(statusMark);
   header.append(description);
   if(actions)header.append(actions);
  }
  if(progress)updateCopy.append(progress);
  if(note)updateCopy.append(note);
  release.append(visit);
  const captions={idle:'Update status',checking:'Checking for updates',current:'Up to date',newer:'Newer than public release',available:'Update available',unsupported:'Update available',downloading:'Downloading update',verifying:'Verifying update',ready:'Integrity checked',failure:'Update failed',unreachable:'Could not check for updates'};
  const glyphs={unreachable:['alert','info'],current:['v2-done','check'],newer:['info','alert'],available:['download','arrow-up'],unsupported:['info','alert'],failure:['alert','info'],ready:['v2-done','check'],verifying:['shield','clock'],downloading:['download','download'],checking:['refresh','update'],idle:['refresh','update']};
  const paint=()=>{
   const state=screen.dataset.updateState||'idle';
   // Keep the controller's actual buttons and steady announcement in place.
   title.textContent=local(captions[state]||captions.idle);
   versionBadge.textContent=state==='checking'?'':screen.dataset.availableVersion||'';versionBadge.hidden=!versionBadge.textContent;
   titleRow.dataset.state=state;
   // The safety reminder stays alongside the update, not an idle status.
   if(note)note.hidden=!['downloading','verifying','ready'].includes(state)&&(state!=='available'||install.hidden);
   check.setAttribute('aria-busy',String(state==='checking'));
   install.setAttribute('aria-busy',String(['downloading','verifying'].includes(state)));
   if(glyph){const [name,fallback]=glyphs[state]||glyphs.idle;glyph.setAttribute('href','#i-'+(by('i-'+name)?name:fallback));}
   visit.classList.toggle('v2-update-primary',state==='unsupported');
   check.classList.toggle('v2-update-secondary',state==='unsupported'||!install.hidden);
   // 'ready' is already the verified handoff, not a second unverified install action.
   install.querySelector('span').textContent=local(state==='failure'?'Retry':'Download and install');
  };
  new MutationObserver(paint).observe(screen,{attributes:true,attributeFilter:['data-update-state','data-available-version']});
  new MutationObserver(paint).observe(install,{attributes:true,attributeFilter:['hidden']});
  new MutationObserver(paint).observe(root,{attributes:true,attributeFilter:['lang']});
  paint();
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
  const search=own(node('input'),'Search settings');search.type='search';
  const searchFrame=node('div',null,'v2-settings-search');searchFrame.append(sharedIcon('magnify'),search);
  const navLabel=node('div',null,'v2-settings-nav-heading'), shellTitle=by('settings-screen').querySelector('.screen-heading h1');
  navLabel.append(sharedIcon('settings'),shellTitle);nav.prepend(navLabel,searchFrame);
  const missing=node('div',null,'v2-settings-no-results');missing.append(own(node('p','No settings found'),'No settings found'),own(button('Clear search',()=>{search.value='';filter();search.focus();}),'Clear search'));missing.hidden=true;container.append(missing);
  if(!currentAppearance){
   const appearance=own(node('button','Appearance','settings-tab'),'Appearance');
   appearance.type='button';appearance.dataset.settingsTab='appearance';appearance.setAttribute('role','tab');appearance.setAttribute('aria-selected','false');
   tab('general').after(appearance);
  }
  tab('appearance').after(tab('downloads'),tab('save'),tab('proxy'));
  own(tab('save'),'Files');own(tab('proxy'),'Network');
  for(const [key,name,fallback] of [['general','settings'],['appearance','palette','eye'],['downloads','download'],['save','folder'],['proxy','globe','link']]){
   const item=tab(key), label=node('span',item.textContent);
   if(item.dataset.v2Copy){own(label,item.dataset.v2Copy);delete item.dataset.v2Copy;}
   item.replaceChildren(sharedIcon(name,fallback),label);
  }
  tab('connection').hidden=true;
  const visibleTabs=()=>Array.from(tabs.querySelectorAll('[data-settings-tab]:not([hidden])'));
  for(const item of visibleTabs()){
   const key=item.dataset.settingsTab,panel=group(key);
   if(panel){item.id='v2-settings-tab-'+key;panel.id='v2-settings-panel-'+key;item.setAttribute('aria-controls',panel.id);panel.setAttribute('role','tabpanel');panel.setAttribute('aria-labelledby',item.id);}
  }
  // The compact tab strip is horizontal; wide Settings uses a vertical rail.
  const horizontalTabs=window.matchMedia('(max-width:1000px), (max-height:650px)');
  const orientTabs=()=>tabs.setAttribute('aria-orientation',horizontalTabs.matches?'horizontal':'vertical');
  horizontalTabs.addEventListener('change',orientTabs);orientTabs();
  tabs.addEventListener('keydown',event=>{
   const horizontal=horizontalTabs.matches, rtl=root.dir==='rtl';
   const nextKey=horizontal?(rtl?'ArrowLeft':'ArrowRight'):'ArrowDown';
   const previousKey=horizontal?(rtl?'ArrowRight':'ArrowLeft'):'ArrowUp';
   if(![nextKey,previousKey,'Home','End'].includes(event.key))return;
   const options=visibleTabs(), at=options.indexOf(document.activeElement);
   if(at<0)return;
   event.preventDefault();
   const next=event.key==='Home'?0:event.key==='End'?options.length-1:(at+options.length+(event.key===nextKey?1:-1))%options.length;
   options[next].click();options[next].focus();
  });
  const initialShow=showSettingsTab;
  const heading=node('h2',null,'v2-settings-section-title'), subtitle=node('p',null,'v2-settings-section-subtitle');
  const sectionHeader=node('header',null,'v2-settings-section-header');
  const headingLine=node('div',null,'v2-settings-crumb');
  const crumb=own(node('span','Settings'),'Settings'), divider=node('span','›');
  divider.setAttribute('aria-hidden','true');
  headingLine.append(crumb,divider,heading);sectionHeader.append(headingLine,subtitle);
  container.prepend(sectionHeader);
  const descriptions={
   general:'',
   appearance:'',
   downloads:'',
   save:'',
   proxy:''
  };
  let section='general';
  function paintSection(){for(const item of visibleTabs())item.tabIndex=item.dataset.settingsTab===section?0:-1;heading.textContent=tab(section)?.textContent||'Settings';subtitle.textContent=local(descriptions[section]||'');subtitle.hidden=!subtitle.textContent;}
  showSettingsTab=function(name){section=name==='connection'?'proxy':name;const result=initialShow(section);paintSection();return result};
  new MutationObserver(paintSection).observe(root,{attributes:true,attributeFilter:['lang']});
  paintSection();
  const controls=id=>{const item=by(id);return item.closest('.setting-card')};
  const clipboardFoot=group('general').querySelector('.setting-foot');
  if(group('general')){
   const info=controls('settings-autopaste').querySelector('.setting-info');
   own(info.querySelector('h2'),'Read links from clipboard');
   own(info.querySelector('p'),'Reads copied links only when Add URL opens.');
   clipboardFoot?.remove();
  }
  own(controls('browser-ext-setup').querySelector('.setting-info p'),'Send links from a supported Chromium browser.');
  controls('settings-concurrency').after(controls('settings-segments'));
  const repeatedProxyNote=group('proxy').querySelector('.setting-foot');
  // Keep the scope of proxy changes directly with the proxy control.
  group('proxy').append(...group('connection').children);
  const advanced=node('details',null,'v2-settings-advanced');advanced.append(own(node('summary','Advanced'),'Advanced'),controls('settings-retries'));group('downloads').append(advanced);
  const nativeLanguages=by('appearance-language');
  const hidden=node('div');hidden.hidden=true;hidden.append(...nativeLanguages.querySelectorAll('label'));nativeLanguages.append(hidden);
  nativeLanguages.hidden=true;
  const language=node('select');language.id='v2-settings-language';language.setAttribute('aria-label','App language');language.setAttribute('data-native-select','');language.setAttribute('data-v2-enhanced-select','');
  for(const field of hidden.querySelectorAll('input')){const opt=node('option',field.parentElement.querySelector('span').textContent);opt.value=field.value;opt.lang=field.value;language.append(opt)}
  language.value=root.lang;
  language.addEventListener('change',()=>{const field=[...hidden.querySelectorAll('input')].find(x=>x.value===language.value);if(field){field.checked=true;field.dispatchEvent(new Event('change',{bubbles:true}));void saveSettings('language');}});
  const languageRow=node('div',null,'setting-card');const instructions=node('div',null,'setting-info');instructions.append(node('h2','App language'),node('p','Change the interface language.'));languageRow.append(instructions,language);group('general').append(languageRow);
  new MutationObserver(()=>{if(language.value!==root.lang){language.value=root.lang;language.dispatchEvent(new Event('ywd:select-refresh'));}}).observe(root,{attributes:true,attributeFilter:['lang']});
  const themeActions=node('div',null,'v2-switch-actions');themeActions.append(own(button('Revert',()=>{window.ywdAppearance?.discardTheme();showSettingsDraft()}),'Revert'),own(button('Keep',()=>void saveSettings('theme'),'primary-btn'),'Keep'));
  styleSettings.querySelector('fieldset.appearance-field:not(#v2-design-picker)').append(themeActions);
  const reflectThemeActions=()=>{themeActions.hidden=!window.ywdAppearance?.themeDirty();};
  window.addEventListener('ywd-appearance-state',reflectThemeActions);reflectThemeActions();
  const installerInfo=controls('settings-programs-dir').querySelector('.setting-info p');
  if(installerInfo)own(installerInfo,'Used only when Separate software installers is enabled.');
  const installerSplit=by('settings-separate-programs'), installerBrowse=by('choose-programs-dir'), installerPath=by('settings-programs-dir');
  if(installerInfo)installerInfo.id='v2-installer-folder-note';
  installerBrowse.setAttribute('aria-describedby','v2-installer-folder-note');
  installerPath.setAttribute('aria-describedby','v2-installer-folder-note');
  function syncInstaller(){installerBrowse.disabled=installerPath.disabled=!installerSplit.checked;}
  installerSplit.addEventListener('change',syncInstaller);
  let saveTimer=0, automaticSave=Promise.resolve();
  const savedIndicator=by('settings-saved-hint'), persistSettings=saveSettings;
  const priorDraftNotice=showSettingsDraft;
  const draftStatus=()=>{
   const themeOnly=window.ywdAppearance?.themeDirty()&&!window.ywdAppearance?.languageDirty()&&!startupDraft()&&!invalidPreferenceControl()&&JSON.stringify(settingsValues())===settingsBaseline;
   return themeOnly?local('Theme preview not saved.'):local('Unsaved changes.');
  };
  const reflectStatus=()=>{
   savedIndicator.parentElement.classList.toggle('v2-setting-savebar-idle',!savedIndicator.textContent.trim());
   savedIndicator.parentElement.classList.toggle('v2-setting-savebar-retry',savedIndicator.dataset.saveResult==='error'&&hasSettingsDraft()&&!window.ywdAppearance?.themeDirty());
  };
  showSettingsDraft=function(){
   if(view!=='settings'||settingsSaving)return;
   priorDraftNotice();
   // This generic status bar must not say settings only apply to downloads
   // when changing language, interface appearance, or Windows startup.
   savedIndicator.textContent=hasSettingsDraft()?draftStatus():'';
   reflectStatus();
  };
  if(!hasSettingsDraft())savedIndicator.textContent='';
  reflectStatus();
  saveSettings=async function(scope='all'){
   if(settingsSaving)return false;
   if(!hasSettingsDraft())return true;
   savedIndicator.dataset.saveResult='saving';
   const ok=await persistSettings(scope);
   savedIndicator.dataset.saveResult=ok?'saved':'error';
   if(ok)savedIndicator.textContent=hasSettingsDraft()?draftStatus():local('Settings saved.');
   reflectStatus();
   return ok;
  };
  form.addEventListener('change',e=>{if(!settingsSaving&&!isTrafficDraftControl(e.target))delete savedIndicator.dataset.saveResult;},true);

  const proxy=by('settings-proxy'), proxyDraft=proxy.cloneNode();proxyDraft.id='v2-proxy-draft';proxyDraft.dir='ltr';
  proxy.hidden=true;proxy.after(proxyDraft);proxyDraft.value=proxy.value;
  const proxyPlaceholder=()=>proxyDraft.placeholder=local('Example: socks5://127.0.0.1:1080');
  proxyPlaceholder();new MutationObserver(proxyPlaceholder).observe(root,{attributes:true,attributeFilter:['lang']});
  const proxyRow=controls('v2-proxy-draft');proxyRow.classList.add('v2-network-proxy-row');
  own(proxyRow.querySelector('h2'),'Proxy URL');
  own(proxyRow.querySelector('.setting-info p'),'HTTP, HTTPS or SOCKS5. Credentials are not stored.');
  const mode=by('settings-network-mode');
  const proxyState=own(node('p',null,'v2-proxy-configured'),'Proxy configured; connection not verified.');
  proxyState.id='v2-proxy-state';
  const proxyFeedback=node('p',null,'v2-proxy-feedback');proxyFeedback.id='v2-proxy-feedback';
  proxyFeedback.setAttribute('role','status');
  proxyDraft.setAttribute('aria-describedby',proxyState.id+' '+proxyFeedback.id);
  proxyRow.append(proxyState,proxyFeedback);
  let proxyDirty=false, proxyApplying=false;
  const refreshProxy=()=>{if(!proxyDirty&&document.activeElement!==proxyDraft)proxyDraft.value=proxy.value;
   const stateCopy=proxyDirty?'Proxy changes not applied.':proxy.value.trim()?'Proxy configured; connection not verified.':'No custom proxy. System default uses proxy environment variables.';
   own(proxyState,stateCopy).textContent=local(stateCopy);
   applyProxy.disabled=proxyApplying||!proxyDirty;
   const opt=mode.querySelector('[value=combine]');if(opt){opt.disabled=Boolean(proxy.value.trim());mode.dispatchEvent(new Event('ywd:select-refresh'));}
  };
  const showProxyFeedback=message=>{proxyFeedback.textContent=local(message);proxyDraft.toggleAttribute('aria-invalid',Boolean(message));};
  const applyProxy=own(button('Apply proxy',async ()=>{
   if(proxyApplying)return;
   showProxyFeedback('');
   const value=proxyDraft.value.trim();
   if(value){
    try{const u=new URL(value);if(!['http:','https:','socks5:'].includes(u.protocol)||!u.hostname||u.username||u.password)throw Error();}
    catch{showProxyFeedback('Enter an HTTP, HTTPS or SOCKS5 URL without credentials.');proxyDraft.focus();return;}
   }
   proxyApplying=true;applyProxy.disabled=true;
   try{
    clearTimeout(saveTimer);
    await automaticSave;
    if(value&&mode.value==='combine'){
     showProxyFeedback('Select System default routing before applying a proxy.');
     return;
    }
    const previous=proxy.value;proxy.value=value;
    if(!(await saveSettings('preferences')))proxy.value=previous;
    else {proxyDirty=false;showProxyFeedback('');}
    refreshProxy();
   }finally{proxyApplying=false;refreshProxy();}
  },'primary-btn'),'Apply proxy');
  proxyDraft.after(applyProxy);
  proxyDraft.addEventListener('keydown',event=>{
   if(event.key==='Enter'&&!event.isComposing){event.preventDefault();applyProxy.click();}
  });
  proxyDraft.addEventListener('input',()=>{proxyDirty=proxyDraft.value.trim()!==proxy.value.trim();showProxyFeedback('');refreshProxy();});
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
  const choiceSteppers=[];
  function makeChoiceStepper(id) {
   const select=by(id), wrapper=node('div',null,'v2-number-stepper');
   const title=select.getAttribute('aria-label')||select.closest('.setting-card').querySelector('h2').textContent;
   const fieldLabel=node('output',null,'v2-stepper-value');
   fieldLabel.setAttribute('aria-live','polite');
   function change(delta){
    const target=select.selectedIndex+delta;
    if(target<0||target>=select.options.length)return;
    select.selectedIndex=target;
    select.dispatchEvent(new Event('change',{bubbles:true}));
    sync();
   }
   const less=button('−',()=>change(-1),'secondary-btn'), more=button('+',()=>change(1),'secondary-btn');
   function sync(){
    const index=select.selectedIndex;
    less.disabled=select.disabled||index<=0;
    more.disabled=select.disabled||index>=select.options.length-1;
    fieldLabel.value=select.value||'—';
    less.setAttribute('aria-label',local('Decrease')+' · '+title);
    more.setAttribute('aria-label',local('Increase')+' · '+title);
   }
   wrapper.setAttribute('role','group');wrapper.setAttribute('aria-label',title);
   select.dataset.nativeSelect='';select.hidden=true;select.tabIndex=-1;
   select.after(wrapper);wrapper.append(less,fieldLabel,more);
   select.addEventListener('change',sync);
   select.addEventListener('ywd:select-refresh',sync);
   choiceSteppers.push(sync);sync();
  }
  for(const id of ['settings-concurrency','settings-segments','settings-retries'])makeChoiceStepper(id);
  new MutationObserver(()=>choiceSteppers.forEach(sync=>sync())).observe(root,{attributes:true,attributeFilter:['lang']});
  const filter=()=>{
    const query=search.value.trim().toLocaleLowerCase();
    sectionHeader.hidden=Boolean(query);
    let any=false;
    for(const item of visibleTabs()){
     item.classList.toggle('v2-settings-search-neutral',Boolean(query));
     item.setAttribute('aria-selected',String(!query&&item.dataset.settingsTab===section));
    }
    for(const panel of container.querySelectorAll('[data-setting-group]')){
     const label=tab(panel.dataset.settingGroup)?.textContent||'';
     if(query&&panel.dataset.settingGroup==='downloads'&&((advanced.textContent+' '+label).toLocaleLowerCase().includes(query)))advanced.open=true;
     if(query){panel.hidden=panel.dataset.settingGroup==='connection';}
     let resultLabel=panel.querySelector('.v2-setting-result-label');
     if(!resultLabel){resultLabel=node('h3',null,'v2-setting-result-label');panel.prepend(resultLabel);}
     resultLabel.textContent=label;resultLabel.hidden=!query;
     for(const row of panel.querySelectorAll('.setting-card,.appearance-field,.setting-foot')){
      const hidden=!!query&&!((row.textContent+' '+label+' '+(row.closest('.v2-setting-cluster')?.querySelector('h3')?.textContent||'')).toLocaleLowerCase().includes(query));
      row.classList.toggle('v2-settings-search-hide',hidden);
      if(!hidden&&!row.hidden&&!panel.hidden)any=true;
     }
     for(const block of panel.querySelectorAll('.v2-setting-cluster')){
      block.hidden=Boolean(query)&&![...block.querySelectorAll('.setting-card,.setting-foot')].some(row=>!row.hidden&&!row.classList.contains('v2-settings-search-hide'));
     }
     if(query&&!panel.hidden){
      panel.hidden=![...panel.querySelectorAll('.setting-card,.appearance-field,.setting-foot')].some(row=>!row.hidden&&!row.classList.contains('v2-settings-search-hide'));
     }
    }
    missing.hidden=!query||any;
    if(!query){initialShow(section);paintSection();}
  };
  search.addEventListener('input',filter);
  tabs.addEventListener('click',e=>{if(e.target.closest('[data-settings-tab]')&&search.value){search.value='';filter();}});
  const deferSave=()=>{
    clearTimeout(saveTimer);
    saveTimer=setTimeout(()=>{
     automaticSave=automaticSave.then(()=>{
      if(!invalidPreferenceControl()&&typeof hasSettingsDraft==='function'&&hasSettingsDraft())return saveSettings('preferences');
     });
    },180);
  };
  form.addEventListener('change',e=>{if(!isTrafficDraftControl(e.target)&&e.target!==proxyDraft&&!e.target.matches('[name=app-theme], [name=app-language]'))deferSave()});
  for(const id of ['choose-download-dir','choose-programs-dir','auto-adapters'])by(id)?.addEventListener('click',()=>{const watchId=id==='choose-download-dir'?'settings-download-dir':'settings-programs-dir';if(id==='auto-adapters'){deferSave();return;}const before=by(watchId).value;const since=Date.now();const task=setInterval(()=>{if(by(watchId).value!==before){clearInterval(task);deferSave()}else if(Date.now()-since>60000)clearInterval(task)},200)});
  const screen=by('settings-screen');new MutationObserver(()=>{if(!screen.hidden){speedSync();refreshProxy();syncInstaller();choiceSteppers.forEach(sync=>sync());}}).observe(screen,{attributes:true,attributeFilter:['hidden']});
  for(const [id,glyph,fallback] of [
   ['start-on-sign-in','windows','window-maximize'],['settings-autopaste','clipboard'],['browser-ext-setup','puzzle','link'],
   ['v2-settings-language','languages','globe'],['settings-segments','network','sliders'],['settings-concurrency','queue'],
   ['settings-retries','refresh','update'],['settings-speed-limit','gauge','active'],['settings-download-dir','folder'],
   ['settings-separate-programs','file-programs','file'],['settings-programs-dir','folder'],
   ['settings-segments-auto','network','sliders']
  ]){
   const control=by(id), row=control?.closest('.setting-card');
   if(!row)continue;
   if(!['settings-segments-auto','browser-ext-setup','v2-settings-language'].includes(id)){
    const graphic=sharedIcon(glyph,fallback);graphic.classList.add('v2-setting-row-icon');row.prepend(graphic);
   }
   const toggled=row.querySelector('input[type="checkbox"]');
   if(toggled){
    row.classList.add('v2-setting-toggle-row');toggled.setAttribute('role','switch');
    const heading=row.querySelector('h2');
    if(heading){if(!heading.id)heading.id='v2-setting-label-'+id;toggled.setAttribute('aria-labelledby',heading.id);}
   }
  }
  // Move real controls into surface groups; form names, native bridges and
  // persisted values remain owned by their original handlers.
  const cards=(key,iconName,caption,entries)=>{
   const panel=group(key), block=node('section',null,'v2-setting-cluster'), head=node('header',null,'v2-setting-cluster-head');
   const title=own(node('h3',caption),caption);
   const id='v2-settings-group-'+panel.querySelectorAll('.v2-setting-cluster').length+'-'+key;title.id=id;
   block.setAttribute('aria-labelledby',id);head.append(sharedIcon(iconName),title);
   const rows=node('div',null,'v2-setting-cluster-rows');
   entries[0].before(block);block.append(head,rows);rows.append(...entries);
   return title;
  };
  cards('general','play','Startup & behavior',[controls('start-on-sign-in'),controls('settings-autopaste')]);
  cards('general','puzzle','Browser integration',[controls('browser-ext-setup')]);
  cards('general','languages','Language',[languageRow]);
  cards('downloads','download','Transfer defaults',[controls('settings-concurrency'),controls('settings-segments'),controls('settings-speed-limit')]);
  cards('save','folder','Download location',[controls('settings-download-dir')]);
  cards('save','file-programs','Installer routing',[controls('settings-separate-programs'),controls('settings-programs-dir')]);
  cards('proxy','shield','Proxy connection',[controls('v2-proxy-draft'),by('proxy-test-card'),repeatedProxyNote].filter(Boolean));
  const adaptiveRow=controls('settings-segments-auto');
  const adaptiveTitle=cards('proxy','network','Adaptive connections',[adaptiveRow]);
  adaptiveRow.querySelector('h2').remove();
  by('settings-segments-auto').setAttribute('aria-labelledby',adaptiveTitle.id);
  cards('proxy','wifi','Network routing',[controls('settings-network-mode'),by('network-controls'),by('network-route-note')]);
  speedSync();refreshProxy();syncInstaller();choiceSteppers.forEach(sync=>sync());labels();paintSection();
 }
 function modernQueueWorkspace(){
  const manager=by('queues-dialog');
  if(!manager||manager.classList.contains('v2-queue-workspace'))return;
  manager.classList.add('v2-queue-workspace');
  const queueTitle=by('queue-selected-name'), header=queueTitle.parentElement;
  const iconMark=node('span',null,'v2-queue-workspace-icon');iconMark.append(sharedIcon('layers','queue'));
  const identity=node('div',null,'v2-queue-workspace-identity');
  header.prepend(iconMark,identity);identity.append(queueTitle,by('queue-summary'));
  queueTitle.tabIndex=-1;queueTitle.dir='auto';queueTitle.setAttribute('data-no-translate','');
  const selector=node('div',null,'v2-queue-switcher-wrap');
  const picker=node('select');picker.id='v2-queue-switcher';picker.setAttribute('aria-label','Select queue');
  selector.append(picker);queueTitle.after(selector);

  const controls=node('div',null,'v2-queue-header-actions');
  controls.append(by('queue-stop'),by('queue-start'));
  const overflow=node('details',null,'v2-queue-overflow');overflow.id='v2-selected-queue-menu';
  const trigger=node('summary',null,'icon-btn');
  trigger.title='Queue actions';trigger.setAttribute('aria-label','Queue actions');
  trigger.append(sharedIcon('more'));
  const popup=node('div',null,'v2-queue-overflow-pop');
  for(const [verb,caption,glyph] of [['rename','Rename queue','queue-edit'],['delete','Delete queue','queue-trash']]){
   const action=button(null,()=>{},'scheduler-row-action');
   action.id='v2-queue-'+verb;action.dataset.label=caption;action.dataset.queueManage=verb;
   action.append(sharedIcon(glyph),node('span',caption));
   if(verb==='rename')action.setAttribute('aria-controls','queue-create-form');
   else action.classList.add('scheduler-row-delete');
   popup.append(action);
  }
  overflow.append(trigger,popup);controls.append(overflow);
  header.append(controls);
  header.after(by('queue-tabs'));

  // Put the compact Files toolbar on the same row as the tabs.
  const toolbar=node('div',null,'v2-queue-files-toolbar');
  const tabs=by('queue-tabs');
  tabs.after(toolbar);toolbar.append(tabs);
  const files=by('queue-files-panel'), importButton=by('queue-show-existing');
  const filesGroup=node('div',null,'v2-queue-files-group');
  toolbar.before(filesGroup);filesGroup.append(toolbar,files);
  if(importButton)toolbar.append(importButton);

  const retry=by('queue-retry-count');
  if(retry){
   const wrap=node('div',null,'queue-stepper v2-queue-retry-stepper');
   const adjust=delta=>{
    if(retry.disabled)return;
    const value=retry.valueAsNumber, min=Number(retry.min), max=Number(retry.max);
    retry.value=String(Number.isFinite(value)?Math.max(min,Math.min(max,value+delta)):min);
    retry.dispatchEvent(new Event('input',{bubbles:true}));syncRetry();
   };
   const less=button(null,()=>adjust(-1)),more=button(null,()=>adjust(1));
   for(const [control,name,glyph] of [[less,'Decrease','minus'],[more,'Increase','plus']]){
    control.dataset.v2RetryLabel=name;control.append(sharedIcon(glyph));
   }
   function syncRetry(){
    less.disabled=retry.disabled||retry.valueAsNumber<=Number(retry.min);
    more.disabled=retry.disabled||retry.valueAsNumber>=Number(retry.max);
    const label=retry.labels?.[0]?.textContent?.trim()||'Retries per file';
    for(const control of [less,more]){
     const text=local(control.dataset.v2RetryLabel)+' · '+label;
     control.title=text;control.setAttribute('aria-label',text);
    }
   }
   retry.before(wrap);wrap.append(less,retry,more);
   retry.addEventListener('input',syncRetry);
   new MutationObserver(syncRetry).observe(retry,{attributes:true,attributeFilter:['disabled']});
   new MutationObserver(syncRetry).observe(by('queue-summary'),{subtree:true,childList:true,characterData:true});
   new MutationObserver(syncRetry).observe(root,{attributes:true,attributeFilter:['lang']});
   syncRetry();
  }
  const list=header;
  const dismissMenus=(except)=>list.querySelectorAll('.v2-queue-overflow[open]').forEach(menu=>{if(menu!==except)menu.open=false;});
  document.addEventListener('pointerdown',event=>{if(manager.open)dismissMenus(event.target.closest('.v2-queue-overflow'));});
  const position=(menu)=>{
   const trigger=menu.querySelector('summary'), popup=menu.querySelector('.v2-queue-overflow-pop');
   if(!trigger||!popup)return;
   const a=trigger.getBoundingClientRect(), b=popup.getBoundingClientRect(), margin=8;
   const ideal=root.dir==='rtl'?a.left:a.right-b.width;
   const above=a.bottom+b.height+2*margin>innerHeight;
   const top=above?a.top-b.height-4:a.bottom+4;
   if(a.bottom<=0||a.top>=innerHeight){menu.open=false;return;}
   popup.style.left=Math.max(margin,Math.min(innerWidth-b.width-margin,ideal))+'px';
   popup.style.top=Math.max(margin,top)+'px';
  };
  list.addEventListener('toggle',event=>{
   const menu=event.target;
   if(!menu.matches('.v2-queue-overflow[open]'))return;
   dismissMenus(menu);position(menu);
  },true);
  list.addEventListener('keydown',event=>{
   const menu=event.target.closest('.v2-queue-overflow');
   if(!menu)return;
   const trigger=menu.querySelector('summary');
   if(event.key==='Escape'&&menu.open){event.preventDefault();event.stopPropagation();menu.open=false;trigger.focus();return;}
   if(!['ArrowDown','ArrowUp','Home','End'].includes(event.key))return;
   const options=[...menu.querySelectorAll('button:not(:disabled)')];if(!options.length)return;
   const at=options.indexOf(document.activeElement);
   const next=event.key==='Home'?0:event.key==='End'?options.length-1:event.key==='ArrowDown'?(at+1)%options.length:(at<0?options.length-1:(at+options.length-1)%options.length);
   event.preventDefault();menu.open=true;position(menu);options[next].focus();
  });
  const closeMovingMenus=()=>{if(manager.open)dismissMenus();};
  manager.addEventListener('scroll',closeMovingMenus,true);
  window.addEventListener('resize',closeMovingMenus,{passive:true});
 }
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',install,{once:true});
 else install();
 window.addEventListener('ywd:design-v2',install);
 window.addEventListener('ywd:interface-ready',install);
 window.ywdInstallDesignV2Settings=install;
})();

// This one preference applies immediately by deliberate selection; independent
// of the per-review timing menu and the existing network Apply transaction.
window.addEventListener('DOMContentLoaded',()=>{
 const group=document.querySelector('[data-setting-group=downloads]');
 if(!group||document.querySelector('#v3-default-download-timing'))return;
 const row=document.createElement('div');row.className='setting-card';row.innerHTML='<div class="setting-info"><h2>Default download action</h2><p>Applies to new Add URL reviews. Individual choices never change this default.</p><small role="status" id="v3-default-timing-status"></small></div><select id="v3-default-download-timing" aria-label="Default download action" data-native-select><option value="now">Download now</option><option value="list">Add to list</option></select>';
 group.prepend(row);
 const field=row.querySelector('select'),status=row.querySelector('[role=status]'),key='ywd.v3.defaultDownloadTiming';
 function read(){const saved=state?.settings?.defaultDownloadTiming;if(saved==='list'||saved==='now')return saved;try{return localStorage.getItem(key)==='list'?'list':'now'}catch(_){return 'now'}}
 function refresh(){if(!field.disabled)field.value=read()}
 field.value=read();
 window.addEventListener('ywd:interface-ready',refresh);window.addEventListener('ywd:design-v2',refresh);
 field.addEventListener('change',async()=>{const chosen=field.value;field.disabled=true;try{if(api?.SetDefaultDownloadTiming){await api.SetDefaultDownloadTiming(chosen);state.settings.defaultDownloadTiming=chosen}localStorage.setItem(key,chosen);status.textContent='Saved'}catch(_){field.value=read();status.textContent='Could not save this preference.'}finally{field.disabled=false}});

});
