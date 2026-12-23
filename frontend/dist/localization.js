/* Translate the desktop interface, not download metadata or form values. */
(() => {
 'use strict';
 const fa = new Map(Object.entries({
  "Media":"رسانه",
  "Collections":"مجموعه‌ها",
  "Waiting":"در انتظار",
  "Media URL":"پیوند رسانه",
  "Inspect link":"بررسی پیوند",
  "Identifying link…":"در حال شناسایی پیوند…",
  "Retrieving media information…":"در حال دریافت اطلاعات رسانه…",
  "Source compatibility":"سازگاری منابع",
  "Media source setup":"راه‌اندازی منبع رسانه",
  "Choose installed extractor":"انتخاب ابزار استخراج نصب‌شده",
  "Video + Audio":"ویدیو و صدا",
  "Audio only":"فقط صدا",
  "Video only":"فقط ویدیو",
  "Media type":"نوع رسانه",
  "Quality and format":"کیفیت و قالب",
  "Download media":"دانلود رسانه",
  "Open original source":"بازکردن منبع اصلی",
  "Open in Spotify":"بازکردن در اسپاتیفای",
  "Inspect collection instead":"بررسی کل مجموعه",
  "Inspect item":"بررسی مورد",
  "New collection":"مجموعهٔ جدید",
  "Edit collection":"ویرایش مجموعه",
  "Manual collection":"مجموعهٔ دستی",
  "Smart collection":"مجموعهٔ هوشمند",
  "View downloads":"نمایش دانلودها",
  "Save collection":"ذخیرهٔ مجموعه",
  "Delete collection":"حذف مجموعه",
  "Add to collection":"افزودن به مجموعه",
  "Add to collection…":"افزودن به مجموعه…",
  "Remove from collection":"حذف از مجموعه",
  "Show all downloads":"نمایش همهٔ دانلودها",
  "Traffic mode":"حالت ترافیک",
  "Balanced":"متعادل",
  "Background":"پس‌زمینه",
  "Focus one file":"تمرکز بر یک فایل",
  "Download priority":"اولویت دانلود",
  "Set priority…":"تنظیم اولویت…",
  "High":"بالا",
  "Normal":"عادی",
  "Low":"پایین",
  "Apply priority":"اعمال اولویت",
  "Search commands or paste link":"جستجوی فرمان یا جای‌گذاری پیوند",
  "Any status":"هر وضعیت",
  "Filename or URL contains":"نام فایل یا پیوند شامل",
  "Direct file found. Open regular Add URL to download without media inspection.":"فایل مستقیم یافت شد. برای دانلود معمولی، افزودن پیوند را باز کنید.",
  "Inspection canceled.":"بررسی لغو شد.",
  "Ready to inspect this link.":"آمادهٔ بررسی این پیوند.",
  "Paste a media link to inspect its available formats.":"پیوند رسانه را وارد کنید تا قالب‌های موجود بررسی شوند.",
  "Inspect a supported link and choose the media you are authorized to download.":"پیوند پشتیبانی‌شده را بررسی و رسانه‌ای را که مجاز به دانلود آن هستید انتخاب کنید.",
  "Organize your library with manual or smart collections.":"کتابخانه را با مجموعه‌های دستی یا هوشمند سازمان‌دهی کنید.",
  "Only the collection is removed. Downloads and their files remain.":"فقط مجموعه حذف می‌شود. دانلودها و فایل‌هایشان باقی می‌مانند.",
  "Mini Mode":"حالت کوچک",
  "Always on top":"همیشه روی پنجره‌ها",
  "Restore main window":"بازگرداندن پنجرهٔ اصلی",
  "Total download speed":"سرعت کل دانلود",
  "Loading transfer summary…":"در حال دریافت خلاصهٔ انتقال…",
  "No active or paused transfer.":"انتقال فعال یا متوقف‌شده‌ای نیست.",
  "Size unknown":"حجم نامشخص",
  "Selected paused download":"دانلود متوقف‌شدهٔ انتخابی",
  "Recognition":"شناسایی",
  "Installation":"نصب",
  "Extension":"افزونه",
  "Connection":"اتصال",
  "Refresh browser status":"تازه‌سازی وضعیت مرورگر",
  "Recognized":"شناخته‌شده",
  "Detected":"شناسایی‌شده",
  "Not detected":"شناسایی نشد",
  "Detection unavailable":"شناسایی در دسترس نیست",
  "Observed active":"فعال مشاهده شد",
  "Recently verified":"اخیراً تأییدشده",
  "Guided setup available":"راه‌اندازی راهنمایی‌شده در دسترس",
  "Browser approval must be verified":"تأیید مرورگر باید بررسی شود",
  "Connector registered; unverified":"اتصال‌دهنده ثبت شده؛ تأیید نشده",
  "Signed package unavailable":"بستهٔ امضاشده در دسترس نیست",
  "Setup unavailable":"راه‌اندازی در دسترس نیست",
  "Manual route":"روش دستی",
  "Manual preparation":"آماده‌سازی دستی",
  "Optional media components":"اجزای اختیاری رسانه",
  "Media presets":"تنظیمات آمادهٔ رسانه",
  "New preset":"تنظیم آمادهٔ جدید",
  "Save preset":"ذخیرهٔ تنظیم آماده",
  "Use preset":"استفاده از تنظیم آماده",
  "Set default":"تنظیم پیش‌فرض",
  "Clear default":"پاک کردن پیش‌فرض",
  "Smart rules":"قوانین هوشمند",
  "New rule":"قانون جدید",
  "Test rules":"آزمایش قوانین",
  "Save rule":"ذخیرهٔ قانون",
  "Confirm add to queue":"تأیید افزودن به صف",
  "Confirm download with rules":"تأیید دانلود با قوانین",
  "Maximum":"حداکثر",
  "Custom":"سفارشی",
  "Bandwidth and traffic modes":"پهنای باند و حالت‌های ترافیک",
  "Background limits":"محدودیت‌های پس‌زمینه",
  "Custom limits":"محدودیت‌های سفارشی",
  "Download first":"دانلود در اولویت",
  "Quality preference":"ترجیح کیفیت",
  "Naming template (optional)":"قالب نام‌گذاری (اختیاری)",
  "Per-file speed ceiling":"سقف سرعت هر فایل",
  "Add tags…":"افزودن برچسب…",
  "Import download":"وارد کردن دانلود",
  "Download priority":"اولویت دانلود",
  "Advanced download options":"تنظیمات پیشرفتهٔ دانلود",
  "Choose destination, queue and priority, then confirm the download.":"مسیر، صف و اولویت را انتخاب و دانلود را تأیید کنید.",
  "Confirm destination, queue and priority. Cancel leaves this download unstarted.":"مسیر، صف و اولویت را تأیید کنید. لغو کردن، دانلود را شروع نمی‌کند.",
  "Use the saved download folders unless you choose another folder.":"از پوشه‌های ذخیره‌شده استفاده می‌شود، مگر اینکه پوشهٔ دیگری انتخاب کنید.",
  "Use the source filename":"استفاده از نام فایل منبع",
  "Expected SHA-256":"SHA-256 مورد انتظار",
  "Per-file ceiling (KiB/s)":"سقف هر فایل (KiB/s)",
  "Retry pending":"در انتظار تلاش مجدد",
  'Duplicate download':'دانلود تکراری',
  'A selected link or filename already exists. Nothing was added.':'پیوند یا نام فایل از قبل وجود دارد. چیزی اضافه نشد.',
  'Review replacement link':'بررسی پیوند جایگزین',
  'Choose a filename':'انتخاب نام فایل',
  'Keep a copy':'نگه‌داشتن یک نسخهٔ جداگانه',

  'OK':'باشه',
  'The download stopped. Open the file details for more information.':'دانلود متوقف شد. برای اطلاعات بیشتر، جزئیات فایل را باز کن.',
  'The server or connection did not respond. You can try again.':'سرور یا اتصال پاسخ نداد. می‌توانی دوباره تلاش کنی.',
  'The file could not be verified. No completed file was saved.':'فایل تأیید نشد و به‌عنوان دانلود کامل ذخیره نشد.',
  'The app could not write to the download folder.':'برنامه نتوانست در پوشهٔ دانلود فایل ذخیره کند.',
  'There is not enough space in the download folder.':'فضای پوشهٔ دانلود کافی نیست.',
  'The file is no longer available from this link.':'فایل دیگر از این لینک در دسترس نیست.',
  'A dropped single-connection download gets one recovery attempt even with extra retries off. Permanent errors such as 404 are not retried.':'اگر دانلود تک‌اتصالی قطع شود، حتی با خاموش بودن تلاش‌های اضافه یک بار بازیابی می‌شود. خطاهای دائمی مثل ۴۰۴ دوباره امتحان نمی‌شوند.',
  'Retry with one connection':'تلاش دوباره با یک اتصال',
  'Open link in browser':'باز کردن لینک در مرورگر',
  'The server denied access. Check whether the link still works.':'سرور دسترسی نداد. بررسی کن که لینک هنوز کار می‌کند.',
  'Show affected file':'نمایش فایل',
  'Downloads need attention':'چند دانلود نیاز به بررسی دارند',
  'A download needs attention':'یک دانلود نیاز به بررسی دارد',
  '(optional)':'(اختیاری)',
  '64 hexadecimal characters':'۶۴ نویسهٔ هگزادسیمال',
  'ACTIONS':'عملیات',
  'Active downloads pause; progress stays.':'دانلودهای فعال متوقف می‌شوند و پیشرفتشان حفظ می‌شود.',
  'Add downloads':'افزودن دانلودها',
  'Add from clipboard':'افزودن از کلیپ‌بورد',
  'Add download to queue':'افزودن دانلود به صف',
  'Start {n} downloads':'شروع {n} دانلود',
  'Add {n} downloads to queue':'افزودن {n} دانلود به صف',
  'Add selected to queue':'افزودن موارد انتخابی به صف',
  'Add to queue':'افزودن به صف',
  'Add to queue…':'افزودن به صف…',
  'Add URL':'افزودن لینک',
  'Add URLs':'افزودن لینک‌ها',
  'Adding…':'در حال افزودن…',
  'All downloads':'همهٔ دانلودها',
  'All types':'همهٔ نوع‌ها',
  'App language':'زبان برنامه',
  'Change the interface language.':'زبان رابط برنامه را تغییر دهید.',
  'APPLICATION':'برنامه',
  'Application menu':'منوی برنامه',
  'Apply':'اعمال',
  'Appearance':'ظاهر',
  'Archive':'فشرده',
  'Archives':'فایل‌های فشرده',
  'Audio':'صوتی',
  'Before installing':'پیش از نصب',
  'Black and red':'مشکی و قرمز',
  'Browse':'انتخاب',
  'Browser':'مرورگر',
  'Browser integration':'اتصال مرورگر',
  'Connect your browser to You Want Download.':'مرورگر را به You Want Download متصل کنید.',
  'Manual setup':'راه‌اندازی دستی',
  'Set up extension':'راه‌اندازی افزونه',
  'Setup guide':'راهنمای راه‌اندازی',
  'Prepare folder':'آماده‌سازی پوشه',
  'Identify portable browser':'شناسایی مرورگر قابل حمل',
  'Checking portable browser…':'در حال شناسایی مرورگر قابل حمل…',
  'Choose Prepare extension folder first.':'ابتدا پوشهٔ افزونه را آماده کنید.',
  'A signed Firefox extension is not available. The Chromium package cannot be used with Firefox.':'افزونهٔ امضاشده‌ای برای فایرفاکس در دسترس نیست. بستهٔ کرومیوم با فایرفاکس کار نمی‌کند.',
  'This browser is detected, but compatible extension setup is not available.':'مرورگر شناسایی شد، اما راه‌اندازی افزونهٔ سازگار در دسترس نیست.',

  'Check connection':'بررسی اتصال',
  'Browser connection verified.':'اتصال مرورگر تأیید شد.',
  'Setup required.':'نیازمند راه‌اندازی',
  'Desktop connector ready. Browser connection not yet verified.':'اتصال‌دهندهٔ برنامه آماده است، اما ارتباط مرورگر هنوز تأیید نشده است.',
  'Browser setup started. Browser connection not yet verified.':'راه‌اندازی آغاز شد، اما اتصال مرورگر هنوز تأیید نشده است.',
  'Finish installing in your browser, then test the desktop connection.':'نصب را در مرورگر تمام کنید و سپس اتصال به برنامه را آزمایش کنید.',
  'The desktop connector needs repair. Run setup again.':'اتصال‌دهندهٔ برنامه به تعمیر نیاز دارد. راه‌اندازی را دوباره اجرا کنید.',
  'Automatic setup is not available for this browser. Use Manual.':'راه‌اندازی خودکار برای این مرورگر در دسترس نیست. از روش دستی استفاده کنید.',
  'No supported browser was found. You can still prepare the extension manually.':'مرورگر پشتیبانی‌شده‌ای پیدا نشد. هنوز می‌توانید افزونه را دستی آماده کنید.',
  'Prepare the extension for a manual installation.':'افزونه را برای نصب دستی آماده کنید.',
  'Choose Set up extension first to prepare the bundled extension.':'برای آماده کردن افزونه ابتدا راه‌اندازی را بزنید.',
  'Use the prepared folder below.':'از پوشهٔ آماده‌شده در پایین استفاده کنید.',
  'Open your browser’s Extensions page and turn on Developer mode.':'صفحهٔ افزونه‌های مرورگر را باز و حالت توسعه‌دهنده را روشن کنید.',
  'Choose Load unpacked and select the prepared folder. If already installed, choose Reload.':'گزینهٔ Load unpacked را بزنید و پوشهٔ آماده‌شده را انتخاب کنید. اگر افزونه نصب است، Reload را بزنید.',
  'From the extension’s icon menu, choose Test desktop connection.':'در منوی آیکون افزونه، Test desktop connection را انتخاب کنید.',
  'Checking the browser connection…':'در حال بررسی اتصال مرورگر…',
  'Preparing browser integration…':'در حال آماده‌سازی اتصال مرورگر…',

  'Calendar':'تقویم',
  'Cancel':'لغو',
  'Check':'بررسی',
  'Check all':'بررسی همه',
  'Check for an update. Nothing is downloaded or installed without your approval.':'به‌روزرسانی را بررسی کنید. بدون تأیید شما چیزی دانلود یا نصب نمی‌شود.',
  'Check for new versions from the official You Want Download releases.':'نسخه‌های جدید You Want Download را از صفحهٔ انتشار رسمی بررسی کنید.',
  'Check for updates':'بررسی به‌روزرسانی',
  'Check updates':'بررسی به‌روزرسانی',
  'Checking file':'در حال بررسی فایل',
  'Checking for browsers…':'در حال بررسی مرورگرها…',
  'Checking for releases…':'در حال بررسی نسخه‌های جدید…',
  'Choose a destination. Running files pause without losing progress.':'یک صف انتخاب کنید. دانلودهای فعال بدون از دست دادن پیشرفت متوقف می‌شوند.',
  'Choose a queue, set when it starts, and order its downloads.':'صف را انتخاب کنید و زمان شروع و ترتیب دانلودهایش را مشخص کنید.',
  'Choose a queue to see its downloads.':'برای دیدن دانلودها یک صف انتخاب کنید.',
  'Choose an existing queue or create a new one.':'یک صف موجود انتخاب کنید یا صف تازه‌ای بسازید.',
  'Choose an installer folder':'پوشهٔ فایل‌های نصب را انتخاب کنید',
  'Choose an option':'یک گزینه انتخاب کنید',
  'Choose another folder':'انتخاب پوشهٔ دیگر',
  'Choose date':'انتخاب تاریخ',
  'Choose the files you want to download or save to a queue.':'فایل‌هایی را که می‌خواهید دانلود کنید یا به صف بفرستید انتخاب کنید.',
  'Cinema':'سینما',
  'Classic':'کلاسیک',
  'Clear completed list':'پاک کردن فهرست دانلودهای کامل',
  'Clear schedule':'پاک کردن زمان‌بندی',
  'Actions':'عملیات',
  'Scheduling help':'راهنمای زمان‌بندی',
  'Scheduled starts require the app to be open and awake.':'برای شروع زمان‌بندی‌شده، برنامه باید باز و دستگاه روشن باشد.',
  'Saved schedule':'زمان‌بندی ذخیره شده',
  'Unsaved schedule changes':'تغییرات ذخیره نشده زمان‌بندی',
  'Choose a different stop time.':'زمان توقف دیگری انتخاب کنید.',
  'Choose at least one weekday.':'حداقل یک روز هفته را انتخاب کنید.',
  'Stop and clear schedule':'توقف و پاک کردن زمان‌بندی',
  'Move download up':'انتقال دانلود به بالا',
  'Move download down':'انتقال دانلود به پایین',
  'Select queue':'انتخاب صف',
  'Already first in the queue':'از قبل اولین فایل صف است',
  'Already last in the queue':'از قبل آخرین فایل صف است',
  'Clear selection':'لغو انتخاب‌ها',
  'Close':'بستن',
  'Close Add URLs':'بستن پنجرهٔ افزودن لینک‌ها',
  'Close app window':'بستن پنجرهٔ برنامه',
  'Close browser setup':'بستن راه‌اندازی مرورگر',
  'Close details':'بستن جزئیات',
  'Close download properties':'بستن مشخصات دانلود',
  'Close import':'بستن پنجرهٔ افزودن دانلودها',
  'Close queue assignment':'بستن پنجرهٔ افزودن به صف',
  'Close queues':'بستن صف‌ها',
  'Combine adapters':'ترکیب آداپتورها',
  'Combining requires direct connections and matching HTTP range responses. Disable the configured proxy to use it.':'ترکیب آداپتورها به اتصال مستقیم و پاسخ‌های یکسان HTTP برای بخش‌های فایل نیاز دارد. برای استفاده، پراکسی را غیرفعال کنید.',
  'Complete installation in your browser.':'نصب را در مرورگر کامل کنید.',
  'Complete the steps in your browser.':'مرحله‌ها را در مرورگر کامل کنید.',
  'Completed':'کامل‌شده',
  'Configure connections before downloading. Servers must support HTTP range requests.':'پیش از دانلود، تعداد اتصال‌ها را تنظیم کنید. سرور باید از درخواست بخش‌های فایل پشتیبانی کند.',
  'CONN.':'اتصال',
  'Connect your networks in the operating system first, for example Ethernet and Wi-Fi. Each Wi-Fi network needs its own adapter. Automatic is the default and uses the active IPv4 adapters, including VPNs. Only choose adapters below if you want to limit which networks the app may use. A file server without verified byte ranges may use only one adapter. Use System default if you need a proxy.':'ابتدا شبکه‌ها را در سیستم‌عامل وصل کنید، مثلاً اترنت و وای‌فای. هر شبکهٔ وای‌فای به آداپتور جداگانه نیاز دارد. حالت خودکار از آداپتورهای فعال IPv4، از جمله VPN، استفاده می‌کند. فقط برای محدود کردن شبکه‌های مجاز آداپتورها را دستی انتخاب کنید. اگر سرور از بخش‌بندی فایل پشتیبانی نکند، ممکن است فقط یک آداپتور استفاده شود. برای استفاده از پراکسی، «پیش‌فرض سیستم» را انتخاب کنید.',
  'Connection':'اتصال',
  'Connection settings':'تنظیمات اتصال',
  'Connections for selected download':'اتصال‌های دانلود انتخاب‌شده',
  'Connections for this file':'اتصال‌های این فایل',
    "Configured maximum": "سقف تنظیم‌شده",
    "Active HTTP requests": "درخواست‌های HTTP فعال",
    "Peak HTTP requests": "بیشترین درخواست‌های هم‌زمان HTTP",
    "HTTP body read (this attempt)": "دادهٔ خوانده‌شده از HTTP در این تلاش",
    "Retry body read (this attempt)": "دادهٔ خوانده‌شده در تلاش‌های مجدد",
    "Temporary files": "فایل‌های موقت",
    "Cleanup pending": "در انتظار پاک‌سازی",
  'Automatic uses active IPv4 adapters, including VPNs. Select adapters only to limit which ones YWD uses.':'انتخاب خودکار از آداپتورهای فعال IPv4، از جمله VPN، استفاده می‌کند. فقط برای محدود کردن آداپتورها آن‌ها را انتخاب کنید.',
  'Adaptive connections':'اتصال‌های تطبیقی',
  'Start with fewer connections and use more only when useful speed improves. Never exceed the selected limit.':'با اتصال‌های کمتری شروع می‌شود و فقط در صورت بهبود سرعت مفید افزایش می‌یابد. از سقف انتخاب‌شده فراتر نمی‌رود.',
  'Connections per file':'اتصال‌ها برای هر فایل',
  'Connections per file (default)':'تعداد پیش‌فرض اتصال‌ها برای هر فایل',
  'Copy folder path':'کپی مسیر پوشه',
  'Could not change the Windows sign-in setting.':'تنظیم شروع با ویندوز تغییر نکرد.',
  'Could not check for updates. Try again.':'بررسی به‌روزرسانی ممکن نشد. دوباره تلاش کنید.',
  'Could not read Windows Startup apps.':'خواندن برنامه‌های آغازین ویندوز ممکن نشد.',
  'Could not save your startup preference.':'تنظیم شروع خودکار ذخیره نشد.',
  'Create':'ایجاد',
  'Create a new queue…':'ساخت صف جدید…',
  'Create and add':'ایجاد و افزودن',
  'Create queue':'ساخت صف',
  'Data received by route in this run':'دادهٔ دریافت‌شده از هر مسیر در این نوبت',
  'Days of the week':'روزهای هفته',
  'Decrease simultaneous downloads':'کاهش تعداد دانلودهای هم‌زمان',
  'The app-wide limit caps this queue.':'سقف کلی برنامه حداکثر دانلودهای این صف را تعیین می‌کند.',
  'Connections per download':'تعداد اتصال برای هر دانلود',
  'Default download directory':'پوشهٔ پیش‌فرض دانلود',
  'Default download folder':'پوشهٔ پیش‌فرض دانلود',
  'Temporary parts and finished downloads go in the chosen folder.':'تکه‌های موقت و فایل نهایی در پوشهٔ انتخابی ذخیره می‌شوند.',
  'Delete queue':'حذف صف',
  'Delete queue?':'صف حذف شود؟',
  'Discard partial data and restart from zero when resumed':'داده‌های ناقص را پاک کن و دانلود را از اول شروع کن',
  'Documents':'سندها',
  'Document':'سند',
  'Does not retry permanent errors such as 404, or bypass file verification.':'خطاهای دائمی مانند ۴۰۴ دوباره امتحان نمی‌شوند و بررسی فایل همچنان انجام می‌شود.',
  'Download actions':'عملیات دانلود',
  'Download and install':'دانلود و نصب',
  'Download details':'جزئیات دانلود',
  'Download it from the official release page.':'به‌روزرسانی را از صفحهٔ رسمی نسخه‌ها دانلود کنید.',
  'Download manager':'مدیریت دانلود',
  'Download no longer exists':'این دانلود دیگر وجود ندارد',
  'Copy link':'کپی پیوند',
  'Planned ranges':'بازه\u200cهای برنامه\u200cریزی\u200cشده',
  'Transfer mode':'حالت انتقال',
  'Single stream':'جریان تکی',
  'Live speed':'سرعت لحظه\u200cای',
  'Remaining':'باقی\u200cمانده',
  'Configured default connections':'تعداد اتصال پیش‌فرض تنظیم‌شده',
  'Date added':'تاریخ افزودن',
  'File path and checksum':'مسیر فایل و مقدار بررسی صحت',
  'Destination path':'مسیر مقصد',
  'Expected SHA-256':'مقدار مورد انتظار SHA-256',
  'Copy file name':'کپی نام فایل',
  'Download properties…':'مشخصات دانلود…',
  'Windows Properties…':'ویژگی‌های فایل در ویندوز…',
  'Copy destination path':'کپی مسیر مقصد',
  'Last download error':'آخرین خطای دانلود',
  'Windows Properties is only available for an existing completed file':'ویژگی‌های ویندوز فقط برای فایل دانلودشده‌ای در دسترس است که روی دیسک وجود داشته باشد',
  "Windows could not open this file's Properties":'ویندوز نتوانست ویژگی‌های این فایل را باز کند',
  'Download properties':'مشخصات دانلود',
  'Download toolbar':'نوار ابزار دانلود',
  'Download URL':'لینک دانلود',
  'Downloaded':'دانلودشده',
  'Downloading':'در حال دانلود',
  'Downloads':'دانلودها',
  'Downloads in selected queue':'دانلودهای صف انتخاب‌شده',
  'Downloads in the app':'دانلودهای برنامه',
  'Downloads wait until you start the queue. Scheduled queues aren’t available here.':'دانلودها تا شروع صف منتظر می‌مانند. صف‌های زمان‌بندی‌شده در این بخش در دسترس نیستند.',
  'e.g. Work files':'مثلاً فایل‌های کاری',
  'Enabled':'فعال',
  'Enabled for your Windows account.':'برای حساب ویندوز شما فعال شد.',
  'English':'انگلیسی',
  'Existing queues':'صف‌های موجود',
  'Expected SHA-256':'مقدار مورد انتظار SHA-256',
  'Extension folder':'پوشهٔ افزونه',
  'Extension folder opened.':'پوشهٔ افزونه باز شد.',
  'Extension folder prepared.':'پوشهٔ افزونه آماده شد.',
  'Extension package is ready':'بستهٔ افزونه آماده است',
  'Failed':'ناموفق',
  'Failed downloads':'دانلودهای ناموفق',
  'File name':'نام فایل',
  'File name, SHA-256, schedule':'نام فایل، SHA-256، زمان‌بندی',
  'File type':'نوع فایل',
  'Files in the queue':'فایل‌های صف',
  'Find downloads':'یافتن دانلودها',
  'Find downloads by name':'جست‌وجو بر اساس نام فایل',
  'Folder path copied.':'مسیر پوشه کپی شد.',
  'Free & open source':'رایگان و متن‌باز',
  'General':'عمومی',
  'GitHub releases':'نسخه‌ها در گیت‌هاب',
  'Held':'منتظر شروع صف',
  'Help':'راهنما',
  'How many different files can transfer at once. Jobs start in FIFO order.':'تعداد فایل‌هایی که می‌توانند هم‌زمان دانلود شوند. فایل‌ها به ترتیب ورود شروع می‌شوند.',
  'HTTP / HTTPS / SOCKS5 proxy':'پراکسی HTTP / HTTPS / SOCKS5',
  'Image':'تصویر',
  'Images':'تصویرها',
  'Import downloads':'افزودن دانلودها',
  'Import selected':'افزودن موارد انتخابی',
  'Increase simultaneous downloads':'افزایش تعداد دانلودهای هم‌زمان',
  'Install now? The app will restart.':'الان نصب شود؟ برنامه دوباره راه‌اندازی می‌شود.',
  'Installer downloads folder':'پوشهٔ فایل‌های نصب',
  'Integrity check':'بررسی صحت فایل',
  'Keep the download and any saved bytes':'دانلود و بخش‌های ذخیره‌شده را نگه دار',
  'LIBRARY':'کتابخانه',
  'Light':'روشن',
  'Main sections':'بخش‌های اصلی',
  'Manual setup help':'راهنمای راه‌اندازی دستی',
  'Maximize':'بزرگ کردن پنجره',
  'Midnight blue':'آبی تیره',
  'Minimize':'کوچک کردن پنجره',
  'More actions':'عملیات بیشتر',
  'Move down':'انتقال به پایین',
  'Move up':'انتقال به بالا',
  'Move window':'جابه‌جایی پنجره',
  'Moving a running download pauses it and keeps its partial data. It can resume when the queue starts, manually or on its schedule, if the file server supports resuming.':'انتقال دانلود فعال به صف، آن را متوقف می‌کند و پیشرفتش را نگه می‌دارد. اگر سرور از ادامهٔ دانلود پشتیبانی کند، فایل پس از شروع دستی یا زمان‌بندی‌شدهٔ صف ادامه پیدا می‌کند.',
  'Music':'موسیقی',
  'NAME':'نام',
  'Name your queue':'نام صف را وارد کنید',
  'Network adapters':'آداپتورهای شبکه',
  'Network routing mode':'شیوهٔ مسیریابی شبکه',
  'New queue':'صف جدید',
  'Back to Queues':'بازگشت به صف‌ها',
  'Group downloads and manage when they run.':'دانلودها را دسته‌بندی کنید و زمان اجرای آن‌ها را تنظیم کنید.',
  'Create a queue to group downloads and run them together.':'برای دسته‌بندی و اجرای گروهی دانلودها یک صف بسازید.',
  'Open queue':'باز کردن صف',
  'Weekly schedule':'زمان‌بندی هفتگی',
  'Paused or failed':'متوقف یا ناموفق',
  'Could not update the queue. Try again.':'به‌روزرسانی صف ممکن نبود. دوباره تلاش کنید.',
  'Could not save the queue. Check the name and try again.':'ذخیرهٔ صف ممکن نبود. نام صف را بررسی و دوباره تلاش کنید.',

  'No queues yet':'هنوز صفی ندارید',
  'Group downloads to start them together or on a schedule.':'دانلودها را دسته‌بندی کنید تا با هم یا طبق زمان‌بندی شروع شوند.',
  'Next month':'ماه بعد',
  'No downloads in this queue yet.':'هنوز دانلودی در این صف نیست.',
  'No matching downloads.':'دانلودی با این مشخصات پیدا نشد.',
  'No schedule set.':'زمان‌بندی تعیین نشده است.',
  'No supported browser was found. See manual setup help.':'مرورگر پشتیبانی‌شده‌ای پیدا نشد. راهنمای راه‌اندازی دستی را ببینید.',
  'No thanks':'نه، ممنون',
  'Not now':'فعلاً نه',
  'Once':'یک‌بار',
  'Only the text changes. The layout stays the same.':'فقط متن تغییر می‌کند؛ چیدمان برنامه ثابت می‌ماند.',
  'Open downloads folder':'باز کردن پوشهٔ دانلودها',
  'Prepare the bundled extension, then install it in your browser.':'افزونهٔ همراه برنامه را آماده کنید، سپس آن را در مرورگر نصب کنید.',
  'Extensions address':'آدرس صفحهٔ افزونه‌ها',
  'Copy address':'کپی آدرس',
  'Paste the address into your browser’s address bar and press Enter.':'آدرس را در نوار آدرس مرورگر وارد کنید و Enter بزنید.',
  'Prepared folder path':'مسیر پوشهٔ آماده‌شده',
  'Paste the path into the Load unpacked picker.':'مسیر را در پنجرهٔ انتخاب پوشهٔ Load unpacked وارد کنید.',
  'Native host registered. Browser connection not yet verified here.':'میزبان بومی ثبت شد. اتصال مرورگر هنوز تأیید نشده است.',
  'Native host not registered. See manual setup help.':'میزبان بومی ثبت نشد. راهنمای نصب دستی را ببینید.',
  'Address copied. Paste it into the browser address bar and press Enter.':'آدرس کپی شد. آن را در نوار آدرس مرورگر جای‌گذاری کنید و Enter بزنید.',
  'Open the selected browser manually, then copy and paste the Extensions address.':'مرورگر انتخاب‌شده را دستی باز کنید، سپس آدرس صفحهٔ افزونه‌ها را کپی و جای‌گذاری کنید.',
  'Extensions address copied. Paste it into the browser address bar.':'آدرس صفحهٔ افزونه‌ها کپی شد. آن را در نوار آدرس مرورگر وارد کنید.',
  'Copy the selected Extensions address manually.':'آدرس انتخاب‌شدهٔ صفحهٔ افزونه‌ها را دستی کپی کنید.',
  'Test desktop connection':'آزمایش اتصال به برنامه',
  'Copy address and open browser':'کپی آدرس و باز کردن مرورگر',
  'Copying address and opening browser…':'در حال کپی آدرس و باز کردن مرورگر…',
  'Open folder':'باز کردن پوشه',
  'Open minimized at sign-in. Closing the window keeps the app in the notification area; use Exit from its tray menu to quit. Windows can override this in Startup apps.':'هنگام ورود به ویندوز، برنامه در پس‌زمینه باز می‌شود. بستن پنجره برنامه را نمی‌بندد؛ برای خروج، گزینهٔ Exit را از منوی آیکون کنار ساعت بزنید. ویندوز می‌تواند این گزینه را در Startup apps تغییر دهد.',
  'Open releases':'باز کردن صفحهٔ نسخه‌ها',
  'Optional browser extension':'افزونهٔ اختیاری مرورگر',
  'Optional checks use HEAD requests. They do not download files.':'بررسی اختیاری با درخواست HEAD انجام می‌شود و فایل‌ها دانلود نمی‌شوند.',
  'Optional proxy URL for new transfers. Leave empty to use system environment proxy settings. Credentials are not stored.':'آدرس اختیاری پراکسی برای دانلودهای جدید. خالی بگذارید تا تنظیمات محیط سیستم استفاده شود. اطلاعات ورود ذخیره نمی‌شود.',
  'Options / Settings':'گزینه‌ها / تنظیمات',
  'Order':'ترتیب',
  'Other':'سایر',
  'Other file':'فایل دیگر',
  'Parallel connections need a server that supports HTTP range requests.':'اتصال‌های هم‌زمان به سروری نیاز دارند که از درخواست بخش‌های فایل پشتیبانی کند.',
  'Paste links':'جای‌گذاری لینک‌ها',
  'Paste links to review them and start the ones you choose.':'لینک‌ها را جای‌گذاری کنید، سپس موارد دلخواه را بررسی و دانلود کنید.',
  'Paste up to 200 direct HTTP(S) links, including links inside text. Previewing them does not contact any website.':'تا ۲۰۰ لینک مستقیم HTTP(S) را، حتی از داخل یک متن، جای‌گذاری کنید. پیش‌نمایش لینک‌ها با هیچ سایتی تماس نمی‌گیرد.',
  'Pause':'توقف موقت',
  'Pause all':'توقف موقت همه',
  'Pause selected':'توقف موارد انتخابی',
  'Pause this queue and cancel its scheduled start':'توقف این صف و لغو شروع زمان‌بندی‌شدهٔ آن',
  'Pause to edit':'توقف برای ویرایش',
  'Paused':'متوقف‌شده',
  'Pure Black':'سیاه خالص',
  'Matrix':'ماتریکس',
  'Black and terminal green':'مشکی و سبزِ ترمینال',
  'Dark rose with rounded icons':'صورتی تیره با آیکون‌های گرد',
  'Black surfaces, neutral controls':'زمینهٔ سیاه و دکمه‌های خنثی',
  'Use next occurrence':'استفاده از نزدیک‌ترین نوبت',
  'No date selected. Uses the next occurrence on your system clock.':'تاریخی انتخاب نشده. نزدیک‌ترین نوبت بر اساس ساعت سیستم اجرا می‌شود.',
  'Runs once using your system time.':'یک‌بار بر اساس ساعت سیستم اجرا می‌شود.',
  'No upcoming local time was found. Check the calendar and clock.':'زمان محلی مناسبی پیدا نشد. تقویم و ساعت را بررسی کنید.',
  'Show files':'نمایش فایل‌ها',
  'Hide HTML':'مخفی کردن HTML',
  'Hide folder links':'مخفی کردن لینک پوشه‌ها',
  'Hide images':'مخفی کردن تصویرها',
  'Preview a look, then save to keep it.':'تم را امتحان کنید و برای نگه داشتن آن، ذخیره بزنید.',
  'Unsaved settings':'تنظیمات ذخیره نشده',
  'Unsaved changes.':'تغییرات ذخیره نشده‌اند.',
  'Save your changes before leaving Settings?':'تغییرات را قبل از خروج از تنظیمات ذخیره می‌کنید؟',
  'Keep editing':'ادامهٔ ویرایش',
  'Leave without saving':'خروج بدون ذخیره',
  'Save and leave':'ذخیره و خروج',
  'Pink':'صورتی',
  'Pink with playful icons':'صورتی با آیکون‌های شاد',
  'Preferences':'تنظیمات برنامه',
  'Prepare again':'آماده‌سازی دوباره',
  'Prepare and open browser':'آماده‌سازی و باز کردن مرورگر',
  'Prepare extension folder':'آماده‌سازی پوشهٔ افزونه',
  'Previous month':'ماه قبل',
  'Program':'برنامه',
  'Programs':'برنامه‌ها',
  'PROGRESS':'پیشرفت',
  'Properties':'مشخصات',
  'Properties…':'مشخصات…',
  'Proxy / SOCKS':'پراکسی / SOCKS',
  'Proxy settings apply to future or resumed downloads, not transfers already in progress.':'تنظیمات پراکسی روی دانلودهای جدید یا ادامه‌داده‌شده اعمال می‌شوند، نه دانلودهای فعال.',
  'Proxy URL':'آدرس پراکسی',
  'Queue':'صف',
  'Queue deleted. Downloads kept.':'صف حذف شد؛ دانلودها باقی ماندند.',
  'Queue file list':'فهرست فایل‌های صف',
  'Queue list':'فهرست صف‌ها',
  'Queue name':'نام صف',
  'Queue settings':'تنظیمات صف',
  'Queued':'در صف',
  'Queues':'صف‌ها',
  'Read URL from clipboard when adding':'خواندن لینک از کلیپ‌بورد هنگام افزودن',
  'Ready':'آماده',
  'Recognized links':'لینک‌های شناسایی‌شده',
  'Refresh adapters':'به‌روزرسانی آداپتورها',
  'Removed from the queue. Files and progress kept.':'موارد از صف خارج شدند؛ فایل‌ها و پیشرفتشان حفظ شد.',
  'Removed from Windows Startup apps.':'از برنامه‌های آغازین ویندوز حذف شد.',
  'Remove from queue (keep the download)':'حذف از صف (حفظ دانلود)',
  'Remove from queue':'حذف از صف',
  'Remove selected…':'حذف موارد انتخابی…',
  'Remove…':'حذف…',
  'Rename':'تغییر نام',
  'Rename queue':'تغییر نام صف',
  'Repeat on selected days':'تکرار در روزهای انتخابی',
  'Restore':'بازگرداندن اندازه',
  'Resume':'ادامه',
  'Resume paused':'ادامهٔ دانلودهای متوقف‌شده',
  'Resume selected':'ادامهٔ موارد انتخابی',
  'Retries per file':'دفعات تلاش مجدد برای هر فایل',
  'Retries per segment':'دفعات تلاش مجدد برای هر بخش',
  'Retry temporary failures automatically':'تلاش مجدد خودکار پس از خطای موقت',
  'Review browser downloads':'بررسی دانلودهای مرورگر',
  'Review browser links in the app before downloading.':'پیش از دانلود، لینک‌های مرورگر را در برنامه بررسی کنید.',
  'Review links':'بررسی لینک‌ها',
  'Same icons, lighter colors':'همان آیکون‌ها با رنگ‌های روشن‌تر',
  'Save changes':'ذخیرهٔ تغییرات',
  'Save limit':'ذخیرهٔ محدودیت',
  'Save location':'محل ذخیره',
  'Save retry settings':'ذخیرهٔ تنظیمات تلاش مجدد',
  'Save schedule':'ذخیرهٔ زمان‌بندی',
  'Save settings':'ذخیرهٔ تنظیمات',
  'Save to':'ذخیره در',
  'Save To':'محل ذخیره',
  'Save to folder':'ذخیره در پوشه',
  'Saved queues':'صف‌های ذخیره‌شده',
  'Saved. Settings apply to new downloads.':'ذخیره شد. تنظیمات برای دانلودهای جدید اعمال می‌شوند.',
  'Saving settings…':'در حال ذخیرهٔ تنظیمات…',
  'Saving…':'در حال ذخیره…',
  'Schedule':'زمان‌بندی',
  'Schedule download':'زمان‌بندی دانلود',
  'Schedule mode':'نوع زمان‌بندی',
  'Search downloads':'جست‌وجوی دانلودها',
  'Search files…':'جست‌وجوی فایل‌ها…',
  'Select all addable':'انتخاب همهٔ موارد قابل افزودن',
  'Select all visible downloads':'انتخاب همهٔ دانلودهای قابل مشاهده',
  'Select visible':'انتخاب موارد قابل مشاهده',
  'Select this page':'انتخاب این صفحه',
  'Download pages':'صفحه‌های دانلود',
  'Previous page':'صفحهٔ قبل',
  'Next page':'صفحهٔ بعد',
  'Loading downloads…':'در حال بارگذاری دانلودها…',
  'No unfinished downloads to add.':'دانلود ناتمامی برای افزودن نیست.',
  'Selected download':'دانلود انتخاب‌شده',
  'Send download links from a supported Chromium browser. The app prepares the extension; you finish enabling it in your browser.':'لینک‌های دانلود را از مرورگرهای پشتیبانی‌شدهٔ Chromium بفرستید. برنامه افزونه را آماده می‌کند و شما آن را در مرورگر فعال می‌کنید.',
  'Separate software installers':'پوشهٔ جداگانه برای فایل‌های نصب',
  'Set up in browser':'راه‌اندازی در مرورگر',
  'Settings':'تنظیمات',
  'Settings apply to new downloads.':'تنظیمات برای دانلودهای جدید اعمال می‌شوند.',
  'Settings sections':'بخش‌های تنظیمات',
  'SHA-256 supplied':'مقدار SHA-256 وارد شده',
  'SHA-256 verified':'صحت SHA-256 تأیید شد',
  'Shared across the file’s connections. Enter 0 for unlimited, or 64–1048576 KiB/s.':'بین اتصال‌های فایل تقسیم می‌شود. صفر یعنی بدون محدودیت؛ یا عددی بین ۶۴ تا ۱۰۴۸۵۷۶ کیبی‌بایت بر ثانیه وارد کنید.',
  'Show folder':'نمایش پوشه',
  'Simultaneous downloads':'دانلودهای هم‌زمان',
  'Single-link options':'تنظیمات تک‌لینک',
  'SIZE':'حجم',
  'Size':'حجم',
  'Software installers folder':'پوشهٔ فایل‌های نصب',
  'Sort by Connections':'مرتب‌سازی بر اساس تعداد اتصال‌ها',
  'Sort by Name':'مرتب‌سازی بر اساس نام',
  'Sort by Progress':'مرتب‌سازی بر اساس پیشرفت',
  'Sort by Size':'مرتب‌سازی بر اساس حجم',
  'Sort by Speed':'مرتب‌سازی بر اساس سرعت',
  'Sort by Status':'مرتب‌سازی بر اساس وضعیت',
  'Source code':'کد منبع',
  'Source URL':'لینک منبع',
  'SPEED':'سرعت',
  'Speed limit per file':'سقف سرعت هر فایل',
  'Speed limit per file in KiB/s':'سقف سرعت هر فایل به کیبی‌بایت بر ثانیه',
  'Start / resume selected queue':'شروع یا ادامهٔ صف انتخابی',
  'Start at':'زمان شروع',
  'Start date':'تاریخ شروع',
  'Start download':'شروع دانلود',
  'Start downloads at':'شروع دانلودها در',
  'Start now':'شروع فوری',
  'Start selected now':'شروع موارد انتخابی',
  'Start selected queue':'شروع صف انتخابی',
  'Start with Windows':'شروع با ویندوز',
  'Start with Windows?':'برنامه با ویندوز شروع شود؟',
  'STATUS':'وضعیت',
  'Status':'وضعیت',
  'Stop date':'تاریخ توقف',
  'Stop downloads at':'توقف دانلودها در',
  'Stop queue':'توقف صف',
  'Store downloaded .exe, .msi, .msix and .appx installers in another folder.':'فایل‌های نصب با پسوندهای .exe، .msi، .msix و .appx را در پوشهٔ دیگری ذخیره کنید.',
  'System default':'پیش‌فرض سیستم',
  'Tasks':'کارها',
  'The app opens minimized at sign-in. Closing the window keeps it running in the notification area. Right-click its tray icon and choose Exit to quit.':'با ورود به ویندوز، برنامه در پس‌زمینه باز می‌شود. بعد از بستن پنجره نیز برنامه فعال می‌ماند. برای خروج کامل، روی آیکون کنار ساعت راست‌کلیک کنید و Exit را بزنید.',
  'The app will close to apply the update. Finish or pause your downloads first. Open releases if you prefer to update manually.':'برای نصب به‌روزرسانی برنامه بسته می‌شود. ابتدا دانلودها را تمام یا متوقف کنید. برای به‌روزرسانی دستی، صفحهٔ نسخه‌ها را باز کنید.',
  'The clipboard is read only when you open Add URL. No background clipboard monitoring.':'کلیپ‌بورد فقط هنگام باز کردن «افزودن لینک» خوانده می‌شود و در پس‌زمینه بررسی نمی‌شود.',
  'The extension comes with the app. No separate ZIP or store download. You approve the extension in your browser.':'افزونه همراه برنامه است و نیازی به دریافت فایل ZIP یا مراجعه به فروشگاه نیست. فعال کردن افزونه را در مرورگر تأیید کنید.',
  'the installed version':'نسخهٔ نصب‌شده',
  'Theme':'تم',
  'This sets the destination of downloaded installer files. It does not change where programs are installed by Windows.':'این گزینه محل ذخیرهٔ فایل‌های نصب را تعیین می‌کند، نه جایی که ویندوز برنامه‌ها را نصب می‌کند.',
  'Time left':'زمان باقی‌مانده',
  'Time remaining':'زمان باقی‌مانده',
  'Time zone':'منطقهٔ زمانی',
  'Times use a 24-hour clock.':'زمان‌ها با قالب ۲۴ ساعته نمایش داده می‌شوند.',
  'Tip: double-click a completed download to open its folder.':'برای باز کردن پوشهٔ یک دانلود کامل‌شده، روی آن دوبار کلیک کنید.',
  'Tools':'ابزارها',
  'Transfer error':'خطای دانلود',
  'Try each compatible adapter on failure. This setting controls the minimum retry budget.':'در صورت خطا، هر آداپتور سازگار امتحان می‌شود. این تنظیم حداقل تعداد تلاش‌ها را تعیین می‌کند.',
  'Unknown type':'نوع نامشخص',
  'Update now':'به‌روزرسانی',
  'Updates':'به‌روزرسانی‌ها',
  'Use automatic selection':'انتخاب خودکار',
  'Routing mode':'شیوهٔ مسیریابی',
  'Use saved download folders':'استفاده از پوشه‌های ذخیره‌شده',
  'Use the filename from the link':'استفاده از نام فایل موجود در لینک',
  'Uses the time zone shown below. The app can only start downloads while open and awake.':'از منطقهٔ زمانی زیر استفاده می‌شود. زمان‌بندی فقط وقتی اجرا می‌شود که برنامه باز و دستگاه بیدار باشد.',
  'Video':'ویدیو',
  'View':'نمایش',
  'Waiting or paused':'در انتظار یا متوقف‌شده',
  'Waiting to start':'در انتظار شروع',
  'Web page':'صفحهٔ وب',
  'When to start':'زمان شروع',
  'When you click Add URL, copied text containing HTTP(S) links fills the input automatically.':'با انتخاب «افزودن لینک»، لینک‌های HTTP(S) موجود در متن کپی‌شده به‌صورت خودکار وارد می‌شوند.',
  'Where all downloads go unless you choose a folder for a particular file.':'دانلودها اینجا ذخیره می‌شوند، مگر اینکه برای فایلی پوشهٔ دیگری انتخاب کنید.',
  'Window title bar':'نوار عنوان پنجره',
  'Windows startup preference':'تنظیم شروع با ویندوز',
  "You're using":'نسخهٔ شما:',
  'Your defaults are saved and reused for every new download.':'تنظیمات پیش‌فرض ذخیره می‌شوند و برای هر دانلود جدید به کار می‌روند.',
  'Enable a start, a stop, or both. The app must be open and awake to run the queue.':'زمان شروع، توقف یا هر دو را فعال کنید. صف فقط وقتی اجرا می‌شود که برنامه باز و دستگاه بیدار باشد.',
  'Repeats on selected days. Missed weekly starts are skipped.':'در روزهای انتخابی تکرار می‌شود. نوبت‌های از دست‌رفته جبران نمی‌شوند.',
  'Stops on selected days. A missed stop is applied when the app next opens.':'در روزهای انتخابی متوقف می‌شود. توقف ازدست‌رفته دفعهٔ بعد که برنامه باز شود اعمال می‌شود.',
  'Runs once. A start without a cutoff can run when the app next opens.':'یک‌بار اجرا می‌شود. اگر زمان توقف نداشته باشد، می‌تواند دفعهٔ بعد که برنامه باز می‌شود شروع شود.',
  'Runs once on the selected date.':'یک‌بار در تاریخ انتخابی اجرا می‌شود.',
  'A stop time earlier than the start falls on the next day.':'اگر ساعت توقف زودتر از شروع باشد، توقف روز بعد انجام می‌شود.',
  'A stop holds the queue without starting it or deleting partial downloads.':'توقف، صف را منتظر نگه می‌دارد و دانلودهای ناقص را پاک نمی‌کند.',
  'Completed downloads are read-only.':'دانلودهای کامل‌شده قابل ویرایش نیستند.',
  'Pause this download before editing.':'پیش از ویرایش، دانلود را موقتاً متوقف کنید.',
  'Changing only the name keeps saved data. Paused downloads resume only when you choose to.':'تغییر نام، داده‌های ذخیره‌شده را حفظ می‌کند. دانلود متوقف‌شده فقط با انتخاب شما ادامه پیدا می‌کند.',
  'A replacement server is selected. Resume checks the finished file against the original SHA-256. Paste the original URL again to switch back.':'سرور جایگزین انتخاب شده است. هنگام ادامه، فایل کامل با SHA-256 اولیه بررسی می‌شود. برای برگشت، لینک اولیه را دوباره جای‌گذاری کنید.',
  'A link from another server needs the trusted SHA-256 saved with the original download. Your partial file is unchanged.':'برای استفاده از سرور دیگر، SHA-256 معتبر باید همراه دانلود اولیه ذخیره شده باشد. فایل ناقص شما دست‌نخورده باقی مانده است.',
  'This removes the replacement link without changing the saved bytes.':'لینک جایگزین حذف می‌شود، اما بخش‌های ذخیره‌شده بدون تغییر می‌مانند.',
  'The app checks the new server first and verifies the whole file against the original SHA-256 before saving it.':'برنامه ابتدا سرور جدید را بررسی می‌کند و پیش از ذخیره، صحت کل فایل را با SHA-256 اولیه می‌سنجد.',
  'Use a refreshed link for the same file. If it can’t be verified, your saved progress stays unchanged.':'لینک تازهٔ همان فایل را وارد کنید. اگر قابل تأیید نباشد، پیشرفت ذخیره‌شده تغییر نمی‌کند.',
  'If the check passes, the new link resumes. Otherwise the app tries the original link once.':'اگر بررسی موفق باشد، دانلود با لینک جدید ادامه پیدا می‌کند؛ در غیر این صورت برنامه یک‌بار لینک اولیه را امتحان می‌کند.',
  'The file stays in its queue until the queue runs.':'فایل تا شروع صف در همان صف می‌ماند.',
  'The file stays paused.':'فایل در حالت توقف موقت می‌ماند.',
  'Verifying link…':'در حال بررسی لینک…',
  'Verify and resume':'بررسی لینک و ادامهٔ دانلود',
  'Verify and save link':'بررسی و ذخیرهٔ لینک',
  'Save link and download':'ذخیرهٔ لینک و دانلود',
  'Use original link':'استفاده از لینک اولیه',
  'Not checked':'بررسی نشده',
  'Invalid link':'لینک نامعتبر',
  'Duplicate':'تکراری',
  'Checking…':'در حال بررسی…',
  'Server replied':'سرور پاسخ داد',
  'Unavailable':'در دسترس نیست',
  'Not confirmed':'تأیید نشده',
  'Download complete. Verifying package…':'دانلود کامل شد. در حال بررسی صحت بسته…',
  'Starting update download…':'در حال شروع دانلود به‌روزرسانی…',
  'Downloading and verifying the update…':'در حال دانلود و بررسی به‌روزرسانی…',
  'Could not prepare the update. Your current version was not changed.':'آماده‌سازی به‌روزرسانی ممکن نشد. نسخهٔ فعلی تغییر نکرد.',
  'Update verified. Closing the app to install.':'به‌روزرسانی تأیید شد. برنامه برای نصب بسته می‌شود.',
  'Downloading missing bytes from the alternate server and verifying the complete file.':'در حال دریافت بخش‌های باقی‌مانده از سرور جایگزین و بررسی صحت کل فایل.',
  'Applies when any download starts or resumes. If the server rejects parallel requests, the app checks whether one connection works.':'هنگام شروع یا ازسرگیری هر دانلود اعمال می‌شود. اگر سرور درخواست‌های موازی را رد کند، برنامه دانلود با یک اتصال را بررسی می‌کند.',
  'System default uses OS routing. Combine adapters may distribute eligible connections across up to 32 active IPv4 adapters, with up to 64 connections per file.':'پیش‌فرض سیستم از مسیریابی سیستم‌عامل استفاده می‌کند. ترکیب آداپتورها می‌تواند اتصال‌های واجد شرایط را بین حداکثر ۳۲ آداپتور فعال IPv4، با حداکثر ۶۴ اتصال برای هر فایل، توزیع کند.',
  'Download with one connection':'دانلود با یک اتصال',
  'Connections are locked after a transfer begins. To change them, add the URL again with a new setting.':'پس از شروع دانلود، تعداد اتصال‌ها قابل تغییر نیست. برای تغییر، لینک را دوباره با تنظیم جدید اضافه کنید.',
 }));
 // These fields can contain a user name, URL, path, adapter name or unstructured
 // error. Even when the value happens to be "Settings", it is not interface copy.
 const data = [
  'script','style','svg','kbd','textarea','[contenteditable]','[data-no-translate]','.appearance-languages span[lang]',
  '.file-text','.scheduler-queue-name','.queue-file-name',
  '#queue-selected-name','#queue-list','#assignment-queues','.queue-import-name',
  '.queue-import-reason','#queue-existing-list input','#network-adapters',
  '#details-title','#detail-name','#detail-path','#detail-url','#detail-error','#detail-routes',
  '.paste-filename','.paste-url','.preview-tag','.file-name','.source-cell .link','.v2-review-identity .link','.column-queue','.column-source','.column-created','.column-completed',
 ].join(',');
 const uiAttrs=['aria-label','title','placeholder','alt'];
 const textMemory=new WeakMap(), attrMemory=new WeakMap();
 const isolate = value => '\u2068'+value+'\u2069';
 const translatedNumbers = new Intl.NumberFormat('fa-IR', {useGrouping:false});
 const num = value => translatedNumbers.format(Number(value));
 const weekday = new Map([
  ['Sunday','یکشنبه'],['Monday','دوشنبه'],['Tuesday','سه‌شنبه'],['Wednesday','چهارشنبه'],
  ['Thursday','پنجشنبه'],['Friday','جمعه'],['Saturday','شنبه'],
  ['Su','ی'],['Mo','د'],['Tu','س'],['We','چ'],['Th','پ'],['Fr','ج'],['Sa','ش'],
 ]);
 const knownSelects = [
  '#file-type-filter','#settings-segments','#settings-network-mode','#settings-concurrency',
  '#settings-retries','.v2-sort-tools select',
  '#appearance-theme','#appearance-language','#app-theme','#app-language',
 ].join(',');
 function chooseLabels(node) {
  const local=node.closest('.select-control');
  const list=node.closest('.select-options');
  const control=local || (list?.id && document.querySelector('.select-trigger[aria-controls="'+list.id+'"]')?.closest('.select-control'));
  return Boolean(control?.querySelector(knownSelects));
 }
 function blocked(node, attr='') {
  if(node.nodeType!==Node.ELEMENT_NODE)return true;
  if(node.closest(data)){
   const v2CatalogEligible=document.documentElement.dataset.interfaceDesign==='v2' &&
      (node.matches('.v2-queue-card-data,#queue-list,.v2-row-error') || node.closest('.v2-queue-overflow') || (attr&&node.matches('.scheduler-row-action,.v2-queue-card-action')));
   if(!v2CatalogEligible)return true;
  }
  if(attr==='title'&&node.matches('.download-row,#original-queue-picker'))return true;
  if(attr==='title'&&node.matches('.status-chip'))return true;
  if(node.closest('.select-option,.select-value')&&!chooseLabels(node))return true;
  if(node.closest('option')&&!node.closest('#capture-priority')&&(!node.closest('select[data-native-select]')||!node.closest('option[value]')))return true;
  if(node.matches('option')&&node.closest('.next-dialog,#next-screen,#next-traffic-mode')){
   const select=node.closest('select');
   // Queue, collection, preset and extracted format names are identifiers,
   // not fixed UI strings. Preserve their original spelling and option value.
   if(select?.matches('#next-media-format'))return true;
   if(!select?.id&&!['','manual','smart','all','any','downloading','queued','paused','completed','error','failed','held','normal','high','low','audio','video','archive','document','image','installer','other','video-audio','audio-only','video-only','recommended','best-quality','compatible','original','mp4','webm','mkv','mp3','m4a','opus','flac','wav','0','720','1080','1440','2160'].includes(node.value))return true;
  }
  if(node.matches('input:not([type="checkbox"]):not([type="radio"]),textarea')&&!attr)return true;
  return false;
 }
 function languageCopy(raw,node,attr) {
  const next=window.ywdNextCopy?.(language,raw,node,attr);
  if(next)return next;
  const action=raw.match(/^(Start (\d+) downloads|Add (\d+) downloads to queue)$/);
  if(action){
   const key=action[2]?'Start {n} downloads':'Add {n} downloads to queue';
   const template=language==='fa'?fa.get(key):window.ywdLocaleCopy?.[language]?.get(key);
   if(template)return template.replace('{n}',new Intl.NumberFormat(language).format(Number(action[2]||action[3])));
  }
  if(attr==='aria-label'&&node.matches('.original-queue-picker-action')){
   const match=raw.match(/^(Rename queue|Delete queue): (.+)$/s);
   const prefix=match&&(language==='fa'?fa.get(match[1]):window.ywdLocaleCopy?.[language]?.get(match[1]));
   if(prefix)return prefix+': '+isolate(match[2]);
  }
  const designCatalog=window.ywdDesignV2LocaleCopy?.[language];
  if(designCatalog&&(document.documentElement.dataset.interfaceDesign==='v2'||node.id==='queue-global-limit'||node.closest('.v2-switch-dialog,.v2-update-design,#v2-design-picker,.browser-setup-stage-details'))){
   const asciiDigits=raw.replace(/[٠-٩۰-۹]/g,c=>String('٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹'.indexOf(c)%10));
   const format=n=>new Intl.NumberFormat(language).format(Number(n));
   const translateNums=(regex,key)=>{const m=asciiDigits.match(regex),t=m&&designCatalog.get(key);return t?.replace('{n}',()=>format(m[1])).replace('{m}',()=>format(m[2]));};
   if(node.matches('#selection-count,#paste-summary,#queue-import-count,.v2-list-selection')){
    const count=translateNums(/^(\d+) selected$/,'{n} selected');
    if(count)return count;
   }
   if(node.matches('.v2-global-active,.v2-global-waiting')){
    const count=translateNums(/^(\d+) active$/,'{n} active')||translateNums(/^(\d+) queued$/,'{n} queued');
    if(count)return count;
   }
   if(node.matches('.v2-queue-card-data')){
    const count=translateNums(/^(\d+) downloads? · (\d+) active$/,'{n} downloads · {m} active');
    if(count)return count;
   }
   if(node.id==='queue-summary'){
    const count=translateNums(/^(\d+) held · (\d+) total$/,'{n} held · {m} total');
    if(count)return count;
   }
   if(node.id==='queue-global-limit'){
    const count=translateNums(/^App-wide limit: (\d+) simultaneous downloads\.$/,'App-wide limit: {n} simultaneous downloads.');
    if(count)return count;
   }
   if(attr==='aria-label'){
    const arc=raw.match(/^(Start queue|Stop queue|Rename queue|Delete queue|Queue actions): (.+)$/s);
    if(arc&&node.matches('.scheduler-row-action,.v2-queue-card-action,.v2-queue-overflow summary')&&designCatalog.has(arc[1]))return designCatalog.get(arc[1])+': '+isolate(arc[2]);
    const file=raw.match(/^(Select|More actions for|Pause|Resume|Retry) (.+)$/s);
    if(file&&node.matches('.row-select,.row-action,.row-transfer')){
     const t=designCatalog.get(file[1]+' {name}');
     if(t)return t.replace('{name}',()=>isolate(file[2]));
    }
    const move=raw.match(/^Move (.+) (up|down)$/s),remove=raw.match(/^Remove (.+) from queue$/s);
    if((move||remove)&&node.matches('[data-move]')){
     const t=designCatalog.get(move?'{name} '+move[2]:'Remove {name} from queue');
     if(t)return t.replace('{name}',()=>isolate((move||remove)[1]));
    }
   }
   const exact=designCatalog.get(raw);
   if(exact)return exact;
   const plural=raw.match(/^(\d+) parts$/);
   const template=plural&&designCatalog.get('{n} parts');
   if(template)return template.replace('{n}',new Intl.NumberFormat(language).format(Number(plural[1])));
   const part=raw.match(/^Part (\d+)$/);
   if(part)return (designCatalog.get('Part')||'Part')+' '+new Intl.NumberFormat(language).format(Number(part[1]));
  }
  if(language!=='fa'){
   const catalog=window.ywdLocaleCopy?.[language];
   if(!catalog)return null;
   const exact=catalog.get(raw);
   if(exact)return exact;
   const localNumber=digits=>new Intl.NumberFormat(language).format(Number(digits));
   if(node.matches('#selection-count,#paste-summary,#queue-import-count')){
    const selected=raw.match(/^(\d+) selected$/);
    if(selected)return catalog.get('{n} selected')?.replace('{n}',localNumber(selected[1]));
   }
   if(node.id==='summary'){
    const counts=raw.match(/^(\d+) downloads? · (\d+) active · (\d+) queued$/);
    if(counts)return catalog.get('Download totals')?.replace('{total}',localNumber(counts[1]))
     .replace('{active}',localNumber(counts[2])).replace('{queued}',localNumber(counts[3]));
   }
   return null;
  }
  const exact=fa.get(raw);
  if(exact)return exact;
  if(node.matches('#queue-schedule-note,#properties-help')) {
   // These two descriptions join fixed explanatory sentences, not user data.
   const parts=raw.split(/(?<=[.!?]) (?=[A-Z])/u);
   if(parts.length>1&&parts.every(part=>fa.has(part)))return parts.map(part=>fa.get(part)).join(' ');
  }
  if(node.closest('#queue-repeat-fields,#queue-calendar-days') && weekday.has(raw))return weekday.get(raw);
  let m;
  if((m=raw.match(/^(\d+) connections?$/))&&node.closest('.select-option,.select-value,option'))return num(m[1])+' اتصال';
  if((m=raw.match(/^(\d+) downloads? · (\d+) active · (\d+) queued$/))&&node.id==='summary')
    return num(m[1])+' دانلود، '+num(m[2])+' فعال، '+num(m[3])+' در صف';
  if((m=raw.match(/^(\d+) selected$/))&&node.matches('#selection-count,#paste-summary,#queue-import-count'))
    return num(m[1])+' انتخاب‌شده';
  if(node.id==='paste-summary'&&/^\d+ selected(?: · \d+ (?:duplicate|invalid))*$/.test(raw))
    return raw.replace(/(\d+) (selected|duplicate|invalid)/g,(_,n,w)=>num(n)+' '+({selected:'انتخاب‌شده',duplicate:'تکراری',invalid:'نامعتبر'})[w]);
  if((m=raw.match(/^Checking (\d+) of (\d+)…$/))&&node.id==='paste-summary')
    return 'در حال بررسی '+num(m[1])+' از '+num(m[2])+'…';
  if((m=raw.match(/^(\d+) held · (?:(\d+) paused or failed · )?(\d+) total$/))&&node.id==='queue-summary')
    return num(m[1])+' منتظر، '+(m[2]?num(m[2])+' متوقف یا ناموفق، ':'')+num(m[3])+' در مجموع';
  if((m=raw.match(/^App-wide limit: (\d+) simultaneous downloads\.$/))&&node.id==='queue-global-limit')
    return 'سقف برنامه: '+num(m[1])+' دانلود هم‌زمان.';
  if((m=raw.match(/^(.+) · (\d+(?:\.\d+)?)%$/))&&node.matches('.queue-file-status')&&fa.has(m[1]))
    return fa.get(m[1])+' · '+m[2]+'%';
  if((m=raw.match(/^Retry pending \((\d+)\)$/))&&node.matches('.queue-file-status,.queue-import-status'))
    return 'در انتظار تلاش مجدد ('+num(m[1])+')';
  if((m=raw.match(/^Downloading update · (\d+)%$/))&&node.matches('#update-progress-label,#update-notice-progress-label'))
    return 'در حال دانلود به‌روزرسانی: '+num(m[1])+'٪';
  if((m=raw.match(/^Update (\S+) is available$/))&&node.id==='update-notice-title')
    return 'نسخهٔ '+isolate(m[1])+' آمادهٔ دریافت است';
  if((m=raw.match(/^Into “(.+)”$/s))&&node.id==='queue-import-target')return 'به صف «'+isolate(m[1])+'»';
  if((m=raw.match(/^Delete “(.+)” and its schedule\? Downloads and partial progress will stay in the app\.$/s))&&node.id==='queue-delete-description')
    return 'صف «'+isolate(m[1])+'» و زمان‌بندی آن حذف شود؟ دانلودها و پیشرفتشان در برنامه باقی می‌مانند.';
  if((m=raw.match(/^([A-Z0-9]{1,12}) · (.+)$/))&&node.matches('.paste-file-kind')&&fa.has(m[2]))
    return isolate(m[1])+' · '+fa.get(m[2]);
  if(attr==='aria-label'&&node.matches('.row-select,.row-action')){
    m=raw.match(/^(More actions for|Select|Pause|Resume|Transfer) (.+)$/s);
    if(m)return ({'More actions for':'عملیات بیشتر برای',Select:'انتخاب',Pause:'توقف موقت',Resume:'ادامهٔ دانلود',Transfer:'انتقال'})[m[1]]+' '+isolate(m[2]);
  }
  return null;
 }
 let language='en';
 function translated(raw,node,attr) {
  const match=raw.match(/^(\s*)(\S(?:[\s\S]*?\S)?)(\s*)$/);
  if(!match)return null;
  const copy=languageCopy(match[2],node,attr);
  return copy ? match[1]+copy+match[3] : null;
 }
 function updateText(text) {
  const node=text.parentElement;
  if(!node||blocked(node))return;
  const old=textMemory.get(text), input=text.data;
  if(language==='en'){
   if(old&&input===old.output&&input!==old.source)text.data=old.source;
   textMemory.delete(text);
   return;
  }
  if(old&&input===old.output)return;
  const output=translated(input,node);
  if(output&&output!==input){
   textMemory.set(text,{source:input,output});
   text.data=output;
  }else textMemory.delete(text);
 }
 function updateAttribute(node,key) {
  if(blocked(node,key))return;
  const old=attrMemory.get(node)?.[key], input=node.getAttribute(key);
  if(language==='en'){
   if(input!==null&&old&&input===old.output&&input!==old.source)node.setAttribute(key,old.source);
   if(old)delete attrMemory.get(node)[key];
   return;
  }
  if(input===null||old&&input===old.output)return;
  const output=translated(input,node,key);
  const values=attrMemory.get(node)||Object.create(null);
  if(output&&output!==input){
   values[key]={source:input,output};
   attrMemory.set(node,values);
   node.setAttribute(key,output);
  }else delete values[key];
 }
 function visit(root) {
  if(root.nodeType===Node.TEXT_NODE){updateText(root);return;}
  if(root.nodeType!==Node.ELEMENT_NODE||root.matches('svg,script,style'))return;
  for(const key of uiAttrs)if(root.hasAttribute(key))updateAttribute(root,key);
  const walker=document.createTreeWalker(root,NodeFilter.SHOW_ELEMENT|NodeFilter.SHOW_TEXT,{
   acceptNode(node){
    if(node.nodeType===Node.ELEMENT_NODE&&node.matches('svg,script,style'))return NodeFilter.FILTER_REJECT;
    return NodeFilter.FILTER_ACCEPT;
   }
  });
  for(let node=walker.nextNode();node;node=walker.nextNode()){
   if(node.nodeType===Node.TEXT_NODE)updateText(node);
   else for(const key of uiAttrs)if(node.hasAttribute(key))updateAttribute(node,key);
  }
 }
 const observer = new MutationObserver(records=>{
  for(const record of records){
   if(record.type==='attributes')updateAttribute(record.target,record.attributeName);
   else if(record.type==='characterData')updateText(record.target);
   else for(const node of record.addedNodes)if(node.isConnected)visit(node);
  }
 });
 window.ywdSetLanguage = preference => {
  observer.disconnect();
  const next=preference==='fa'||window.ywdLocaleCopy?.[preference] instanceof Map?preference:'en';
  if(language!==next){
   language='en';
   visit(document.body);
   for(const select of document.querySelectorAll(knownSelects))
    select.dispatchEvent(new Event('ywd:select-refresh'));
  }
  language=next;
  document.documentElement.lang=language;
  document.documentElement.dir=document.documentElement.dataset.interfaceDesign==='v2'&&['fa','ar'].includes(language)?'rtl':'ltr';
  visit(document.body);
  if(language!=='en')observer.observe(document.body,{
   subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:uiAttrs
  });
  // Rebuild custom selector labels from their original (untranslated) options.
  if(language==='en')for(const select of document.querySelectorAll(knownSelects))
   select.dispatchEvent(new Event('ywd:select-refresh'));
  return language;
 };
})();
