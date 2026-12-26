/* Exact, reversible UI copy for the Next Generation controls. User data is never a key. */
(()=>{'use strict';
 const locales=['fa','ar','es','tr','fr','de','ja','ko','zh-Hans'];
 const maps=Object.fromEntries(locales.map(l=>[l,new Map()]));
 const primary=`
Timed per-file ceiling|سقف سرعت زمان‌بندی‌شده برای هر فایل|حد السرعة المجدول لكل ملف
Clock boundaries apply during supported active transfers. Schedule edits apply to new transfer attempts. Overnight times use the selected starting weekday and local time.|سقف در زمان تعیین‌شده برای انتقال‌های فعالِ پشتیبانی‌شده اعمال می‌شود. تغییر برنامه برای تلاش‌های بعدی است. بازه شبانه بر اساس روز شروع و ساعت محلی است.|تطبق حدود الوقت أثناء عمليات النقل النشطة المدعومة. تسري تعديلات الجدول على المحاولات الجديدة. تعتمد الفترات الليلية على يوم البدء والتوقيت المحلي.
Enable weekly ceiling|فعال‌سازی سقف هفتگی|تفعيل الحد الأسبوعي
Start time|زمان شروع|وقت البدء
End time|زمان پایان|وقت الانتهاء
Per-file ceiling (KiB/s)|سقف هر فایل (KiB/s)|حد كل ملف (KiB/s)
Starting weekdays|روزهای شروع|أيام البدء
Apply timed ceiling|اعمال سقف زمان‌بندی‌شده|تطبيق الحد المجدول
Timed ceiling saved.|سقف زمان‌بندی‌شده ذخیره شد.|تم حفظ الحد المجدول.
At last check, no timed ceiling applied.|در آخرین بررسی، سقف زمان‌بندی‌شده فعال نبود.|عند آخر فحص لم يكن هناك حد مجدول.
Could not save toolbar preferences.|ذخیره تنظیمات نوار ابزار ممکن نشد.|تعذر حفظ تفضيلات شريط الأدوات.
Transfer update delayed. Restore main window to check.|به‌روزرسانی انتقال تأخیر دارد. پنجره اصلی را باز کنید.|تأخر تحديث النقل. أعد فتح النافذة الرئيسية للتحقق.
Review files and media|بازبینی فایل‌ها و رسانه|مراجعة الملفات والوسائط
Choose items and review available media formats. Nothing starts until confirmation.|موارد را انتخاب و قالب‌های رسانه را بررسی کنید. تا تأیید شما دانلودی شروع نمی‌شود.|حدد العناصر وراجع التنسيقات المتاحة. لن يبدأ أي تنزيل قبل التأكيد.
Mixed download review|بازبینی دانلود ترکیبی|مراجعة التنزيل المختلط
Back to links|بازگشت به پیوندها|العودة إلى الروابط
Start or add files to queue|شروع یا افزودن فایل‌ها به صف|البدء أو إضافة الملفات إلى قائمة الانتظار
Existing files|فایل‌های موجود|الملفات الموجودة
Save to (optional)|ذخیره در (اختیاری)|الحفظ في (اختياري)
Selected base folder|پوشهٔ اصلی انتخاب‌شده|المجلد الأساسي المحدد
Skip conflicting existing files|رد کردن فایل‌های موجودِ متعارض|تخطي الملفات المتعارضة الموجودة
Download again with unique filename|دانلود دوباره با نام فایل یکتا|إعادة التنزيل باسم ملف فريد
1080p only (strict)|فقط کیفیت 1080p|1080p فقط
Up to 1080p (allow lower)|تا 1080p (اجازهٔ کیفیت کمتر)|حتى 1080p (السماح بجودة أقل)
Open source|باز کردن منبع|فتح المصدر
Media batch review|بازبینی گروهی رسانه|مراجعة مجموعة الوسائط
Analyze batch|بررسی گروهی|تحليل المجموعة
Cancel batch analysis|لغو بررسی گروهی|إلغاء تحليل المجموعة
Filter batch results|فیلتر نتایج گروهی|تصفية نتائج المجموعة
Select visible available|انتخاب موارد موجودِ قابل مشاهده|تحديد العناصر المتاحة الظاهرة
Common media type|نوع مشترک رسانه|نوع الوسائط المشترك
Common quality|کیفیت مشترک|الجودة المشتركة
Original format preference|ترجیح قالب اصلی|تفضيل التنسيق الأصلي
Preview selected formats|پیش‌نمایش قالب‌های انتخابی|معاينة التنسيقات المحددة
Download confirmed selection|دانلود موارد تأییدشده|تنزيل العناصر المؤكدة
Use common preference|استفاده از ترجیح مشترک|استخدام التفضيل المشترك
Selection changed. Preview the current formats again.|انتخاب تغییر کرد. قالب‌های فعلی را دوباره بررسی کنید.|تغير التحديد. عاين التنسيقات الحالية مجددًا.
Submitting confirmed selection…|در حال افزودن موارد تأییدشده…|جارٍ إرسال الاختيار المؤكد…
Include available audio or video metadata|افزودن فرادادهٔ موجود|تضمين البيانات الوصفية المتاحة
Embed available cover artwork|جاسازی تصویر جلد موجود|تضمين صورة الغلاف المتاحة
Cover artwork embedded|تصویر جلد جاسازی شد|تم تضمين صورة الغلاف
Metadata included and checked|فراداده افزوده و بررسی شد|تم تضمين البيانات الوصفية والتحقق منها
Processed output checked|خروجی پردازش بررسی شد|تم فحص المخرجات المعالجة
Media jobs|کارهای رسانه‌ای|مهام الوسائط
Paste|جای‌گذاری|لصق
Media|رسانه|الوسائط
Collections|مجموعه‌ها|المجموعات
Waiting|در انتظار|قيد الانتظار
Media URL|پیوند رسانه|رابط الوسائط
Inspect link|بررسی پیوند|فحص الرابط
Identifying link…|در حال شناسایی پیوند…|جارٍ تحديد الرابط…
Retrieving media information…|در حال دریافت اطلاعات رسانه…|جارٍ جلب معلومات الوسائط…
Source compatibility|سازگاری منابع|توافق المصادر
Media source setup|راه‌اندازی منبع رسانه|إعداد مصدر الوسائط
Choose installed extractor|انتخاب ابزار استخراج نصب‌شده|اختيار أداة الاستخراج المثبتة
Video + Audio|ویدیو و صدا|فيديو وصوت
Audio only|فقط صدا|الصوت فقط
Video only|فقط ویدیو|الفيديو فقط
Media type|نوع رسانه|نوع الوسائط
Quality and format|کیفیت و قالب|الجودة والتنسيق
Download media|دانلود رسانه|تنزيل الوسائط
Open original source|باز کردن منبع اصلی|فتح المصدر الأصلي
Open in Spotify|باز کردن در Spotify|فتح في Spotify
Inspect collection instead|بررسی کل مجموعه|فحص المجموعة بدلاً من ذلك
Inspect item|بررسی مورد|فحص العنصر
New collection|مجموعهٔ جدید|مجموعة جديدة
Edit collection|ویرایش مجموعه|تعديل المجموعة
Manual collection|مجموعهٔ دستی|مجموعة يدوية
Smart collection|مجموعهٔ هوشمند|مجموعة ذكية
View downloads|نمایش دانلودها|عرض التنزيلات
Save collection|ذخیرهٔ مجموعه|حفظ المجموعة
Delete collection|حذف مجموعه|حذف المجموعة
Add to collection|افزودن به مجموعه|إضافة إلى المجموعة
Add to collection…|افزودن به مجموعه…|إضافة إلى المجموعة…
Remove from collection|حذف از مجموعه|إزالة من المجموعة
Show all downloads|نمایش همهٔ دانلودها|عرض كل التنزيلات
Traffic mode|حالت ترافیک|وضع حركة البيانات
Balanced|متعادل|متوازن
Maximum|حداکثر|الحد الأقصى
Background|پس‌زمینه|في الخلفية
Custom|سفارشی|مخصص
Download priority|اولویت دانلود|أولوية التنزيل
Set priority…|تنظیم اولویت…|تعيين الأولوية…
High|بالا|عالية
Normal|عادی|عادية
Low|پایین|منخفضة
Apply priority|اعمال اولویت|تطبيق الأولوية
Search commands or paste link|جست‌وجوی فرمان یا جای‌گذاری پیوند|ابحث عن أمر أو الصق رابطًا
Any status|هر وضعیت|أي حالة
Filename or URL contains|نام فایل یا پیوند شامل|اسم الملف أو الرابط يحتوي على
Direct file found. Open regular Add URL to download without media inspection.|فایل مستقیم یافت شد؛ برای دانلود معمولی افزودن پیوند را باز کنید.|تم العثور على ملف مباشر. افتح إضافة رابط عاديًا لتنزيله دون فحص الوسائط.
Inspection canceled.|بررسی لغو شد.|تم إلغاء الفحص.
Ready to inspect this link.|آمادهٔ بررسی این پیوند.|جاهز لفحص هذا الرابط.
Paste a media link to inspect its available formats.|پیوند رسانه را وارد کنید تا قالب‌های موجود بررسی شوند.|الصق رابط وسائط لفحص التنسيقات المتاحة.
Inspect a supported link and choose the media you are authorized to download.|پیوند پشتیبانی‌شده را بررسی و رسانهٔ مجاز برای دانلود را انتخاب کنید.|افحص رابطًا مدعومًا واختر الوسائط المسموح لك بتنزيلها.
Organize your library with manual or smart collections.|کتابخانه را با مجموعه‌های دستی یا هوشمند سازمان‌دهی کنید.|نظّم مكتبتك في مجموعات يدوية أو ذكية.
Only the collection is removed. Downloads and their files remain.|فقط مجموعه حذف می‌شود. دانلودها و فایل‌هایشان باقی می‌مانند.|تُحذف المجموعة فقط. تبقى التنزيلات وملفاتها.
Mini Mode|حالت کوچک|الوضع المصغر
Always on top|همیشه روی پنجره‌ها|دائمًا في المقدمة
Restore main window|بازگرداندن پنجرهٔ اصلی|استعادة النافذة الرئيسية
Restore|بازگرداندن|استعادة
Total download speed|سرعت کل دانلود|إجمالي سرعة التنزيل
Loading transfer summary…|در حال دریافت خلاصهٔ انتقال…|جارٍ تحميل ملخص النقل…
No active or paused transfer.|انتقال فعال یا متوقف‌شده‌ای نیست.|لا توجد عمليات نقل نشطة أو متوقفة مؤقتًا.
Size unknown|حجم نامشخص|الحجم غير معروف
Selected paused download|دانلود متوقف‌شدهٔ انتخابی|التنزيل المتوقف المحدد
Drag to move|برای جابه‌جایی بکشید|اسحب للتحريك
Current download progress|پیشرفت دانلود فعلی|تقدم التنزيل الحالي
Loading…|در حال بارگیری…|جارٍ التحميل…
Unnamed download|دانلود بدون نام|تنزيل بلا اسم
Showing one of {n}|نمایش یکی از {n}|عرض واحد من {n}
{n} active|{n} فعال|{n} نشط
Mini Mode did not switch.|حالت کوچک فعال نشد.|تعذر تبديل الوضع المصغر.
Could not restore the main window.|پنجرهٔ اصلی بازنگشت.|تعذرت استعادة النافذة الرئيسية.
Pin did not change.|وضعیت ثابت ماندن تغییر نکرد.|لم يتغير التثبيت.
Could not change window pin.|تغییر ثابت ماندن پنجره ممکن نشد.|تعذر تغيير تثبيت النافذة.
Pausing…|در حال توقف موقت…|جارٍ الإيقاف المؤقت…
Resuming…|در حال ادامه…|جارٍ الاستئناف…
Could not change this download.|تغییر این دانلود ممکن نشد.|تعذر تغيير هذا التنزيل.
Recognition|شناسایی|التعرّف
Installation|نصب|التثبيت
Extension|افزونه|الإضافة
Connection|اتصال|الاتصال
Refresh browser status|تازه‌سازی وضعیت مرورگر|تحديث حالة المتصفح
Recognized|شناخته‌شده|معروف
Detected|شناسایی‌شده|تم الكشف
Not detected|شناسایی نشد|لم يتم الكشف
Detection unavailable|شناسایی در دسترس نیست|الكشف غير متاح
Observed active|فعال مشاهده شد|لوحظ أنه نشط
Recently verified|اخیراً تأییدشده|تم التحقق مؤخرًا
Guided setup available|راه‌اندازی راهنمایی‌شده در دسترس|يتوفر إعداد موجه
Browser approval must be verified|تأیید مرورگر باید بررسی شود|يجب التحقق من موافقة المتصفح
Connector registered; unverified|اتصال‌دهنده ثبت شده؛ تأیید نشده|الموصل مسجل دون تحقق
Signed package unavailable|بستهٔ امضاشده در دسترس نیست|الحزمة الموقعة غير متاحة
Setup unavailable|راه‌اندازی در دسترس نیست|الإعداد غير متاح
Manual route|روش دستی|المسار اليدوي
Manual preparation|آماده‌سازی دستی|التحضير اليدوي
Optional media components|اجزای اختیاری رسانه|مكونات الوسائط الاختيارية
Media presets|تنظیمات آمادهٔ رسانه|إعدادات الوسائط المسبقة
New preset|تنظیم آمادهٔ جدید|إعداد مسبق جديد
Save preset|ذخیرهٔ تنظیم آماده|حفظ الإعداد المسبق
Use preset|استفاده از تنظیم آماده|استخدام الإعداد المسبق
Set default|تنظیم پیش‌فرض|تعيين افتراضي
Clear default|پاک کردن پیش‌فرض|مسح الافتراضي
Smart rules|قوانین هوشمند|القواعد الذكية
New rule|قانون جدید|قاعدة جديدة
Test rules|آزمایش قوانین|اختبار القواعد
Save rule|ذخیرهٔ قانون|حفظ القاعدة
Confirm add to queue|تأیید افزودن به صف|تأكيد الإضافة إلى قائمة الانتظار
Confirm download with rules|تأیید دانلود با قوانین|تأكيد التنزيل باستخدام القواعد
Bandwidth and traffic modes|پهنای باند و حالت‌های ترافیک|النطاق الترددي وأوضاع حركة البيانات
Background limits|محدودیت‌های پس‌زمینه|حدود الخلفية
Custom limits|محدودیت‌های سفارشی|حدود مخصصة
Download first|ابتدا این را دانلود کن|التنزيل أولًا
Quality preference|ترجیح کیفیت|تفضيل الجودة
Naming template (optional)|الگوی نام‌گذاری (اختیاری)|قالب التسمية (اختياري)
Per-file speed ceiling|سقف سرعت هر فایل|حد سرعة كل ملف
Add tags…|افزودن برچسب…|إضافة وسوم…
Use an installed open-source media extractor where supported; no credentials or automatic tool downloads.|در صورت پشتیبانی از ابزار استخراج متن‌باز نصب‌شده استفاده کنید؛ بدون دریافت اعتبارنامه یا دانلود خودکار ابزار.|استخدم أداة استخراج مفتوحة المصدر مثبتة حيثما أمكن؛ دون بيانات اعتماد أو تنزيل تلقائي للأدوات.
Only authorized, accessible streams can be downloaded. Protected content is not extracted. Spotify is metadata-only where available.|فقط جریان‌های مجاز و در دسترس دانلود می‌شوند. محتوای حفاظت‌شده استخراج نمی‌شود؛ Spotify در صورت امکان فقط فراداده ارائه می‌دهد.|يمكن تنزيل التدفقات المصرح بها والمتاحة فقط. لا يُستخرج المحتوى المحمي. يقتصر Spotify على البيانات الوصفية حيثما تتاح.
Collections organize existing downloads without moving or deleting files.|مجموعه‌ها دانلودها را بدون جابه‌جایی یا حذف فایل‌ها سازمان‌دهی می‌کنند.|تنظّم المجموعات التنزيلات الحالية دون نقل الملفات أو حذفها.
Operation failed|عملیات ناموفق بود|فشلت العملية
Available in the installed application.|در برنامهٔ نصب‌شده در دسترس است.|متاح في التطبيق المثبت.
Enter a valid HTTP(S) URL.|پیوند معتبر HTTP(S) وارد کنید.|أدخل رابط HTTP(S) صالحًا.
Open Add URL|باز کردن افزودن پیوند|فتح إضافة رابط
Media found. Choose an available format.|رسانه پیدا شد. قالب موجود را انتخاب کنید.|تم العثور على وسائط. اختر تنسيقًا متاحًا.
Metadata only. No permitted downloadable media is available.|فقط فراداده؛ رسانهٔ مجاز قابل دانلود موجود نیست.|بيانات وصفية فقط. لا توجد وسائط مسموح بتنزيلها.
Some actions are unavailable for this source.|برخی عملیات برای این منبع در دسترس نیست.|بعض الإجراءات غير متاحة لهذا المصدر.
Source temporarily unavailable.|منبع موقتاً در دسترس نیست.|المصدر غير متاح مؤقتًا.
This content requires authorized access.|این محتوا به دسترسی مجاز نیاز دارد.|يتطلب هذا المحتوى وصولًا مصرحًا به.
Unsupported source.|منبع پشتیبانی نمی‌شود.|المصدر غير مدعوم.
Inspection complete.|بررسی کامل شد.|اكتمل الفحص.
Collection review finished.|بازبینی مجموعه پایان یافت.|انتهت مراجعة المجموعة.
Media thumbnail|تصویر کوچک رسانه|صورة مصغرة للوسائط
Media link|پیوند رسانه|رابط الوسائط
Search collection|جست‌وجوی مجموعه|بحث في المجموعة
Select visible media items for review|انتخاب رسانه‌های قابل مشاهده برای بازبینی|تحديد الوسائط الظاهرة للمراجعة
Select visible items for review|انتخاب موارد قابل مشاهده برای بازبینی|تحديد العناصر الظاهرة للمراجعة
Review selected items|بازبینی موارد انتخابی|مراجعة العناصر المحددة
Media item|مورد رسانه‌ای|عنصر وسائط
Source unavailable|منبع در دسترس نیست|المصدر غير متاح
Skip this item|رد کردن این مورد|تجاوز هذا العنصر
Cancel collection review|لغو بازبینی مجموعه|إلغاء مراجعة المجموعة
Collection review canceled.|بازبینی مجموعه لغو شد.|ألغيت مراجعة المجموعة.
Select items for sequential format review. Each download requires its own confirmation; a shared preset can be applied.|موارد را برای بازبینی متوالی قالب انتخاب کنید. هر دانلود به تأیید جداگانه نیاز دارد؛ تنظیم آمادهٔ مشترک قابل اعمال است.|حدد العناصر لمراجعة التنسيقات بالتتابع. يتطلب كل تنزيل تأكيدًا مستقلًا؛ يمكن تطبيق إعداد مسبق مشترك.
Download was not added.|دانلود اضافه نشد.|لم يُضَف التنزيل.
Media download added.|دانلود رسانه اضافه شد.|تمت إضافة تنزيل الوسائط.
Media download added to your downloads.|دانلود رسانه به فهرست دانلودها اضافه شد.|أضيف تنزيل الوسائط إلى تنزيلاتك.
A download with this media identity or filename already exists. Choose a different quality, filename, or explicitly keep another copy.|دانلودی با همین شناسهٔ رسانه یا نام فایل موجود است؛ کیفیت یا نام متفاوتی انتخاب کنید یا نسخهٔ جداگانه را تأیید کنید.|يوجد تنزيل بهوية الوسائط أو اسم الملف نفسه. اختر جودة أو اسمًا مختلفًا أو أكد الاحتفاظ بنسخة أخرى.
Skip|رد کردن|تجاوز
Keep a separate copy|نگه‌داشتن نسخهٔ جداگانه|الاحتفاظ بنسخة منفصلة
Open existing download|باز کردن دانلود موجود|فتح التنزيل الموجود
Manual format|قالب دستی|تنسيق يدوي
Recommended compatible|سازگار پیشنهادی|متوافق موصى به
Compatible original|نسخهٔ اصلی سازگار|الأصلي المتوافق
Original stream|جریان اصلی|التدفق الأصلي
Best available|بهترین گزینهٔ موجود|أفضل المتاح
Filename is determined from the source.|نام فایل از منبع تعیین می‌شود.|يُحدد اسم الملف من المصدر.
Size unknown until download|حجم تا شروع دانلود نامشخص است|الحجم غير معروف حتى التنزيل
Advanced output|خروجی پیشرفته|إخراج متقدم
Priority|اولویت|الأولوية
Preset does not match an available stream.|تنظیم آماده با جریان‌های موجود سازگار نیست.|الإعداد المسبق لا يطابق تدفقًا متاحًا.
This selection includes media-page links. Keep your direct files selected and inspect each media link in Media separately.|انتخاب شامل پیوند صفحات رسانه است؛ فایل‌های مستقیم را انتخاب نگه دارید و هر پیوند رسانه را جداگانه در بخش رسانه بررسی کنید.|يتضمن التحديد روابط صفحات وسائط. أبقِ الملفات المباشرة محددة وافحص كل رابط وسائط منفردًا في الوسائط.
No collections yet. Create one to organize your downloads.|هنوز مجموعه‌ای نیست. برای سازمان‌دهی دانلودها یک مجموعه بسازید.|لا توجد مجموعات بعد. أنشئ واحدة لتنظيم التنزيلات.
Add selected downloads|افزودن دانلودهای انتخابی|إضافة التنزيلات المحددة
Select downloads in the library first.|ابتدا دانلودها را در کتابخانه انتخاب کنید.|حدد التنزيلات في المكتبة أولًا.
Selected downloads added to collection.|دانلودهای انتخابی به مجموعه اضافه شدند.|أضيفت التنزيلات المحددة إلى المجموعة.
Built-in view|نمای داخلی|عرض مدمج
Category|دسته‌بندی|الفئة
Applies to eligible waiting jobs and future attempts. Active downloads are not interrupted.|برای کارهای در انتظار واجد شرایط و تلاش‌های آتی اعمال می‌شود؛ دانلودهای فعال قطع نمی‌شوند.|يُطبّق على المهام المنتظرة المؤهلة والمحاولات المقبلة دون إيقاف التنزيلات النشطة.
Download priority saved.|اولویت دانلود ذخیره شد.|حُفظت أولوية التنزيل.
Start before the saved schedule|شروع پیش از زمان‌بندی ذخیره‌شده|البدء قبل الموعد المحفوظ
Apply per-file limit|اعمال محدودیت هر فایل|تطبيق حد كل ملف
Per-file limit saved for future transfer attempts.|محدودیت هر فایل برای تلاش‌های آتی ذخیره شد.|حُفظ حد كل ملف لمحاولات النقل المقبلة.
Tags are labels only. Files and queues stay unchanged.|برچسب‌ها صرفاً عنوان هستند؛ فایل‌ها و صف‌ها تغییر نمی‌کنند.|الوسوم مجرد تسميات. تبقى الملفات وقوائم الانتظار دون تغيير.
Add tags|افزودن برچسب|إضافة وسوم
Tags saved.|برچسب‌ها ذخیره شدند.|حُفظت الوسوم.
Download tags|برچسب‌های دانلود|وسوم التنزيل
Tags (comma separated)|برچسب‌ها (جداشده با ویرگول)|وسوم (مفصولة بفواصل)
Selected downloads stay in their original locations.|دانلودهای انتخابی در محل اصلی می‌مانند.|تبقى التنزيلات المحددة في مواقعها الأصلية.
Create a manual collection first.|ابتدا مجموعهٔ دستی بسازید.|أنشئ مجموعة يدوية أولًا.
Added to collection.|به مجموعه اضافه شد.|أضيف إلى المجموعة.
Collection|مجموعه|المجموعة
Name|نام|الاسم
Type|نوع|النوع
Traffic mode for future transfers|حالت ترافیک انتقال‌های آتی|وضع حركة البيانات لعمليات النقل المقبلة
Profiles apply to future transfers and never exceed your configured manual limits. Existing transfers are not interrupted.|پروفایل‌ها برای انتقال‌های آتی اعمال می‌شوند و از محدودیت‌های دستی فراتر نمی‌روند؛ انتقال‌های جاری قطع نمی‌شوند.|تُطبّق الملفات الشخصية على عمليات النقل المقبلة ولا تتجاوز حدودك اليدوية. لا تتوقف عمليات النقل الحالية.
Concurrent files|فایل‌های هم‌زمان|الملفات المتزامنة
Use 0 or at least 64 KiB/s.|صفر یا حداقل 64 KiB/s وارد کنید.|استخدم 0 أو 64 KiB/s على الأقل.
Use adaptive connections within cap|اتصال تطبیقی در محدودهٔ سقف|استخدام اتصالات تكيفية ضمن الحد
Each Apply saves only its own traffic settings, not general preferences.|هر دکمهٔ اعمال فقط تنظیمات ترافیک مربوط به خودش را ذخیره می‌کند، نه تنظیمات عمومی را.|يحفظ كل زر تطبيق إعدادات حركة البيانات الخاصة به فقط، لا التفضيلات العامة.
Apply traffic limits|اعمال محدودیت‌های ترافیک|تطبيق حدود حركة البيانات
Traffic limits saved.|محدودیت‌های ترافیک ذخیره شدند.|حُفظت حدود حركة البيانات.
Traffic mode applies to future transfers. Active transfers are unchanged.|حالت ترافیک برای انتقال‌های آتی است؛ انتقال‌های فعال تغییر نمی‌کنند.|ينطبق وضع حركة البيانات على عمليات النقل المقبلة دون تغيير الحالية.
Open Media|باز کردن رسانه|فتح الوسائط
Open Collections|باز کردن مجموعه‌ها|فتح المجموعات
Library|کتابخانه|المكتبة
Create collection|ساخت مجموعه|إنشاء مجموعة
Open link|باز کردن پیوند|فتح الرابط
Ordinary downloads never require these components. Optional tools use the verified publisher source or a trusted local executable.|دانلودهای معمولی به این اجزا نیاز ندارند. ابزارهای اختیاری از منبع تأییدشدهٔ ناشر یا فایل اجرایی محلی معتبر استفاده می‌کنند.|لا تحتاج التنزيلات العادية إلى هذه المكونات. تستخدم الأدوات الاختيارية مصدر الناشر المتحقق منه أو ملفًا تنفيذيًا محليًا موثوقًا.
Component installation progress|پیشرفت نصب جزء|تقدم تثبيت المكون
Remove component|حذف جزء|إزالة المكون
Managed component removed.|جزء مدیریت‌شده حذف شد.|تمت إزالة المكون المدار.
Review install|بازبینی نصب|مراجعة التثبيت
Check for component updates|بررسی به‌روزرسانی اجزا|التحقق من تحديثات المكون
Install optional yt-dlp?|yt-dlp اختیاری نصب شود؟|هل تريد تثبيت yt-dlp الاختياري؟
Install component|نصب جزء|تثبيت المكون
Downloading optional component…|در حال دانلود جزء اختیاری…|جارٍ تنزيل المكون الاختياري…
Managed component verified and installed.|جزء مدیریت‌شده تأیید و نصب شد.|تم التحقق من المكون المدار وتثبيته.
Cancel component installation|لغو نصب جزء|إلغاء تثبيت المكون
Choose a preferred format, not a guarantee of availability. The resolved stream must support the requested option.|قالب ترجیحی را انتخاب کنید؛ دسترسی تضمین نمی‌شود. جریان شناسایی‌شده باید از گزینهٔ درخواستی پشتیبانی کند.|اختر تنسيقًا مفضلًا دون ضمان توفره. يجب أن يدعم التدفق المكتشف الخيار المطلوب.
Preset selected; unavailable choices must be reviewed.|تنظیم آماده انتخاب شد؛ گزینه‌های ناموجود باید بررسی شوند.|تم تحديد الإعداد المسبق؛ يجب مراجعة الخيارات غير المتاحة.
No saved presets yet.|هنوز تنظیم آماده‌ای ذخیره نشده است.|لا توجد إعدادات مسبقة محفوظة بعد.
Recommended|پیشنهادی|موصى به
Compatible|سازگار|متوافق
MP4 (when available)|MP4 (در صورت دسترسی)|MP4 (عند توفره)
WebM (when available)|WebM (در صورت دسترسی)|WebM (عند توفره)
MKV (when available)|MKV (در صورت دسترسی)|MKV (عند توفره)
MP3 (only if supported)|MP3 (فقط در صورت پشتیبانی)|MP3 (عند دعمه فقط)
No resolution preference|بدون ترجیح وضوح|بلا تفضيل للدقة
Up to {n}p|تا {n}p|حتى {n}p
Preferred maximum resolution|حداکثر وضوح ترجیحی|الدقة القصوى المفضلة
Edit preset|ویرایش تنظیم آماده|تعديل الإعداد المسبق
Format preference|ترجیح قالب|تفضيل التنسيق
Output container|قالب خروجی|حاوية الإخراج
Naming template|الگوی نام‌گذاری|قالب التسمية
Destination (optional)|مقصد (اختیاری)|الوجهة (اختيارية)
Delete preset?|تنظیم آماده حذف شود؟|حذف الإعداد المسبق؟
This removes the preference only.|فقط تنظیم ترجیحی حذف می‌شود.|يزيل هذا التفضيل فقط.
Delete preset|حذف تنظیم آماده|حذف الإعداد المسبق
This feature is unavailable in this build.|این قابلیت در این نسخه موجود نیست.|هذه الميزة غير متاحة في هذا الإصدار.
Rules run in order. The first matching rule for each setting wins; explicit user choices take precedence. Existing files are unchanged.|قوانین به ترتیب اجرا می‌شوند. اولین قانون منطبق برای هر تنظیم اعمال می‌شود؛ انتخاب صریح کاربر مقدم است. فایل‌های موجود تغییر نمی‌کنند.|تُنفذ القواعد بالترتيب. تُطبّق أول قاعدة مطابقة لكل إعداد وتكون اختيارات المستخدم الصريحة لها الأولوية. لا تتغير الملفات الحالية.
No rules configured.|قانونی تنظیم نشده است.|لا توجد قواعد مكوّنة.
Enabled|فعال|ممكّن
Disabled|غیرفعال|معطّل
Edit rule|ویرایش قانون|تعديل القاعدة
No change|بدون تغییر|بلا تغيير
File extensions (comma separated)|پسوند فایل‌ها (جداشده با ویرگول)|امتدادات الملفات (مفصولة بفواصل)
Domains|دامنه‌ها|النطاقات
Filename contains|نام فایل شامل|اسم الملف يحتوي على
Media types|انواع رسانه|أنواع الوسائط
Minimum size (bytes)|حداقل حجم (بایت)|الحجم الأدنى (بايت)
Maximum size (bytes)|حداکثر حجم (بایت)|الحجم الأقصى (بايت)
Sources|منابع|المصادر
Statuses|وضعیت‌ها|الحالات
Metadata contains|فراداده شامل|البيانات الوصفية تحتوي على
Destination|مقصد|الوجهة
Tags|برچسب‌ها|الوسوم
Media preset|تنظیم آمادهٔ رسانه|إعداد وسائط مسبق
Match all specified conditions|تطبیق همهٔ شرایط تعیین‌شده|مطابقة جميع الشروط المحددة
Apply matching actions|اعمال عملیات منطبق|تطبيق الإجراءات المطابقة
Delete rule?|قانون حذف شود؟|حذف القاعدة؟
This removes the automation only, not downloads or files.|فقط خودکارسازی حذف می‌شود، نه دانلودها یا فایل‌ها.|يزيل هذا الأتمتة فقط، وليس التنزيلات أو الملفات.
Delete rule|حذف قانون|حذف القاعدة
Test smart rules|آزمایش قوانین هوشمند|اختبار القواعد الذكية
Preview|پیش‌نمایش|معاينة
No matching rules|قانون منطبقی نیست|لا قواعد مطابقة
Filename|نام فایل|اسم الملف
Size (bytes, if known)|حجم (بایت، در صورت مشخص بودن)|الحجم (بايت، إن كان معروفًا)
Explicit destination (optional)|مقصد صریح (اختیاری)|الوجهة الصريحة (اختيارية)
Source|منبع|المصدر
Metadata|فراداده|البيانات الوصفية
Customize toolbar…|سفارشی‌سازی نوار ابزار…|تخصيص شريط الأدوات…
Customize Original toolbar|سفارشی‌سازی نوار ابزار اصلی|تخصيص شريط أدوات التصميم الأصلي
Add URL remains visible. Hidden transfer commands are still available in the Downloads menu and file context menu.|افزودن پیوند قابل مشاهده می‌ماند. فرمان‌های انتقال پنهان در منوی دانلودها و منوی زمینهٔ فایل موجودند.|تبقى إضافة رابط ظاهرة. تظل أوامر النقل المخفية متاحة في قائمة التنزيلات وقائمة سياق الملف.
Pause and resume controls|کنترل‌های توقف و ادامه|عناصر الإيقاف والاستئناف
Current speed in toolbar|سرعت فعلی در نوار ابزار|السرعة الحالية في شريط الأدوات
Reset|بازنشانی|إعادة ضبط
Progress|پیشرفت|التقدم
Speed|سرعت|السرعة
Date completed|تاریخ تکمیل|تاريخ الاكتمال
Some columns fit only in a wider window.|برخی ستون‌ها فقط در پنجرهٔ عریض‌تر جا می‌شوند.|لا تتسع بعض الأعمدة إلا في نافذة أوسع.
Customize table columns|سفارشی‌سازی ستون‌های جدول|تخصيص أعمدة الجدول
Completion dates appear only when recorded by the download engine.|تاریخ تکمیل فقط در صورت ثبت توسط موتور دانلود نمایش داده می‌شود.|تظهر تواريخ الاكتمال فقط عندما يسجلها محرك التنزيل.
Columns|ستون‌ها|الأعمدة
Reset defaults|بازنشانی پیش‌فرض‌ها|إعادة الإعدادات الافتراضية
Done|تمام|تم
Refresh browser detection and connection status|تازه‌سازی شناسایی و اتصال مرورگر|تحديث اكتشاف المتصفح وحالة الاتصال
Browser integration stages|مراحل اتصال مرورگر|مراحل تكامل المتصفح
Unknown|نامشخص|غير معروف
Not verified|تأیید نشده|لم يتم التحقق
Check failed|بررسی ناموفق|فشل التحقق
Repair required|نیازمند تعمیر|يلزم الإصلاح
Automatic detection is unavailable on this platform. Choose the manual setup route.|شناسایی خودکار در این پلتفرم موجود نیست. روش راه‌اندازی دستی را انتخاب کنید.|الاكتشاف التلقائي غير متاح على هذه المنصة. اختر مسار الإعداد اليدوي.
Installation not detected. Install this browser before setting up its extension.|نصب شناسایی نشد؛ پیش از راه‌اندازی افزونه مرورگر را نصب کنید.|لم يُكتشف التثبيت. ثبّت المتصفح قبل إعداد إضافته.
Could not verify the browser connection. Check connection again.|اتصال مرورگر تأیید نشد؛ دوباره بررسی کنید.|تعذر التحقق من اتصال المتصفح. افحص الاتصال مجددًا.
Extension files are ready. Browser approval is still required.|فایل‌های افزونه آماده‌اند؛ تأیید مرورگر همچنان لازم است.|ملفات الإضافة جاهزة. لا تزال موافقة المتصفح مطلوبة.
Automatic detection is unavailable here. Choose the manual route.|شناسایی خودکار در اینجا موجود نیست؛ روش دستی را انتخاب کنید.|الاكتشاف التلقائي غير متاح هنا. اختر المسار اليدوي.
Installation not detected in a recognized location.|نصب در محل شناخته‌شده‌ای یافت نشد.|لم يُكتشف التثبيت في موقع معروف.
No current connection status returned|وضعیت اتصال فعلی دریافت نشد|لم تُرجع حالة الاتصال الحالية
Copying folder path…|در حال کپی مسیر پوشه…|جارٍ نسخ مسار المجلد…
Select and copy the folder path manually.|مسیر پوشه را دستی انتخاب و کپی کنید.|حدد مسار المجلد وانسخه يدويًا.
Opening folder…|در حال باز کردن پوشه…|جارٍ فتح المجلد…
Prepared folder opened.|پوشهٔ آماده‌شده باز شد.|فُتح المجلد المعد.
Copying Extensions address…|در حال کپی نشانی افزونه‌ها…|جارٍ نسخ عنوان الإضافات…
A signed Firefox extension is not available.|افزونهٔ امضاشدهٔ Firefox در دسترس نیست.|إضافة Firefox موقعة غير متاحة.
Open the portable browser manually to continue.|برای ادامه مرورگر قابل حمل را دستی باز کنید.|افتح المتصفح المحمول يدويًا للمتابعة.
Reviewing the exact browser artifact…|در حال بررسی فایل دقیق مرورگر…|جارٍ مراجعة ملف المتصفح المحدد…
Review cancelled. Your browser download was not changed.|بازبینی لغو شد؛ دانلود مرورگر تغییر نکرد.|أُلغيت المراجعة. لم يتغير تنزيل المتصفح.
Desktop review approved. Copy the response into the same browser profile.|بازبینی برنامه تأیید شد؛ پاسخ را در همان پروفایل مرورگر کپی کنید.|تمت الموافقة على مراجعة سطح المكتب. انسخ الاستجابة إلى ملف المتصفح الشخصي نفسه.
Checking one protected metadata response…|در حال بررسی یک پاسخ فرادادهٔ حفاظت‌شده…|جارٍ فحص استجابة بيانات وصفية محمية واحدة…
Prepared. Browser still owns the download.|آماده شد. مرورگر همچنان مالک دانلود است.|تم التحضير. لا يزال المتصفح مسؤولًا عن التنزيل.
Copying desktop review response…|در حال کپی پاسخ بازبینی برنامه…|جارٍ نسخ استجابة مراجعة سطح المكتب…
Review response copied. Paste it into the browser review tab.|پاسخ بازبینی کپی شد؛ در زبانهٔ بررسی مرورگر جای‌گذاری کنید.|نُسخت استجابة المراجعة. الصقها في تبويب مراجعة المتصفح.
Copy the selected review response manually.|پاسخ انتخابی بازبینی را دستی کپی کنید.|انسخ استجابة المراجعة المحددة يدويًا.
Review this download once in You Want Download. Cancel leaves it unstarted.|این دانلود را یک بار در You Want Download بازبینی کنید. لغو آن را شروع نمی‌کند.|راجع هذا التنزيل مرة واحدة في You Want Download. الإلغاء يتركه دون بدء.
Use browser download manager|استفاده از مدیر دانلود مرورگر|استخدام مدير تنزيل المتصفح
Ask before downloading|پرسش پیش از دانلود|السؤال قبل التنزيل
Download automatically|دانلود خودکار|التنزيل تلقائيًا
Browser fallback unavailable.|روش جایگزین مرورگر در دسترس نیست.|الرجوع إلى المتصفح غير متاح.
Browser fallback authorized.|روش جایگزین مرورگر تأیید شد.|تم السماح بالرجوع إلى المتصفح.
You Want Download already accepted this download.|You Want Download قبلاً این دانلود را پذیرفته است.|قبل You Want Download هذا التنزيل بالفعل.
Rules will be previewed before adding a single download.|پیش از افزودن یک دانلود، قوانین پیش‌نمایش داده می‌شوند.|ستُعرض معاينة القواعد قبل إضافة تنزيل منفرد.
Matching rules will be reviewed before a single download is added. Batch downloads use the ordinary workflow.|قوانین منطبق پیش از افزودن یک دانلود بازبینی می‌شوند؛ دانلود دسته‌ای مسیر معمول دارد.|تُراجع القواعد المطابقة قبل إضافة تنزيل منفرد. تستخدم التنزيلات المجمعة المسار العادي.
Download request|درخواست دانلود|طلب تنزيل
Review request|بازبینی درخواست|مراجعة الطلب
Dismiss|بستن|تجاهل
This text is not an addable HTTP(S) link.|این متن پیوند HTTP(S) قابل افزودن نیست.|هذا النص ليس رابط HTTP(S) قابلًا للإضافة.
This link appears earlier in this batch.|این پیوند قبلاً در دسته آمده است.|ظهر هذا الرابط سابقًا في الدفعة.
The HEAD request succeeded. The file download has not been tested.|درخواست HEAD موفق شد؛ دانلود فایل آزمایش نشده است.|نجح طلب HEAD. لم يُختبر تنزيل الملف.
The server rejected the HEAD request.|سرور درخواست HEAD را رد کرد.|رفض الخادم طلب HEAD.
An availability check could not confirm this link.|بررسی دسترسی نتوانست این پیوند را تأیید کند.|تعذر تأكيد هذا الرابط بفحص التوفر.
Select all visible|انتخاب همهٔ موارد قابل مشاهده|تحديد كل العناصر الظاهرة
Download link|پیوند دانلود|رابط التنزيل
Open the installed app to use this action.|برای این عملیات برنامهٔ نصب‌شده را باز کنید.|افتح التطبيق المثبت لاستخدام هذا الإجراء.
Pasted text exceeds 1 MiB. Split it into smaller batches.|متن جای‌گذاری‌شده بیش از 1 MiB است؛ آن را به دسته‌های کوچک‌تر تقسیم کنید.|النص الملصق يتجاوز 1 MiB. قسّمه إلى دفعات أصغر.
Reading links…|در حال خواندن پیوندها…|جارٍ قراءة الروابط…
No links found. Paste an HTTP(S) URL to get started.|پیوندی پیدا نشد؛ برای شروع پیوند HTTP(S) وارد کنید.|لم يتم العثور على روابط. الصق رابط HTTP(S) للبدء.
The availability check did not return results.|بررسی دسترسی نتیجه‌ای نداد.|لم يُرجع فحص التوفر نتائج.
The check did not return a result for this link.|بررسی برای این پیوند نتیجه‌ای نداد.|لم يُرجع الفحص نتيجة لهذا الرابط.
Close browser download review|بستن بازبینی دانلود مرورگر|إغلاق مراجعة تنزيل المتصفح
Clipboard text exceeds 1 MiB. Split it into smaller batches.|متن حافظهٔ موقت بیش از 1 MiB است؛ آن را به دسته‌های کوچک‌تر تقسیم کنید.|يتجاوز نص الحافظة 1 MiB. قسّمه إلى دفعات أصغر.
Duplicate link|پیوند تکراری|رابط مكرر
Different folder for this operation only.|پوشهٔ متفاوت فقط برای این عملیات.|مجلد مختلف لهذه العملية فقط.
Installers use their saved folder.|فایل‌های نصب از پوشهٔ ذخیره‌شده استفاده می‌کنند.|تستخدم ملفات التثبيت مجلدها المحفوظ.
Using saved download folder.|در حال استفاده از پوشهٔ دانلود ذخیره‌شده.|استخدام مجلد التنزيل المحفوظ.
That local time does not exist. Choose a time after the clock change.|این زمان محلی وجود ندارد؛ زمانی بعد از تغییر ساعت انتخاب کنید.|ذلك الوقت المحلي غير موجود. اختر وقتًا بعد تغيير الساعة.
Waiting for confirmation…|در انتظار تأیید…|في انتظار التأكيد…
Browser capture acceptance is not available in this build.|پذیرش دانلود مرورگر در این نسخه موجود نیست.|قبول التقاط المتصفح غير متاح في هذا الإصدار.
Browser capture was not accepted.|دانلود مرورگر پذیرفته نشد.|لم يُقبل التقاط المتصفح.
Browser download accepted by You Want Download.|دانلود مرورگر توسط You Want Download پذیرفته شد.|قبل You Want Download تنزيل المتصفح.
Smart rule did not return a download ID.|قانون هوشمند شناسهٔ دانلودی برنگرداند.|لم تُرجع القاعدة الذكية معرّف تنزيل.
Download added with confirmed smart rules.|دانلود با قوانین هوشمند تأییدشده اضافه شد.|أضيف التنزيل بالقواعد الذكية المؤكدة.
Create a queue in Queues first.|ابتدا در بخش صف‌ها یک صف بسازید.|أنشئ قائمة انتظار في القوائم أولًا.
No downloads were added to the queue.|دانلودی به صف اضافه نشد.|لم تُضف تنزيلات إلى قائمة الانتظار.
No downloads were added.|دانلودی اضافه نشد.|لم تُضف تنزيلات.
Download scheduled.|دانلود زمان‌بندی شد.|تمت جدولة التنزيل.
Download request failed.|درخواست دانلود ناموفق بود.|فشل طلب التنزيل.
A download already exists.|دانلود از قبل موجود است.|يوجد تنزيل بالفعل.

Table columns|ستون‌های جدول|أعمدة الجدول
Choose optional columns, widths and order. Name and actions always stay available. Changes are saved automatically.|ستون‌های اختیاری، عرض و ترتیب را انتخاب کنید. نام و عملیات همیشه در دسترس‌اند. تغییرات خودکار ذخیره می‌شوند.|اختر الأعمدة الاختيارية وعرضها وترتيبها. يظل الاسم والإجراءات متاحين دائمًا. تُحفظ التغييرات تلقائيًا.
Column|ستون|العمود
Width (px)|عرض (پیکسل)|العرض (بكسل)
Order|ترتیب|الترتيب
{column} width|عرض ستون {column}|عرض عمود {column}
Resize {column} column|تغییر عرض ستون {column}|تغيير عرض عمود {column}
Move {column} earlier|انتقال ستون {column} به قبل|نقل عمود {column} للأمام
Move {column} later|انتقال ستون {column} به بعد|نقل عمود {column} للخلف
Sort by {column}|مرتب‌سازی بر اساس {column}|فرز حسب {column}
Date added|تاریخ افزودن|تاريخ الإضافة
Downloaded|دانلودشده|تم تنزيله
Time left|زمان باقی‌مانده|الوقت المتبقي
Size|حجم|الحجم
Status|وضعیت|الحالة
Actions|عملیات|الإجراءات
Queue|صف|قائمة الانتظار
Tag|برچسب|وسم
KiB/s (0 = inherit configured ceiling)|KiB/s (صفر = سقف تنظیم‌شده)|KiB/s (0 = وراثة الحد المُعد)
Per-file ceiling (KiB/s; 0 = unlimited)|سقف هر فایل (KiB/s؛ صفر = نامحدود)|حد كل ملف (KiB/s؛ 0 = بلا حد)
Connections per file|اتصال‌ها برای هر فایل|الاتصالات لكل ملف
Media jobs|کارهای رسانه‌ای|مهام الوسائط
No media processing jobs.|کار پردازش رسانه‌ای وجود ندارد.|لا توجد مهام لمعالجة الوسائط.
Source transfer progress|پیشرفت انتقال منبع|تقدم نقل المصدر
Processing media|در حال پردازش رسانه|معالجة الوسائط
Processing verified source data…|در حال پردازش دادهٔ منبع تأییدشده…|جارٍ معالجة بيانات المصدر المتحقق منها…
Cancel job|لغو کار|إلغاء المهمة
Retry job|تلاش مجدد کار|إعادة محاولة المهمة
Open output|باز کردن خروجی|فتح المخرجات
Refresh jobs|تازه‌سازی کارها|تحديث المهام
Media processing tools|ابزارهای پردازش رسانه|أدوات معالجة الوسائط
Choose trusted local FFmpeg and ffprobe executables. They are used only for explicitly selected media processing.|فایل‌های اجرایی معتبر محلی FFmpeg و ffprobe را انتخاب کنید؛ فقط برای پردازش رسانهٔ صریحاً انتخاب‌شده به کار می‌روند.|اختر ملفات FFmpeg وffprobe التنفيذية المحلية الموثوقة. لا تستخدم إلا لمعالجة الوسائط المحددة صراحة.
Choose ffmpeg|انتخاب ffmpeg|اختيار ffmpeg
Choose ffprobe|انتخاب ffprobe|اختيار ffprobe
Process downloaded media|پردازش رسانهٔ دانلودشده|معالجة الوسائط المنزلة
Processing output|خروجی پردازش|مخرجات المعالجة
Download and process|دانلود و پردازش|التنزيل والمعالجة
Media job was not created.|کار رسانه‌ای ساخته نشد.|لم تُنشأ مهمة الوسائط.
Media job added. Output is completed only after real processing and verification.|کار رسانه‌ای اضافه شد؛ خروجی فقط پس از پردازش واقعی و تأیید کامل می‌شود.|أضيفت مهمة الوسائط. يكتمل الإخراج فقط بعد المعالجة الفعلية والتحقق.
preparing|در حال آماده‌سازی|جارٍ التحضير
waiting|در انتظار|في الانتظار
downloading|در حال دانلود|جارٍ التنزيل
processing|در حال پردازش|جارٍ المعالجة
committing|در حال ثبت خروجی|جارٍ تثبيت المخرجات
cancelling|در حال لغو|جارٍ الإلغاء
cancelled|لغوشده|ملغى
paused|متوقف‌شده|متوقف مؤقتًا
failed|ناموفق|فشل
completed|کامل‌شده|مكتمل
Collection: {name}|مجموعه: {name}|المجموعة: {name}
Delete {name}?|{name} حذف شود؟|حذف {name}؟
Enable {name}|فعال‌سازی {name}|تمكين {name}
Select {name}|انتخاب {name}|تحديد {name}
Selected extractor: {path}|ابزار استخراج انتخابی: {path}|أداة الاستخراج المحددة: {path}
Estimated size: {size}|حجم تخمینی: {size}|الحجم التقديري: {size}
Reported size: {size}|حجم گزارش‌شده: {size}|الحجم المبلغ عنه: {size}
Traffic: {mode}|ترافیک: {mode}|حركة البيانات: {mode}
{n} visible · {m} selected|{n} قابل مشاهده · {m} انتخاب‌شده|{n} ظاهر · {m} محدد
{n} hidden|{n} پنهان|{n} مخفي
{n} total|{n} مجموع|{n} إجمالي
(partial enumeration)|(فهرست ناقص)|(تعداد جزئي)
Total size unknown; availability checked per item.|حجم کل نامشخص است؛ دسترسی هر مورد جداگانه بررسی می‌شود.|الحجم الإجمالي غير معروف؛ يُفحص توفر كل عنصر منفردًا.
{n} items remain to review, including this item.|{n} مورد برای بازبینی باقی مانده، شامل این مورد.|تبقى {n} عناصر للمراجعة، بما فيها هذا العنصر.

Import download|وارد کردن دانلود|استيراد تنزيل
Advanced download options|تنظیمات پیشرفتهٔ دانلود|خيارات التنزيل المتقدمة
Choose destination, queue and priority, then confirm the download.|مسیر، صف و اولویت را انتخاب و دانلود را تأیید کنید.|اختر الوجهة وقائمة الانتظار والأولوية ثم أكد التنزيل.
Confirm destination, queue and priority. Cancel leaves this download unstarted.|مسیر، صف و اولویت را تأیید کنید. لغو کردن، دانلود را شروع نمی‌کند.|أكد الوجهة وقائمة الانتظار والأولوية. الإلغاء يترك التنزيل دون بدء.
Use the saved download folders unless you choose another folder.|از پوشه‌های ذخیره‌شده استفاده می‌شود، مگر اینکه پوشهٔ دیگری انتخاب کنید.|استخدم مجلدات التنزيل المحفوظة ما لم تختر مجلدًا آخر.
Use the source filename|استفاده از نام فایل منبع|استخدام اسم ملف المصدر
Expected SHA-256|SHA-256 مورد انتظار|SHA-256 المتوقع
Per-file ceiling (KiB/s)|سقف هر فایل (KiB/s)|حد كل ملف (KiB/s)
Retry pending|در انتظار تلاش مجدد|في انتظار إعادة المحاولة

Reported size from the anonymous download check.|حجم گزارش‌شده از بررسی ناشناس دانلود.|الحجم المبلغ عنه من فحص التنزيل المجهول.
Not checked|بررسی نشده|لم يتم الفحص
Prepared; not verified|آماده شده؛ تأیید نشده|معد دون تحقق
File name|نام فایل|اسم الملف
`;
 function put(rows,langs){for(const line of rows.trim().split('\n')){if(!line.trim())continue;const [key,...values]=line.split('|');if(values.length!==langs.length)throw Error('Next locale row: '+key);langs.forEach((l,i)=>maps[l].set(key,values[i]));}}
 put(primary,['fa','ar']);
 put(`
No end time|بدون زمان پایان|بلا وقت انتهاء|Sin hora de fin|Bitiş saati yok|Sans heure de fin|Keine Endzeit|終了時刻なし|종료 시간 없음|无结束时间
Start at|شروع در|البدء عند|Iniciar a las|Başlangıç|Démarrer à|Start um|開始時刻|시작 시간|开始时间
Stop at|توقف در|التوقف عند|Detener a las|Bitiş|Arrêter à|Stopp um|停止時刻|중지 시간|停止时间
Stop|توقف|إيقاف|Detener|Durdur|Arrêter|Stopp|停止|중지|停止
Stop time|زمان توقف|وقت التوقف|Hora de parada|Durdurma saati|Heure d’arrêt|Stoppzeit|停止時刻|중지 시간|停止时间
Back|بازگشت|رجوع|Volver|Geri|Retour|Zurück|戻る|뒤로|返回
Every day|هر روز|كل يوم|Todos los días|Her gün|Tous les jours|Jeden Tag|毎日|매일|每天
All formats|همهٔ قالب‌ها|كل التنسيقات|Todos los formatos|Tüm biçimler|Tous les formats|Alle Formate|すべての形式|모든 형식|所有格式
Show fewer|نمایش کمتر|عرض أقل|Mostrar menos|Daha az göster|Afficher moins|Weniger anzeigen|表示を減らす|간략히 보기|收起
Direct|مستقیم|مباشر|Directo|Doğrudan|Direct|Direkt|直接|직접|直接
`,locales);
 const essential=`
Media|Multimedia|Medya|Médias|Medien|メディア|미디어|媒体
Collections|Colecciones|Koleksiyonlar|Collections|Sammlungen|コレクション|컬렉션|收藏集
Waiting|En espera|Bekliyor|En attente|Wartend|待機中|대기 중|等待中
Media URL|URL multimedia|Medya bağlantısı|URL du média|Medien-URL|メディアURL|미디어 URL|媒体链接
Inspect link|Examinar enlace|Bağlantıyı incele|Analyser le lien|Link prüfen|リンクを調べる|링크 검사|检查链接
Identifying link…|Identificando enlace…|Bağlantı tanımlanıyor…|Identification du lien…|Link wird erkannt…|リンクを識別中…|링크 식별 중…|正在识别链接…
Retrieving media information…|Obteniendo información…|Medya bilgisi alınıyor…|Récupération des informations…|Mediendaten werden abgerufen…|メディア情報を取得中…|미디어 정보 가져오는 중…|正在获取媒体信息…
Source compatibility|Compatibilidad de fuentes|Kaynak uyumluluğu|Compatibilité des sources|Quellenkompatibilität|ソースの互換性|소스 호환성|来源兼容性
Media source setup|Configurar fuente|Medya kaynağı ayarı|Configuration de la source|Medienquelle einrichten|メディアソース設定|미디어 소스 설정|媒体来源设置
Choose installed extractor|Elegir extractor instalado|Yüklü çıkarıcıyı seç|Choisir l’extracteur installé|Installierten Extraktor wählen|インストール済み抽出ツールを選択|설치된 추출기 선택|选择已安装的提取工具
Video + Audio|Vídeo + Audio|Video + Ses|Vidéo + Audio|Video + Audio|映像＋音声|영상 + 음성|视频＋音频
Audio only|Solo audio|Yalnızca ses|Audio seulement|Nur Audio|音声のみ|음성만|仅音频
Video only|Solo vídeo|Yalnızca video|Vidéo seulement|Nur Video|映像のみ|영상만|仅视频
Media type|Tipo de medio|Medya türü|Type de média|Medientyp|メディアの種類|미디어 유형|媒体类型
Quality and format|Calidad y formato|Kalite ve biçim|Qualité et format|Qualität und Format|品質と形式|품질 및 형식|质量和格式
Download media|Descargar medio|Medyayı indir|Télécharger le média|Medium herunterladen|メディアをダウンロード|미디어 다운로드|下载媒体
Open original source|Abrir fuente original|Asıl kaynağı aç|Ouvrir la source originale|Originalquelle öffnen|元のソースを開く|원본 소스 열기|打开原始来源
Open in Spotify|Abrir en Spotify|Spotify’da aç|Ouvrir dans Spotify|In Spotify öffnen|Spotifyで開く|Spotify에서 열기|在 Spotify 中打开
Inspect collection instead|Examinar colección|Koleksiyonu incele|Analyser la collection|Sammlung prüfen|コレクションを調べる|컬렉션 검사|检查收藏集
Inspect item|Examinar elemento|Öğeyi incele|Analyser l’élément|Eintrag prüfen|項目を調べる|항목 검사|检查项目
New collection|Nueva colección|Yeni koleksiyon|Nouvelle collection|Neue Sammlung|新しいコレクション|새 컬렉션|新建收藏集
Edit collection|Editar colección|Koleksiyonu düzenle|Modifier la collection|Sammlung bearbeiten|コレクションを編集|컬렉션 편집|编辑收藏集
Manual collection|Colección manual|Elle koleksiyon|Collection manuelle|Manuelle Sammlung|手動コレクション|수동 컬렉션|手动收藏集
Smart collection|Colección inteligente|Akıllı koleksiyon|Collection intelligente|Intelligente Sammlung|スマートコレクション|스마트 컬렉션|智能收藏集
View downloads|Ver descargas|İndirmeleri görüntüle|Voir les téléchargements|Downloads anzeigen|ダウンロードを表示|다운로드 보기|查看下载
Save collection|Guardar colección|Koleksiyonu kaydet|Enregistrer la collection|Sammlung speichern|コレクションを保存|컬렉션 저장|保存收藏集
Delete collection|Eliminar colección|Koleksiyonu sil|Supprimer la collection|Sammlung löschen|コレクションを削除|컬렉션 삭제|删除收藏集
Add to collection…|Añadir a colección…|Koleksiyona ekle…|Ajouter à la collection…|Zur Sammlung hinzufügen…|コレクションに追加…|컬렉션에 추가…|添加到收藏集…
Remove from collection|Quitar de colección|Koleksiyondan çıkar|Retirer de la collection|Aus Sammlung entfernen|コレクションから削除|컬렉션에서 제거|从收藏集中移除
Show all downloads|Mostrar todas las descargas|Tüm indirmeleri göster|Afficher tous les téléchargements|Alle Downloads anzeigen|すべてのダウンロードを表示|모든 다운로드 보기|显示所有下载
Traffic mode|Modo de tráfico|Trafik modu|Mode de trafic|Verkehrsmodus|通信モード|트래픽 모드|流量模式
Balanced|Equilibrado|Dengeli|Équilibré|Ausgewogen|バランス|균형|均衡
Maximum|Máximo|En yüksek|Maximum|Maximum|最大|최대|最大
Background|Segundo plano|Arka plan|Arrière-plan|Hintergrund|バックグラウンド|백그라운드|后台
Custom|Personalizado|Özel|Personnalisé|Benutzerdefiniert|カスタム|사용자 지정|自定义
Download priority|Prioridad de descarga|İndirme önceliği|Priorité de téléchargement|Download-Priorität|ダウンロード優先度|다운로드 우선순위|下载优先级
Set priority…|Definir prioridad…|Önceliği ayarla…|Définir la priorité…|Priorität festlegen…|優先度を設定…|우선순위 설정…|设置优先级…
High|Alta|Yüksek|Haute|Hoch|高|높음|高
Normal|Normal|Normal|Normale|Normal|標準|보통|普通
Low|Baja|Düşük|Basse|Niedrig|低|낮음|低
Apply priority|Aplicar prioridad|Önceliği uygula|Appliquer la priorité|Priorität anwenden|優先度を適用|우선순위 적용|应用优先级
Search commands or paste link|Buscar comandos o pegar enlace|Komut ara veya bağlantı yapıştır|Rechercher une commande ou coller un lien|Befehle suchen oder Link einfügen|コマンドを検索またはリンクを貼り付け|명령 검색 또는 링크 붙여넣기|搜索命令或粘贴链接
Mini Mode|Modo mini|Mini mod|Mode mini|Mini-Modus|ミニモード|미니 모드|迷你模式
Always on top|Siempre visible|Her zaman üstte|Toujours au premier plan|Immer im Vordergrund|常に手前に表示|항상 위|始终置顶
Restore main window|Restaurar ventana principal|Ana pencereyi geri yükle|Restaurer la fenêtre principale|Hauptfenster wiederherstellen|メインウィンドウに戻る|기본 창 복원|恢复主窗口
Total download speed|Velocidad total|Toplam indirme hızı|Vitesse totale|Gesamte Downloadrate|合計ダウンロード速度|전체 다운로드 속도|总下载速度
No active or paused transfer.|No hay transferencias activas o pausadas.|Etkin veya duraklatılmış aktarım yok.|Aucun transfert actif ou en pause.|Keine aktiven oder pausierten Übertragungen.|実行中または一時停止中の転送はありません。|활성 또는 일시 중지된 전송 없음.|没有进行中或暂停的传输。
Size unknown|Tamaño desconocido|Boyut bilinmiyor|Taille inconnue|Größe unbekannt|サイズ不明|크기 알 수 없음|大小未知
Optional media components|Componentes multimedia opcionales|İsteğe bağlı medya bileşenleri|Composants multimédias facultatifs|Optionale Medienkomponenten|オプションのメディアコンポーネント|선택적 미디어 구성 요소|可选媒体组件
Media presets|Preajustes multimedia|Medya ön ayarları|Préréglages multimédias|Medienvorgaben|メディアプリセット|미디어 사전 설정|媒体预设
New preset|Nuevo preajuste|Yeni ön ayar|Nouveau préréglage|Neue Vorgabe|新しいプリセット|새 사전 설정|新建预设
Save preset|Guardar preajuste|Ön ayarı kaydet|Enregistrer le préréglage|Vorgabe speichern|プリセットを保存|사전 설정 저장|保存预设
Use preset|Usar preajuste|Ön ayarı kullan|Utiliser le préréglage|Vorgabe verwenden|プリセットを使用|사전 설정 사용|使用预设
Set default|Establecer predeterminado|Varsayılan yap|Définir par défaut|Als Standard festlegen|既定に設定|기본값 설정|设为默认
Clear default|Quitar predeterminado|Varsayılanı temizle|Effacer le défaut|Standard entfernen|既定を解除|기본값 해제|清除默认
Smart rules|Reglas inteligentes|Akıllı kurallar|Règles intelligentes|Intelligente Regeln|スマートルール|스마트 규칙|智能规则
New rule|Nueva regla|Yeni kural|Nouvelle règle|Neue Regel|新しいルール|새 규칙|新建规则
Test rules|Probar reglas|Kuralları test et|Tester les règles|Regeln prüfen|ルールをテスト|규칙 테스트|测试规则
Save rule|Guardar regla|Kuralı kaydet|Enregistrer la règle|Regel speichern|ルールを保存|규칙 저장|保存规则
Confirm add to queue|Confirmar añadir a cola|Kuyruğa eklemeyi onayla|Confirmer l’ajout à la file|Zur Warteschlange hinzufügen bestätigen|キューへの追加を確認|대기열 추가 확인|确认加入队列
Confirm download with rules|Confirmar descarga con reglas|Kurallarla indirmeyi onayla|Confirmer le téléchargement avec règles|Download mit Regeln bestätigen|ルールを適用してダウンロードを確認|규칙을 적용한 다운로드 확인|确认按规则下载
Quality preference|Preferencia de calidad|Kalite tercihi|Préférence de qualité|Qualitätspräferenz|品質の設定|품질 기본 설정|质量偏好
Advanced output|Salida avanzada|Gelişmiş çıktı|Sortie avancée|Erweiterte Ausgabe|詳細出力|고급 출력|高级输出
Priority|Prioridad|Öncelik|Priorité|Priorität|優先度|우선순위|优先级
Download first|Descargar primero|Önce indir|Télécharger en premier|Zuerst herunterladen|先にダウンロード|먼저 다운로드|优先下载
Background limits|Límites de segundo plano|Arka plan sınırları|Limites en arrière-plan|Hintergrundlimits|バックグラウンド制限|백그라운드 제한|后台限制
Custom limits|Límites personalizados|Özel sınırlar|Limites personnalisées|Eigene Limits|カスタム制限|사용자 지정 제한|自定义限制
Each Apply saves only its own traffic settings, not general preferences.|Cada botón Aplicar guarda solo sus propios ajustes de tráfico, no las preferencias generales.|Her Uygula düğmesi yalnızca kendi trafik ayarlarını kaydeder, genel tercihleri değil.|Chaque bouton Appliquer enregistre uniquement ses propres paramètres de trafic, pas les préférences générales.|Jede Schaltfläche Anwenden speichert nur ihre eigenen Verkehrseinstellungen, nicht die allgemeinen Einstellungen.|各適用ボタンは対応する通信設定のみ保存し、一般設定は保存しません。|각 적용 버튼은 해당 트래픽 설정만 저장하며 일반 환경설정은 저장하지 않습니다.|每个应用按钮仅保存自身的流量设置，不保存常规首选项。
Apply traffic limits|Aplicar límites de tráfico|Trafik sınırlarını uygula|Appliquer les limites de trafic|Verkehrslimits anwenden|通信制限を適用|트래픽 제한 적용|应用流量限制
Columns|Columnas|Sütunlar|Colonnes|Spalten|列|열|列
Customize table columns|Personalizar columnas|Tablo sütunlarını özelleştir|Personnaliser les colonnes|Tabellenspalten anpassen|表の列をカスタマイズ|표 열 사용자 지정|自定义表格列
Customize toolbar…|Personalizar barra…|Araç çubuğunu özelleştir…|Personnaliser la barre…|Symbolleiste anpassen…|ツールバーをカスタマイズ…|도구 모음 사용자 지정…|自定义工具栏…
Reset defaults|Restaurar valores|Varsayılanları sıfırla|Rétablir les valeurs par défaut|Standards wiederherstellen|既定値に戻す|기본값 복원|恢复默认值
Review install|Revisar instalación|Kurulumu incele|Examiner l’installation|Installation prüfen|インストールを確認|설치 검토|查看安装
Install component|Instalar componente|Bileşeni kur|Installer le composant|Komponente installieren|コンポーネントをインストール|구성 요소 설치|安装组件
Remove component|Eliminar componente|Bileşeni kaldır|Supprimer le composant|Komponente entfernen|コンポーネントを削除|구성 요소 제거|移除组件
Cancel component installation|Cancelar instalación|Bileşen kurulumunu iptal et|Annuler l’installation du composant|Komponenteninstallation abbrechen|インストールをキャンセル|구성 요소 설치 취소|取消组件安装
Delete preset|Eliminar preajuste|Ön ayarı sil|Supprimer le préréglage|Vorgabe löschen|プリセットを削除|사전 설정 삭제|删除预设
Edit preset|Editar preajuste|Ön ayarı düzenle|Modifier le préréglage|Vorgabe bearbeiten|プリセットを編集|사전 설정 편집|编辑预设
Delete rule|Eliminar regla|Kuralı sil|Supprimer la règle|Regel löschen|ルールを削除|규칙 삭제|删除规则
Edit rule|Editar regla|Kuralı düzenle|Modifier la règle|Regel bearbeiten|ルールを編集|규칙 편집|编辑规则
No change|Sin cambios|Değişiklik yok|Aucun changement|Keine Änderung|変更なし|변경 없음|不更改
Preview|Vista previa|Önizleme|Aperçu|Vorschau|プレビュー|미리 보기|预览
Refresh browser status|Actualizar estado del navegador|Tarayıcı durumunu yenile|Actualiser l’état du navigateur|Browserstatus aktualisieren|ブラウザーの状態を更新|브라우저 상태 새로 고침|刷新浏览器状态
Recognition|Reconocimiento|Tanıma|Reconnaissance|Erkennung|認識|인식|识别
Installation|Instalación|Kurulum|Installation|Installation|インストール|설치|安装
Extension|Extensión|Uzantı|Extension|Erweiterung|拡張機能|확장 프로그램|扩展程序
Connection|Conexión|Bağlantı|Connexion|Verbindung|接続|연결|连接
Recognized|Reconocido|Tanınan|Reconnu|Erkannt|認識済み|인식됨|已识别
Detected|Detectado|Algılandı|Détecté|Gefunden|検出済み|감지됨|已检测
Not detected|No detectado|Algılanmadı|Non détecté|Nicht gefunden|未検出|감지되지 않음|未检测
Detection unavailable|Detección no disponible|Algılama kullanılamıyor|Détection indisponible|Erkennung nicht verfügbar|検出できません|감지 불가|检测不可用
Use browser download manager|Usar gestor del navegador|Tarayıcı indirme yöneticisini kullan|Utiliser le gestionnaire du navigateur|Browser-Downloadmanager verwenden|ブラウザーのダウンロード機能を使う|브라우저 다운로드 관리자 사용|使用浏览器下载管理器
Ask before downloading|Preguntar antes de descargar|İndirmeden önce sor|Demander avant de télécharger|Vor dem Download fragen|ダウンロード前に確認|다운로드 전에 묻기|下载前询问
Download automatically|Descargar automáticamente|Otomatik indir|Télécharger automatiquement|Automatisch herunterladen|自動でダウンロード|자동 다운로드|自动下载
Browser capture was not accepted.|La captura del navegador no se aceptó.|Tarayıcı aktarımı kabul edilmedi.|La capture du navigateur n’a pas été acceptée.|Browserübernahme wurde nicht akzeptiert.|ブラウザーの取り込みは受け入れられませんでした。|브라우저 캡처가 수락되지 않았습니다.|未接受浏览器捕获。
Browser fallback unavailable.|Alternativa del navegador no disponible.|Tarayıcıya dönüş kullanılamıyor.|Retour au navigateur indisponible.|Browser-Ersatzweg nicht verfügbar.|ブラウザーへの切り替えは利用できません。|브라우저 대체 경로를 사용할 수 없습니다.|浏览器回退不可用。
Browser fallback authorized.|Alternativa del navegador autorizada.|Tarayıcıya dönüş yetkilendirildi.|Retour au navigateur autorisé.|Browser-Ersatzweg autorisiert.|ブラウザーへの切り替えが許可されました。|브라우저 대체 경로가 승인되었습니다.|已授权浏览器回退。

Media jobs|Tareas multimedia|Medya işleri|Tâches multimédias|Medienaufträge|メディアジョブ|미디어 작업|媒体任务
Refresh jobs|Actualizar tareas|İşleri yenile|Actualiser les tâches|Aufträge aktualisieren|ジョブを更新|작업 새로 고침|刷新任务
Media processing tools|Herramientas de procesamiento|Medya işleme araçları|Outils de traitement|Medienverarbeitungswerkzeuge|メディア処理ツール|미디어 처리 도구|媒体处理工具
Process downloaded media|Procesar medio descargado|İndirilen medyayı işle|Traiter les médias téléchargés|Heruntergeladene Medien verarbeiten|ダウンロードしたメディアを処理|다운로드한 미디어 처리|处理下载的媒体
Processing output|Salida de procesamiento|İşleme çıktısı|Sortie du traitement|Verarbeitungsausgabe|処理の出力|처리 출력|处理输出
Download and process|Descargar y procesar|İndir ve işle|Télécharger et traiter|Herunterladen und verarbeiten|ダウンロードして処理|다운로드 및 처리|下载并处理
Cancel job|Cancelar tarea|İşi iptal et|Annuler la tâche|Auftrag abbrechen|ジョブをキャンセル|작업 취소|取消任务
Retry job|Reintentar tarea|İşi yeniden dene|Réessayer la tâche|Auftrag erneut versuchen|ジョブを再試行|작업 다시 시도|重试任务
Open output|Abrir salida|Çıktıyı aç|Ouvrir la sortie|Ausgabe öffnen|出力を開く|출력 열기|打开输出
Choose ffmpeg|Elegir ffmpeg|ffmpeg seç|Choisir ffmpeg|ffmpeg wählen|ffmpegを選択|ffmpeg 선택|选择 ffmpeg
Choose ffprobe|Elegir ffprobe|ffprobe seç|Choisir ffprobe|ffprobe wählen|ffprobeを選択|ffprobe 선택|选择 ffprobe
Search collection|Buscar en colección|Koleksiyonda ara|Rechercher dans la collection|Sammlung durchsuchen|コレクションを検索|컬렉션 검색|搜索收藏集
Select visible items for review|Seleccionar visibles para revisar|Görünen öğeleri incelemek için seç|Sélectionner les éléments visibles|Sichtbare Einträge zur Prüfung wählen|表示中の項目を確認用に選択|표시 항목 선택|选择可见项目以供查看
Review selected items|Revisar elementos elegidos|Seçili öğeleri incele|Examiner les éléments sélectionnés|Ausgewählte Einträge prüfen|選択した項目を確認|선택 항목 검토|查看选定项目
Skip this item|Omitir elemento|Bu öğeyi atla|Ignorer cet élément|Diesen Eintrag überspringen|この項目をスキップ|이 항목 건너뛰기|跳过此项目
Cancel collection review|Cancelar revisión de colección|Koleksiyon incelemesini iptal et|Annuler la révision de collection|Sammlungsprüfung abbrechen|コレクションの確認をキャンセル|컬렉션 검토 취소|取消收藏集检查
Keep a separate copy|Conservar copia separada|Ayrı kopyayı tut|Conserver une copie distincte|Separate Kopie behalten|別のコピーを保持|별도 사본 유지|保留独立副本
Open existing download|Abrir descarga existente|Mevcut indirmeyi aç|Ouvrir le téléchargement existant|Vorhandenen Download öffnen|既存のダウンロードを開く|기존 다운로드 열기|打开现有下载
Manual format|Formato manual|Elle biçim|Format manuel|Manuelles Format|手動形式|수동 형식|手动格式
Original stream|Flujo original|Özgün akış|Flux original|Originalstream|元のストリーム|원본 스트림|原始流
Best available|Mejor disponible|Mevcut en iyi|Meilleur disponible|Bestes verfügbares|利用可能な最良|사용 가능한 최상|最佳可用
Preferred maximum resolution|Resolución máxima preferida|Tercih edilen en yüksek çözünürlük|Résolution maximale préférée|Bevorzugte Höchstauflösung|優先する最大解像度|선호 최대 해상도|首选最大分辨率
Format preference|Preferencia de formato|Biçim tercihi|Préférence de format|Formatpräferenz|形式の設定|형식 기본 설정|格式偏好
Output container|Contenedor de salida|Çıktı kapsayıcısı|Conteneur de sortie|Ausgabecontainer|出力コンテナ|출력 컨테이너|输出容器
Naming template|Plantilla de nombre|Adlandırma şablonu|Modèle de nom|Namensvorlage|命名テンプレート|이름 지정 템플릿|命名模板
Naming template (optional)|Plantilla de nombre (opcional)|Adlandırma şablonu (isteğe bağlı)|Modèle de nom (facultatif)|Namensvorlage (optional)|命名テンプレート（任意）|이름 지정 템플릿 (선택)|命名模板（可选）
Destination (optional)|Destino (opcional)|Hedef (isteğe bağlı)|Destination (facultative)|Ziel (optional)|保存先（任意）|대상 (선택)|目标位置（可选）
No resolution preference|Sin preferencia de resolución|Çözünürlük tercihi yok|Aucune préférence de résolution|Keine Auflösungspräferenz|解像度の指定なし|해상도 기본 설정 없음|无分辨率偏好
Check for component updates|Buscar actualizaciones del componente|Bileşen güncellemelerini denetle|Vérifier les mises à jour du composant|Komponentenupdates suchen|コンポーネントの更新を確認|구성 요소 업데이트 확인|检查组件更新
Install optional yt-dlp?|¿Instalar yt-dlp opcional?|İsteğe bağlı yt-dlp kurulsun mu?|Installer yt-dlp facultatif ?|Optionales yt-dlp installieren?|任意のyt-dlpをインストールしますか？|선택적 yt-dlp를 설치할까요?|安装可选的 yt-dlp？
Download tags|Etiquetas de descargas|İndirme etiketleri|Étiquettes des téléchargements|Download-Tags|ダウンロードタグ|다운로드 태그|下载标签
Add tags…|Añadir etiquetas…|Etiket ekle…|Ajouter des étiquettes…|Tags hinzufügen…|タグを追加…|태그 추가…|添加标签…
Apply per-file limit|Aplicar límite por archivo|Dosya başına sınırı uygula|Appliquer la limite par fichier|Limit pro Datei anwenden|ファイルごとの制限を適用|파일별 제한 적용|应用单文件限制
Per-file speed ceiling|Límite de velocidad por archivo|Dosya başına hız sınırı|Limite de vitesse par fichier|Geschwindigkeitslimit pro Datei|ファイルごとの速度上限|파일별 속도 상한|单文件速度上限
Bandwidth and traffic modes|Modos de tráfico y ancho de banda|Bant genişliği ve trafik modları|Modes de bande passante et de trafic|Bandbreiten- und Verkehrsmodi|帯域幅と通信モード|대역폭 및 트래픽 모드|带宽和流量模式
Concurrent files|Archivos simultáneos|Eşzamanlı dosyalar|Fichiers simultanés|Gleichzeitige Dateien|同時ファイル数|동시 파일|并发文件
File extensions (comma separated)|Extensiones (separadas por comas)|Dosya uzantıları (virgülle ayrılmış)|Extensions (séparées par virgules)|Dateiendungen (kommagetrennt)|拡張子（カンマ区切り）|파일 확장자 (쉼표 구분)|文件扩展名（逗号分隔）
Domains|Dominios|Alan adları|Domaines|Domains|ドメイン|도메인|域名
Filename contains|Nombre contiene|Dosya adı içerir|Nom de fichier contient|Dateiname enthält|ファイル名に含む|파일 이름 포함|文件名包含
Media types|Tipos de medios|Medya türleri|Types de média|Medientypen|メディアの種類|미디어 유형|媒体类型
Minimum size (bytes)|Tamaño mínimo (bytes)|En küçük boyut (bayt)|Taille minimale (octets)|Mindestgröße (Bytes)|最小サイズ（バイト）|최소 크기 (바이트)|最小大小（字节）
Maximum size (bytes)|Tamaño máximo (bytes)|En büyük boyut (bayt)|Taille maximale (octets)|Maximalgröße (Bytes)|最大サイズ（バイト）|최대 크기 (바이트)|最大大小（字节）
Metadata contains|Metadatos contienen|Meta veriler içerir|Métadonnées contiennent|Metadaten enthalten|メタデータに含む|메타데이터 포함|元数据包含
Match all specified conditions|Coincidir con todas las condiciones|Belirtilen tüm koşulları eşleştir|Respecter toutes les conditions|Alle Bedingungen erfüllen|指定された条件すべてに一致|지정한 모든 조건 일치|匹配所有指定条件
Apply matching actions|Aplicar acciones coincidentes|Eşleşen işlemleri uygula|Appliquer les actions correspondantes|Passende Aktionen anwenden|一致した操作を適用|일치하는 작업 적용|应用匹配的操作
Test smart rules|Probar reglas inteligentes|Akıllı kuralları test et|Tester les règles intelligentes|Intelligente Regeln prüfen|スマートルールをテスト|스마트 규칙 테스트|测试智能规则
Media preset|Preajuste multimedia|Medya ön ayarı|Préréglage multimédia|Medienvorgabe|メディアプリセット|미디어 사전 설정|媒体预设
No matching rules|No hay reglas coincidentes|Eşleşen kural yok|Aucune règle correspondante|Keine passenden Regeln|一致するルールなし|일치하는 규칙 없음|没有匹配规则
Explicit destination (optional)|Destino explícito (opcional)|Açık hedef (isteğe bağlı)|Destination explicite (facultative)|Explizites Ziel (optional)|明示的な保存先（任意）|명시적 대상 (선택)|明确目标位置（可选）
Customize Original toolbar|Personalizar barra Original|Orijinal araç çubuğunu özelleştir|Personnaliser la barre Original|Original-Symbolleiste anpassen|オリジナルのツールバーをカスタマイズ|기존 디자인 도구 모음 사용자 지정|自定义原版工具栏
Pause and resume controls|Controles pausa y reanudar|Duraklat ve sürdür denetimleri|Commandes pause et reprise|Pause- und Fortsetzen-Steuerung|一時停止と再開の操作|일시 중지 및 재개 컨트롤|暂停和继续控件
Current speed in toolbar|Velocidad actual en barra|Araç çubuğunda geçerli hız|Vitesse actuelle dans la barre|Aktuelle Geschwindigkeit in Symbolleiste|ツールバーに現在の速度|도구 모음 현재 속도|工具栏中的当前速度
Table columns|Columnas de tabla|Tablo sütunları|Colonnes du tableau|Tabellenspalten|表の列|표 열|表格列
Width (px)|Ancho (px)|Genişlik (px)|Largeur (px)|Breite (px)|幅（px）|너비 (px)|宽度（px）

Import download|Importar descarga|İndirmeyi içe aktar|Importer un téléchargement|Download importieren|ダウンロードを取り込む|다운로드 가져오기|导入下载
Advanced download options|Opciones avanzadas de descarga|Gelişmiş indirme seçenekleri|Options de téléchargement avancées|Erweiterte Downloadoptionen|詳細なダウンロード設定|고급 다운로드 옵션|高级下载选项
Use the source filename|Usar nombre de archivo original|Kaynak dosya adını kullan|Utiliser le nom du fichier source|Quelldateinamen verwenden|ソースのファイル名を使う|원본 파일 이름 사용|使用源文件名
Expected SHA-256|SHA-256 esperado|Beklenen SHA-256|SHA-256 attendu|Erwarteter SHA-256|想定SHA-256|예상 SHA-256|预期 SHA-256
Per-file ceiling (KiB/s)|Límite por archivo (KiB/s)|Dosya başına sınır (KiB/s)|Limite par fichier (KiB/s)|Limit pro Datei (KiB/s)|ファイルごとの上限（KiB/s）|파일별 상한 (KiB/s)|单文件上限（KiB/s）
Confirm destination, queue and priority. Cancel leaves this download unstarted.|Confirma destino, cola y prioridad. Si cancelas, no se iniciará la descarga.|Hedefi, kuyruğu ve önceliği onayla. İptal edilirse indirme başlamaz.|Confirmez la destination, la file et la priorité. Annuler ne démarre pas le téléchargement.|Ziel, Warteschlange und Priorität bestätigen. Abbrechen startet den Download nicht.|保存先、キュー、優先度を確認します。キャンセルするとダウンロードは開始されません。|대상, 대기열 및 우선순위를 확인하세요. 취소하면 다운로드가 시작되지 않습니다.|确认目标、队列及优先级。取消不会启动下载。

Not verified|Sin verificar|Doğrulanmadı|Non vérifié|Nicht verifiziert|未確認|확인되지 않음|未验证
Not checked|No comprobado|Kontrol edilmedi|Non vérifié|Nicht geprüft|未確認|확인하지 않음|未检查
Repair required|Reparación necesaria|Onarım gerekli|Réparation requise|Reparatur erforderlich|修復が必要|복구 필요|需要修复
Check failed|Comprobación fallida|Kontrol başarısız|Échec de la vérification|Prüfung fehlgeschlagen|確認失敗|확인 실패|检查失败
Recently verified|Verificado recientemente|Yakın zamanda doğrulandı|Vérifié récemment|Kürzlich verifiziert|最近確認済み|최근 확인됨|最近已验证
Observed active|Actividad observada|Etkin olduğu gözlendi|Activité observée|Aktivität beobachtet|動作を確認|활성 상태 관측|观察到活动
Browser approval must be verified|Falta verificar aprobación del navegador|Tarayıcı onayı doğrulanmalı|Approbation du navigateur à vérifier|Browserfreigabe muss geprüft werden|ブラウザーの承認を確認してください|브라우저 승인 확인 필요|需验证浏览器批准
Connector registered; unverified|Conector registrado sin verificar|Bağlayıcı kayıtlı, doğrulanmadı|Connecteur enregistré, non vérifié|Connector registriert, nicht verifiziert|接続ツール登録済み、未確認|커넥터 등록됨, 미확인|连接器已注册，未验证
Signed package unavailable|Paquete firmado no disponible|İmzalı paket yok|Paquet signé indisponible|Signiertes Paket nicht verfügbar|署名済みパッケージなし|서명된 패키지 없음|签名软件包不可用
Setup unavailable|Configuración no disponible|Kurulum kullanılamıyor|Configuration indisponible|Einrichtung nicht verfügbar|設定不可|설정 불가|设置不可用
Manual route|Método manual|Elle kurulum|Méthode manuelle|Manueller Weg|手動手順|수동 경로|手动方式
Manual preparation|Preparación manual|Elle hazırlık|Préparation manuelle|Manuelle Vorbereitung|手動準備|수동 준비|手动准备
Prepared; not verified|Preparado sin verificar|Hazırlandı, doğrulanmadı|Préparé, non vérifié|Vorbereitet, nicht verifiziert|準備済み、未確認|준비됨, 미확인|已准备，未验证
Guided setup available|Configuración guiada disponible|Yönlendirmeli kurulum var|Configuration guidée disponible|Geführte Einrichtung verfügbar|ガイド付き設定が利用可能|안내 설정 사용 가능|可用引导设置
File name|Nombre de archivo|Dosya adı|Nom du fichier|Dateiname|ファイル名|파일 이름|文件名
`;
 put(essential,locales.slice(2));
 put(`Open Media|Abrir multimedia|Medyayı aç|Ouvrir les médias|Medien öffnen|メディアを開く|미디어 열기|打开媒体
Open Collections|Abrir colecciones|Koleksiyonları aç|Ouvrir les collections|Sammlungen öffnen|コレクションを開く|컬렉션 열기|打开收藏集
Create collection|Crear colección|Koleksiyon oluştur|Créer une collection|Sammlung erstellen|コレクションを作成|컬렉션 만들기|创建收藏集
Traffic: {mode}|Tráfico: {mode}|Trafik: {mode}|Trafic : {mode}|Verkehr: {mode}|通信: {mode}|트래픽: {mode}|流量：{mode}`,locales.slice(2));
 put(`Saving limits does not switch the active traffic mode or save general preferences.|ذخیرهٔ محدودیت‌ها حالت فعال ترافیک یا تنظیمات عمومی را تغییر نمی‌دهد.|حفظ الحدود لا يغيّر وضع حركة البيانات النشط ولا يحفظ التفضيلات العامة.
Save custom limits|ذخیرهٔ محدودیت‌های سفارشی|حفظ الحدود المخصصة
Save background limits|ذخیرهٔ محدودیت‌های پس‌زمینه|حفظ حدود الخلفية
Effective ceiling at last check (future transfers):|سقف مؤثر در آخرین بررسی (انتقال‌های آتی):|الحد الفعلي عند آخر فحص (عمليات النقل المقبلة):
Unlimited|بدون سقف|غير محدود
Limited by:|محدودشده توسط:|يحدده:
Configured limit|محدودیت تنظیم‌شده|الحد المضبوط
Timed ceiling|سقف زمان‌بندی‌شده|الحد المجدول`,locales.slice(0,2));
 put(`Saving limits does not switch the active traffic mode or save general preferences.|Guardar límites no cambia el modo de tráfico activo ni guarda las preferencias generales.|Sınırları kaydetmek etkin trafik modunu değiştirmez ve genel tercihleri kaydetmez.|Enregistrer les limites ne change pas le mode actif et n’enregistre pas les préférences générales.|Das Speichern von Limits wechselt nicht den aktiven Verkehrsmodus und speichert keine allgemeinen Einstellungen.|制限の保存では現在の通信モードや一般設定は変更されません。|제한을 저장해도 활성 트래픽 모드나 일반 설정은 변경되지 않습니다.|保存限制不会切换当前流量模式或保存常规首选项。
Save custom limits|Guardar límites personalizados|Özel sınırları kaydet|Enregistrer les limites personnalisées|Eigene Limits speichern|カスタム制限を保存|사용자 지정 제한 저장|保存自定义限制
Save background limits|Guardar límites de segundo plano|Arka plan sınırlarını kaydet|Enregistrer les limites en arrière-plan|Hintergrundlimits speichern|バックグラウンド制限を保存|백그라운드 제한 저장|保存后台限制
Effective ceiling at last check (future transfers):|Límite efectivo en la última comprobación (transferencias futuras):|Son denetimde geçerli sınır (gelecek aktarımlar):|Limite effective au dernier contrôle (transferts futurs) :|Wirksames Limit bei letzter Prüfung (künftige Übertragungen):|前回確認時の有効上限（今後の転送）：|마지막 확인 시 유효 한도(향후 전송):|上次检查时的有效上限（后续传输）：
Unlimited|Sin límite|Sınırsız|Sans limite|Unbegrenzt|制限なし|무제한|无限制
Limited by:|Limitado por:|Sınırlayan:|Limité par :|Begrenzt durch:|制限元：|제한 요인:|限制来源：
Configured limit|Límite configurado|Yapılandırılan sınır|Limite configurée|Konfiguriertes Limit|設定済み上限|설정된 제한|配置的限制
Timed ceiling|Límite programado|Zamanlanmış sınır|Limite programmée|Zeitgesteuertes Limit|時間指定の上限|예약된 한도|定时上限`,locales.slice(2));
 for(const l of locales)for(const mode of ['Balanced','Maximum','Background','Custom'])maps[l].set('Traffic: '+mode,maps[l].get('Traffic: {mode}').replace('{mode}',maps[l].get(mode)));
 put(`Manage collection: {name}|مدیریت مجموعه: {name}|إدارة المجموعة: {name}
Edit collection: {name}|ویرایش مجموعه: {name}|تعديل المجموعة: {name}
Delete collection: {name}|حذف مجموعه: {name}|حذف المجموعة: {name}
Collection actions: {name}|عملیات مجموعه: {name}|إجراءات المجموعة: {name}
Select downloads in the library first.|ابتدا دانلودها را در کتابخانه انتخاب کنید.|حدد التنزيلات في المكتبة أولاً.
Delete collection?|مجموعه حذف شود؟|حذف المجموعة؟
Downloaded files and download history are kept.|فایل‌های دانلودشده و تاریخچه دانلودها حفظ می‌شوند.|يتم الاحتفاظ بالملفات التي تم تنزيلها وسجل التنزيل.
Custom category…|دسته سفارشی…|فئة مخصصة…
Custom category name|نام دسته سفارشی|اسم الفئة المخصصة
Enter a custom category name.|نام دسته سفارشی را وارد کنید.|أدخل اسم الفئة المخصصة.
Separate tags with commas|برچسب‌ها را با ویرگول جدا کنید|افصل الوسوم بفواصل
Choose at least one match condition.|حداقل یک شرط انتخاب کنید.|اختر شرط مطابقة واحدًا على الأقل.
Choose at least one rule action.|حداقل یک عملیات انتخاب کنید.|اختر إجراءً واحدًا للقاعدة على الأقل.
Choose an existing queue, collection or preset.|صف، مجموعه یا پیش‌تنظیم موجود را انتخاب کنید.|اختر قائمة انتظار أو مجموعة أو إعدادًا مسبقًا موجودًا.
Media preset rules must specify applicable media types.|نوع رسانه مناسب برای قانون پیش‌تنظیم را مشخص کنید.|يجب تحديد أنواع الوسائط المناسبة لقواعد الإعداد المسبق.
Discard unsaved rule changes?|تغییرات ذخیره‌نشده قانون کنار گذاشته شود؟|تجاهل تغييرات القاعدة غير المحفوظة؟
Continue editing|ادامه ویرایش|متابعة التحرير
Discard changes|کنار گذاشتن تغییرات|تجاهل التغييرات
The draft changed. Review the updated values before saving.|پیش‌نویس تغییر کرد. پیش از ذخیره مقادیر جدید را بررسی کنید.|تغيرت المسودة. راجع القيم المحدثة قبل الحفظ.`,locales.slice(0,2));
 put(`Add action|افزودن عملیات|إضافة إجراء
Add action…|افزودن عملیات…|إضافة إجراء…
Add sample details|افزودن جزئیات نمونه|إضافة تفاصيل العينة
Preview only. No files or downloads are created.|فقط پیش‌نمایش است؛ هیچ فایل یا دانلودی ایجاد نمی‌شود.|معاينة فقط. لا تُنشأ ملفات أو تنزيلات.
Default download action|عملیات پیش‌فرض دانلود|إجراء التنزيل الافتراضي
Applies to new Add URL reviews. Individual choices never change this default.|برای بازبینی‌های جدید افزودن لینک اعمال می‌شود؛ انتخاب‌های جداگانه این پیش‌فرض را تغییر نمی‌دهند.|ينطبق على مراجعات إضافة الرابط الجديدة. الخيارات الفردية لا تغير هذا الافتراضي.
Could not save this preference.|ذخیره این تنظیم ممکن نشد.|تعذر حفظ هذا التفضيل.
Add to list|افزودن به فهرست|إضافة إلى القائمة
Download now|دانلود اکنون|تنزيل الآن`,locales.slice(0,2));
 put(`Add links|افزودن لینک‌ها|إضافة روابط
Paste one or more links|یک یا چند لینک را جای‌گذاری کنید|ألصق رابطًا واحدًا أو أكثر
Close Add links|بستن افزودن لینک‌ها|إغلاق إضافة الروابط
Continue|ادامه|متابعة
Change folder|تغییر پوشه|تغيير المجلد
Change|تغییر|تغيير
Rules on|قوانین فعال|القواعد مفعّلة
Review links|بازبینی لینک‌ها|مراجعة الروابط
Check size|بررسی حجم|التحقق من الحجم
Edit link|ویرایش لینک|تعديل الرابط
Technical details|جزئیات فنی|التفاصيل التقنية
Spotify track|آهنگ Spotify|مقطوعة Spotify
Spotify episode|قسمت Spotify|حلقة Spotify
Spotify playlist|فهرست پخش Spotify|قائمة تشغيل Spotify
Spotify link|لینک Spotify|رابط Spotify
Track information is unavailable. You can open this link in Spotify.|اطلاعات آهنگ در دسترس نیست. می‌توانید لینک را در Spotify باز کنید.|معلومات المقطوعة غير متاحة. يمكنك فتح هذا الرابط في Spotify.
No downloadable file found|فایل قابل دانلودی پیدا نشد|لم يُعثر على ملف قابل للتنزيل
Select all available|انتخاب همه موارد موجود|تحديد كل العناصر المتاحة
Select visible|انتخاب موارد قابل مشاهده|تحديد العناصر الظاهرة
Only this item|فقط این مورد|هذا العنصر فقط
Reveal|نمایش موارد|إظهار
Choose at least one item|حداقل یک مورد را انتخاب کنید|اختر عنصرًا واحدًا على الأقل
Copy full path|کپی مسیر کامل|نسخ المسار الكامل
Copy filename|کپی نام فایل|نسخ اسم الملف
Copy folder|کپی پوشه|نسخ المجلد
Copy source link|کپی لینک منبع|نسخ رابط المصدر
Use automatic selection|استفاده از انتخاب خودکار|استخدام الاختيار التلقائي
Create subfolder|ساخت زیرپوشه|إنشاء مجلد فرعي
Smart views|نماهای هوشمند|العروض الذكية
Queue file actions|عملیات فایل‌های صف|إجراءات ملفات قائمة الانتظار
Remove from queue|حذف از صف|إزالة من قائمة الانتظار
Move up|انتقال به بالا|نقل للأعلى
Move down|انتقال به پایین|نقل للأسفل
Resume queue|ادامه صف|استئناف قائمة الانتظار
Clear schedule?|زمان‌بندی پاک شود؟|مسح الجدول؟
Next occurrence on your system clock|اجرای بعدی بر اساس ساعت سیستم|الموعد التالي وفق ساعة النظام
No active downloads · 0 B/s|دانلود فعالی نیست · ۰ B/s|لا توجد تنزيلات نشطة · ٠ B/s
Start at|شروع در|البدء عند
Stop at|توقف در|التوقف عند
Ends next day|پایان در روز بعد|ينتهي في اليوم التالي
Save changes for {name} before switching to {target}?|تغییرات {name} پیش از رفتن به {target} ذخیره شوند؟|حفظ تغييرات {name} قبل الانتقال إلى {target}؟
Remove the saved schedule for {name}? Running downloads continue. Waiting downloads will not start automatically.|زمان‌بندی ذخیره شده {name} پاک شود؟ دانلودهای جاری ادامه می‌یابند؛ موارد در انتظار خودکار شروع نمی‌شوند.|إزالة الجدول المحفوظ لـ {name}؟ تستمر التنزيلات الجارية. لن تبدأ التنزيلات المنتظرة تلقائيًا.`,locales.slice(0,2));
 put(`If all conditions match|اگر همهٔ شرط‌ها برقرار باشند|إذا تحققت جميع الشروط
Then apply|سپس اعمال کن|ثم طبّق
Add condition…|افزودن شرط…|إضافة شرط…
Add condition|افزودن شرط|إضافة شرط
Dismiss|بستن|إغلاق
Current|فعلی|الحالي
Peak|بیشینه|الذروة`,locales.slice(0,2));
 put(`Profile scope|محدوده نمایه|نطاق الملف الشخصي
Recent browser session only|فقط نشست اخیر مرورگر|جلسة المتصفح الأخيرة فقط
Download handoff|واگذاری دانلود|تسليم التنزيل
Not tested in this dialog|در این پنجره آزمایش نشده|لم يختبر في هذه النافذة
Troubleshooting|رفع اشکال|استكشاف الأخطاء وإصلاحها
Reopen browser|باز کردن دوباره مرورگر|إعادة فتح المتصفح
From the extension’s icon menu, choose Test desktop connection. Then use Check connection below.|از منوی افزونه، آزمایش اتصال برنامه را انتخاب کنید. سپس بررسی اتصال را در پایین بزنید.|من قائمة رمز الإضافة اختر اختبار الاتصال بالتطبيق، ثم تحقق من الاتصال أدناه.
Edit limits|ویرایش محدودیت‌ها|تحرير الحدود
Current traffic mode: {mode}|حالت فعلی ترافیک: {mode}|وضع حركة البيانات الحالي: {mode}
Integrity checked|صحت بسته بررسی شد|تم التحقق من سلامة الحزمة
Could not check for updates|بررسی به‌روزرسانی‌ها ممکن نبود|تعذر التحقق من التحديثات
Package integrity will be checked before installation. This does not establish a trusted publisher signature.|صحت بسته پیش از نصب بررسی می‌شود. این بررسی اثبات امضای معتبر ناشر نیست.|سيتم التحقق من سلامة الحزمة قبل التثبيت. لا يثبت ذلك توقيع ناشر موثوق.
Finish or pause active downloads before updating. The app will restart.|پیش از به‌روزرسانی دانلودهای فعال را پایان دهید یا متوقف کنید. برنامه دوباره راه‌اندازی می‌شود.|أكمل التنزيلات النشطة أو أوقفها مؤقتًا قبل التحديث. ستتم إعادة تشغيل التطبيق.`,locales.slice(0,2));
 put(`Download handoff|Entrega de descarga|İndirme devri|Transfert de téléchargement|Download-Übergabe|ダウンロードの引き継ぎ|다운로드 인계|下载移交
Not tested in this dialog|No probado en este diálogo|Bu pencerede test edilmedi|Non testé dans cette fenêtre|In diesem Dialog nicht getestet|このダイアログでは未検証|이 대화 상자에서 테스트하지 않음|未在此对话框中测试
Troubleshooting|Solución de problemas|Sorun giderme|Dépannage|Problembehandlung|トラブルシューティング|문제 해결|故障排除
Reopen browser|Volver a abrir el navegador|Tarayıcıyı yeniden aç|Rouvrir le navigateur|Browser erneut öffnen|ブラウザーを再度開く|브라우저 다시 열기|重新打开浏览器
From the extension’s icon menu, choose Test desktop connection. Then use Check connection below.|En el menú de la extensión, prueba la conexión de escritorio. Luego comprueba la conexión abajo.|Uzantı simgesinin menüsünden masaüstü bağlantısını test et. Sonra aşağıdaki bağlantı kontrolünü kullan.|Dans le menu de l’extension, testez la connexion au bureau. Puis utilisez Vérifier la connexion ci-dessous.|Wähle im Erweiterungsmenü den Desktop-Verbindungstest. Prüfe danach unten die Verbindung.|拡張機能アイコンのメニューでデスクトップ接続をテストし、下の接続確認を使用します。|확장 프로그램 아이콘 메뉴에서 데스크톱 연결 테스트를 선택하고 아래에서 연결을 확인하세요.|在扩展图标菜单中测试桌面连接，然后使用下方的连接检查。
Edit limits|Editar límites|Sınırları düzenle|Modifier les limites|Limits bearbeiten|上限を編集|제한 편집|编辑限制
Current traffic mode: {mode}|Modo de tráfico actual: {mode}|Geçerli trafik modu: {mode}|Mode de trafic actuel : {mode}|Aktueller Verkehrsmodus: {mode}|現在の通信モード：{mode}|현재 트래픽 모드: {mode}|当前流量模式：{mode}
Integrity checked|Integridad comprobada|Bütünlük kontrol edildi|Intégrité vérifiée|Integrität geprüft|整合性確認済み|무결성 확인됨|已检查完整性
Could not check for updates|No se pudieron comprobar las actualizaciones|Güncellemeler denetlenemedi|Impossible de vérifier les mises à jour|Updates konnten nicht geprüft werden|更新を確認できませんでした|업데이트를 확인할 수 없음|无法检查更新
Package integrity will be checked before installation. This does not establish a trusted publisher signature.|Se comprobará la integridad del paquete antes de instalarlo. Esto no acredita una firma de editor de confianza.|Paket bütünlüğü kurulumdan önce denetlenir. Bu, güvenilen yayıncı imzasını kanıtlamaz.|L’intégrité du paquet sera vérifiée avant l’installation. Cela ne prouve pas une signature d’éditeur approuvée.|Die Paketintegrität wird vor der Installation geprüft. Das bestätigt keine vertrauenswürdige Herausgebersignatur.|インストール前にパッケージの整合性を確認します。信頼された発行元の署名を証明するものではありません。|설치 전에 패키지 무결성을 확인합니다. 신뢰할 수 있는 게시자 서명을 증명하는 것은 아닙니다.|安装前将检查软件包完整性。这不代表已验证可信发布者签名。
Finish or pause active downloads before updating. The app will restart.|Finaliza o pausa las descargas activas antes de actualizar. La aplicación se reiniciará.|Güncellemeden önce etkin indirmeleri bitir veya duraklat. Uygulama yeniden başlatılacak.|Terminez ou mettez en pause les téléchargements actifs avant la mise à jour. L’application va redémarrer.|Beende oder pausiere aktive Downloads vor dem Update. Die App startet neu.|更新前に進行中のダウンロードを終了または一時停止してください。アプリが再起動します。|업데이트 전에 활성 다운로드를 완료하거나 일시 중지하세요. 앱이 다시 시작됩니다.|更新前请完成或暂停活动下载。应用将重新启动。`,locales.slice(2));
 for(const l of locales)for(const mode of ['Balanced','Maximum','Background','Custom'])maps[l].set('Current traffic mode: '+mode,maps[l].get('Current traffic mode: {mode}').replace('{mode}',maps[l].get(mode)||mode));
 put(`File is unavailable|فایل در دسترس نیست|الملف غير متاح
The saved file cannot be opened. Open its containing folder to locate it.|فایل ذخیره شده باز نمی‌شود. پوشهٔ آن را برای پیدا کردن فایل باز کنید.|تعذر فتح الملف المحفوظ. افتح المجلد الذي يحتوي عليه لتحديد موقعه.
Show containing folder|نمایش پوشهٔ فایل|إظهار المجلد الحاوي`,locales.slice(0,2));
put(`Spotify track|آهنگ Spotify|مسار Spotify
Spotify episode|قسمت Spotify|حلقة Spotify
Spotify playlist|فهرست پخش Spotify|قائمة تشغيل Spotify
Spotify album|آلبوم Spotify|ألبوم Spotify
Spotify collection|مجموعه Spotify|مجموعة Spotify
Spotify link|پیوند Spotify|رابط Spotify
Only metadata is available. Downloading Spotify audio is not supported.|فقط فراداده در دسترس است. دانلود صدای Spotify پشتیبانی نمی‌شود.|تتوفر البيانات الوصفية فقط. لا يدعم تنزيل صوت Spotify.
Track information is unavailable. You can open this link in Spotify.|اطلاعات آهنگ در دسترس نیست. می‌توانید پیوند را در Spotify باز کنید.|معلومات المسار غير متوفرة. يمكنك فتح الرابط في Spotify.
No downloadable file found.|فایل قابل دانلود پیدا نشد.|لم يُعثر على ملف قابل للتنزيل.
No downloadable file found|فایل قابل دانلود پیدا نشد|لم يُعثر على ملف قابل للتنزيل
Source unavailable|منبع در دسترس نیست|المصدر غير متاح
Access required|دسترسی لازم است|يلزم الوصول
Review source|بازبینی منبع|مراجعة المصدر
Checking output options…|بررسی گزینه‌های خروجی…|التحقق من خيارات الإخراج…
This video|این ویدیو|هذا الفيديو
Only this item|فقط این مورد|هذا العنصر فقط
Item actions|عملیات مورد|إجراءات العنصر
Select page|انتخاب صفحه|تحديد الصفحة
Select visible|انتخاب موارد نمایان|تحديد العناصر الظاهرة
Select all available|انتخاب همه موارد موجود|تحديد كل العناصر المتاحة
Reveal selected|نمایش موارد انتخاب‌شده|إظهار العناصر المحددة
Collection is incomplete. Only loaded items can be selected.|مجموعه ناقص است. فقط موارد بارگیری‌شده قابل انتخاب‌اند.|المجموعة غير مكتملة. يمكن تحديد العناصر المحملة فقط.
Sequential inspection is required in this build. You can cancel at any time.|در این نسخه بررسی ترتیبی لازم است. هر زمان می‌توانید لغو کنید.|يتطلب هذا الإصدار الفحص بالتتابع. يمكنك الإلغاء في أي وقت.
Technical details|جزئیات فنی|التفاصيل التقنية
Choose exact stream|انتخاب جریان دقیق|اختيار الدفق المحدد
Use automatic selection|استفاده از انتخاب خودکار|استخدام الاختيار التلقائي
Best available · Original|بهترین موجود · اصلی|أفضل متاح · أصلي
Previous options|گزینه‌های قبلی|الخيارات السابقة
Next options|گزینه‌های بعدی|الخيارات التالية
Optional processing tools|ابزارهای اختیاری پردازش|أدوات المعالجة الاختيارية
Select trusted installed FFmpeg and ffprobe to enable compatible processing.|برای فعال‌کردن پردازش سازگار، FFmpeg و ffprobe معتبر نصب‌شده را انتخاب کنید.|اختر FFmpeg وffprobe المثبتين والموثوقين لتمكين المعالجة المتوافقة.
Compatible processing is not yet available.|پردازش سازگار هنوز در دسترس نیست.|المعالجة المتوافقة غير متوفرة بعد.
Scheduled media is not supported for this source.|زمان‌بندی رسانه برای این منبع پشتیبانی نمی‌شود.|جدولة الوسائط غير مدعومة لهذا المصدر.
Deferred or scheduled media is unavailable for this source.|رسانه معوق یا زمان‌بندی‌شده برای این منبع موجود نیست.|الوسائط المؤجلة أو المجدولة غير متاحة لهذا المصدر.
Edit naming|ویرایش نام‌گذاری|تعديل التسمية`,locales.slice(0,2));
 put(`Choose your downloads|دانلودهای خود را انتخاب کنید|اختر تنزيلاتك
Checking selections…|در حال بررسی انتخاب‌ها…|جارٍ فحص التحديدات…
Check again|بررسی دوباره|الفحص مجددًا
Choose at least one item|حداقل یک مورد انتخاب کنید|اختر عنصرًا واحدًا على الأقل
Choose items|انتخاب موارد|اختر العناصر
Select all available|انتخاب همه موارد موجود|تحديد كل العناصر المتاحة
Select visible|انتخاب موارد نمایان|تحديد العناصر الظاهرة
Select page|انتخاب این صفحه|تحديد الصفحة
Clear all selections|پاک کردن همه انتخاب‌ها|مسح جميع التحديدات
Reveal selected|نمایش موارد منتخب|إظهار العناصر المحددة
Output & location|خروجی و محل ذخیره|الإخراج والموقع
Back to items|بازگشت به موارد|العودة إلى العناصر
Item settings|تنظیمات مورد|إعدادات العنصر
Common preference|ترجیح مشترک|التفضيل المشترك
Reset overrides|بازنشانی تنظیمات جداگانه|إعادة ضبط الاستثناءات
Selected files|فایل‌های منتخب|الملفات المحددة
Review results above|نتیجه‌ها را در بالا بررسی کنید|راجع النتائج أعلاه
Create subfolder|ایجاد زیرپوشه|إنشاء مجلد فرعي
Save to|ذخیره در|حفظ في
Size unknown|اندازه نامشخص|الحجم غير معروف
Only this item|فقط این مورد|هذا العنصر فقط
Open source|باز کردن منبع|فتح المصدر
Manual start supports direct files and verified publisher originals only.|شروع دستی فقط فایل‌های مستقیم و نسخه‌های اصلی تأییدشده را پشتیبانی می‌کند.|يدعم البدء اليدوي الملفات المباشرة والنسخ الأصلية الموثقة فقط.
Queues support direct files and require an existing queue.|صف‌ها فقط فایل‌های مستقیم را پشتیبانی می‌کنند و به یک صف موجود نیاز دارند.|تدعم قوائم الانتظار الملفات المباشرة وتتطلب قائمة موجودة.
Submitting confirmed selection…|در حال ثبت انتخاب تأییدشده…|جارٍ إرسال الاختيار المؤكد…
The review did not return every selected item. Check again.|همه موارد منتخب بررسی نشدند. دوباره بررسی کنید.|لم تشمل المراجعة كل العناصر المحددة. افحص مجددًا.
Review revision mismatch. Check again.|نسخه بازبینی تغییر کرده است. دوباره بررسی کنید.|إصدار المراجعة غير مطابق. افحص مجددًا.
Filename already exists or conflicts with another selected item. Choose keep both or exclude this item.|نام فایل از قبل وجود دارد یا با مورد منتخب دیگری تداخل دارد. هر دو را نگه دارید یا این مورد را حذف کنید.|اسم الملف موجود أو يتعارض مع عنصر محدد آخر. احتفظ بكليهما أو استبعد هذا العنصر.
Cannot inspect destination filename.|بررسی نام فایل مقصد ممکن نیست.|تعذر فحص اسم الملف الوجهة.
Review {n} item|بازبینی {n} مورد|مراجعة {n} عنصر
Review {n} items|بازبینی {n} مورد|مراجعة {n} عناصر
Select all available ({n})|انتخاب همه موارد موجود ({n})|تحديد كل العناصر المتاحة ({n})
Exclude {n} unavailable|حذف {n} مورد ناموجود از انتخاب|استبعاد {n} غير متاح
{n} selected|{n} مورد منتخب|{n} محدد
{n} hidden|{n} مورد پنهان|{n} مخفي
{n} unavailable|{n} مورد ناموجود|{n} غير متاح
{n} inspecting|در حال بررسی {n} مورد|جارٍ فحص {n}
{n} size unknown|اندازه {n} مورد نامشخص|حجم {n} غير معروف
{n} downloads accepted|{n} دانلود پذیرفته شد|تم قبول {n} تنزيل
{n} not added|{n} مورد افزوده نشد|لم تتم إضافة {n}
{n} selected item needs attention. Repair the choice or exclude explicitly.|{n} مورد منتخب نیاز به بررسی دارد. انتخاب را اصلاح یا آن را کنار بگذارید.|عنصر محدد {n} يحتاج إلى الانتباه. صحح الاختيار أو استبعده صراحة.
{n} selected items need attention. Repair the choice or exclude explicitly.|{n} مورد منتخب نیاز به بررسی دارند. انتخاب را اصلاح یا آنها را کنار بگذارید.|{n} من العناصر المحددة تحتاج إلى الانتباه. صحح الاختيار أو استبعدها صراحة.
For {name}|برای {name}|لـ {name}
Apply to {n} media items|اعمال به {n} مورد رسانه|تطبيق على {n} عناصر وسائط
Available outputs for {name}|خروجی‌های موجود برای {name}|المخرجات المتاحة لـ {name}
Actions for {name}|عملیات برای {name}|إجراءات لـ {name}
Output for {name}|خروجی برای {name}|الإخراج لـ {name}`,locales.slice(0,2));

 put(`Unsupported link|لینک پشتیبانی‌نشده|رابط غير مدعوم
Only HTTP(S) links can be added.|فقط لینک‌های HTTP(S) را می‌توان افزود.|يمكن إضافة روابط HTTP(S) فقط.
Folder options|گزینه‌های پوشه|خيارات المجلد
Copy path|کپی مسیر|نسخ المسار
Path copied.|مسیر کپی شد.|تم نسخ المسار.
Could not copy the path.|کپی مسیر ممکن نشد.|تعذر نسخ المسار.
Checking rules…|در حال بررسی قوانین…|جارٍ فحص القواعد…
Undo|بازگرداندن|تراجع
Could not check rules. Turn off rules for this download or retry.|بررسی قوانین ممکن نشد. قوانین را برای این دانلود غیرفعال کنید یا دوباره تلاش کنید.|تعذر فحص القواعد. عطّل القواعد لهذا التنزيل أو أعد المحاولة.
Cancel leaves this download unstarted.|لغو کردن این دانلود را شروع نمی‌کند.|الإلغاء يترك هذا التنزيل دون بدء.`,locales.slice(0,2));
 put(`Recommended for each item|پیشنهادی برای هر مورد|الموصى به لكل عنصر`,locales.slice(0,2));
 put(`Download audio|دانلود صدا|تنزيل الصوت
Download video|دانلود ویدیو|تنزيل الفيديو
Download video only|دانلود فقط ویدیو|تنزيل الفيديو فقط`,locales.slice(0,2));
 put(`Download audio|Descargar audio|Sesi indir|Télécharger l’audio|Audio herunterladen|音声をダウンロード|오디오 다운로드|下载音频
Download video|Descargar vídeo|Videoyu indir|Télécharger la vidéo|Video herunterladen|動画をダウンロード|동영상 다운로드|下载视频
Download video only|Descargar solo vídeo|Yalnızca videoyu indir|Télécharger la vidéo seule|Nur Video herunterladen|動画のみダウンロード|동영상만 다운로드|仅下载视频`,locales.slice(2));
 put(`Links|پیوندها|الروابط
Paste one link per line|در هر خط یک پیوند وارد کنید|ألصق رابطًا واحدًا في كل سطر
Filename, schedule and verification|نام فایل، زمان‌بندی و بررسی صحت|اسم الملف والجدولة والتحقق
Organize into subfolders|سازمان‌دهی در زیرپوشه‌ها|التنظيم في مجلدات فرعية
Destination set by rule|مقصد تعیین‌شده توسط قانون|الوجهة المحددة حسب القاعدة
Copy destination path|کپی مسیر مقصد|نسخ مسار الوجهة
Copy source URL|کپی نشانی منبع|نسخ عنوان المصدر
Copy folder path|کپی مسیر پوشه|نسخ مسار المجلد
Waiting|در انتظار|قيد الانتظار
Choose the public-domain files to review.|فایل‌های مالکیت عمومی را برای بازبینی انتخاب کنید.|اختر ملفات الملكية العامة للمراجعة.
Media configuration|تنظیمات رسانه|إعدادات الوسائط
More|بیشتر|المزيد
Output options|گزینه‌های خروجی|خيارات الإخراج
Edit output|ویرایش خروجی|تعديل الإخراج
Edit {n} videos|ویرایش {n} ویدیو|تعديل {n} فيديو
Edit {n} audio files|ویرایش {n} فایل صوتی|تعديل {n} ملف صوتي
Edit {n} items|ویرایش {n} مورد|تعديل {n} عنصر
Edit output for {n} audio files|ویرایش خروجی {n} فایل صوتی|تعديل إخراج {n} ملف صوتي
Edit output for {n} items|ویرایش خروجی {n} مورد|تعديل إخراج {n} عنصر
Applies to {n} selected audio files · {m} individual overrides retained|اعمال به {n} فایل صوتی منتخب · حفظ {m} تنظیم فردی|ينطبق على {n} ملف صوتي محدد · الاحتفاظ بـ {m} تعديل فردي
Applies to {n} selected items · {m} individual overrides retained|اعمال به {n} مورد منتخب · حفظ {m} تنظیم فردی|ينطبق على {n} عنصر محدد · الاحتفاظ بـ {m} تعديل فردي
Edit output for {n} videos|ویرایش خروجی {n} ویدیو|تعديل إخراج {n} فيديو
Applies to {n} selected videos · {m} individual overrides retained|اعمال به {n} ویدیوی منتخب · حفظ {m} تنظیم فردی|ينطبق على {n} فيديو محدد · الاحتفاظ بـ {m} تعديل فردي
{n} individual overrides retained. Direct files are not changed.|{n} تنظیم فردی حفظ شد. فایل‌های مستقیم تغییر نمی‌کنند.|تم الاحتفاظ بـ {n} تعديل فردي. الملفات المباشرة لا تتغير.
Review options|گزینه‌های بازبینی|خيارات المراجعة
Destination override|مقصد اختصاصی|وجهة مخصصة
Item destination override|مقصد اختصاصی این مورد|وجهة مخصصة للعنصر
Use shared destination|استفاده از مقصد مشترک|استخدام الوجهة المشتركة
Use shared preference|استفاده از ترجیح مشترک|استخدام التفضيل المشترك
Choose folder|انتخاب پوشه|اختيار مجلد
Retry unavailable items|تلاش مجدد برای موارد ناموجود|إعادة محاولة العناصر غير المتاحة
Back to list|بازگشت به فهرست|العودة إلى القائمة
Item details|جزئیات مورد|تفاصيل العنصر
Resolve conflict|رفع تداخل|حل التعارض
Filename conflict|تداخل نام فایل|تعارض اسم الملف
Inspect item|بررسی مورد|فحص العنصر
Keep both filenames|حفظ هر دو فایل با نام‌های متفاوت|الاحتفاظ بالملفين بأسماء مختلفة
Exclude this item|کنار گذاشتن این مورد|استبعاد هذا العنصر
Change format|تغییر قالب|تغيير التنسيق
Select a row to inspect it.|برای مشاهدهٔ جزئیات یک ردیف را انتخاب کنید.|حدد صفًا لفحصه.
Resolve selected items before downloading.|پیش از دانلود، مشکل موارد منتخب را حل کنید.|حل مشكلات العناصر المحددة قبل التنزيل.
Choose at least one item|حداقل یک مورد را انتخاب کنید|حدد عنصرًا واحدًا على الأقل
{n} hidden selected|{n} مورد منتخب پنهان|{n} عنصر محدد ومخفي
{n} on other pages|{n} مورد در صفحات دیگر|{n} في صفحات أخرى
{n} ready|{n} مورد آماده|{n} جاهز
{n} needs a decision|{n} مورد نیازمند تصمیم|{n} يتطلب قرارًا
{n} need decisions|{n} مورد نیازمند تصمیم|{n} تتطلب قرارات
{n} unknown size|اندازهٔ {n} مورد نامشخص|حجم {n} غير معروف
{n} unknown sizes|اندازهٔ {n} مورد نامشخص|حجم {n} غير معروف
Choose an absolute destination folder for this item.|برای این مورد یک مسیر کامل پوشهٔ مقصد انتخاب کنید.|اختر مسار مجلد وجهة مطلق لهذا العنصر.
Start now does not save this draft. Saved stops and weekly rules still apply.|شروع فوری این پیش‌نویس را ذخیره نمی‌کند. توقف‌ها و قواعد هفتگی ذخیره‌شده همچنان اعمال می‌شوند.|البدء الآن لا يحفظ هذه المسودة. تظل أوقات التوقف والقواعد الأسبوعية المحفوظة سارية.
Start now without saving changes. A saved one-time start is consumed; saved stops and weekly rules remain.|شروع فوری بدون ذخیرهٔ تغییرات. شروع یک‌بارهٔ ذخیره‌شده مصرف می‌شود؛ توقف‌ها و قواعد هفتگی باقی می‌مانند.|ابدأ الآن دون حفظ التغييرات. يُستهلك موعد البدء المحفوظ لمرة واحدة؛ تبقى أوقات التوقف والقواعد الأسبوعية.
Start the selected queue now|شروع فوری صف منتخب|ابدأ قائمة الانتظار المحددة الآن
Unsaved schedule changes were not applied.|تغییرات ذخیره‌نشدهٔ زمان‌بندی اعمال نشد.|لم تُطبق تعديلات الجدول غير المحفوظة.
Manual|دستی|يدوي
Next day|روز بعد|اليوم التالي`,locales.slice(0,2));
 put(`Source details|جزئیات منبع|تفاصيل المصدر
Track details unavailable|جزئیات آهنگ در دسترس نیست|تفاصيل المسار غير متوفرة
Episode details unavailable|جزئیات قسمت در دسترس نیست|تفاصيل الحلقة غير متوفرة
Playlist details unavailable|جزئیات فهرست پخش در دسترس نیست|تفاصيل قائمة التشغيل غير متوفرة
Album details unavailable|جزئیات آلبوم در دسترس نیست|تفاصيل الألبوم غير متوفرة
Media details unavailable|جزئیات رسانه در دسترس نیست|تفاصيل الوسائط غير متوفرة
Audio downloading is not supported for this source.|دانلود صدا از این منبع پشتیبانی نمی‌شود.|تنزيل الصوت غير مدعوم لهذا المصدر.
Metadata temporarily unavailable; audio downloading is not supported.|فراداده موقتاً در دسترس نیست؛ دانلود صدا پشتیبانی نمی‌شود.|البيانات الوصفية غير متوفرة مؤقتًا؛ تنزيل الصوت غير مدعوم.
Checking filename…|در حال بررسی نام فایل…|جارٍ التحقق من اسم الملف…
Artwork loading|در حال بارگیری تصویر|جارٍ تحميل الصورة
Artwork unavailable|تصویر در دسترس نیست|الصورة غير متوفرة
Source quality|کیفیت منبع|جودة المصدر
Converts to {format}|تبدیل به {format}|تحويل إلى {format}
Copies video stream|جریان ویدیو را کپی می‌کند|نسخ دفق الفيديو
Combines video and audio|ویدیو و صدا را ترکیب می‌کند|دمج الفيديو والصوت
This format cannot be started later. Choose Download now explicitly or select a format that supports Add to list.|این قالب قابل شروع در آینده نیست. صریحاً دانلود اکنون را انتخاب کنید یا قالبی با امکان افزودن به فهرست برگزینید.|لا يمكن بدء هذا التنسيق لاحقًا. اختر التنزيل الآن صراحةً أو تنسيقًا يدعم الإضافة إلى القائمة.`,locales.slice(0,2));
 put(`Source details|Detalles de la fuente|Kaynak ayrıntıları|Détails de la source|Quellendetails|ソースの詳細|소스 세부 정보|来源详情
Track details unavailable|Detalles de la pista no disponibles|Parça ayrıntıları kullanılamıyor|Détails du titre indisponibles|Titeldetails nicht verfügbar|トラック情報は利用できません|트랙 정보 없음|曲目信息不可用
Episode details unavailable|Detalles del episodio no disponibles|Bölüm ayrıntıları kullanılamıyor|Détails de l’épisode indisponibles|Episodendetails nicht verfügbar|エピソード情報は利用できません|에피소드 정보 없음|单集信息不可用
Playlist details unavailable|Detalles de la lista no disponibles|Oynatma listesi ayrıntıları kullanılamıyor|Détails de la liste de lecture indisponibles|Playlistdetails nicht verfügbar|再生リスト情報は利用できません|재생목록 정보 없음|播放列表详情不可用
Album details unavailable|Detalles del álbum no disponibles|Albüm ayrıntıları kullanılamıyor|Détails de l’album indisponibles|Albumdetails nicht verfügbar|アルバム情報は利用できません|앨범 정보 없음|专辑详情不可用
Media details unavailable|Detalles multimedia no disponibles|Medya ayrıntıları kullanılamıyor|Détails du média indisponibles|Mediendetails nicht verfügbar|メディア情報は利用できません|미디어 정보 없음|媒体详情不可用
Audio downloading is not supported for this source.|Esta fuente no admite descargas de audio.|Bu kaynaktan ses indirme desteklenmiyor.|Cette source ne permet pas le téléchargement audio.|Diese Quelle unterstützt keine Audiodownloads.|このソースは音声のダウンロードに対応していません。|이 소스는 오디오 다운로드를 지원하지 않습니다.|此来源不支持音频下载。
Metadata temporarily unavailable; audio downloading is not supported.|Metadatos no disponibles temporalmente; no se admite descargar audio.|Meta veriler geçici olarak kullanılamıyor; ses indirme desteklenmiyor.|Métadonnées temporairement indisponibles ; le téléchargement audio n’est pas pris en charge.|Metadaten vorübergehend nicht verfügbar; Audiodownloads werden nicht unterstützt.|メタデータは一時的に利用できません。音声ダウンロードは非対応です。|메타데이터를 일시적으로 사용할 수 없으며 오디오 다운로드는 지원되지 않습니다.|元数据暂时不可用；不支持音频下载。
Checking filename…|Comprobando nombre…|Dosya adı kontrol ediliyor…|Vérification du nom…|Dateiname wird geprüft…|ファイル名を確認中…|파일 이름 확인 중…|正在检查文件名…
Artwork loading|Cargando imagen|Görsel yükleniyor|Chargement de l’image|Cover wird geladen|アートワークを読み込み中|이미지 로드 중|正在加载封面
Artwork unavailable|Imagen no disponible|Görsel kullanılamıyor|Image indisponible|Cover nicht verfügbar|アートワークなし|이미지 없음|封面不可用
Source quality|Calidad de origen|Kaynak kalitesi|Qualité source|Quellqualität|ソース品質|원본 품질|源质量
Converts to {format}|Convierte a {format}|{format} biçimine dönüştürür|Convertit en {format}|Konvertiert in {format}|{format} に変換|{format}(으)로 변환|转换为 {format}
Copies video stream|Copia el flujo de vídeo|Video akışını kopyalar|Copie le flux vidéo|Kopiert den Videostream|動画ストリームをコピー|비디오 스트림 복사|复制视频流
Combines video and audio|Combina vídeo y audio|Video ve sesi birleştirir|Combine vidéo et audio|Kombiniert Video und Audio|動画と音声を結合|비디오와 오디오 결합|合并视频和音频
Previous options|Opciones anteriores|Önceki seçenekler|Options précédentes|Vorherige Optionen|前の選択肢|이전 옵션|上一个选项
Next options|Opciones siguientes|Sonraki seçenekler|Options suivantes|Weitere Optionen|次の選択肢|다음 옵션|下一个选项
This format cannot be started later. Choose Download now explicitly or select a format that supports Add to list.|Este formato no puede iniciarse más tarde. Elige descargar ahora o un formato que permita añadir a la lista.|Bu biçim daha sonra başlatılamaz. Şimdi indir’i veya listeye eklenebilen bir biçimi seçin.|Ce format ne peut pas être lancé plus tard. Choisissez explicitement Télécharger maintenant ou un format permettant l’ajout à la liste.|Dieses Format kann nicht später gestartet werden. Wähle ausdrücklich Jetzt herunterladen oder ein Format, das Zur Liste hinzufügen unterstützt.|この形式は後で開始できません。今すぐダウンロードするか、リストに追加できる形式を選択してください。|이 형식은 나중에 시작할 수 없습니다. 지금 다운로드를 명시적으로 선택하거나 목록에 추가할 수 있는 형식을 선택하세요.|此格式无法稍后启动。请明确选择立即下载，或选择支持添加到列表的格式。`,locales.slice(2));
 put(`More qualities|Más calidades|Daha fazla kalite|Plus de qualités|Weitere Qualitätsstufen|その他の画質|더 많은 품질|更多画质
Fewer qualities|Menos calidades|Daha az kalite|Moins de qualités|Weniger Qualitätsstufen|画質を減らす|품질 줄이기|收起画质`,locales.slice(2));
 // P11 control and status language. Templates are translated as complete phrases.
 put(`Paste a link|پیوند را جای‌گذاری کنید|ألصق رابطًا
One link per line|هر خط یک لینک|رابط واحد في كل سطر
Show all links|نمایش همهٔ پیوندها|عرض جميع الروابط
Show only issues|نمایش فقط موارد دارای مشکل|عرض المشكلات فقط
Configure selected media|تنظیم رسانهٔ انتخاب‌شده|ضبط الوسائط المحددة
Optional server check (HEAD)|بررسی اختیاری سرور (HEAD)|تحقق اختياري من الخادم (HEAD)
Link details|جزئیات پیوند|تفاصيل الروابط
Edit links|ویرایش پیوندها|تحرير الروابط
{n} ready to review|{n} آمادهٔ بررسی|{n} جاهزة للمراجعة
{n} duplicate|{n} تکراری|{n} مكررة
{n} invalid|{n} نامعتبر|{n} غير صالحة
{n} unsupported|{n} پشتیبانی‌نشده|{n} غير مدعومة
Save video|ذخیرهٔ ویدیو|حفظ الفيديو
Save audio|ذخیرهٔ صدا|حفظ الصوت
Save video only|ذخیرهٔ فقط ویدیو|حفظ الفيديو فقط
Rename|تغییر نام|إعادة تسمية
Copy folder path|کپی مسیر پوشه|نسخ مسار المجلد
Choose download timing|انتخاب زمان دانلود|اختيار توقيت التنزيل
Back to collection|بازگشت به فهرست پخش|العودة إلى المجموعة
Media scope|محدودهٔ رسانه|نطاق الوسائط
This video|این ویدیو|هذا الفيديو
Playlist|فهرست پخش|قائمة التشغيل
Playlist ({n})|فهرست پخش ({n})|قائمة التشغيل ({n})
Recommended|پیشنهادی|موصى به
Contents|محتوا|المحتويات
Quality|کیفیت|الجودة
More qualities|کیفیت‌های بیشتر|مزيد من الجودات
Fewer qualities|کیفیت‌های کمتر|جودات أقل
Format|قالب فایل|تنسيق الملف
Folder organization|پوشه‌بندی|تنظيم المجلدات
More options|گزینه‌های بیشتر|خيارات أخرى
Video + audio|تصویر و صدا|فيديو وصوت
Video + Audio|تصویر و صدا|فيديو وصوت
Page {n} of {m}|صفحهٔ {n} از {m}|الصفحة {n} من {m}
Auto · {format}|خودکار · {format}|تلقائي · {format}
Retry failed|تلاش مجدد ناموفق‌ها|إعادة محاولة العناصر الفاشلة
Unknown progress|پیشرفت نامشخص|تقدم غير معروف`,locales.slice(0,2));
 put(`{total} downloads · {active} active · {waiting} waiting · {paused} paused|{total} دانلود · {active} فعال · {waiting} در صف · {paused} متوقف|{total} تنزيلات · {active} نشطة · {waiting} في الانتظار · {paused} متوقفة
{active} active|{active} فعال|{active} نشطة
{waiting} queued · {paused} paused|{waiting} در صف · {paused} متوقف|{waiting} في الانتظار · {paused} متوقفة
{done} of {total} downloaded|{done} از {total} دانلود شده|تم تنزيل {done} من {total}
{shown} of {total} shown|نمایش {shown} از {total}|عرض {shown} من {total}
{n} completed|{n} کامل‌شده|{n} مكتملة
{n} active|{n} فعال|{n} نشطة
{n} failed|{n} ناموفق|{n} فاشلة
{n} waiting / paused|{n} منتظر یا متوقف|{n} في الانتظار أو متوقفة
{n} selected|{n} انتخاب‌شده|{n} محددة
History incomplete|تاریخچه هنوز کامل نیست|السجل غير مكتمل
Failed items|موارد ناموفق|العناصر الفاشلة
Waiting / paused|منتظر / متوقف|في الانتظار / متوقفة`,locales.slice(0,2));
 put(`{total} downloads · {active} active · {waiting} waiting · {paused} paused|{total} descargas · {active} activas · {waiting} en espera · {paused} pausadas|{total} indirme · {active} etkin · {waiting} bekliyor · {paused} duraklatıldı|{total} téléchargements · {active} actifs · {waiting} en attente · {paused} en pause|{total} Downloads · {active} aktiv · {waiting} wartend · {paused} pausiert|{total} 件 · 実行中 {active} · 待機中 {waiting} · 一時停止 {paused}|다운로드 {total}개 · 진행 중 {active}개 · 대기 {waiting}개 · 일시정지 {paused}개|{total} 个下载 · {active} 个进行中 · {waiting} 个等待 · {paused} 个暂停
{active} active|{active} activas|{active} etkin|{active} actifs|{active} aktiv|実行中 {active}|진행 중 {active}개|{active} 个进行中
{waiting} queued · {paused} paused|{waiting} en cola · {paused} pausadas|{waiting} sırada · {paused} duraklatıldı|{waiting} en attente · {paused} en pause|{waiting} wartend · {paused} pausiert|待機中 {waiting} · 一時停止 {paused}|대기 {waiting}개 · 일시정지 {paused}개|{waiting} 个等待 · {paused} 个暂停
{done} of {total} downloaded|{done} de {total} descargados|{total} öğeden {done} indirildi|{done} sur {total} téléchargés|{done} von {total} heruntergeladen|{total} 件中 {done} 件ダウンロード済み|{total}개 중 {done}개 다운로드|已下载 {done}/{total}
{shown} of {total} shown|{shown} de {total} visibles|{total} öğeden {shown} gösteriliyor|{shown} sur {total} affichés|{shown} von {total} angezeigt|{total} 件中 {shown} 件表示|{total}개 중 {shown}개 표시|显示 {shown}/{total}
{n} completed|{n} completadas|{n} tamamlandı|{n} terminés|{n} abgeschlossen|完了 {n} 件|완료 {n}개|{n} 个完成
{n} active|{n} activas|{n} etkin|{n} actifs|{n} aktiv|実行中 {n} 件|진행 중 {n}개|{n} 个进行中
{n} failed|{n} fallidas|{n} başarısız|{n} échoués|{n} fehlgeschlagen|失敗 {n} 件|실패 {n}개|{n} 个失败
{n} waiting / paused|{n} en espera/pausadas|{n} bekliyor/duraklatıldı|{n} en attente/en pause|{n} wartend/pausiert|待機/一時停止 {n} 件|대기/일시정지 {n}개|{n} 个等待/暂停
{n} selected|{n} seleccionadas|{n} seçili|{n} sélectionnés|{n} ausgewählt|選択中 {n} 件|{n}개 선택|已选择 {n} 个
History incomplete|Historial incompleto|Geçmiş eksik|Historique incomplet|Verlauf unvollständig|履歴は未完了|기록이 불완전함|历史记录不完整`,locales.slice(2));
 // A limited dynamic vocabulary, restricted to controls that generate it.
 const localNum=(l,s)=>new Intl.NumberFormat(l,{useGrouping:false}).format(Number(s));
 put(`Close review|بستن بازبینی|إغلاق المراجعة
Default downloads folder|پوشهٔ پیش‌فرض دانلودها|مجلد التنزيلات الافتراضي
Inspection unavailable.|بررسی در دسترس نیست.|الفحص غير متاح.
Output:|خروجی:|الإخراج:
Download {n} now|دانلود {n} مورد اکنون|تنزيل {n} الآن
Add {n} to list|افزودن {n} مورد به فهرست|إضافة {n} إلى القائمة
Add {n} to {name}|افزودن {n} مورد به {name}|إضافة {n} إلى {name}`,locales.slice(0,2));
 function copy(language,raw,node,attr){
  const map=maps[language];if(!map)return null;
  if(node.matches('#mini-active')&&/^\d+ active$/.test(raw)){const n=raw.match(/^\d+/)[0];return map.get('{n} active')?.replace('{n}',localNum(language,n))||null;}
  if(node.matches('#mini-message')&&/^Showing one of \d+$/.test(raw)){const n=raw.match(/\d+$/)[0];return map.get('Showing one of {n}')?.replace('{n}',localNum(language,n))||null;}
  const res=raw.match(/^Up to (\d+)p$/);if(res&&node.matches('option'))return map.get('Up to {n}p')?.replace('{n}',res[1])||null;
  const fill=(key,values)=>{let t=map.get(key);if(!t)return null;for(const [k,v] of Object.entries(values))t=t.replace('{'+k+'}',()=>v);return t;};
  const bidi=value=>'\u2068'+value+'\u2069';
  // The format fragment is an actual edition/encoding, not interface prose.
  if(node.closest('#next-media-batch,#next-media-panel,#next-inline-mixed-region,#add-dialog')){
   const page=raw.match(/^Page ([\d,]+) of ([\d,]+)$/);if(page)return fill('Page {n} of {m}',{n:localNum(language,page[1].replace(/,/g,'')),m:localNum(language,page[2].replace(/,/g,''))});
   const playlist=raw.match(/^Playlist \(([\d,]+)\)$/);if(playlist)return fill('Playlist ({n})',{n:localNum(language,playlist[1].replace(/,/g,''))});
   const auto=raw.match(/^Auto · (.+)$/);if(auto)return fill('Auto · {format}',{format:bidi(auto[1])});
  }

  if(node.closest('#queue-screen,.queue-dialog,.v3-queue-leave,.v2-switch-dialog,dialog')){
   const switchQueue=raw.match(/^Save changes for (.+) before switching to (.+)\?$/s);
   if(switchQueue)return fill('Save changes for {name} before switching to {target}?',{name:bidi(switchQueue[1]),target:bidi(switchQueue[2])});
   const clearQueue=raw.match(/^Remove the saved schedule for (.+)\? Running downloads continue\. Waiting downloads will not start automatically\.$/s);
   if(clearQueue)return fill('Remove the saved schedule for {name}? Running downloads continue. Waiting downloads will not start automatically.',{name:bidi(clearQueue[1])});
  }

  if(node.closest('#next-media-batch,#next-inline-mixed-region')||node.matches('#dialog-heading')){
    let action=raw.match(/^Download (\d+) now$/);if(action)return fill('Download {n} now',{n:localNum(language,action[1])});
    action=raw.match(/^Add (\d+) to (.+)$/s);if(action)return action[2]==='list'?fill('Add {n} to list',{n:localNum(language,action[1])}):fill('Add {n} to {name}',{n:localNum(language,action[1]),name:bidi(action[2])});

    const simple=raw.match(/^(Review (\d+) items?|Select all available \((\d+)\)|Exclude (\d+) unavailable|Apply to (\d+) media items)$/);
    if(simple){const n=simple[2]||simple[3]||simple[4]||simple[5];return fill(raw.replace(n,'{n}'),{n:localNum(language,n)})||null;}
    const named=raw.match(/^(For|Available outputs for|Actions for|Output for) (.+)$/s);
    if(named&&node.closest('#next-media-batch'))return fill(named[1]+' {name}',{name:bidi(named[2])});
    const fragments=raw.split(' · ');if(fragments.length&&node.closest('#next-media-batch')){
      const translated=fragments.map(fragment=>{const x=fragment.match(/^(\d+) (selected|hidden|unavailable|inspecting|size unknown|downloads accepted|not added|hidden selected|on other pages|ready|needs a decision|need decisions|unknown size|unknown sizes)$/);return x?fill('{n} '+x[2],{n:localNum(language,x[1])}):null;});
      if(translated.every(Boolean))return translated.join(' · ');
    }
    const commonEdit=raw.match(/^(Edit(?: output for)?) (\d+) (videos|audio files|items)$/);if(commonEdit)return fill(commonEdit[1]+' {n} '+commonEdit[3],{n:localNum(language,commonEdit[2])});
    const scope=raw.match(/^Applies to (\d+) selected (videos|audio files|items) · (\d+) individual overrides retained$/);if(scope)return fill('Applies to {n} selected '+scope[2]+' · {m} individual overrides retained',{n:localNum(language,scope[1]),m:localNum(language,scope[3])});
    const kept=raw.match(/^(\d+) individual overrides retained\. Direct files are not changed\.$/);if(kept)return fill('{n} individual overrides retained. Direct files are not changed.',{n:localNum(language,kept[1])});
    const attention=raw.match(/^(\d+) selected items? needs? attention\. Repair the choice or exclude explicitly\.$/);if(attention)return fill(raw.replace(attention[1],'{n}'),{n:localNum(language,attention[1])});
  }

  const col=raw.match(/^(Resize (.+) column|Move (.+) (earlier|later)|Sort by (.+)|(.+) width)$/);
  if(col&&attr&&node.closest('#next-columns-dialog,.table-header')){const name=col[2]||col[3]||col[5]||col[6];const key=col[2]?'Resize {column} column':col[3]?'Move {column} '+col[4]:col[5]?'Sort by {column}':'{column} width';return fill(key,{column:map.get(name)||name});}
  if(attr==='aria-label'&&node.closest('.next-collection-menu,.next-collection-menu-actions')){const m=raw.match(/^(Manage collection|Edit collection|Delete collection|Collection actions): (.+)$/s);if(m)return fill(m[1]+': {name}',{name:bidi(m[2])});}
  if(node.closest('#next-collection-scope')&&raw.startsWith('Collection: '))return fill('Collection: {name}',{name:bidi(raw.slice(12))});
  if(node.matches('#next-media-extractor')&&raw.startsWith('Selected extractor: '))return fill('Selected extractor: {path}',{path:bidi(raw.slice(20))});
  if(node.matches('#next-media-size')){const parts=raw.split(' · ');if(parts.length>1)return parts.map(part=>{const c=part.match(/^Converts to (.+)$/);if(c)return fill('Converts to {format}',{format:bidi(c[1])})||part;const m=part.match(/^(Estimated|Reported) size: (.+)$/);return m?fill(m[1]+' size: {size}',{size:bidi(m[2])})||part:map.get(part)||part}).join(' · ');const m=raw.match(/^(Estimated|Reported) size: (.+)$/);if(m)return fill(m[1]+' size: {size}',{size:bidi(m[2])});}
  if(node.closest('.next-dialog')&&node.matches('h2')&&/^Delete .+\?$/.test(raw)&&!map.has(raw))return fill('Delete {name}?',{name:bidi(raw.slice(7,-1))});
  if(attr==='aria-label'&&node.closest('#next-rule-list,#next-media-items')){const m=raw.match(/^(Enable|Select) (.+)$/);if(m&&!map.has(raw))return fill(m[1]+' {name}',{name:bidi(m[2])});}
  if(node.matches('#next-media-items-summary')){const m=raw.match(/^(\d+) visible · (\d+) selected(?: · (\d+) hidden)? · (\d+) total( \(partial enumeration\))? · Total size unknown; availability checked per item\.$/);if(m&&map.has('{n} visible · {m} selected'))return [fill('{n} visible · {m} selected',{n:localNum(language,m[1]),m:localNum(language,m[2])}),m[3]?fill('{n} hidden',{n:localNum(language,m[3])}):'',fill('{n} total',{n:localNum(language,m[4])})+(m[5]?' '+map.get('(partial enumeration)'):''),map.get('Total size unknown; availability checked per item.')].filter(Boolean).join(' · ');}
  if(node.closest('#next-media-results')){const m=raw.match(/^(\d+) items remain to review, including this item\.$/);if(m)return fill('{n} items remain to review, including this item.',{n:localNum(language,m[1])});}
  if(node.matches('.next-job-state'))return map.get(raw)||null;
  if(/^([a-z]+)$/.test(raw))return null; // never generic provider or user data
  return map.get(raw)||null;
 }
 window.ywdNextLocaleCopy=maps;
 window.ywdNextCopy=copy;
})();
