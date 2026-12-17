/* Exact-source translations for the optional Design Version 2 interface. */
(() => {
 'use strict';
 const keys='Search or paste a link (Ctrl+K)|Search or paste a link|Commands|No matching commands|Show commands|Use ↑ ↓ to move · Enter to open · Esc to close|Match downloads|Open this link|Open queues|Create queue|App menu|Check for updates|Download manager|App tools|Interface design|Original|Version 2|Apply and restart|Back to Original design|Try Design Version 2|Restarting…|Switch interface design?|Downloads resume where the server allows it.|All|Paused|Downloading|Completed|Failed|Queued|Free disk space|Saved|Details|Parts|Copy error details|Download activity|Total speed|Overall progress|Time left|Sort downloads|Active downloads|Download package|Parts in package|Keep|Revert'.split('|');
 const strings={
  fa:'جست‌وجو یا جای‌گذاری پیوند (Ctrl+K)|جست‌وجو یا جای‌گذاری پیوند|فرمان‌ها|فرمانی پیدا نشد|نمایش فرمان‌ها|↑ ↓ جابه‌جایی، Enter باز کردن، Esc بستن|یافتن دانلودهای مرتبط|باز کردن این پیوند|باز کردن صف‌ها|ایجاد صف|منوی برنامه|بررسی به‌روزرسانی‌ها|مدیریت دانلود|ابزارهای برنامه|طراحی رابط|اصلی|نسخهٔ ۲|اعمال و راه‌اندازی دوباره|بازگشت به طرح اصلی|امتحان طرح نسخهٔ ۲|در حال راه‌اندازی دوباره…|طراحی رابط عوض شود؟|اگر سرور اجازه بدهد، دانلودها ادامه پیدا می‌کنند.|همه|متوقف‌شده|در حال دانلود|کامل‌شده|ناموفق|در صف|فضای آزاد دیسک|ذخیره شد|جزئیات|بخش‌ها|کپی جزئیات خطا|فعالیت دانلود|سرعت کل|پیشرفت کلی|زمان باقی‌مانده|مرتب‌سازی دانلودها|دانلودهای فعال|بستهٔ دانلود|بخش‌های بسته|نگه‌داشتن|بازگرداندن',
  es:'Buscar o pegar un enlace (Ctrl+K)|Buscar o pegar un enlace|Comandos|No hay comandos coincidentes|Mostrar comandos|↑ ↓ para moverse · Intro para abrir · Esc para cerrar|Buscar descargas coincidentes|Abrir este enlace|Abrir colas|Crear cola|Menú de la aplicación|Buscar actualizaciones|Gestor de descargas|Herramientas de la aplicación|Diseño de interfaz|Original|Versión 2|Aplicar y reiniciar|Volver al diseño original|Probar el diseño de la versión 2|Reiniciando…|¿Cambiar el diseño de la interfaz?|Las descargas se reanudarán si el servidor lo permite.|Todas|En pausa|Descargando|Completadas|Fallidas|En cola|Espacio libre en disco|Guardado|Detalles|Partes|Copiar detalles del error|Actividad de descarga|Velocidad total|Progreso total|Tiempo restante|Ordenar descargas|Descargas activas|Paquete de descarga|Partes del paquete|Conservar|Revertir',
  tr:'Bağlantı ara veya yapıştır (Ctrl+K)|Bağlantı ara veya yapıştır|Komutlar|Eşleşen komut yok|Komutları göster|↑ ↓ gezin · Enter aç · Esc kapat|Eşleşen indirmeleri bul|Bu bağlantıyı aç|Kuyrukları aç|Kuyruk oluştur|Uygulama menüsü|Güncellemeleri denetle|İndirme yöneticisi|Uygulama araçları|Arayüz tasarımı|Orijinal|Sürüm 2|Uygula ve yeniden başlat|Orijinal tasarıma dön|Sürüm 2 tasarımını dene|Yeniden başlatılıyor…|Arayüz tasarımı değiştirilsin mi?|Sunucu izin verirse indirmeler devam eder.|Tümü|Duraklatıldı|İndiriliyor|Tamamlandı|Başarısız|Kuyrukta|Boş disk alanı|Kaydedildi|Ayrıntılar|Parçalar|Hata ayrıntılarını kopyala|İndirme etkinliği|Toplam hız|Genel ilerleme|Kalan süre|İndirmeleri sırala|Etkin indirmeler|İndirme paketi|Paketteki parçalar|Koru|Geri al',
  ar:'ابحث أو الصق رابطًا (Ctrl+K)|ابحث أو الصق رابطًا|الأوامر|لا أوامر مطابقة|عرض الأوامر|↑ ↓ للتنقل · Enter للفتح · Esc للإغلاق|البحث عن تنزيلات مطابقة|فتح هذا الرابط|فتح قوائم الانتظار|إنشاء قائمة انتظار|قائمة التطبيق|التحقق من التحديثات|مدير التنزيلات|أدوات التطبيق|تصميم الواجهة|الأصلي|الإصدار ٢|تطبيق وإعادة التشغيل|العودة إلى التصميم الأصلي|تجربة تصميم الإصدار ٢|جارٍ إعادة التشغيل…|هل تريد تغيير تصميم الواجهة؟|تُستأنف التنزيلات إذا سمح الخادم بذلك.|الكل|متوقف مؤقتًا|جارٍ التنزيل|مكتمل|فشل|في قائمة الانتظار|مساحة القرص المتاحة|تم الحفظ|التفاصيل|الأجزاء|نسخ تفاصيل الخطأ|نشاط التنزيل|السرعة الإجمالية|التقدم الإجمالي|الوقت المتبقي|فرز التنزيلات|التنزيلات النشطة|حزمة تنزيل|أجزاء الحزمة|إبقاء|تراجع',
  fr:'Rechercher ou coller un lien (Ctrl+K)|Rechercher ou coller un lien|Commandes|Aucune commande correspondante|Afficher les commandes|↑ ↓ pour naviguer · Entrée pour ouvrir · Échap pour fermer|Trouver les téléchargements correspondants|Ouvrir ce lien|Ouvrir les files d’attente|Créer une file d’attente|Menu de l’application|Rechercher des mises à jour|Gestionnaire de téléchargements|Outils de l’application|Style de l’interface|Original|Version 2|Appliquer et redémarrer|Revenir au style original|Essayer le style de la version 2|Redémarrage…|Changer le style de l’interface ?|Les téléchargements reprennent si le serveur le permet.|Tous|En pause|En cours|Terminés|Échoués|En attente|Espace disque libre|Enregistré|Détails|Parties|Copier les détails de l’erreur|Activité des téléchargements|Vitesse totale|Progression globale|Temps restant|Trier les téléchargements|Téléchargements actifs|Paquet de téléchargement|Parties du paquet|Conserver|Annuler',
  de:'Suchen oder Link einfügen (Strg+K)|Suchen oder Link einfügen|Befehle|Keine passenden Befehle|Befehle anzeigen|↑ ↓ zum Navigieren · Eingabe zum Öffnen · Esc zum Schließen|Passende Downloads suchen|Diesen Link öffnen|Warteschlangen öffnen|Warteschlange erstellen|App-Menü|Nach Updates suchen|Download-Manager|App-Werkzeuge|Oberflächendesign|Original|Version 2|Übernehmen und neu starten|Zum Originaldesign zurückkehren|Design Version 2 ausprobieren|Neustart läuft…|Oberflächendesign wechseln?|Downloads werden fortgesetzt, wenn der Server es erlaubt.|Alle|Pausiert|Wird heruntergeladen|Abgeschlossen|Fehlgeschlagen|In Warteschlange|Freier Speicherplatz|Gespeichert|Details|Teile|Fehlerdetails kopieren|Download-Aktivität|Gesamtgeschwindigkeit|Gesamtfortschritt|Verbleibende Zeit|Downloads sortieren|Aktive Downloads|Download-Paket|Teile im Paket|Beibehalten|Rückgängig',
  ja:'検索またはリンクを貼り付け (Ctrl+K)|検索またはリンクを貼り付け|コマンド|一致するコマンドがありません|コマンドを表示|↑ ↓ で移動 · Enter で開く · Esc で閉じる|一致するダウンロードを検索|このリンクを開く|キューを開く|キューを作成|アプリメニュー|更新を確認|ダウンロードマネージャー|アプリのツール|インターフェースデザイン|オリジナル|バージョン 2|適用して再起動|オリジナルのデザインに戻す|デザイン バージョン 2 を試す|再起動中…|デザインを切り替えますか？|サーバーが許可している場合、ダウンロードは再開されます。|すべて|一時停止中|ダウンロード中|完了|失敗|待機中|ディスクの空き容量|保存済み|詳細|パート|エラーの詳細をコピー|ダウンロード状況|合計速度|全体の進捗|残り時間|ダウンロードを並べ替え|実行中のダウンロード|ダウンロードパッケージ|パッケージ内のパート|保持|元に戻す',
  ko:'검색하거나 링크 붙여넣기 (Ctrl+K)|검색하거나 링크 붙여넣기|명령|일치하는 명령 없음|명령 표시|↑ ↓ 이동 · Enter 열기 · Esc 닫기|일치하는 다운로드 검색|이 링크 열기|대기열 열기|대기열 만들기|앱 메뉴|업데이트 확인|다운로드 관리자|앱 도구|인터페이스 디자인|기존 디자인|버전 2|적용하고 다시 시작|기존 디자인으로 돌아가기|디자인 버전 2 사용해 보기|다시 시작하는 중…|인터페이스 디자인을 바꾸시겠어요?|서버가 허용하면 다운로드를 이어서 진행합니다.|전체|일시 중지|다운로드 중|완료|실패|대기 중|디스크 여유 공간|저장됨|세부 정보|분할 파일|오류 세부 정보 복사|다운로드 활동|전체 속도|전체 진행률|남은 시간|다운로드 정렬|진행 중인 다운로드|다운로드 묶음|묶음의 분할 파일|유지|되돌리기',
  'zh-Hans':'搜索或粘贴链接 (Ctrl+K)|搜索或粘贴链接|命令|没有匹配的命令|显示命令|↑ ↓ 移动 · Enter 打开 · Esc 关闭|查找匹配的下载|打开此链接|打开队列|新建队列|应用菜单|检查更新|下载管理器|应用工具|界面设计|原版|版本 2|应用并重新启动|返回原版设计|试用版本 2 设计|正在重新启动…|要切换界面设计吗？|服务器允许时，下载会继续。|全部|已暂停|正在下载|已完成|失败|排队中|可用磁盘空间|已保存|详情|分卷|复制错误详情|下载活动|总速度|总体进度|剩余时间|排序下载|正在进行的下载|下载包|包内分卷|保留|还原'
 };
 const catalogs={en:new Map(keys.map(key=>[key,key]))};
 for(const [language,source] of Object.entries(strings)){
  const values=source.split('|');
  if(values.length!==keys.length) throw new Error('Invalid V2 locale: '+language);
  catalogs[language]=new Map(keys.map((key,i)=>[key,values[i]]));
 }
 const extras = [
  "Select all visible downloads|انتخاب همهٔ دانلودهای قابل مشاهده|Seleccionar todas las descargas visibles|Görünen tüm indirmeleri seç|تحديد كل التنزيلات الظاهرة|Sélectionner tous les téléchargements visibles|Alle sichtbaren Downloads auswählen|表示中のダウンロードをすべて選択|표시된 다운로드 모두 선택|选择所有可见的下载",
  "Filter and sort|فیلتر و مرتب‌سازی|Filtrar y ordenar|Filtrele ve sırala|التصفية والفرز|Filtrer et trier|Filtern und sortieren|絞り込みと並べ替え|필터 및 정렬|筛选和排序",
  "Show {n} more parts|نمایش {n} بخش دیگر|Mostrar {n} partes más|{n} parça daha göster|عرض {n} أجزاء أخرى|Afficher {n} parties de plus|{n} weitere Teile anzeigen|残り {n} パートを表示|분할 파일 {n}개 더 보기|再显示 {n} 个分卷",
  "Show fewer parts|نمایش بخش‌های کمتر|Mostrar menos partes|Daha az parça göster|عرض أجزاء أقل|Afficher moins de parties|Weniger Teile anzeigen|表示するパートを減らす|분할 파일 간략히 보기|显示较少分卷",
  "Transfer mode|حالت انتقال|Modo de transferencia|Aktarım modu|وضع النقل|Mode de transfert|Übertragungsmodus|転送モード|전송 모드|传输模式",
  "Single stream|جریان تکی|Flujo único|Tek akış|دفق واحد|Flux unique|Einzelner Datenstrom|単一ストリーム|단일 스트림|单流",
  "Planned ranges|بازه‌های برنامه‌ریزی‌شده|Rangos previstos|Planlanan aralıklar|النطاقات المخططة|Plages prévues|Geplante Bereiche|予定範囲|계획된 범위|计划范围",
  "Queue actions|عملیات صف|Acciones de cola|Kuyruk işlemleri|إجراءات قائمة الانتظار|Actions de la file|Warteschlangenaktionen|キューの操作|대기열 작업|队列操作",
  "Waiting for an active download|در انتظار دانلود فعال|Esperando una descarga activa|Etkin indirme bekleniyor|بانتظار تنزيل نشط|En attente d’un téléchargement actif|Warte auf einen aktiven Download|実行中のダウンロードを待機中|진행 중인 다운로드를 기다리는 중|正在等待活动下载",
  "Collecting speed…|در حال اندازه‌گیری سرعت…|Midiendo la velocidad…|Hız ölçülüyor…|جارٍ قياس السرعة…|Mesure de la vitesse…|Geschwindigkeit wird gemessen…|速度を測定中…|속도 측정 중…|正在测量速度…",
  "Filter downloads|فیلتر دانلودها|Filtrar descargas|İndirmeleri filtrele|تصفية التنزيلات|Filtrer les téléchargements|Downloads filtern|ダウンロードを絞り込む|다운로드 필터링|筛选下载",
  "Unknown total size|اندازهٔ کل نامشخص|Tamaño total desconocido|Toplam boyut bilinmiyor|الحجم الإجمالي غير معروف|Taille totale inconnue|Gesamtgröße unbekannt|合計サイズ不明|총 크기 알 수 없음|总大小未知",
  "Package|بسته|Paquete|Paket|حزمة|Paquet|Paket|パッケージ|묶음|下载包",
  "Transfer byte ranges|بازه‌های بایتی انتقال|Rangos de bytes de la transferencia|Aktarım bayt aralıkları|نطاقات بايت النقل|Plages d’octets du transfert|Bytebereiche der Übertragung|転送バイト範囲|전송 바이트 범위|传输字节范围",
  "No matching archive parts.|بخش دیگری برای این آرشیو پیدا نشد.|No hay partes del archivo que coincidan.|Eşleşen arşiv parçası yok.|لا توجد أجزاء أرشيف مطابقة.|Aucune partie d’archive correspondante.|Keine passenden Archivteile.|一致するアーカイブのパートがありません。|일치하는 압축 파일 분할본이 없습니다.|没有匹配的压缩分卷。",
  "Could not copy to clipboard.|کپی در کلیپ‌بورد انجام نشد.|No se pudo copiar al portapapeles.|Panoya kopyalanamadı.|تعذّر النسخ إلى الحافظة.|Impossible de copier dans le presse-papiers.|Kopieren in die Zwischenablage fehlgeschlagen.|クリップボードにコピーできませんでした。|클립보드에 복사할 수 없습니다.|无法复制到剪贴板。",
  "Connections|اتصال‌ها|Conexiones|Bağlantılar|الاتصالات|Connexions|Verbindungen|接続数|연결 수|连接数",
  "Queue|صف|Cola|Kuyruk|قائمة الانتظار|File d’attente|Warteschlange|キュー|대기열|队列",
  "Remaining|باقی‌مانده|Restante|Kalan|المتبقي|Restant|Verbleibend|残り|남은 용량|剩余",
  "Started|زمان آغاز|Inicio|Başlangıç|وقت البدء|Début|Gestartet|開始時刻|시작 시간|开始时间",
  "Part|بخش|Parte|Parça|الجزء|Partie|Teil|パート|분할 파일|分卷",
  "{n} parts|{n} بخش|{n} partes|{n} parça|الأجزاء: {n}|{n} parties|{n} Teile|パート数: {n}|분할 파일 {n}개|{n} 个分卷",
  "Copy link|کپی پیوند|Copiar enlace|Bağlantıyı kopyala|نسخ الرابط|Copier le lien|Link kopieren|リンクをコピー|링크 복사|复制链接",
  "Open link|باز کردن پیوند|Abrir enlace|Bağlantıyı aç|فتح الرابط|Ouvrir le lien|Link öffnen|リンクを開く|링크 열기|打开链接",
  "Retry|تلاش دوباره|Reintentar|Yeniden dene|إعادة المحاولة|Réessayer|Erneut versuchen|再試行|다시 시도|重试",
  "Open file|باز کردن فایل|Abrir archivo|Dosyayı aç|فتح الملف|Ouvrir le fichier|Datei öffnen|ファイルを開く|파일 열기|打开文件",
  "Change interface design?|طراحی رابط عوض شود؟|¿Cambiar el diseño de la interfaz?|Arayüz tasarımı değiştirilsin mi?|هل تريد تغيير تصميم الواجهة؟|Changer le style de l’interface ?|Oberflächendesign wechseln?|デザインを切り替えますか？|인터페이스 디자인을 바꾸시겠어요?|要切换界面设计吗？",
  "Save or discard Settings changes before switching designs.|قبل از تغییر طراحی، تغییرات تنظیمات را ذخیره یا لغو کن.|Guarda o descarta los cambios de ajustes antes de cambiar de diseño.|Tasarımı değiştirmeden önce ayar değişikliklerini kaydet veya geri al.|احفظ تغييرات الإعدادات أو تجاهلها قبل تغيير التصميم.|Enregistrez ou annulez les modifications des paramètres avant de changer de style.|Einstellungsänderungen vor dem Designwechsel speichern oder verwerfen.|デザインを切り替える前に、設定の変更を保存または破棄してください。|디자인을 바꾸기 전에 설정 변경 사항을 저장하거나 취소하세요.|切换设计前，请保存或放弃设置更改。",
  "Design switching requires the desktop app.|تغییر طراحی فقط در برنامهٔ دسکتاپ ممکن است.|Para cambiar el diseño necesitas la aplicación de escritorio.|Tasarımı değiştirmek için masaüstü uygulaması gerekir.|يتطلب تبديل التصميم تطبيق سطح المكتب.|Le changement de style nécessite l’application de bureau.|Für den Designwechsel ist die Desktop-App erforderlich.|デザインの切り替えにはデスクトップアプリが必要です。|디자인 변경에는 데스크톱 앱이 필요합니다.|切换设计需要桌面应用。",
  "Enter an HTTP, HTTPS or SOCKS5 URL without credentials.|نشانی HTTP، HTTPS یا SOCKS5 را بدون نام کاربری یا رمز وارد کن.|Introduce una URL HTTP, HTTPS o SOCKS5 sin credenciales.|Kimlik bilgisi içermeyen bir HTTP, HTTPS veya SOCKS5 URL’si gir.|أدخل عنوان HTTP أو HTTPS أو SOCKS5 من دون بيانات اعتماد.|Saisissez une URL HTTP, HTTPS ou SOCKS5 sans identifiants.|Gib eine HTTP-, HTTPS- oder SOCKS5-URL ohne Anmeldedaten ein.|認証情報を含まない HTTP、HTTPS、SOCKS5 の URL を入力してください。|인증 정보가 없는 HTTP, HTTPS 또는 SOCKS5 URL을 입력하세요.|请输入不含凭据的 HTTP、HTTPS 或 SOCKS5 URL。",
  "Set at least 64 KiB/s.|حداقل ۶۴ کیبی‌بایت بر ثانیه تنظیم کن.|Establece al menos 64 KiB/s.|En az 64 KiB/s olarak ayarla.|اضبط القيمة على 64 كِبيبايت في الثانية على الأقل.|Définissez au moins 64 Kio/s.|Stelle mindestens 64 KiB/s ein.|64 KiB/s 以上に設定してください。|64 KiB/s 이상으로 설정하세요.|请设置为至少 64 KiB/s。",
  "Adding…|در حال افزودن…|Añadiendo…|Ekleniyor…|جارٍ الإضافة…|Ajout…|Wird hinzugefügt…|追加中…|추가 중…|正在添加…",
  "Resume all|ادامهٔ همه|Reanudar todo|Tümünü sürdür|استئناف الكل|Tout reprendre|Alle fortsetzen|すべて再開|모두 다시 시작|全部继续",
  "Ascending|صعودی|Ascendente|Artan|تصاعدي|Croissant|Aufsteigend|昇順|오름차순|升序",
  "Descending|نزولی|Descendente|Azalan|تنازلي|Décroissant|Absteigend|降順|내림차순|降序",
  "{total} downloads · {active} active · {queued} queued|{total} دانلود · {active} فعال · {queued} در صف|Descargas: {total} · Activas: {active} · En cola: {queued}|{total} indirme · {active} etkin · {queued} kuyrukta|التنزيلات: {total} · النشطة: {active} · في الانتظار: {queued}|Téléchargements : {total} · Actifs : {active} · En attente : {queued}|Downloads: {total} · Aktiv: {active} · Wartend: {queued}|ダウンロード {total} 件 · 実行中 {active} 件 · 待機中 {queued} 件|다운로드 {total}개 · 진행 중 {active}개 · 대기 중 {queued}개|下载 {total} 项 · 进行中 {active} 项 · 排队中 {queued} 项",
  "active|فعال|activas|etkin|نشطة|actifs|aktiv|実行中|진행 중|进行中",
  "queued|در صف|en cola|kuyrukta|في الانتظار|en attente|wartend|待機中|대기 중|排队中",
  "Live speed|سرعت لحظه‌ای|Velocidad en directo|Anlık hız|السرعة الحالية|Vitesse en direct|Aktuelle Geschwindigkeit|現在の速度|실시간 속도|实时速度",
  "Schedule & settings|زمان‌بندی و تنظیمات|Horario y ajustes|Zamanlama ve ayarlar|الجدول والإعدادات|Planification et réglages|Zeitplan und Einstellungen|スケジュールと設定|일정 및 설정|计划与设置",
  "Files in the queue|فایل‌های صف|Archivos de la cola|Kuyruktaki dosyalar|الملفات في قائمة الانتظار|Fichiers en attente|Dateien in der Warteschlange|キュー内のファイル|대기열 파일|队列中的文件",
  "Free & Open Source|رایگان و متن‌باز|Gratis y de código abierto|Ücretsiz ve açık kaynak|مجاني ومفتوح المصدر|Gratuit et open source|Kostenlos und quelloffen|無料・オープンソース|무료 오픈 소스|免费开源"
 ];
 for(const row of extras){
  const [key,...values]=row.split('|');
  Object.values(catalogs).forEach((catalog,i)=>catalog.set(key,i?values[i-1]:key));
 }
 for(const [language, entries] of Object.entries({
  "ar": {
    "Group downloads to start them together or on a schedule.": "اجمع التنزيلات لبدئها معًا أو وفق جدول زمني.",
    "When you click Add URL, copied text containing HTTP(S) links fills the input automatically.": "عند النقر على إضافة رابط، تُملأ الخانة تلقائيًا بالنص المنسوخ الذي يحتوي على روابط HTTP أو HTTPS.",
    "Enabled": "مفعّل",
    "Optional browser extension": "إضافة المتصفح الاختيارية",
    "Send download links from a supported Chromium browser. The app prepares the extension; you finish enabling it in your browser.": "أرسل روابط التنزيل من متصفح Chromium مدعوم. يجهّز التطبيق الإضافة وتكمل أنت تفعيلها في المتصفح.",
    "Set up in browser": "الإعداد في المتصفح",
    "The clipboard is read only when you open Add URL. No background clipboard monitoring.": "تُقرأ الحافظة فقط عند فتح إضافة رابط، ولا تُراقب في الخلفية.",
    "Settings apply to new downloads.": "تنطبق الإعدادات على التنزيلات الجديدة.",
    "Preview a look, then save to keep it.": "عاين المظهر ثم احفظه للاحتفاظ به.",
    "Classic": "كلاسيكي",
    "Midnight blue": "أزرق ليلي",
    "Cinema": "سينما",
    "Black and red": "أسود وأحمر",
    "Light": "فاتح",
    "Same icons, lighter colors": "الأيقونات نفسها بألوان أفتح",
    "Pink": "وردي",
    "Dark rose with playful icons": "وردي داكن مع أيقونات مرحة",
    "Matrix": "ماتريكس",
    "Black and terminal green": "أسود وأخضر طرفي",
    "Pure Black": "أسود خالص",
    "Black surfaces, neutral controls": "أسطح سوداء وعناصر تحكم محايدة",
    "How many different files can transfer at once. Jobs start in FIFO order.": "عدد الملفات التي يمكن تنزيلها في الوقت نفسه. تُنفّذ المهام حسب ترتيب إضافتها.",
    "Shared across the file’s connections. Enter 0 for unlimited, or 64–1048576 KiB/s.": "تتقاسم اتصالات الملف هذا الحد. أدخل 0 لإلغاء الحدّ، أو قيمة بين 64 و1048576 كيبيبايت في الثانية.",
    "Try each compatible adapter on failure. This setting controls the minimum retry budget.": "عند الفشل، جرّب كل محوّل متوافق. يحدد هذا الإعداد الحد الأدنى لعدد المحاولات.",
    "Temporary parts and finished downloads go in the chosen folder.": "تُحفَظ الأجزاء المؤقتة والتنزيلات المكتملة في المجلد المختار.",
    "Separate software installers": "فصل مثبتات البرامج",
    "Store downloaded .exe, .msi, .msix and .appx installers in another folder.": "احفظ ملفات التثبيت المنزّلة بصيغ .exe و.msi و.msix و.appx في مجلد آخر.",
    "Installer downloads folder": "مجلد تنزيل ملفات التثبيت",
    "This sets the destination of downloaded installer files. It does not change where programs are installed by Windows.": "يحدد هذا مكان حفظ ملفات التثبيت المنزّلة، ولا يغيّر مكان تثبيت البرامج في ويندوز.",
    "Proxy settings apply to future or resumed downloads, not transfers already in progress.": "تنطبق إعدادات الوكيل على التنزيلات الجديدة أو المستأنفة، لا على عمليات النقل الجارية.",
    "HTTP / HTTPS / SOCKS5 proxy": "وكيل HTTP / HTTPS / SOCKS5",
    "Optional proxy URL for new transfers. Leave empty to use system environment proxy settings. Credentials are not stored.": "عنوان وكيل اختياري للتنزيلات الجديدة. اتركه فارغًا لاستخدام إعدادات وكيل النظام. لا تُحفَظ بيانات الاعتماد.",
    "Use multiple Internet connections": "استخدام اتصالات إنترنت متعددة",
    "Spread downloads across up to 32 active IPv4 adapters, with up to 64 connections per file.": "وزّع التنزيلات على ما يصل إلى 32 محوّل IPv4 نشطًا، بحد أقصى 64 اتصالًا للملف.",
    "Combining requires direct connections and matching HTTP range responses. Disable the configured proxy to use it.": "يتطلب الدمج اتصالات مباشرة واستجابات نطاق HTTP متطابقة. عطّل الوكيل المُعدّ لاستخدامه.",
    "Check for new versions from the official You Want Download releases.": "تحقّق من الإصدارات الجديدة المنشورة رسميًا لتطبيق You Want Download.",
    "You're using": "إصدارك الحالي",
    "Check for an update. Nothing is downloaded or installed without your approval.": "تحقّق من وجود تحديث. لا يُنزّل أو يُثبّت شيء إلا بموافقتك.",
    "Open releases": "فتح صفحة الإصدارات",
    "Before installing": "قبل التثبيت",
    "The app will close to apply the update. Finish or pause your downloads first. Open releases if you prefer to update manually.": "سيُغلَق التطبيق لتطبيق التحديث. أكمل التنزيلات أو أوقفها مؤقتًا أولًا. افتح صفحة الإصدارات للتحديث يدويًا.",
    "This action is available in the installed Windows app.": "يتوفر هذا الإجراء في تطبيق ويندوز المثبّت."
  },
  "fa": {
    "This action is available in the installed Windows app.": "این کار در نسخهٔ نصب‌شدهٔ ویندوز در دسترس است."
  }
})) {
  for(const [key,value] of Object.entries(entries)) catalogs[language].set(key,value);
 }
 for(const [language, entries] of Object.entries({
  "ar": {
    "Held": "بانتظار البدء",
    "Choose a queue, set when it starts, and order its downloads.": "اختر قائمة انتظار وحدّد موعد بدء التنزيلات وترتيبها.",
    "Save limit": "حفظ الحد",
    "Add downloads": "إضافة تنزيلات",
    "Order": "الترتيب",
    "Waiting to start": "بانتظار البدء",
    "Schedule mode": "وضع الجدولة",
    "Once": "مرة واحدة",
    "Repeat on selected days": "التكرار في الأيام المحدّدة",
    "Start downloads at": "بدء التنزيلات في",
    "Stop downloads at": "إيقاف التنزيلات في",
    "No schedule set.": "لم تُحدّد جدولة.",
    "Enable a start, a stop, or both. The app must be open and awake to run the queue.": "فعّل وقت البدء أو الإيقاف أو كليهما. يجب أن يظل التطبيق مفتوحًا وألا يكون الجهاز في وضع السكون.",
    "Time zone": "المنطقة الزمنية",
    "Failed downloads": "التنزيلات الفاشلة",
    "Retry temporary failures automatically": "إعادة محاولة الأخطاء المؤقتة تلقائيًا",
    "A dropped single-connection download gets one recovery attempt even with extra retries off. Permanent errors such as 404 are not retried.": "يحاول التطبيق استعادة التنزيل ذي الاتصال الواحد مرةً واحدة بعد انقطاعه، حتى عند تعطيل المحاولات الإضافية. لا تُعاد محاولة الأخطاء الدائمة مثل 404.",
    "Start selected queue": "بدء القائمة المحدّدة",
    "Window title bar": "شريط عنوان النافذة",
    "Move window": "تحريك النافذة",
    "Close app window": "إغلاق نافذة التطبيق",
    "Main sections": "الأقسام الرئيسية",
    "Preferences": "التفضيلات",
    "Download toolbar": "شريط أدوات التنزيل",
    "Selected download": "التنزيل المحدّد",
    "Resume selected": "استئناف المحدّد",
    "Pause selected": "إيقاف المحدّد مؤقتًا",
    "File type": "نوع الملف",
    "Search files…": "ابحث في الملفات…",
    "Select all visible downloads": "تحديد كل التنزيلات الظاهرة",
    "Sort by Name": "فرز حسب الاسم",
    "Sort by Size": "فرز حسب الحجم",
    "Sort by Progress": "فرز حسب التقدّم",
    "Sort by Status": "فرز حسب الحالة",
    "Sort by Speed": "فرز حسب السرعة",
    "More actions": "إجراءات أخرى",
    "Saved queues": "القوائم المحفوظة",
    "Start queue": "بدء القائمة",
    "Stop queue": "إيقاف القائمة",
    "Rename queue": "إعادة تسمية القائمة",
    "Delete queue": "حذف القائمة",
    "Decrease simultaneous downloads": "تقليل عدد التنزيلات المتزامنة",
    "Increase simultaneous downloads": "زيادة عدد التنزيلات المتزامنة",
    "Import from downloads already in the app": "استيراد من التنزيلات الموجودة في التطبيق",
    "Queue file list": "قائمة ملفات الانتظار",
    "Downloads in selected queue": "التنزيلات في القائمة المحدّدة",
    "Move up": "تحريك لأعلى",
    "Move down": "تحريك لأسفل",
    "Remove from queue (keep the download)": "إزالة من القائمة مع الاحتفاظ بالتنزيل",
    "Start hour": "ساعة البدء",
    "Start minute": "دقيقة البدء",
    "End hour": "ساعة الانتهاء",
    "End minute": "دقيقة الانتهاء",
    "Pause this queue and cancel its scheduled start": "إيقاف القائمة مؤقتًا وإلغاء موعد بدئها",
    "Paste links to review them and start the ones you choose.": "الصق الروابط لمراجعتها وبدء تنزيل ما تختاره.",
    "Paste up to 200 direct HTTP(S) links, including links inside text. Previewing them does not contact any website.": "الصق حتى 200 رابط HTTP(S) مباشر، بما في ذلك الروابط داخل نص. لا يتصل التطبيق بأي موقع أثناء المعاينة.",
    "Save to": "الحفظ في",
    "Close Add URLs": "إغلاق إضافة الروابط",
    "Open downloads folder": "فتح مجلد التنزيلات",
    "Resume paused": "استئناف المتوقّف مؤقتًا",
    "Clear completed list": "مسح قائمة التنزيلات المكتملة",
    "Tools": "الأدوات",
    "Source code": "الشيفرة المصدرية",
    "GitHub releases": "إصدارات GitHub",
    "Settings sections": "أقسام الإعدادات",
    "{n} active": "{n} نشط",
    "{n} queued": "{n} في الانتظار",
    "{n} downloads · {m} active": "التنزيلات: {n} · النشطة: {m}",
    "{n} held · {m} total": "في الانتظار: {n} · الإجمالي: {m}",
    "App-wide limit: {n} simultaneous downloads.": "الحد للتطبيق: {n} تنزيلات متزامنة.",
    "{name} up": "تحريك {name} لأعلى",
    "{name} down": "تحريك {name} لأسفل",
    "Remove {name} from queue": "إزالة {name} من القائمة",
    "Select {name}": "تحديد {name}",
    "More actions for {name}": "إجراءات أخرى لـ {name}",
    "Pause {name}": "إيقاف {name} مؤقتًا",
    "Resume {name}": "استئناف {name}",
    "Retry {name}": "إعادة محاولة {name}"
  },
  "fa": {
    "Saved queues": "صف‌های ذخیره‌شده",
    "Start queue": "شروع صف",
    "Stop queue": "توقف صف",
    "Rename queue": "تغییر نام صف",
    "Delete queue": "حذف صف",
    "Import from downloads already in the app": "وارد کردن از دانلودهای موجود در برنامه",
    "Start hour": "ساعت شروع",
    "Start minute": "دقیقهٔ شروع",
    "End hour": "ساعت پایان",
    "End minute": "دقیقهٔ پایان",
    "Using saved download folder.": "پوشهٔ ذخیره‌شدهٔ دانلود استفاده می‌شود.",
    "{n} active": "{n} فعال",
    "{n} queued": "{n} در صف",
    "{n} downloads · {m} active": "{n} دانلود · {m} فعال",
    "{name} up": "انتقال {name} به بالا",
    "{name} down": "انتقال {name} به پایین",
    "Remove {name} from queue": "حذف {name} از صف",
    "Retry {name}": "تلاش دوباره برای {name}"
  }
})) {
  for(const [key,value] of Object.entries(entries)) catalogs[language].set(key,value);
 }
 for(const [language, entries] of Object.entries({
  fa: {'Select all':'انتخاب همه', 'Settings saved.':'تنظیمات ذخیره شد.', '{n} selected':'{n} مورد انتخاب شده', 'Saving…':'در حال ذخیره…'},
  ar: {'Select all':'تحديد الكل', 'Settings saved.':'حُفظت الإعدادات.', '{n} selected':'تم تحديد {n}', 'Saving…':'جارٍ الحفظ…'},
 })) for(const [key,value] of Object.entries(entries)) catalogs[language].set(key,value);
 const progressCopy=[
  [
    "Loading download history…",
    "در حال بارگیری سابقهٔ دانلود…",
    "Cargando el historial de descargas…",
    "İndirme geçmişi yükleniyor…",
    "جارٍ تحميل سجل التنزيلات…",
    "Chargement de l’historique des téléchargements…",
    "Downloadverlauf wird geladen…",
    "ダウンロード履歴を読み込み中…",
    "다운로드 기록을 불러오는 중…",
    "正在加载下载历史…"
  ],
  [
    "Loading more downloads…",
    "در حال بارگیری دانلودهای بیشتر…",
    "Cargando más descargas…",
    "Diğer indirmeler yükleniyor…",
    "جارٍ تحميل المزيد من التنزيلات…",
    "Chargement d’autres téléchargements…",
    "Weitere Downloads werden geladen…",
    "続きのダウンロードを読み込み中…",
    "추가 다운로드를 불러오는 중…",
    "正在加载更多下载…"
  ],
  [
    "Could not load download history.",
    "بارگیری سابقهٔ دانلود ناموفق بود.",
    "No se pudo cargar el historial de descargas.",
    "İndirme geçmişi yüklenemedi.",
    "تعذّر تحميل سجل التنزيلات.",
    "Impossible de charger l’historique des téléchargements.",
    "Der Downloadverlauf konnte nicht geladen werden.",
    "ダウンロード履歴を読み込めませんでした。",
    "다운로드 기록을 불러오지 못했습니다.",
    "无法加载下载历史。"
  ],
  [
    "Waiting for confirmation…",
    "در انتظار تأیید…",
    "Esperando confirmación…",
    "Onay bekleniyor…",
    "في انتظار التأكيد…",
    "En attente de confirmation…",
    "Warten auf Bestätigung…",
    "確認を待っています…",
    "확인 대기 중…",
    "正在等待确认…"
  ],
  [
    "Review request",
    "بررسی درخواست",
    "Revisar solicitud",
    "İsteği incele",
    "مراجعة الطلب",
    "Examiner la demande",
    "Anfrage prüfen",
    "リクエストを確認",
    "요청 검토",
    "查看请求"
  ],
  [
    "Dismiss",
    "بستن",
    "Cerrar",
    "Kapat",
    "إغلاق",
    "Fermer",
    "Schließen",
    "閉じる",
    "닫기",
    "关闭"
  ],
  [
    "Download request failed.",
    "درخواست دانلود ناموفق بود.",
    "No se pudo solicitar la descarga.",
    "İndirme isteği başarısız oldu.",
    "فشل طلب التنزيل.",
    "La demande de téléchargement a échoué.",
    "Die Downloadanfrage ist fehlgeschlagen.",
    "ダウンロードのリクエストに失敗しました。",
    "다운로드 요청이 실패했습니다.",
    "下载请求失败。"
  ],
  [
    "A download already exists.",
    "این دانلود از قبل وجود دارد.",
    "Esta descarga ya existe.",
    "Bu indirme zaten var.",
    "هذا التنزيل موجود بالفعل.",
    "Ce téléchargement existe déjà.",
    "Dieser Download ist bereits vorhanden.",
    "このダウンロードはすでに存在します。",
    "이미 있는 다운로드입니다.",
    "该下载已存在。"
  ]
];
 for(const row of progressCopy)row.forEach((value,i)=>catalogs[['en','fa','es','tr','ar','fr','de','ja','ko','zh-Hans'][i]].set(row[0],value));
 const pendingNames=['Download request','درخواست دانلود','Solicitud de descarga','İndirme isteği','طلب التنزيل','Demande de téléchargement','Downloadanfrage','ダウンロードのリクエスト','다운로드 요청','下载请求'];
 pendingNames.forEach((value,i)=>catalogs[['en','fa','es','tr','ar','fr','de','ja','ko','zh-Hans'][i]].set(pendingNames[0],value));
 const emptyCopy={"en": ["No active downloads", "No completed downloads", "No failed downloads", "No waiting downloads"], "fa": ["دانلود فعالی نیست", "دانلودی کامل نشده", "دانلود ناموفقی نیست", "دانلودی در صف نیست"], "ar": ["لا تنزيلات نشطة", "لا تنزيلات مكتملة", "لا تنزيلات فاشلة", "لا تنزيلات في الانتظار"], "es": ["No hay descargas activas", "No hay descargas completadas", "No hay descargas fallidas", "No hay descargas en espera"], "tr": ["Etkin indirme yok", "Tamamlanmış indirme yok", "Başarısız indirme yok", "Bekleyen indirme yok"], "de": ["Keine aktiven Downloads", "Keine abgeschlossenen Downloads", "Keine fehlgeschlagenen Downloads", "Keine wartenden Downloads"], "fr": ["Aucun téléchargement actif", "Aucun téléchargement terminé", "Aucun téléchargement échoué", "Aucun téléchargement en attente"], "ja": ["実行中のダウンロードはありません", "完了したダウンロードはありません", "失敗したダウンロードはありません", "待機中のダウンロードはありません"], "ko": ["진행 중인 다운로드가 없습니다", "완료된 다운로드가 없습니다", "실패한 다운로드가 없습니다", "대기 중인 다운로드가 없습니다"], "zh-Hans": ["没有正在进行的下载", "没有已完成的下载", "没有失败的下载", "没有等待中的下载"]};
 for(const [language,labels] of Object.entries(emptyCopy))labels.forEach((value,i)=>catalogs[language].set(emptyCopy.en[i],value));
 const inspectorCopy=[
  ['File information','اطلاعات فایل','Información del archivo','Dosya bilgileri','معلومات الملف','Informations sur le fichier','Dateiinformationen','ファイル情報','파일 정보','文件信息'],
  ['Location and source','مسیر و منبع','Ubicación y origen','Konum ve kaynak','الموقع والمصدر','Emplacement et source','Speicherort und Quelle','保存先とソース','저장 위치 및 출처','位置和来源'],
  ['Configured default connections','تعداد پیش‌فرض اتصال‌ها','Conexiones predeterminadas','Varsayılan bağlantı sayısı','عدد الاتصالات الافتراضي','Connexions par défaut','Standardanzahl der Verbindungen','既定の接続数','기본 연결 수','默认连接数'],
  ['Transfer','انتقال','Transferencia','Aktarım','النقل','Transfert','Übertragung','転送','전송','传输'],
  ['Advanced','پیشرفته','Avanzado','Gelişmiş','متقدم','Avancé','Erweitert','詳細設定','고급','高级']
 ];
 for(const row of inspectorCopy)row.forEach((value,i)=>catalogs[['en','fa','es','tr','ar','fr','de','ja','ko','zh-Hans'][i]].set(row[0],value));
 window.ywdDesignV2LocaleCopy=Object.freeze(catalogs);
})();
