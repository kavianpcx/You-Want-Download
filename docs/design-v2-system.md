# You Want Download — V2 presentation system

V2 is opt-in. The Original interface remains the default. V2 constructs its own shell groups, rendered download cards, inspector, settings layouts and review layouts while retaining existing button nodes, controls, configuration, localization and command handlers. It does not duplicate the engine or make unsupported mockup controls interactive.

## Isolation and diagnosis

The prior V2 overrode colors but still reused Original dimensions and type selectors. For example, styles.css assigned table headers 9.5 px/750, filenames 11.7 px/680, meta 10 px, body rows 11.5 px, and buttons weight 650. V2 had late theme-dependent overrides and some broad typography aliases that left descendants at conflicting sizes. The rebuilt view no longer presents the classic grid header as its primary structure. Existing controls are moved, not copied, where this preserves listeners and native semantics. The independent browser review WebView imports the same primitives stylesheet from the app's local asset handler.

Styles are scoped to `html[data-interface-design="v2"]`. `design-v2.css` owns semantic theme/geometry tokens and `design-v2-system.css` holds shared controls and shell layout. Presentation modules own their view structure. No new framework, remote font requests or network assets. The Windows review exports actual WebView computed styles for diagnosis; Linux Chromium does not establish Windows typography or DPI behavior.

## Core tokens and targets

| Contract | Classic value / target |
|---|---|
| Background / surface / elevated | `#0E0F13` / `#16181E` / `#1E2129` |
| Primary / secondary / muted | `#F4F5F7` / `#A3A9B6` / `#737B8C` (muted for quiet, nonessential copy) |
| Accent / white-label fill / border | `#4C7DFF` / `#315FDC` / white at 8% opacity |
| Success / warning / error | `#34C98B` / `#EAB54A` / `#EF6464` |
| Typography | Segoe UI Variable, Segoe UI, system/local-script fallbacks; metrics 32/600; page heading 24/600; row labels 14/500; controls 13/500; secondary 12–13/400 |
| Geometry | 52 px chrome, 216 px rail (64 compact), 200 px settings rail, 320 px docked inspector (overlay below 1280), 38 px status bar, 36 px control, 64 px row, 40 px member |
| Space / radius / motion | 8 px base with 4 px in compact slots; 8/12/16 px radii; 150 ms, respects reduced motion |

RTL uses logical grid placement and explicit technical-text direction for transfers, filenames, URLs and paths. Artwork, priorities, free disk space, exact sockets/timestamps and updater behavior that does not exist are not copied from the mockups.

## Component inventory

| Primitive | Implementation |
|---|---|
| PrimaryButton, SecondaryButton, IconButton | Scoped role classes and shared CSS. Includes focus, disabled, busy and pressed styling; keeps genuine buttons. |
| TextInput, SearchInput, Select, Checkbox | Shared scoped field and semantic native controls; localized labels, per-screen validated values and preserved keyboard behavior. |
| SegmentedControl, Toggle, NumberStepper | Pressed/selected semantic controls, real checkbox toggles, backed settings options and explicit numeric boundaries. |
| StatusPill, ProgressBar, SegmentedArchiveProgress, SpeedChart | Filename/transfer presentation in Downloads; semantic state labels and real metrics. Each archive segment is an archive member, not a worker socket. |
| NavigationItem, SectionHeader | Fixed V2 shell rail and shared title/control hierarchy. Existing shortcuts and app overflow route to original commands. |
| SettingsRow | Settings rebuild preserves real controls and persistence. Compact folder/proxy groups use stacked field rows without inherited fixed heights. |
| QueueCard | Compact queue identity and status with natural width; existing queue controller, reorder and schedule. |
| DownloadRow, ArchiveChildRow, DetailsPropertyRow | Reconstructed card slots and full filename inspector. Virtualization and overlay maintained. |
| Dialog | Shared rounded visual shell for in-app review; independently owned native browser review window shares controls and tokens. |
| Tooltip, EmptyState, Toast | Themed explanatory surfaces; status/announcement controls use existing data and semantics. |

See the action-parity inventory and unsupported feature notes for capability boundaries. Real Windows screenshots and exact computed metrics are release-independent review artifacts.
