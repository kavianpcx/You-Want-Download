# Premium V2 visual identity, interaction and QA

This pass follows the separately captured Final Visual Rebuild (Windows run 49879603211). It is only for the existing QA branch. Original is the default. Shared controller commands, persisted settings, languages and the download/verification engine remain in place. The local SVG outlines are original project artwork: no CDN, icon package or third-party marks were imported. The product mark shown in the title bar was retained. No release, tag, bump or release-branch merge.

## Icon inventory and replacement map

| Surface | Retained/replacement semantics | Implementation and verification |
|---|---|---|
| Title bar, navigation and footer | Existing product mark; line minimize, maximize/restore and close; magnifier; horizontal ellipsis; grid for all, download for active, circle-check for completed, circle-alert for failed, layers for queues, gear for settings, refresh for updates, download for transfer summary | Local symbol sprite, 20 px navigation; current selection is also conveyed by text and ARIA; actual desktop frame and native controls retained |
| Download cards | File outlines for ZIP, RAR, 7z, split child, parent package, executable/installer, ISO, PDF, text, photo, video, audio and unknown; restrained class colors; download/clock/pause/check/alert state badges; pause/play, retry arrow, ellipsis | Vector fallbacks are intentional in V2 so the family stays coherent; Original retains OS associations. Chromium tests assert icon IDs and file names, including mixed-direction suffixes |
| Downloads header and list controls | Magnifier, list filter, order direction, plus/add URL, pause/play, select-all checkbox, empty library/download or status-specific icon | Existing accessible control and keyboard bindings; status is never inferred from color alone. Numeric transfer samples remain genuine |
| Details and context menu | File identity, network range/stream, timer, queue, folder, link, integrity/check, copy, external link, error/alert, retry, properties, remove | Reused outline symbols, order follows real actions. The Properties command uses the existing surface and retains copyable technical details. No extra backend actions |
| Settings | Gear, palette, download, folder, globe, Windows startup, clipboard, extension puzzle, languages, network/gauge, proxy shield, Wi-Fi/adapters, browse, minus/plus stepper, theme swatches and saved/error indicators | Sprite with 20–24 px semantic row glyphs and local fallbacks; purpose and localization precede visual styling |
| Queues and schedule | Layers/folder identity, ellipsis for edit/remove, start/stop, grip, arrow move, trash, calendar-clock, marked schedule interval/weekday state | Genuine queue status only. Visible insertion marker follows actual pointer position; keyboard move actions use existing handlers. Timeline is explanatory, not fake draggable handles |
| Updates | Refresh/check, genuine status icon for current/checking/available/downloading/verifying/verified/failure/unsupported, external official release link, existing install/download | Installed and available versions remain separate. State-controlled test numbers are marked as fixtures; no production version invented |
| Native browser import, Add URL | Link/download header, folder browse, file category, group expand/collapse, three-state checkbox, optional validation, queue/start/cancel and review counts | Shared primitives and local companion vector assets; independent native window preserved; hover, selection and disabled feedback share tokens |
| Feedback, tooltip and overlays | Semantic info/check/alert, separate status copy, visible focus, themed chrome and filename tooltips, calm modal/backdrop | Keyboard and pointer labels use existing real controls/copy; status events do not generate new repetitive toasts. Native OS menus outside the WebView are not restyled |

## Shared interaction specification

- 120 ms visual hover/press, 150 ms controls, 190 ms dialog entrance, 205 ms inspector entrance and restrained mobile/compact overlay. No exit delay blocks the next action. Menus and tooltips fade/translate a few CSS pixels; no decorative motion runs while idle.
- System reduced-motion sets durations to zero. A Windows runner may not expose or relay that setting into WebView2; its exact result is in the machine-readable limitations, separately from Chromium media-emulation checks.
- Shared focus outline, accessible names, semantic native checkbox/radio/input behavior and three-state selections. V2 checkboxes render an SVG mask and return to native appearance in Windows forced colors; the native assistive-technology contract is not replaced.
- Progress interpolates between real values only. A numeric-only update changes the text/width of existing visible cards. Structural changes preserve the existing virtualized path and item actions. No periodic animation of the whole list.
- Queue reorder uses before/after insertion rather than arbitrary offsets; controls remain keyboard reachable. No changes to scheduling units, constraints or update authorization.
- Rates, sizes, counters and ETA use tabular numbers. Names, links, paths and extensions remain isolated in RTL; a full filename is retained in Details and the themed tooltip. Long literal errors are not used as the list's primary caption.

## Visual failure tests and limits

| Target | Prior visual/behavior cause | Change and verification target |
|---|---|---|
| Generic/missing icons | Original system associations and format-agnostic icons mixed with UI status symbols | 13 V2 identity/glyph categories; shared outline/action sizes; compare Downloads, inspector, settings, schedule and companion in real captures |
| Repainting during transfer | Numeric progress shared the same DOM-replacement path as structural changes | Stable mounted card identity verified during three overlapping simulated transfers; unchanged virtualization exercised with more than 1,000 items. Native loopback connection/transfer evidence is separate. This is not a native CPU/GPU or input-latency benchmark |
| Long mixed-script values | Ellipsis and numeric width competed with primary columns | 800/1440 tests with affected names, selected suffix, accessible full label, and native capture with long path/source/error. Compare browser import and QA native screenshot report |
| Default-looking checkbox and menus | OS/CSS controls used competing shape and color rules | Shared compact fields, 17 px checkboxes, branded semantic controls, stable focus and unobtrusive contrast. Native menu and hover captures are reported separately |
| Unclear state changes | No common motion or state grouping | Short, purpose-specific entrances; genuine feedback and motion preference; native recordings when captured and marked as sampling, never FPS measurements |
| Queues and schedule | Unclear insertion target and weak active interval | Distinct real schedule endpoints, checked weekday chips, real active/stopped labels, before/after marker and keyboard alternative |
| Unusable empty or failed UI | All categories inherited one generic no-result presentation | Intentional status-specific empty text; visible recovery, technical details accessible separately. No fake loading delay |

An app that passes visual checks is not automatically approved. Independent native 125%/150% DPI, Snap Layout/mixed monitors, exhaustive localized text and screen readers, idle CPU/GPU benchmarking and installation of an actual updater package should not be inferred from this review. A future scoring sheet must separate subjective judgment, measured evidence and not-verified items.

## Controlled progress workload

`tests/design_v2_progress_perf.py` compares the same Chromium app with the numeric patch disabled/enabled, 1,030 items, four active transfers and 30 measured synchronous update samples each after four warmups. In one cloud run, 19 rows stayed mounted in both cases; list-level child mutations went from 30 to zero. Median synchronous event work went from 33.10 ms to 3.25 ms, with a 45.3 ms → 4.2 ms sample p95. This is a local headless Chromium comparison, not a native Windows CPU/idle/resource/latency claim. The machine sample in the review ZIP gives the measured values.
