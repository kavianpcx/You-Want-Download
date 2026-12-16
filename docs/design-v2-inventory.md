# You Want Download: Original interface and V2 parity inventory

Baseline: published **0.5.33**, source merge `d9bebd9ff070d324eca4365260cfeb136018aecc`. This is a baseline source audit, not a result of V2 QA. All paths refer to that snapshot; browser-hand-off, updater and file-transfer claims below are contracts, not evidence that a specific host or user machine works.

## Main window and screens

| Surface | Original behavior to retain | Primary source |
| --- | --- | --- |
| Native shell | Frameless Windows main window; draggable title area, double-click maximize/restore, Minimize, Maximize/Restore, Close. Close protects an unsaved Settings draft and hides in the tray when the Windows sign-in/tray setting and tray are active, otherwise quits. A second app launch restores the one existing main window. | `main.go`, `app.go` (Window* methods, hideForWindowClose), `frontend/dist/index.html` (.window-chrome), `frontend/dist/app.js` (bindClicks) |
| Library views | All downloads, Downloading, Completed, Failed, and the menu-only Waiting or paused view. Live sidebar counts; current selection indicator. Waiting includes held, queued **and paused**; the Original bottom label “queued” uses that same predicate. Footer also shows total, active and completed-file double-click hint. | `app.js` (matches, count, isQueued, renderView, renderCounts), `index.html` (#navigation, #summary) |
| Downloads controls | Add URL; Pause/Resume selection (enable by eligible status); select all visible, mixed state; text search against name and source URL; file types All, Archives, Documents, Images, Music, Programs, Video, Other; column sorting by Name, Size, Progress, Status, Speed (ascending, descending, default order, persists; unknown data last). Visible rows include filename and host, native/generic type icon, size, bytes and percentage, bar, status, speed, transfer toggle, overflow. Explicit numbered `part` suffix remains visible in narrow windows; full exact name retained. Windowed list once above 120 rows. | `app.js` (visibleDownloads, renderList, paintDownloadWindow, row, renderFileTypeIcon); `download-list.css` |
| Selection/details | Click opens single-file details; checkbox only changes selection; Ctrl/Meta toggle, Shift range; multi-selection count and aggregate Pause/Resume; Escape clears selection outside dialogs. Single-file details show filename, chosen folder, source (replacement if active), downloaded/total, estimated time, SHA-256 availability/verification, route bytes, and exact last error if present. Properties and Close controls; removing the file from state dismisses details. Completed double-click reveals the file in its folder, not launches it. | `app.js` (syncRowSelection, selectRow, row, renderSelected), `index.html` (#details), `app.go` (ShowFile) |
| Properties | Independent movable frameless Windows companion; in-app modeless fallback if unavailable. Shows status, last error, editable URL/folder/name, Browse, Close; Pause to edit when eligible. Completed is read-only. Same-file refreshed links verify partial bytes; separate-host resume requires preexisting trusted SHA-256; old link restored when requested; declined or unsafe change keeps bytes. Change of destination after progress requires explicit discard-and-restart acknowledgement. Completed files are never replaced. | `app_native_properties.go`, `app_native_scheduler_windows.go`, `app_properties.go`, `internal/downloader/properties.go`, `app.js` (propertiesUpdate, propertyEditPlan) |
| New link(s) | Modal Add URLs; paste HTTP(S) links from free text (up to 200); automatically read clipboard only on opening if enabled; preview is local, optional Check all / per-row HEAD; rows include proposed names, type, status/check reason and selectable eligible links; default Hide HTML/Hide folder links, optional Hide images; select all addable, deselect; folder override via picker/reset, or configured installer/general defaults. Start selected now or add to eligible queue; one-link name/SHA-256/schedule advanced controls; inline duplicate and validation, cancel. Duplicate default Cancel, explicit Keep a copy; rename or review replacement link to existing eligible download. | `paste.js`, `index.html` (#add-dialog), `app_bulk.go`, `internal/downloader/bulk.go`, `bulk_verify.go` |
| Browser import / native review | Extension can hand off 1–200 direct links. Supported handoff consumes inbox once; opens single-file review or full batch (native separate window where available). Existing Add URLs fallback on desktop; browser fallback review HTML when native bridge is unavailable. Native batch review retains source, shows unknown size (it does not probe), filters for web pages/navigation/images, select allowed/visible links, counts, folder and queue handoff where exposed. Invalid/duplicate/unavailable rows need accurate labels rather than fictitious metadata. | `app_native_review*.go`, `app_browser.go`, `native-review/index.html`, `native-review/review.js`, `browser-extension/review.html`, `browser-extension/review.js`, `queues.js` (takeBrowserLinks) |
| Browser integration setup | Detect supported Chromium choices plus manual option. Prepare optional extension, register host where supported, copy/reveal prepared folder, open/reopen Extensions page, manual guide, close. Browser approval still required; setup state is not proof of an installed or connected extension. Browser toolbar action toggles direct file-click review for tab, logo while selecting links can be changed, right-click can review a direct link, review selected links, or review links on page. | `browser-setup.js`, `app_browser.go`, `internal/browsersetup/`, `browser-extension/worker.js`, `selection-button.js` |
| Named queues | Windows companion or app fallback. Empty state, saved queues list, select, New/Create, rename, delete with confirmation without deleting files, Start/Resume queue, Stop queue (pause and cancel scheduled start). Schedule/Files tabs. Once date and optional start/stop, repeat weekday selection and separate start/stop, 24-hour controls, displayed time zone, saved status, calendar previous/next and date selection, explicit Save schedule / Clear schedule, app must be open/awake. Files table name/size/status/ETA, move up/down and remove from queue (keep transfer); Add downloads imports existing jobs with search, 50-result paging, selection persisted across pages, select this page, clear-selection, respects blocked/scheduled/completed entries, bounded selection. Queue concurrency setting, app-wide limit disclosure, optional 1–10 transient retries per file (0=off for extra queue retries); current selection, status, inline errors. | `queues.js`, `index.html` (#queues-dialog), `queue-companion.js`, `app_queues.go`, `app_queue_manage.go`, `app_native_scheduler.go`, `internal/downloader/queues.go`, `queue_retry.go` |
| Assign queue | Opens from selected download(s) context menu; existing queue or create new, preserve saved progress, pause running jobs as needed, cancel/confirm; completed transfers not eligible; scheduled targets may impose constraints. Remove from queue keeps file/progress and has running-job restrictions. | `app.js` (showDownloadMenu), `queues.js` (openYwdQueueAssignment), `app_queues.go` (AssignQueue, RemoveFromQueue) |
| Settings | Original tabs General, Connection, Save To, Downloads, Proxy/SOCKS. General currently contains Appearance and App language. Explicit Save, native folder chooser and validation, unsaved guard default Keep editing / discard / save-and-leave; Start With Windows settings are separate from transport preferences. Buckets may move in V2 without losing controls or defaults. | `index.html` (#settings-screen, #settings-leave-dialog), `app.js` (hydrateSettings, settingsValues, saveSettings, leaveSettings) |
| Updates | Current version, Check for updates, official releases, availability/unsupported manual-update fallback, download and verify with progress, verified package presents ready before existing install-and-close, deferred/expired/error states. Running checks are quiet; no downloads before consent. Optional out-of-focus update notice with Not now / Update now or Open releases. | `updates.js`, `index.html` (#updates-screen, #update-notice), `app.go` (CheckUpdate, InstallUpdate), `internal/updater/release.go` |
| Startup offer/toasts/failure | First-run opt-in for Start with Windows with No thanks and real success/failure status. Nonmodal success/error toast plus screen-reader live region. Significant new final transfer failures surface a reason, Show affected file, OK, and background Windows notifications while minimized/in tray, aggregated and quiet-mode-aware; click goes to unfiltered Failed. Truly quitting stops work. | `startup-prompt.js`, `app_startup.go`, `app.js` (watchDownloadFailures, renderDownloadFailure), `app_download_failure.go`, `app_failure_notice_windows.go`, `internal/tray/` |

Unless a source link explicitly refers to the native companion, shorthand frontend paths above are under `frontend/dist/`.

## Menu, dialog, and shortcut parity

### Global menus

| Menu | Existing action and shortcut |
| --- | --- |
| Tasks | Add URL (Ctrl+N); Add from clipboard (Ctrl+Shift+V); Open downloads folder. |
| Downloads | Pause all; Resume paused; Clear completed list (confirmation; files kept). |
| View | All downloads; Waiting or paused; Completed; Find downloads (Ctrl+F). |
| Tools | Options / Settings; Connection settings; Check updates (opens Updates page, not an automatic check). |
| Help | Source code; GitHub releases. |
| Row / selection context | Pause; Resume; failed original-only eligible one-connection retry; failed Open link in browser (ordinary HTTP(S)); completed Open folder; Add to queue; Properties; Remove from queue (with eligibility); Remove from list with confirmation, leaving completed files alone. Row overflow and right-click share this menu. |
| Windows tray | Open You Want Download (also icon activation); Exit You Want Download; verified update and grouped failure notices have their own click actions. Taskbar recreation and optional launch-minimized remain native. |

### V2 parity cross-check (source review, not Windows acceptance)

V2 hides the legacy menu with both `aria-hidden` and `inert`, but retains those original command nodes as its single dispatch source. The V2 title-bar ellipsis and Ctrl+K use the same command palette; the selected command invokes the original handler. The old menu is not displayed alongside these controls. A source comparison against the baseline confirmed the same 15 `data-command` keys, in the same order, and a corresponding handler for every key:

| Original group | Confirmed command IDs and V2 access |
| --- | --- |
| Tasks | `add`, `clipboard`, `folder`: palette/ellipsis; Add URL or shortcuts also available. |
| Downloads | `pause-all`, `resume-all`, `clear-completed`: palette/ellipsis; Pause all and Resume all also in the Downloads action strip. Clear completed retains confirmation without disk deletion. |
| View | `all`, `queued`, `completed`, `search`: palette/ellipsis; direct filters/sidebar where applicable. `queued` selects the Original Waiting or paused view, not only jobs whose status is Queued. |
| Tools | `settings`, `connection`, `updates`: palette/ellipsis; Settings, Network and Updates also reachable in the navigation. The menu’s Updates command opens the screen; the screen’s Check for updates actually checks. |
| Help | `repository`, `releases`: palette/ellipsis, same official destinations. |
| New commands | Open queues, Create queue, Match downloads, and stage a pasted HTTP(S) URL in Add URLs for confirmation. URL Enter does not silently start a transfer. |

The row context still uses `showDownloadMenu` for eligible Pause/Resume, one-connection retry, browser-open fallback, Open folder, queue assignment/removal, Properties, and confirmed Remove. Details add copy link and copy original diagnostics, and one-file retry; these are not replacements for the context commands. File open is not offered without the native action. V2 uses the existing queue/create/delete, browser-review, Properties, download removal, update, and startup controllers. The Windows tray is not restyled and retains the native behavior described above. These mappings are not proof that every command path responds with the correct result on a particular Windows installation.

For the approved boundaries and features not supported by the current application, see [Proposed features](design-v2-proposed-features.md). Runtime assertions and actual screenshot filenames belong with the test evidence, not this source inventory.

### Dialogs, popovers and other auxiliary surfaces

Add URLs (single/batch preview, advanced fields, duplicate inline review), download removal / clear completed confirmation, Properties (native companion, in-app fallback), settings leave confirmation (uses dirty/error state), Queues (native companion or modal), calendar picker, 24h time widgets (start/end), create/rename inline form, queue-delete confirmation, Add existing downloads paginated picker, download-to-queue assignment popup (existing/new queue), browser integration setup, browser single handoff and batch review (native), Chromium review page fallback, OS folder pickers (general, installers, Add, Properties, import). Custom select popovers have a curated listbox, keyboard focus restoration, type-ahead, disabled entries and above/below placement. Update notices, startup opt-in and final failures are banners, not blocking modals.

### Existing keyboard interactions

- Ctrl/Meta+N Add URL, Ctrl/Meta+Shift+V Add from clipboard; Ctrl/Meta+V on the non-editing app surface opens clipboard review (never intercept ordinary paste in a textbox/modal); Ctrl/Meta+F opens All and focuses search. V2 Ctrl+K is new.
- Download grid: Ctrl/Meta+A selects all filtered visible, arrows move focus, Home/End across windowed list, Shift extends range, Space toggles, Enter opens details; Menu key/Shift+F10 opens row menu; row-menu arrows/Home/End, Right enters queue assignment, Escape/Tab close and restore focus.
- Queue row list arrows/Home/End select; queue tabs Left/Right/Home/End; calendar arrows move one day / week, Escape closes and restores; picker, editor and popover preserve cancel while idle and do not close mid-save where applicable.
- Custom select trigger/listbox: arrow navigation, Home/End, Enter/Space commit/toggle as applicable, typing option search, Escape and Tab dismiss without stray focus.
- Escape also closes native/modeless Properties, dismisses update notice, clears application menus/selection outside dialogs, and follows dialog-level cancel semantics. Native system keys remain Windows-owned and need actual Windows accessibility/DPI testing.

Sources: `app.js` (bindClicks, row, enhanceSelects), `paste.js` (paste shortcut guard), `queues.js` (queue list, tabs, calendar, assignment), `updates.js`, `internal/tray/tray_windows.go`.

## Settings and persistence contract

| Setting / action | Existing supported values and caveats |
| --- | --- |
| Simultaneous downloads | 1–8 distinct transfers; fresh default 3. Queue concurrency obeys global slots. |
| Connections per download | Existing picker 1, 2, 4, 8, 10, 12, 16, 24, 32, 64. Fresh engine default 8, accepts numeric 1–64. Applies on start/resume. Client adapts to range support, but it does not have a persisted “Auto” choice. |
| Retries per segment | 0–5, fresh default 2; independent of queue transient retry limit. |
| Per-file rate preference | Global **default that applies independently to each file**, one limiter shared by that file’s connections; 0 unlimited, otherwise integer 64–1048576 KiB/s. No total app rate multiplier and no per-job override. Turning off can safely map to 0; ordinary V2 editing should guard partial numeric input before autosaving. |
| General folder / separate installers | Choose folder; installer routing toggle and separate installer folder. Recognized installer suffixes include .exe, .msi, .msix, .msixbundle, .appx, .appxbundle. This never changes the installation directory of launched installers. |
| Clipboard | Default on, reads only when Add opens; explicit paste works regardless. |
| Startup/tray | Windows opt-in, starts minimized, dismissal persisted, native query detects startup state; operating system may override Startup apps status. |
| Network mode | System default or combine available direct IPv4 adapters, up to 32 interfaces, disable combining with explicit configured proxy; Automatic adapter selection = no explicit interface list (different from connection count). Refresh and manual adapter checklist. Server lacking verified range support can use only one path. |
| Proxy | HTTP/HTTPS/SOCKS5 URL with host and without userinfo; empty defers to environment/system; new or resumed downloads only; no credentials persisted. Do not silently alter proxy if the user has not applied a draft. |
| Theme | Classic, Cinema, Light, Pink (persisted key `cute`), Matrix, Pure Black (`black`); Original preview/save behavior and Pink assets retained. V2 may render different component tokens over same selected theme. |
| Language | English, فارسی (fa), العربية (ar), Español, Türkçe, Français, Deutsch, 日本語, 한국어, 简体中文 (zh-Hans). Preserve native names and existing exact preference keys; Original locale coverage is broader in Persian than the eight added dictionaries. Dynamic names, URLs, paths and diagnostics are data, not translation keys. |
| Per-queue settings | Named queue, concurrency 0/app-wide or configured below limit, autosave of queue-specific options through existing queue surface, optional per-file retry 0 or 1–10, explicit schedule save and clear. Weekly schedules store selected weekdays, start/end local times and IANA zone; Original picks OS zone or retains saved zone. |
| Other client state | Download sort setting, appearance/language and existing queue preferences, transient selection and dialogs. No need to migrate engine data or write a new downloads history file to add V2. |

Sources: `internal/downloader/engine.go` (Settings, New, UpdateSettings, isInstaller), `frontend/dist/appearance.js`, `locale-copy.js`, `localization.js`, `app_startup.go`.

## Status and failure parity

| Scope | Existing modeled states or behavior |
| --- | --- |
| Transfer | `downloading`, `queued`, `paused`, `completed`, `error` displayed as Failed; queued+held has dedicated Held indicator, scheduled start is a queued substate, retry backoff is queued with time, current segment/range/route information can change. Zero/unknown total, no current transfer rate, and unavailable ETA are not errors. |
| Integrity | SHA-256 absent / provided / verified; mismatch or server validator/range mismatch is a hard failure, not a completed file. |
| Import | Initial local URL review; ready/eligible, checking, verified/declared transfer metadata, duplicate, hidden by filter, website/navigation, excluded/blocked, inaccessible/inaccessible size, add-in-progress, saved/created or inline validation. Distinguish Unknown from 0 B. |
| Queues | Empty/no selection, held/manual, scheduled once or repeated, active, stopped/paused, completed/failed member; retry pending, stale item and folder/permission errors; keep unaffected jobs moving. |
| Settings/updates | Saved/dirty/pending/invalid, setup preparing/needs browser approval/failed, checking/current/available/download verifying/ready/expired/blocked/error. Auto-notice acknowledgment is not installation consent. |
| User-facing transfer reasons | Denied (401/403/refused), gone (404/410), throttled (429/etc.), timeout/server or network/routing, no space, permission/write failure, corrupt/mismatched/hash, unknown. Raw error remains available in Properties/details; no cookies, credentials, query tokens or raw URLs in background notifications. OS errors may add dynamic text. |
| Retry policy | Optional queue retries only transient 408, 429, 500, 502, 503, 504 plus stalled, timeout, EOF, reset/abort and related network errors. Retry-After within bounds honored. Single-stream interruption can still yield one built-in recovery attempt even with extra retries off; 404 and integrity never loop. Manual ordinary retry, one-connection retry (original eligible), browser-open fallback and verified replacement link are distinct. |

Sources: `frontend/dist/app.js` (statuses, downloadFailureReason), `app_download_failure.go`, `internal/downloader/failure_notice.go`, `queue_retry.go`. The annex below enumerates source-declared messages; dynamic platform/server text is intentionally not a finite list.

## Supported by existing data vs proposed features (approval required)

- **Supported presentation without engine changes:** total measured download speed and real history accumulated in the current window; completed/total bytes and speed-derived ETA when a total exists, dash/unknown otherwise; group explicit numbered names visually using same source/destination and stable matching, individual progress per archive file; estimate remaining bytes from known total; details link copy/open using connected/native primitives where appropriate; queue drag reorder using existing signed single-step move with keyboard alternatives; keyboard and customizable appearance all display-side. Preserve explicit separate one-link start time and hash workflow even if not prominent.
- **No measured available/free disk API** in baseline. A read-only native telemetry binding could provide this without affecting downloads, but until present use “Unknown” and do not claim a capacity comparison. Same applies to verified browser extension installed/connected status: existing integration only reports detection/preparation/registration and incoming handoff.
- **No aggregate app rate limit, per-job rate override, true automatic numeric connection-choice setting, or transfer start-time field**; only shared per-file cap, range/adaptive behavior, and original `createdAt` (label it Added). Do not label `parts.length` as measured live connections; ranges may exceed actual workers and plans can change. Byte ranges are known; no individual range progress/transfer-rate breakdown.
- **No download priorities editable by UI**, cover art lookup, upload statistics, category-generated queues, or after-finish sleep/shutdown. No archive auto-extraction or generic file-type folder rules beyond the installer routing group. Proposed only; ask before adding.
- **No tracked final-file deletion**; Remove cancels/removes app record only and does not delete the completed file. Existing completed action reveals its containing folder. A separate native Open file handler would need trusted path/complete validation; destructive disk deletion requires new explicit consent and test contracts. Neither should masquerade as an existing action.
- **No release-note body in updater response** (can link official release information); the verified ready state proceeds to closing/install after the earlier explicit Download and install consent. Do not fabricate staged/restart-later without implementing and approving a true updater contract change.
- **Timezone picker** can represent supported weekly IANA zones using existing schedule request, subject to runtime timezone data; one-time scheduling is an explicit instant based on the picker’s local date/time, not a new server capability. Timeline is a visualization/editor for these actual values only.
- **Native snap / DPI and accessibility** require a Windows runner; existing Original custom maximize button is not proof of a documented Win11 hover Snap Layout, nor are emulated screenshots proof at 200% Windows scale.

## Baseline verification boundary

Audited source only: renderer, native companions/Windows tray, exposed Wails APIs, persistence and engine types, browser extension and updater. Runtime screenshots, actual Windows scaling and notifications, design switch with in-flight transfer, every translated surface, and V2 parity require separate test results.

## Annex: literal backend errors and dynamic formats

Generated from literal `errors.New` and `fmt.Errorf` call sites in the audited application/engine areas at the baseline commit. Entries without an own screen may be contextual causes wrapped by a friendlier message; keep diagnostics distinct from user guidance. Placeholders describe dynamic or wrapped fields, not display text. Browser extension and renderer notices are covered above; operating-system errors and server response codes cannot be enumerated as a closed string set.

### `app.go`

- `the app is restarting to install an update`
- `engine not ready`
- `only ordinary HTTP(S) download links can be opened in the browser`
- `set a download folder in Settings`
- `file is not completed`
- `Pause or finish active downloads before installing the update.`

### `app_browser.go`

- `invalid browser setup path`
- `could not open the browser extensions page`
- `could not open the extension folder`

### `app_bulk.go`

- `engine not ready`

### `app_native_properties.go`

- `download manager disconnected`
- `invalid download properties operation`
- `the app is restarting to install an update`

### `app_native_review.go`

- `invalid review packet`
- `review packet too large`
- `invalid review action`
- `select at least one download`
- `invalid download folder`
- `unexpected queue`
- `choose one of the displayed queues; create queues in Queues`
- `invalid download selection`
- `The download manager is restarting. Try again after it opens.`

### `app_native_review_windows.go`

- `This review is no longer available.`
- `The download manager is no longer available.`
- `The download manager closed.`

### `app_native_scheduler.go`

- `invalid scheduler data`
- `too many entries for the separate scheduler window`
- `scheduler unavailable`
- `operation is not available in the scheduler`
- `incorrect queue arguments`
- `invalid queue arguments`
- `The download manager is restarting. Try again after it opens.`
- `invalid download page`

### `app_native_scheduler_windows.go`

- `scheduler shell assets unavailable`
- `directory picker unavailable`
- `invalid scheduler operation`
- `scheduler unavailable`
- `invalid scheduler parameters`
- `download manager disconnected`

### `app_properties.go`

- `engine not ready`
- `the app is restarting to install an update`

### `app_queue_manage.go`

- `engine not ready`

### `app_queues.go`

- `engine not ready`

### `internal/browserinbox/inbox.go`

- `invalid or oversized browser links`
- `invalid browser inbox directory`

### `internal/browsersetup/platform_other.go`

- `in-app extension setup is available on Windows`
- `in-app native messaging registration is available on Windows`

### `internal/browsersetup/platform_windows.go`

- `selected browser is not installed in a standard location`
- `unsupported browser`
- `invalid native messaging manifest`

### `internal/browsersetup/setup.go`

- `invalid extension package version`
- `prepare the extension folder first`
- `invalid browser setup directory`
- `invalid bundled native helper`
- `write extension file %s: %w`
- `invalid browser setup file`

### `internal/downloader/bulk.go`

- `pasted text must be at most 1 MiB`
- `review up to %d links at a time`
- `invalid batch duplicate decision`
- `select 1–%d reviewed links`
- `link %d: %s`
- `choose an absolute download folder`

### `internal/downloader/bulk_verify.go`

- `Availability is only checked on public HTTP(S) hosts and standard ports.`
- `another availability check is already running`
- `check 1–%d links at a time`
- `host resolution failed`

### `internal/downloader/duplicate.go`

- `invalid duplicate download decision`
- `%s:%s`
- `%s:-`

### `internal/downloader/engine.go`

- `invalid saved downloads: %w`
- `only HTTP and HTTPS links are supported`
- `invalid URL`
- `destination filename exhausted`
- `SHA-256 must contain exactly 64 hexadecimal characters`
- `invalid schedule; ISO8601 timestamp required`
- `download not found`
- `start this download from Named queues`
- `one-connection retry is available for failed or paused downloads using the original link`
- `simultaneous downloads 1–8, connections per file 1–64, retries 0–5`
- `per-file speed limit must be 0 (unlimited) or 64–1048576 KiB/s`
- `unknown network mode`
- `select no more than %d network adapters`
- `combine mode requires a direct connection; remove the proxy or select System default`
- `select each network adapter only once`
- `proxy must be an HTTP, HTTPS or SOCKS5 URL without credentials`
- `choose a default download folder`
- `the server returned an invalid HTTP response`
- `compressed HTTP response cannot be downloaded safely`
- `%s; the original link could not resume: %s. Saved progress was kept`
- `the server did not return this file with one connection. If the link works only in your browser, open it there`
- `%w. Open the link in your browser if the site requires sign-in`
- `download access refused: %w. If the link only works in a signed-in browser or expired, download in the browser or get a fresh direct link`
- `download link is no longer available: %w. Get a fresh direct link`
- `download request failed: %w`
- `could not connect to the download server through the selected routes: %w`
- `remote file changed; saved data was kept; get a fresh direct link`
- `remote file changed; downloaded bytes were kept; remove and add the download again only if you choose to start over`
- `server cannot safely resume; downloaded bytes were kept; remove and add the download again only if you choose to start over`
- `partial data is not a regular file`
- `partial data exceeds its segment boundary`
- `server cannot safely resume; downloaded bytes were kept`
- `server cannot safely resume; downloaded bytes were kept: %w`
- `exhausted retries`
- `unexpected compressed HTTP body`
- `file validator changed while downloading`
- `%w: unexpected HTTP body length`
- `unexpected HTTP body length`
- `%w: mismatched Content-Range; refusing corrupt file`
- `HTTP response exceeds its byte boundary`
- `incomplete segment: expected %d got %d`
- `final size verification failed; partial segments were retained`
- `SHA-256 mismatch; file was not published. Check the expected hash and add the download again`
- `another file now has this name; existing file and downloaded parts were kept`

### `internal/downloader/mirror.go`

- `alternate server file does not match the trusted SHA-256`
- `the alternate server cannot be safely used; saved progress was kept`
- `no partial bytes are saved; add the alternate link as a separate download`
- `saved byte ranges do not match the original file`
- `saved byte ranges do not cover the expected file size`
- `the alternate server refused the requested bytes; saved progress was kept`
- `the verified file was saved, but download state could not be updated; original saved bytes were kept`
- `alternate server transfer ended early; saved progress was kept`
- `alternate server did not respect its byte range; saved progress was kept`

### `internal/downloader/properties.go`

- `download URL is too long`
- `enter a valid HTTP(S) download URL without credentials`
- `choose an absolute download folder`
- `enter a valid file name without folder separators or reserved characters`
- `choose either keep progress or restart, not both`
- `pause the download before editing; completed downloads cannot be edited`
- `the download is still pausing; try saving again in a moment`
- `the download changed while checking the new link; try again`
- `changing the link or folder would discard partial data; confirm the restart to continue`
- `the download changed; open Properties again`
- `there are no saved bytes to resume`

### `internal/downloader/queue_manage.go`

- `enter a queue name of 1–80 characters`
- `queue not found`
- `a queue with that name already exists`
- `pause this queue and wait for its active downloads to stop first`

### `internal/downloader/queue_read.go`

- `invalid download page`

### `internal/downloader/queue_retry.go`

- `network route stalled while reading the file`
- `single-connection download was interrupted`
- `choose 0–10 automatic retries per file`
- `queue not found`

### `internal/downloader/queue_weekly.go`

- `choose different start and end times`
- `select at least one weekday`
- `select valid, unique weekdays`
- `choose a named time zone`
- `choose a valid time zone`
- `choose a valid 24-hour time (HH:MM)`
- `could not find the next selected weekday`
- `queue not found`

### `internal/downloader/queues.go`

- `enter 1–%d links per batch`
- `download manager is shutting down`
- `the app is restarting to install an update`
- `invalid batch duplicate decision`
- `link %d: %s`
- `enter a queue name of 1–80 characters`
- `choose an absolute download folder`
- `a queue with that name already exists`
- `queue not found`
- `clear the queue schedule before adding more links`
- `choose an absolute installer folder`
- `select 1–8 simultaneous downloads`
- `select 1–%d downloads`
- `clear the destination queue schedule before adding downloads`
- `pause %q and wait for it to stop before adding it to a queue`
- `completed downloads cannot be added to a queue`
- `clear the source queue schedule before moving its downloads`
- `the selected downloads are already in this queue`
- `choose a future %s time`
- `the end time must follow the start time`
- `this queue has no downloads waiting to start`
- `move a download up or down one place`
- `download not found in this queue`
- `download is already at that end of the queue`
- `every selected download must belong to a queue`
- `pause the active downloads and wait for them to stop first`

### `internal/downloader/refresh_link.go`

- `pause the download and wait for it to stop before checking the new link`
- `original file size is unavailable`
- `to keep progress, only change the signing or expiry fields of the original link; keep its server, file path, save folder, and file name`
- `changing download servers requires the trusted SHA-256 supplied when the download was added; saved progress was kept`
- `the original download has no strong file validator; progress was kept but this link cannot be used to resume`
- `no partial bytes are saved on disk; add the new link as a separate download`
- `saved part boundaries could not be verified`

### `internal/downloader/routes.go`

- `no eligible IPv4 network adapter is active; reconnect or check Settings → Connection`
- `combine mode requires a direct connection; remove the proxy or select System default`
- `unsafe redirect`

### `internal/downloader/single_connection.go`

- `invalid or mismatched HTTP byte range`
- `server returned a web page instead of the download`
- `server cannot safely restart multiple saved segments`
- `saved retry data is not a regular file`

### `internal/startup/startup.go`

- `move the app to a local folder before enabling Windows sign-in`

### `internal/startup/startup_other.go`

- `launch at sign-in is only available on Windows`

### `internal/startup/startup_windows.go`

- `could not update the Windows startup entry safely`

### `internal/updater/platform_other.go`

- `in-app installation isn't supported on this platform; use the release page`

### `internal/updater/platform_windows.go`

- `only a regular local Windows drive supports in-app updates`
- `use the release page for this installation`
- `Couldn't refresh the update list. Try again or use Open releases.`
- `the offered version changed; check for updates again`
- `the updater couldn't prepare in time; the installed app was not changed`
- `the updater couldn't verify or prepare the package; the installed app was not changed`
- `invalid staged package file`
- `invalid update staging directory`
- `invalid updater handoff`
- `the running app did not match the update helper`
- `cannot identify the running installation`
- `Could not verify the selected update list. The installed app was not changed.`
- `the installation folder isn't writable; use the standard installer`
- `the installed app's registry entry isn't writable; use the standard installer`
- `the original app did not exit; it was not replaced`
- `the original executable changed while the update was being staged; no files were replaced`
- `the original app was not replaced: %w`
- `automatic rollback failed; recovery files were retained in %s: %w`
- `setup did not complete: %w`
- `setup did not leave the expected installed executable`
- `the new app could not start; the previous app was restored: %w`
- `the new app closed before startup completed`

### `internal/updater/release.go`

- `the published release has no update manifest`
- `invalid stable release`
- `automatic installation isn't supported for this build`
- `duplicate update asset`
- `GitHub did not provide a verified package for this installation`
- `unexpected update manifest redirect`
- `unexpected release asset redirect`
- `invalid update version`
- `update manifest returned HTTP %d`
- `release metadata is too large`
- `update manifest did not contain the expected stable version`
- `invalid package metadata`
- `The update download timed out. Try again or use Open releases.`
- `Couldn't connect to the update download server. Try again or use Open releases.`
- `Couldn't download the update (HTTP %d). Try again or use Open releases.`
- `The update download size didn't match. No update was installed.`
- `The update download was interrupted. Try again or use Open releases.`
- `release package failed SHA-256 or size verification`

## Final visual rebuild parity notes

- The reconstructed title bar keeps the existing native window controls and double-click handler. Ctrl+K and overflow route to the same application commands.
- Downloads keeps selection, select-all, sorting, filters, native details and original actions behind the new card slots. Archive parent expansion is a presentation action; actions remain on individual downloads and do not invent package-level mutations.
- Settings retains the exact supported numeric option sets behind the replacement controls. Proxy stays staged; theme preview remains reversible; interface switching still performs the supported safe restart.
- Queue destination and submit action remain separate in native import. Existing validation, server decisions and scheduled-queue availability are retained. The independent review window preserves Original's launch size; V2 fits the preferred larger review to the actual Windows work area.
- V2 uses the existing updater callback state and official release link. Fixtures must be absent from production builds.
