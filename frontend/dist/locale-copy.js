/* Desktop copy. Columns: es, tr, ar, fr, de, ja, ko, zh-Hans.
 * Keep names, paths, URLs and numbers out of this catalog.
 */
(() => {
 'use strict';
 const locales = ['es','tr','ar','fr','de','ja','ko','zh-Hans'];
 const rows = `
Actions|Acciones|İşlemler|الإجراءات|Actions|Aktionen|操作|작업|操作
Scheduled starts require the app to be open and awake.|Los inicios programados requieren que la aplicación esté abierta y activa.|Zamanlanmış başlangıçlar için uygulamanın açık ve uyanık olması gerekir.|يتطلب بدء التنزيل المجدول أن يكون التطبيق مفتوحًا والجهاز مستيقظًا.|Les démarrages planifiés nécessitent que l’application soit ouverte et active.|Geplante Starts erfordern eine geöffnete App und ein waches Gerät.|予約開始にはアプリが開いていてデバイスが起動している必要があります。|예약 시작을 위해 앱이 열려 있고 기기가 깨어 있어야 합니다.|计划启动要求应用保持打开且设备处于唤醒状态。
Scheduling help|Ayuda de programación|Zamanlama yardımı|مساعدة الجدولة|Aide à la planification|Zeitplanhilfe|スケジュールのヘルプ|예약 도움말|计划帮助
Saved schedule|Programación guardada|Kaydedilen zamanlama|الجدول المحفوظ|Planification enregistrée|Gespeicherter Zeitplan|保存済みスケジュール|저장된 예약|已保存的计划
Unsaved schedule changes|Cambios de programación sin guardar|Kaydedilmemiş zamanlama değişiklikleri|تغييرات الجدولة غير المحفوظة|Modifications de planification non enregistrées|Nicht gespeicherte Zeitplanänderungen|未保存のスケジュール変更|저장되지 않은 예약 변경 사항|未保存的计划更改
Choose a different stop time.|Elige otra hora de parada.|Farklı bir durdurma saati seçin.|اختر وقت توقف آخر.|Choisissez une autre heure d’arrêt.|Wählen Sie eine andere Stoppzeit.|異なる停止時刻を選択してください。|다른 중지 시간을 선택하세요.|请选择其他停止时间。
Choose at least one weekday.|Elige al menos un día de la semana.|En az bir gün seçin.|اختر يومًا واحدًا على الأقل من الأسبوع.|Choisissez au moins un jour de la semaine.|Wählen Sie mindestens einen Wochentag.|曜日を少なくとも1つ選択してください。|요일을 하나 이상 선택하세요.|请至少选择一个星期中的日期。
Stop and clear schedule|Detener y borrar programación|Durdur ve zamanlamayı temizle|إيقاف ومسح الجدولة|Arrêter et effacer la planification|Stoppen und Zeitplan löschen|停止してスケジュールを消去|중지하고 예약 지우기|停止并清除计划
Move download up|Subir descarga|İndirmeyi yukarı taşı|نقل التنزيل لأعلى|Déplacer le téléchargement vers le haut|Download nach oben verschieben|ダウンロードを上へ移動|다운로드 위로 이동|上移下载
Move download down|Bajar descarga|İndirmeyi aşağı taşı|نقل التنزيل لأسفل|Déplacer le téléchargement vers le bas|Download nach unten verschieben|ダウンロードを下へ移動|다운로드 아래로 이동|下移下载
Select queue|Seleccionar cola|Kuyruk seç|اختر قائمة الانتظار|Sélectionner une file|Warteschlange auswählen|キューを選択|대기열 선택|选择队列
Rename queue|Renombrar cola|Kuyruğu yeniden adlandır|إعادة تسمية قائمة الانتظار|Renommer la file|Warteschlange umbenennen|キューの名前を変更|대기열 이름 변경|重命名队列
Already first in the queue|Ya es el primero de la cola|Zaten kuyruğun başında|الأول بالفعل في قائمة الانتظار|Déjà en tête de file|Bereits an erster Stelle der Warteschlange|すでにキューの先頭です|이미 대기열의 첫 항목입니다|已是队列中的第一项
Already last in the queue|Ya es el último de la cola|Zaten kuyruğun sonunda|الأخير بالفعل في قائمة الانتظار|Déjà en fin de file|Bereits an letzter Stelle der Warteschlange|すでにキューの末尾です|이미 대기열의 마지막 항목입니다|已是队列中的最后一项
Retry pending|Reintento pendiente|Yeniden deneme bekleniyor|بانتظار إعادة المحاولة|Nouvelle tentative en attente|Erneuter Versuch ausstehend|再試行待ち|재시도 대기 중|等待重试
Settings|Ajustes|Ayarlar|الإعدادات|Paramètres|Einstellungen|設定|설정|设置
App language|Idioma de la aplicación|Uygulama dili|لغة التطبيق|Langue de l’application|App-Sprache|アプリの言語|앱 언어|应用语言
Change the interface language.|Cambia el idioma de la interfaz.|Arayüz dilini değiştirin.|غيّر لغة الواجهة.|Changez la langue de l’interface.|Oberflächensprache ändern.|画面の表示言語を変更します。|인터페이스 언어를 변경합니다.|更改界面语言。
Appearance|Apariencia|Görünüm|المظهر|Apparence|Darstellung|外観|모양|外观
Theme|Tema|Tema|السمة|Thème|Design|テーマ|테마|主题
General|General|Genel|عام|Général|Allgemein|一般|일반|常规
Interface|Interfaz|Arayüz|الواجهة|Interface|Oberfläche|インターフェース|인터페이스|界面
Connection|Conexión|Bağlantı|الاتصال|Connexion|Verbindung|接続|연결|连接
Network|Red|Ağ|الشبكة|Réseau|Netzwerk|ネットワーク|네트워크|网络
Connections per download|Conexiones por descarga|İndirme başına bağlantı|الاتصالات لكل تنزيل|Connexions par téléchargement|Verbindungen pro Download|ダウンロードごとの接続数|다운로드당 연결 수|每项下载的连接数
Applies when any download starts or resumes. If the server rejects parallel requests, the app checks whether one connection works.|Se aplica al iniciar o reanudar una descarga. Si el servidor rechaza las solicitudes simultáneas, la aplicación comprueba si funciona una sola conexión.|Her indirme başladığında veya sürdürüldüğünde uygulanır. Sunucu paralel istekleri reddederse uygulama tek bağlantıyı dener.|يُطبّق عند بدء أي تنزيل أو استئنافه. إذا رفض الخادم الطلبات المتوازية، يتحقق التطبيق من إمكانية التنزيل باتصال واحد.|S’applique au démarrage ou à la reprise d’un téléchargement. Si le serveur refuse les requêtes simultanées, l’application vérifie si une seule connexion fonctionne.|Gilt beim Starten oder Fortsetzen eines Downloads. Lehnt der Server parallele Anfragen ab, prüft die App eine einzelne Verbindung.|ダウンロードの開始・再開時に適用されます。サーバーが並列リクエストを拒否した場合は、単一接続でダウンロードできるか確認します。|다운로드를 시작하거나 재개할 때 적용됩니다. 서버가 병렬 요청을 거부하면 연결 하나로 다운로드할 수 있는지 확인합니다.|在开始或恢复下载时生效。如果服务器拒绝并行请求，应用会检查是否可使用单个连接下载。
Downloads|Descargas|İndirmeler|التنزيلات|Téléchargements|Downloads|ダウンロード|다운로드|下载
All downloads|Todas las descargas|Tüm indirmeler|كل التنزيلات|Tous les téléchargements|Alle Downloads|すべてのダウンロード|모든 다운로드|所有下载
Downloading|Descargando|İndiriliyor|جارٍ التنزيل|Téléchargement en cours|Wird heruntergeladen|ダウンロード中|다운로드 중|正在下载
Completed|Completadas|Tamamlananlar|مكتملة|Terminés|Abgeschlossen|完了|완료|已完成
Failed|Fallidas|Başarısız|فاشلة|Échecs|Fehlgeschlagen|失敗|실패|失败
Paused|En pausa|Duraklatıldı|متوقفة مؤقتًا|En pause|Pausiert|一時停止中|일시 중지됨|已暂停
Queued|En cola|Sırada|في قائمة الانتظار|En attente|In Warteschlange|待機中|대기 중|排队中
Queues|Colas|Kuyruklar|قوائم الانتظار|Files d’attente|Warteschlangen|キュー|대기열|队列
Named queues|Colas con nombre|Adlandırılmış kuyruklar|قوائم انتظار مسمّاة|Files nommées|Benannte Warteschlangen|名前付きキュー|이름 있는 대기열|命名队列
New queue|Nueva cola|Yeni kuyruk|قائمة انتظار جديدة|Nouvelle file|Neue Warteschlange|新しいキュー|새 대기열|新建队列
Add to queue|Añadir a la cola|Kuyruğa ekle|أضف إلى قائمة الانتظار|Ajouter à la file|Zur Warteschlange hinzufügen|キューに追加|대기열에 추가|加入队列
File type|Tipo de archivo|Dosya türü|نوع الملف|Type de fichier|Dateityp|ファイルの種類|파일 형식|文件类型
Unknown type|Tipo desconocido|Bilinmeyen tür|نوع غير معروف|Type inconnu|Unbekannter Typ|不明な形式|알 수 없는 형식|未知类型
Queue|Cola|Kuyruk|قائمة الانتظار|File d’attente|Warteschlange|キュー|대기열|队列
Queue settings|Ajustes de la cola|Kuyruk ayarları|إعدادات قائمة الانتظار|Paramètres de la file|Warteschlangeneinstellungen|キュー設定|대기열 설정|队列设置
Add URL|Añadir URL|URL ekle|أضف رابطًا|Ajouter une URL|URL hinzufügen|URL を追加|URL 추가|添加网址
Add URLs|Añadir URL|URL’ler ekle|أضف روابط|Ajouter des URL|URLs hinzufügen|URL を追加|URL 추가|添加多个网址
Paste links|Pegar enlaces|Bağlantıları yapıştır|الصق الروابط|Coller les liens|Links einfügen|リンクを貼り付け|링크 붙여넣기|粘贴链接
Start download|Iniciar descarga|İndirmeyi başlat|ابدأ التنزيل|Démarrer le téléchargement|Download starten|ダウンロードを開始|다운로드 시작|开始下载
Start {n} downloads|Iniciar {n} descargas|{n} indirmeyi başlat|ابدأ {n} تنزيلات|Démarrer {n} téléchargements|{n} Downloads starten|{n} 件のダウンロードを開始|다운로드 {n}개 시작|开始 {n} 个下载
Add download to queue|Añadir descarga a cola|İndirmeyi kuyruğa ekle|أضف التنزيل إلى قائمة الانتظار|Ajouter le téléchargement à la file|Download zur Warteschlange hinzufügen|ダウンロードをキューに追加|다운로드를 대기열에 추가|将下载加入队列
Add {n} downloads to queue|Añadir {n} descargas a cola|{n} indirmeyi kuyruğa ekle|أضف {n} تنزيلات إلى قائمة الانتظار|Ajouter {n} téléchargements à la file|{n} Downloads zur Warteschlange hinzufügen|{n} 件のダウンロードをキューに追加|다운로드 {n}개를 대기열에 추가|将 {n} 个下载加入队列
Start selected now|Iniciar selección ahora|Seçilenleri şimdi başlat|ابدأ المحدد الآن|Démarrer la sélection|Auswahl jetzt starten|選択項目を今すぐ開始|선택 항목 지금 시작|立即开始所选下载
File name|Nombre del archivo|Dosya adı|اسم الملف|Nom du fichier|Dateiname|ファイル名|파일 이름|文件名
Start at|Iniciar a las|Başlangıç zamanı|وقت البدء|Démarrer à|Startzeit|開始時刻|시작 시간|开始时间
Download folder|Carpeta de descargas|İndirme klasörü|مجلد التنزيلات|Dossier de téléchargement|Downloadordner|ダウンロード先|다운로드 폴더|下载文件夹
Choose another folder|Elegir otra carpeta|Başka klasör seç|اختر مجلدًا آخر|Choisir un autre dossier|Anderen Ordner auswählen|別のフォルダーを選択|다른 폴더 선택|选择其他文件夹
Using saved download folder.|Se usa la carpeta de descargas guardada.|Kayıtlı indirme klasörü kullanılıyor.|يُستخدم مجلد التنزيلات المحفوظ.|Le dossier de téléchargement enregistré est utilisé.|Der gespeicherte Downloadordner wird verwendet.|保存済みのダウンロード先を使用します。|저장된 다운로드 폴더를 사용합니다.|使用已保存的下载文件夹。
Pause|Pausar|Duraklat|إيقاف مؤقت|Mettre en pause|Pausieren|一時停止|일시 중지|暂停
Resume|Reanudar|Sürdür|استئناف|Reprendre|Fortsetzen|再開|재개|继续
Pause all|Pausar todo|Tümünü duraklat|أوقف الكل مؤقتًا|Tout mettre en pause|Alle pausieren|すべて一時停止|모두 일시 중지|全部暂停
Resume all|Reanudar todo|Tümünü sürdür|استأنف الكل|Tout reprendre|Alle fortsetzen|すべて再開|모두 재개|全部继续
Remove|Quitar|Kaldır|إزالة|Retirer|Entfernen|削除|제거|移除
Remove from list?|¿Quitar de la lista?|Listeden kaldırılsın mı?|إزالة من القائمة؟|Retirer de la liste ?|Aus der Liste entfernen?|一覧から削除しますか？|목록에서 제거할까요?|从列表中移除？
Downloaded files will not be deleted.|No se borrarán los archivos descargados.|İndirilen dosyalar silinmez.|لن تُحذف الملفات المنزّلة.|Les fichiers téléchargés ne seront pas supprimés.|Heruntergeladene Dateien werden nicht gelöscht.|ダウンロード済みファイルは削除されません。|다운로드한 파일은 삭제되지 않습니다.|不会删除已下载的文件。
Open folder|Abrir carpeta|Klasörü aç|افتح المجلد|Ouvrir le dossier|Ordner öffnen|フォルダーを開く|폴더 열기|打开文件夹
Properties|Propiedades|Özellikler|الخصائص|Propriétés|Eigenschaften|プロパティ|속성|属性
Copy link|Copiar enlace|Bağlantıyı kopyala|نسخ الرابط|Copier le lien|Link kopieren|リンクをコピー|링크 복사|复制链接
Planned ranges|Rangos previstos|Planlanan aralıklar|النطاقات المخططة|Plages prévues|Geplante Bereiche|予定範囲|계획된 범위|计划范围
Transfer mode|Modo de transferencia|Aktarım modu|وضع النقل|Mode de transfert|Übertragungsmodus|転送モード|전송 모드|传输模式
Single stream|Flujo único|Tek akış|دفق واحد|Flux unique|Einzelner Datenstrom|単一ストリーム|단일 스트림|单流
Live speed|Velocidad en directo|Anlık hız|السرعة الحالية|Vitesse en direct|Aktuelle Geschwindigkeit|現在の速度|실시간 속도|实时速度
Remaining|Restante|Kalan|المتبقي|Restant|Verbleibend|残り|남은 용량|剩余
Integrity check|Comprobación de integridad|Bütünlük denetimi|فحص السلامة|Contrôle d’intégrité|Integritätsprüfung|整合性チェック|무결성 검사|完整性检查
SHA-256 supplied|SHA-256 proporcionado|SHA-256 sağlandı|تم توفير SHA-256|SHA-256 fourni|SHA-256 angegeben|SHA-256 が指定されています|SHA-256 제공됨|已提供 SHA-256
SHA-256 verified|SHA-256 verificado|SHA-256 doğrulandı|تم التحقق من SHA-256|SHA-256 vérifié|SHA-256 verifiziert|SHA-256 検証済み|SHA-256 확인됨|SHA-256 已验证
Configured default connections|Conexiones predeterminadas configuradas|Yapılandırılmış varsayılan bağlantılar|الاتصالات الافتراضية المضبوطة|Connexions par défaut configurées|Konfigurierte Standardverbindungen|既定の接続数の設定|기본 연결 수 설정|已配置的默认连接数
Date added|Fecha de adición|Eklenme tarihi|تاريخ الإضافة|Date d’ajout|Hinzugefügt am|追加日|추가한 날짜|添加日期
File path and checksum|Ruta del archivo y suma de verificación|Dosya yolu ve sağlama toplamı|مسار الملف والمجموع الاختباري|Chemin du fichier et somme de contrôle|Dateipfad und Prüfsumme|ファイルパスとチェックサム|파일 경로와 체크섬|文件路径和校验和
Destination path|Ruta de destino|Hedef yolu|مسار الوجهة|Chemin de destination|Zielpfad|保存先のパス|대상 경로|目标路径
Expected SHA-256|SHA-256 esperado|Beklenen SHA-256|قيمة SHA-256 المتوقعة|SHA-256 attendu|Erwarteter SHA-256|想定される SHA-256|예상 SHA-256|预期 SHA-256
Copy file name|Copiar nombre del archivo|Dosya adını kopyala|نسخ اسم الملف|Copier le nom du fichier|Dateinamen kopieren|ファイル名をコピー|파일 이름 복사|复制文件名
Download properties…|Propiedades de la descarga…|İndirme özellikleri…|خصائص التنزيل…|Propriétés du téléchargement…|Downloadeigenschaften…|ダウンロードのプロパティ…|다운로드 속성…|下载属性…
Windows Properties…|Propiedades de Windows…|Windows Özellikleri…|خصائص Windows…|Propriétés Windows…|Windows-Eigenschaften…|Windows のプロパティ…|Windows 속성…|Windows 属性…
Copy destination path|Copiar ruta de destino|Hedef yolu kopyala|نسخ مسار الوجهة|Copier le chemin de destination|Zielpfad kopieren|保存先のパスをコピー|대상 경로 복사|复制目标路径
Last download error|Último error de descarga|Son indirme hatası|آخر خطأ في التنزيل|Dernière erreur de téléchargement|Letzter Downloadfehler|直近のダウンロードエラー|최근 다운로드 오류|最近的下载错误
Windows Properties is only available for an existing completed file|Las propiedades de Windows solo están disponibles si el archivo descargado existe|Windows Özellikleri yalnızca diskte bulunan tamamlanmış bir dosya için kullanılabilir|خصائص Windows متاحة فقط لملف مكتمل موجود على القرص|Les propriétés Windows sont disponibles seulement si le fichier téléchargé existe|Windows-Eigenschaften sind nur für eine vorhandene, vollständig heruntergeladene Datei verfügbar|Windows のプロパティは、ダウンロードが完了して実在するファイルにのみ使用できます|Windows 속성은 완료되어 디스크에 있는 파일에만 사용할 수 있습니다|Windows 属性仅适用于已完成且实际存在的文件
Windows could not open this file's Properties|Windows no pudo abrir las propiedades de este archivo|Windows bu dosyanın özelliklerini açamadı|تعذر على Windows فتح خصائص هذا الملف|Windows n’a pas pu ouvrir les propriétés de ce fichier|Windows konnte die Eigenschaften dieser Datei nicht öffnen|Windows でこのファイルのプロパティを開けませんでした|Windows에서 이 파일의 속성을 열 수 없습니다|Windows 无法打开此文件的属性
Download properties|Propiedades de la descarga|İndirme özellikleri|خصائص التنزيل|Propriétés du téléchargement|Downloadeigenschaften|ダウンロードのプロパティ|다운로드 속성|下载属性
Search|Buscar|Ara|بحث|Rechercher|Suchen|検索|검색|搜索
Search downloads|Buscar descargas|İndirmelerde ara|ابحث في التنزيلات|Rechercher des téléchargements|Downloads suchen|ダウンロードを検索|다운로드 검색|搜索下载
All types|Todos los tipos|Tüm türler|كل الأنواع|Tous les types|Alle Typen|すべての種類|모든 유형|所有类型
Speed|Velocidad|Hız|السرعة|Vitesse|Geschwindigkeit|速度|속도|速度
Size|Tamaño|Boyut|الحجم|Taille|Größe|サイズ|크기|大小
Status|Estado|Durum|الحالة|État|Status|状態|상태|状态
NAME|NOMBRE|AD|الاسم|NOM|NAME|名前|이름|名称
SIZE|TAMAÑO|BOYUT|الحجم|TAILLE|GRÖSSE|サイズ|크기|大小
SPEED|VELOCIDAD|HIZ|السرعة|VITESSE|TEMPO|速度|속도|速度
STATUS|ESTADO|DURUM|الحالة|ÉTAT|STATUS|状態|상태|状态
PROGRESS|PROGRESO|İLERLEME|التقدم|PROGRESSION|FORTSCHRITT|進捗|진행률|进度
ACTIONS|ACCIONES|İŞLEMLER|الإجراءات|ACTIONS|AKTIONEN|操作|작업|操作
Save|Guardar|Kaydet|حفظ|Enregistrer|Speichern|保存|저장|保存
Save changes|Guardar cambios|Değişiklikleri kaydet|احفظ التغييرات|Enregistrer les modifications|Änderungen speichern|変更を保存|변경 사항 저장|保存更改
Cancel|Cancelar|İptal|إلغاء|Annuler|Abbrechen|キャンセル|취소|取消
Close|Cerrar|Kapat|إغلاق|Fermer|Schließen|閉じる|닫기|关闭
Apply|Aplicar|Uygula|تطبيق|Appliquer|Anwenden|適用|적용|应用
Select all|Seleccionar todo|Tümünü seç|حدد الكل|Tout sélectionner|Alle auswählen|すべて選択|모두 선택|全选
Updates|Actualizaciones|Güncellemeler|التحديثات|Mises à jour|Updates|更新|업데이트|更新
Check for updates|Buscar actualizaciones|Güncellemeleri denetle|تحقّق من التحديثات|Rechercher des mises à jour|Nach Updates suchen|更新を確認|업데이트 확인|检查更新
System default|Del sistema|Sistem varsayılanı|افتراضي النظام|Par défaut du système|Systemstandard|システム既定|시스템 기본값|系统默认
Tasks|Tareas|Görevler|المهام|Tâches|Aufgaben|タスク|작업|任务
View|Vista|Görünüm|عرض|Affichage|Ansicht|表示|보기|视图
Help|Ayuda|Yardım|مساعدة|Aide|Hilfe|ヘルプ|도움말|帮助
Settings saved.|Ajustes guardados.|Ayarlar kaydedildi.|حُفظت الإعدادات.|Paramètres enregistrés.|Einstellungen gespeichert.|設定を保存しました。|설정을 저장했습니다.|设置已保存。
Save settings|Guardar ajustes|Ayarları kaydet|احفظ الإعدادات|Enregistrer les paramètres|Einstellungen speichern|設定を保存|설정 저장|保存设置
Options / Settings|Opciones / Ajustes|Seçenekler / Ayarlar|الخيارات / الإعدادات|Options / Paramètres|Optionen / Einstellungen|オプション／設定|옵션 / 설정|选项 / 设置
Connection settings|Ajustes de conexión|Bağlantı ayarları|إعدادات الاتصال|Paramètres de connexion|Verbindungseinstellungen|接続設定|연결 설정|连接设置
Check updates|Buscar actualizaciones|Güncellemeleri denetle|تحقّق من التحديثات|Rechercher des mises à jour|Nach Updates suchen|更新を確認|업데이트 확인|检查更新
Waiting or paused|En espera o en pausa|Bekleyen veya duraklatılan|قيد الانتظار أو متوقفة مؤقتًا|En attente ou en pause|Wartend oder pausiert|待機中または一時停止中|대기 또는 일시 중지|等待中或已暂停
Find downloads|Buscar descargas|İndirmeleri bul|ابحث في التنزيلات|Rechercher des téléchargements|Downloads suchen|ダウンロードを検索|다운로드 찾기|查找下载
Download details|Detalles de la descarga|İndirme ayrıntıları|تفاصيل التنزيل|Détails du téléchargement|Downloaddetails|ダウンロードの詳細|다운로드 세부 정보|下载详情
Downloaded|Descargado|İndirilen|تم التنزيل|Téléchargé|Heruntergeladen|ダウンロード済み|다운로드됨|已下载
Transfer error|Error de transferencia|Aktarım hatası|خطأ في النقل|Erreur de transfert|Übertragungsfehler|転送エラー|전송 오류|传输错误
Time remaining|Tiempo restante|Kalan süre|الوقت المتبقي|Temps restant|Verbleibende Zeit|残り時間|남은 시간|剩余时间
Source URL|URL de origen|Kaynak URL|رابط المصدر|URL source|Quell-URL|取得元 URL|원본 URL|源网址
Save To|Guardar en|Kaydetme konumu|حفظ في|Enregistrer dans|Speicherort|保存先|저장 위치|保存位置
Browse|Examinar|Gözat|استعراض|Parcourir|Durchsuchen|参照|찾아보기|浏览
Routing mode|Modo de enrutamiento|Yönlendirme modu|وضع التوجيه|Mode de routage|Routing-Modus|経路設定モード|라우팅 모드|路由模式
System default uses OS routing. Combine adapters may distribute eligible connections across up to 32 active IPv4 adapters, with up to 64 connections per file.|El modo predeterminado usa el enrutamiento del sistema operativo. Combinar adaptadores puede distribuir las conexiones aptas entre hasta 32 adaptadores IPv4 activos, con un máximo de 64 conexiones por archivo.|Sistem varsayılanı işletim sistemi yönlendirmesini kullanır. Bağdaştırıcıları birleştirme, uygun bağlantıları en fazla 32 etkin IPv4 bağdaştırıcısına dağıtabilir; dosya başına en fazla 64 bağlantı kullanılır.|يستخدم الوضع الافتراضي توجيه نظام التشغيل. قد يوزّع دمج المحوّلات الاتصالات المؤهلة على ما يصل إلى 32 محوّل IPv4 نشطًا، بحد أقصى 64 اتصالًا لكل ملف.|Le mode par défaut suit le routage du système. La combinaison des adaptateurs peut répartir les connexions éligibles sur jusqu’à 32 adaptateurs IPv4 actifs, avec 64 connexions au maximum par fichier.|Die Systemeinstellung nutzt das Routing des Betriebssystems. Beim Bündeln können geeignete Verbindungen auf bis zu 32 aktive IPv4-Adapter verteilt werden, mit bis zu 64 Verbindungen pro Datei.|システム既定は OS の経路設定を使用します。アダプターの併用では、対象の接続を最大 32 個の有効な IPv4 アダプターに分散でき、ファイルごとに最大 64 接続を使用できます。|시스템 기본값은 OS 라우팅을 사용합니다. 어댑터 결합은 지원되는 연결을 최대 32개의 활성 IPv4 어댑터에 분산할 수 있으며 파일당 최대 64개의 연결을 사용합니다.|系统默认使用操作系统路由。合并适配器可将符合条件的连接分配到最多 32 个活动 IPv4 适配器，每个文件最多可使用 64 个连接。
Resume paused|Reanudar pausadas|Duraklatılanları sürdür|استئناف المتوقفة مؤقتًا|Reprendre les téléchargements en pause|Pausierte fortsetzen|一時停止中のダウンロードを再開|일시 중지된 다운로드 재개|继续已暂停的下载
Combine adapters|Combinar adaptadores|Bağdaştırıcıları birleştir|ادمج المحوّلات|Combiner les adaptateurs|Adapter bündeln|アダプターを併用|어댑터 결합|合并适配器
Network adapters|Adaptadores de red|Ağ bağdaştırıcıları|محولات الشبكة|Adaptateurs réseau|Netzwerkadapter|ネットワークアダプター|네트워크 어댑터|网络适配器
Default download folder|Carpeta de descarga predeterminada|Varsayılan indirme klasörü|مجلد التنزيل الافتراضي|Dossier de téléchargement par défaut|Standard-Downloadordner|既定のダウンロード先|기본 다운로드 폴더|默认下载文件夹
The app-wide limit caps this queue.|El límite de la aplicación restringe esta cola.|Uygulama genelindeki sınır bu kuyruğu da kısıtlar.|يقيّد الحد العام للتطبيق قائمة الانتظار هذه.|La limite de l’application s’applique à cette file.|Das App-Limit begrenzt diese Warteschlange.|アプリ全体の上限がこのキューにも適用されます。|앱 전체 제한이 이 대기열에도 적용됩니다.|应用全局限制同样适用于此队列。
Simultaneous downloads|Descargas simultáneas|Eşzamanlı indirmeler|التنزيلات المتزامنة|Téléchargements simultanés|Gleichzeitige Downloads|同時ダウンロード数|동시 다운로드|同时下载数
Retries per segment|Reintentos por segmento|Parça başına yeniden deneme|محاولات الإعادة لكل جزء|Tentatives par segment|Wiederholungen pro Segment|区間ごとの再試行回数|구간당 재시도 횟수|每段重试次数
Speed limit per file|Límite de velocidad por archivo|Dosya başına hız sınırı|حد السرعة لكل ملف|Limite de débit par fichier|Tempolimit pro Datei|ファイルごとの速度制限|파일당 속도 제한|每个文件的速度上限
Review links|Revisar enlaces|Bağlantıları incele|راجع الروابط|Vérifier les liens|Links prüfen|リンクを確認|링크 검토|检查链接
Check all|Comprobar todo|Tümünü kontrol et|تحقّق من الكل|Tout vérifier|Alle prüfen|すべて確認|모두 검사|全部检查
Start now|Iniciar ahora|Şimdi başlat|ابدأ الآن|Démarrer maintenant|Jetzt starten|今すぐ開始|지금 시작|立即开始
No queues yet|Todavía no hay colas|Henüz kuyruk yok|لا توجد قوائم انتظار بعد|Aucune file pour l’instant|Noch keine Warteschlangen|キューはまだありません|대기열이 없습니다|暂无队列
Queue list|Lista de colas|Kuyruk listesi|قوائم الانتظار|Liste des files|Warteschlangenliste|キュー一覧|대기열 목록|队列列表
Schedule|Programación|Zamanlama|الجدول الزمني|Planification|Zeitplan|スケジュール|예약|计划
Files in the queue|Archivos de la cola|Kuyruktaki dosyalar|الملفات في قائمة الانتظار|Fichiers dans la file|Dateien in der Warteschlange|キュー内のファイル|대기열의 파일|队列中的文件
Queue name|Nombre de la cola|Kuyruk adı|اسم قائمة الانتظار|Nom de la file|Name der Warteschlange|キュー名|대기열 이름|队列名称
Create|Crear|Oluştur|إنشاء|Créer|Erstellen|作成|만들기|创建
Stop queue|Detener cola|Kuyruğu durdur|أوقف قائمة الانتظار|Arrêter la file|Warteschlange stoppen|キューを停止|대기열 중지|停止队列
Save schedule|Guardar programación|Zamanlamayı kaydet|احفظ الجدول|Enregistrer la planification|Zeitplan speichern|スケジュールを保存|예약 저장|保存计划
Clear schedule|Borrar programación|Zamanlamayı temizle|امسح الجدول|Effacer la planification|Zeitplan löschen|スケジュールをクリア|예약 지우기|清除计划
Download and install|Descargar e instalar|İndir ve yükle|نزّل وثبّت|Télécharger et installer|Herunterladen und installieren|ダウンロードしてインストール|다운로드 및 설치|下载并安装
Update now|Actualizar ahora|Şimdi güncelle|حدّث الآن|Mettre à jour maintenant|Jetzt aktualisieren|今すぐ更新|지금 업데이트|立即更新
Not now|Ahora no|Şimdi değil|ليس الآن|Pas maintenant|Nicht jetzt|今はしない|나중에|暂不更新
{n} selected|Selección: {n}|{n} seçili|المحدد: {n}|Sélection : {n}|{n} ausgewählt|{n} 件選択|{n}개 선택|已选择 {n} 项
Download totals|Total: {total} · Activas: {active} · En cola: {queued}|Toplam: {total} · Etkin: {active} · Sırada: {queued}|الإجمالي: {total} · النشطة: {active} · في الانتظار: {queued}|Total : {total} · En cours : {active} · En attente : {queued}|Gesamt: {total} · Aktiv: {active} · In Warteschlange: {queued}|合計: {total} 件・実行中: {active} 件・待機中: {queued} 件|전체 {total}개 · 진행 중 {active}개 · 대기 {queued}개|共 {total} 项 · 下载中 {active} 项 · 排队中 {queued} 项
Tip: double-click a completed download to open its folder.|Consejo: haz doble clic en una descarga completada para abrir su carpeta.|İpucu: Klasörünü açmak için tamamlanmış bir indirmeye çift tıklayın.|تلميح: انقر مرتين على تنزيل مكتمل لفتح مجلده.|Astuce : double-cliquez sur un téléchargement terminé pour ouvrir son dossier.|Tipp: Doppelklicke auf einen abgeschlossenen Download, um seinen Ordner zu öffnen.|ヒント: 完了したダウンロードをダブルクリックすると、保存先を開けます。|팁: 완료된 다운로드를 두 번 클릭하면 저장 폴더가 열립니다.|提示：双击已完成的下载可打开其文件夹。
Different folder for this operation only.|Usar otra carpeta solo esta vez.|Yalnızca bu işlem için farklı klasör.|مجلد مختلف لهذه العملية فقط.|Utiliser un autre dossier pour cette opération uniquement.|Anderer Ordner nur für diesen Vorgang.|今回のみ別のフォルダーを使用します。|이 작업에만 다른 폴더를 사용합니다.|仅此次操作使用其他文件夹。
Installers use their saved folder.|Los instaladores usan su carpeta guardada.|Kurulum dosyaları kayıtlı klasöre kaydedilir.|تستخدم ملفات التثبيت مجلدها المحفوظ.|Les programmes d’installation utilisent le dossier enregistré.|Installationsdateien nutzen ihren gespeicherten Ordner.|インストーラーは設定済みのフォルダーに保存されます。|설치 파일은 설정된 폴더에 저장됩니다.|安装程序使用其已保存的文件夹。
Use saved download folders|Usar las carpetas de descarga guardadas|Kayıtlı indirme klasörlerini kullan|استخدم مجلدات التنزيل المحفوظة|Utiliser les dossiers de téléchargement enregistrés|Gespeicherte Downloadordner verwenden|設定済みの保存先を使用|저장된 다운로드 폴더 사용|使用已保存的下载文件夹
Clear completed|Quitar las completadas|Tamamlananları temizle|أزل التنزيلات المكتملة|Effacer les téléchargements terminés|Abgeschlossene entfernen|完了済みを一覧から削除|완료 항목 지우기|清除已完成项
Start queue|Iniciar cola|Kuyruğu başlat|ابدأ قائمة الانتظار|Démarrer la file|Warteschlange starten|キューを開始|대기열 시작|启动队列
Delete queue|Eliminar cola|Kuyruğu sil|احذف قائمة الانتظار|Supprimer la file|Warteschlange löschen|キューを削除|대기열 삭제|删除队列
Select visible|Seleccionar visibles|Görünenleri seç|حدد العناصر الظاهرة|Sélectionner les éléments visibles|Sichtbare auswählen|表示中の項目を選択|표시된 항목 선택|选择可见项
Clear selection|Borrar selección|Seçimi temizle|ألغِ التحديد|Effacer la sélection|Auswahl aufheben|選択を解除|선택 해제|清除选择
Import|Importar|İçe aktar|استيراد|Importer|Importieren|インポート|가져오기|导入
Filter|Filtrar|Filtrele|تصفية|Filtrer|Filtern|フィルター|필터|筛选
Add from clipboard|Añadir desde el portapapeles|Panodan ekle|أضف من الحافظة|Ajouter depuis le presse-papiers|Aus der Zwischenablage hinzufügen|クリップボードから追加|클립보드에서 추가|从剪贴板添加
Language|Idioma|Dil|اللغة|Langue|Sprache|言語|언어|语言
Minimize|Minimizar|Küçült|تصغير|Réduire|Minimieren|最小化|최소화|最小化
Maximize|Maximizar|Büyüt|تكبير|Agrandir|Maximieren|最大化|최대화|最大化
Restore|Restaurar|Geri yükle|استعادة|Restaurer|Wiederherstellen|元のサイズに戻す|이전 크기로 복원|还原
No downloads yet|Todavía no hay descargas|Henüz indirme yok|لا توجد تنزيلات بعد|Aucun téléchargement pour l’instant|Noch keine Downloads|ダウンロードはまだありません|다운로드가 없습니다|暂无下载
No matching downloads|No hay descargas que coincidan|Eşleşen indirme yok|لا توجد تنزيلات مطابقة|Aucun téléchargement correspondant|Keine passenden Downloads|一致するダウンロードがありません|일치하는 다운로드가 없습니다|没有符合条件的下载
Read URL from clipboard when adding|Leer la URL del portapapeles al añadir|Eklerken panodaki URL’yi oku|اقرأ الرابط من الحافظة عند الإضافة|Lire l’URL du presse-papiers à l’ajout|Beim Hinzufügen URL aus der Zwischenablage lesen|追加時にクリップボードの URL を読み込む|추가할 때 클립보드 URL 읽기|添加时读取剪贴板中的网址
Run at startup|Iniciar con el sistema|Başlangıçta çalıştır|التشغيل عند بدء النظام|Lancer au démarrage|Beim Systemstart ausführen|起動時に実行|시작 시 실행|开机时运行
Browser integration|Integración con el navegador|Tarayıcı entegrasyonu|التكامل مع المتصفح|Intégration au navigateur|Browser-Integration|ブラウザー連携|브라우저 연동|浏览器集成
A download needs attention|Una descarga requiere atención|Bir indirmeyi kontrol edin|هناك تنزيل يحتاج إلى انتباهك|Un téléchargement nécessite votre attention|Ein Download braucht Aufmerksamkeit|確認が必要なダウンロードがあります|확인이 필요한 다운로드가 있습니다|有一项下载需要处理
Downloads need attention|Hay descargas que requieren atención|İndirmeleri kontrol edin|هناك تنزيلات تحتاج إلى انتباهك|Des téléchargements nécessitent votre attention|Downloads brauchen Aufmerksamkeit|確認が必要なダウンロードがあります|확인이 필요한 다운로드가 있습니다|有多项下载需要处理
Show affected file|Mostrar archivo afectado|İlgili dosyayı göster|أظهر الملف المتأثر|Afficher le fichier concerné|Betroffene Datei anzeigen|対象のファイルを表示|해당 파일 표시|显示受影响的文件
The server denied access. Check whether the link still works.|El servidor denegó el acceso. Comprueba si el enlace todavía funciona.|Sunucu erişimi reddetti. Bağlantının çalıştığını kontrol edin.|رفض الخادم الوصول. تحقق مما إذا كان الرابط لا يزال يعمل.|Le serveur a refusé l’accès. Vérifiez si le lien fonctionne encore.|Der Server hat den Zugriff verweigert. Prüfen Sie, ob der Link noch funktioniert.|サーバーがアクセスを拒否しました。リンクがまだ有効か確認してください。|서버가 접근을 거부했습니다. 링크가 여전히 유효한지 확인하세요.|服务器拒绝了访问。请检查链接是否仍然有效。
The file is no longer available from this link.|El archivo ya no está disponible en este enlace.|Dosya artık bu bağlantıda yok.|لم يعد الملف متاحًا على هذا الرابط.|Le fichier n’est plus disponible via ce lien.|Die Datei ist unter diesem Link nicht mehr verfügbar.|このリンクからファイルを取得できなくなりました。|이 링크에서 더 이상 파일을 받을 수 없습니다.|此链接已无法提供该文件。
There is not enough space in the download folder.|No hay espacio suficiente en la carpeta de descarga.|İndirme klasöründe yeterli boş alan yok.|لا توجد مساحة كافية في مجلد التنزيلات.|L’espace disponible dans le dossier de téléchargement est insuffisant.|Im Downloadordner ist nicht genug Speicherplatz frei.|ダウンロード先の空き容量が不足しています。|다운로드 폴더의 공간이 부족합니다.|下载文件夹的可用空间不足。
The app could not write to the download folder.|La aplicación no pudo escribir en la carpeta de descarga.|Uygulama indirme klasörüne yazamadı.|تعذّرت الكتابة في مجلد التنزيلات.|L’application n’a pas pu écrire dans le dossier de téléchargement.|Die App konnte nicht in den Downloadordner schreiben.|ダウンロード先に書き込めませんでした。|앱이 다운로드 폴더에 쓸 수 없습니다.|应用无法写入下载文件夹。
The file could not be verified. No completed file was saved.|No se pudo verificar el archivo. No se guardó un archivo completo.|Dosya doğrulanamadı. Tamamlanmış dosya kaydedilmedi.|تعذّر التحقق من الملف. لم يُحفظ ملف مكتمل.|Le fichier n’a pas pu être vérifié. Aucun fichier complet n’a été enregistré.|Die Datei konnte nicht überprüft werden. Es wurde keine vollständige Datei gespeichert.|ファイルを検証できませんでした。完全なファイルは保存されていません。|파일을 확인할 수 없습니다. 완료된 파일은 저장되지 않았습니다.|无法验证文件。未保存完整文件。
The server or connection did not respond. You can try again.|El servidor o la conexión no respondió. Puedes volver a intentarlo.|Sunucu veya bağlantı yanıt vermedi. Yeniden deneyebilirsiniz.|لم يستجب الخادم أو الاتصال. يمكنك المحاولة مجددًا.|Le serveur ou la connexion n’a pas répondu. Vous pouvez réessayer.|Der Server oder die Verbindung hat nicht reagiert. Sie können es erneut versuchen.|サーバーまたは接続が応答しませんでした。再試行できます。|서버 또는 연결이 응답하지 않았습니다. 다시 시도할 수 있습니다.|服务器或连接未响应。你可以重试。
The download stopped. Open the file details for more information.|La descarga se detuvo. Abre los detalles del archivo para obtener más información.|İndirme durdu. Daha fazla bilgi için dosya ayrıntılarını açın.|توقف التنزيل. افتح تفاصيل الملف لمعرفة المزيد.|Le téléchargement s’est arrêté. Ouvrez les détails du fichier pour en savoir plus.|Der Download wurde gestoppt. Weitere Informationen finden Sie in den Dateidetails.|ダウンロードが停止しました。詳しくはファイルの詳細を確認してください。|다운로드가 중단되었습니다. 자세한 내용은 파일 세부 정보를 확인하세요.|下载已停止。请打开文件详情了解更多信息。
OK|Aceptar|Tamam|حسنًا|OK|OK|OK|확인|确定
`;
 const catalogs = Object.fromEntries(locales.map(locale => [locale, new Map()]));
 for (const row of rows.trim().split('\n')) {
  const [key, ...columns] = row.split('|');
  if (columns.length !== locales.length) throw new Error('Invalid translations: ' + key);
  for (const [index, locale] of locales.entries()) catalogs[locale].set(key, columns[index]);
 }
 for (const [key,value] of Object.entries({"Media": "الوسائط", "Collections": "المجموعات", "Waiting": "قيد الانتظار", "Media URL": "رابط الوسائط", "Inspect link": "فحص الرابط", "Identifying link…": "جارٍ تحديد الرابط…", "Retrieving media information…": "جارٍ جلب معلومات الوسائط…", "Source compatibility": "توافق المصادر", "Media source setup": "إعداد مصدر الوسائط", "Choose installed extractor": "اختيار أداة الاستخراج المثبتة", "Video + Audio": "فيديو وصوت", "Audio only": "الصوت فقط", "Video only": "الفيديو فقط", "Media type": "نوع الوسائط", "Quality and format": "الجودة والتنسيق", "Download media": "تنزيل الوسائط", "Open original source": "فتح المصدر الأصلي", "Open in Spotify": "فتح في سبوتيفاي", "Inspect collection instead": "فحص المجموعة بدلاً من ذلك", "Inspect item": "فحص العنصر", "New collection": "مجموعة جديدة", "Edit collection": "تعديل المجموعة", "Manual collection": "مجموعة يدوية", "Smart collection": "مجموعة ذكية", "View downloads": "عرض التنزيلات", "Save collection": "حفظ المجموعة", "Delete collection": "حذف المجموعة", "Add to collection": "إضافة إلى المجموعة", "Add to collection…": "إضافة إلى المجموعة…", "Remove from collection": "إزالة من المجموعة", "Show all downloads": "عرض كل التنزيلات", "Traffic mode": "وضع حركة البيانات", "Balanced": "متوازن", "Background": "في الخلفية", "Focus one file": "التركيز على ملف واحد", "Download priority": "أولوية التنزيل", "Set priority…": "تعيين الأولوية…", "High": "عالية", "Normal": "عادية", "Low": "منخفضة", "Apply priority": "تطبيق الأولوية", "Search commands or paste link": "ابحث عن أمر أو الصق رابطًا", "Any status": "أي حالة", "Filename or URL contains": "اسم الملف أو الرابط يحتوي على", "Inspection canceled.": "تم إلغاء الفحص.", "Ready to inspect this link.": "جاهز لفحص هذا الرابط.", "Paste a media link to inspect its available formats.": "الصق رابط وسائط لفحص التنسيقات المتاحة.", "Inspect a supported link and choose the media you are authorized to download.": "افحص رابطًا مدعومًا واختر الوسائط المسموح لك بتنزيلها.", "Organize your library with manual or smart collections.": "نظّم مكتبتك في مجموعات يدوية أو ذكية.", "Only the collection is removed. Downloads and their files remain.": "تُزال المجموعة فقط. تبقى التنزيلات وملفاتها."})) catalogs.ar.set(key,value);
 for (const [key,value] of Object.entries({"Mini Mode": "الوضع المصغر", "Always on top": "دائمًا في المقدمة", "Restore main window": "استعادة النافذة الرئيسية", "Total download speed": "إجمالي سرعة التنزيل", "Loading transfer summary…": "جارٍ تحميل ملخص النقل…", "No active or paused transfer.": "لا توجد عمليات نقل نشطة أو متوقفة مؤقتًا.", "Size unknown": "الحجم غير معروف", "Recognition": "التعرّف", "Installation": "التثبيت", "Extension": "الإضافة", "Connection": "الاتصال", "Refresh browser status": "تحديث حالة المتصفح", "Recognized": "معروف", "Detected": "تم الكشف", "Not detected": "لم يتم الكشف", "Detection unavailable": "الكشف غير متاح", "Optional media components": "مكونات الوسائط الاختيارية", "Media presets": "إعدادات الوسائط المسبقة", "New preset": "إعداد مسبق جديد", "Save preset": "حفظ الإعداد المسبق", "Use preset": "استخدام الإعداد المسبق", "Set default": "تعيين افتراضي", "Clear default": "مسح الافتراضي", "Smart rules": "القواعد الذكية", "New rule": "قاعدة جديدة", "Test rules": "اختبار القواعد", "Save rule": "حفظ القاعدة", "Confirm add to queue": "تأكيد الإضافة إلى قائمة الانتظار", "Confirm download with rules": "تأكيد التنزيل باستخدام القواعد", "Maximum": "الحد الأقصى", "Custom": "مخصص", "Bandwidth and traffic modes": "النطاق الترددي وأوضاع حركة البيانات", "Background limits": "حدود الخلفية", "Custom limits": "حدود مخصصة", "Download first": "التنزيل أولًا", "Quality preference": "تفضيل الجودة", "Naming template (optional)": "قالب التسمية (اختياري)", "Per-file speed ceiling": "حد سرعة كل ملف", "Add tags…": "إضافة وسوم…"})) catalogs.ar.set(key,value);
 window.ywdLocaleCopy = catalogs;
})();
