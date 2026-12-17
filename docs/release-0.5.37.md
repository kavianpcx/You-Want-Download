# You Want Download 0.5.37

**Original remains the default for new installations.** Updating keeps your current interface choice. To try Version 2, go to **Settings > Appearance > Version 2 > Apply and restart**. Choose **Original** in the same selector to switch back.

- **Downloads and Details:** A simpler Filters and Sort panel, clearer live progress and file metadata, and better spacing for multipart archive rows. The Details inspector docks beside the list at wider sizes and opens as a drawer in compact windows.
- **Queues, Settings, and Updates:** Queues keep files front and center, with scheduling in a separate compact view when space is tight. Appearance shows all six themes in an adaptive grid. Updates focuses on the installed version and the current update state.
- **Browser import and Properties:** Review selected links in the independent native window, including partially selected multipart packages and batches of up to 200 links. Unknown sizes remain marked unknown. File icons still follow Windows associations, and completed files can still open genuine Windows Properties when present.
- **Performance and localization:** Removed unchanged download-history broadcasts when no transfers are active, while keeping scheduler timing and progress notifications for active transfers. Corrected Persian and Arabic download summaries.

In a [controlled pre-release Windows benchmark](https://github.com/kavianpcx/You-Want-Download/actions/runs/50071375972), median settled process-tree CPU equivalents fell from **2.72% to 0.40% of one logical core** with an empty history, and from **46.67% to 0.79%** with 10,000 paused downloads. For the 10,000-item case, median tree working set fell from **572.35 to 433.85 MiB** and private bytes from **325.51 to 191.59 MiB**. Each comparison used six valid pairs against the clean public v0.5.36 executable, with 30 seconds to settle followed by a 60-second sample. These were measurements of the approved QA build on a hosted runner, not of the production artifacts or general Windows performance.

Compare your files with **SHA256SUMS.txt**. Windows binaries are not digitally signed and may trigger SmartScreen. Native layout behavior can vary with display scaling and file associations.
