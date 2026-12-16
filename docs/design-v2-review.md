# Design Version 2 — review build, not a release

Original stays the default and retains its menus and commands. The review build uses the same downloader engine, job history, queue store, preferences, and updater. Switching designs saves the choice, performs the normal safe shutdown, and relaunches. Downloads resume when validation permits; manually paused ones remain paused. The native watchdog falls back to Original if V2 cannot finish loading. No release workflow is run by the QA branch.

## Design changes

- Centered Ctrl+K command palette and a compact overflow entry replace the five visible menus in V2. Existing actions remain available through their original command handlers. Links entered in the palette are staged for review, never downloaded on Enter alone.
- Real speed samples and overall transfer metrics replace sample cover art. Explicit numbered archive volumes are grouped by name, directory and source. Individual controls and the virtual list remain.
- The Details drawer overlays at medium/compact widths and docks when wide. Full filenames, paths, source links and original failure diagnostics are retained.
- Browser review, Add URLs and Queues retain the original controllers. Queues have a full-page surface, drag reorder and an overnight schedule preview; keyboard move controls remain.
- Five searchable Settings sections use ordinary autosave, explicit proxy Apply, and reversible theme preview. Six palettes, a native-name language selector and mirrored Persian/Arabic are available. English base strings and existing translation gaps are not replaced with machine-invented data.

## Proposed features — not enabled

- Free-space readout/comparison, one global throughput cap, per-job rate override, Auto connection count, and automatic archive extraction.
- Safe, explicit open-file and delete-from-disk actions. For now, keep Open folder and confirmed removal from the list; do not delete the payload.
- An extension connection heartbeat, embedded release-note body, and a separate, persistent restart-ready update stage are not exposed by the current backend.
- True transfer-start time, live socket count and bytes per *network* segment are not exposed. Archive bars use real bytes from each separately downloaded archive file; Connections shows a known mode/plan or an em dash.
- Optional post-download sleep/shutdown, priority, category automation, upload metrics and cover art were not implemented.
- Native Windows Snap Layout hover and restoring custom geometry on mixed-DPI multiple monitors are not established. The existing draggable/maximize behavior is retained. Browser effective viewport tests do not establish native monitor behavior.

The baseline action and error inventory is in [design-v2-inventory.md](design-v2-inventory.md). A Windows run produces review screenshots from the actual Wails WebView2 application with synthetic fixtures, not a published installer. Effective viewport and device scaling are exercised separately from the native desktop.
