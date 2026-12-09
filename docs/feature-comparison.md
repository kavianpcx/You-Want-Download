# Download-manager feature scope

You Want Download is independent MIT-licensed software. These capabilities are
tracked against the official [IDM feature overview](https://www.internetdownloadmanager.com/features2.html)
and [download and browser integration guide](https://www.internetdownloadmanager.com/support/using_idm/starting.html).
A matching use case does not imply a matching implementation or measured speed.

| Use case | Project scope |
| --- | --- |
| Everyday workflow | The app groups Add URL, Resume, Pause, Open folder and Remove in one command bar, with status filters, file types and search. Named queues stay one click away. The visual design is independent. |
| Direct HTTP(S) downloads, parallel connections and resuming | Already supported. Generating ranges and resuming depend on server support and file validation. |
| Speed limits, retries, search, separate installer folder and proxy settings | Already supported within the documented settings. SOCKS authentication and site-login profiles remain separate. |
| Select and review a group of links, choose a folder and save to a named queue | Add URL recognizes multiple links, lists duplicates, optionally checks public links, and starts the chosen downloads immediately. The separate named-queue review remains available. Review/check does not start file transfers. |
| Start one queue or schedule a queue | New one-time schedule. When the app is not running or the computer sleeps, the schedule is handled when the app can run again. It does not wake the machine, shut it down or synchronize remote websites. |
| Windows Setup and Portable updates from inside the app | Supported for compatible Windows installations after an explicit click. Older versions without this feature need one manual upgrade. Managed installs and Linux packages still use manual/platform updates. |
| Selected-link browser handoff | Separate opt-in Chromium extension. Selected links are reviewed before queuing. Not browser-wide interception and not a Chrome Web Store release. |
| Site grabber, recursive offline mirroring, periodic site synchronization, FTP, authenticated-cookie pickup, media/stream capture, categories by site and recurring queue policies | Not included. These are separate features, not implied by direct-link capture. No DRM or access-control bypass. |

## Windows workflow audit

Compared with the official [main window](https://www.internetdownloadmanager.com/support/using_idm/using_idm.html),
[queue controls](https://www.internetdownloadmanager.com/support/idm-scheduler/idm_queues.html),
[Scheduler](https://www.internetdownloadmanager.com/support/idm-scheduler/idm_scheduler.html), and
[Options](https://www.internetdownloadmanager.com/support/using_idm/options.html) guides.
This is a documentation and project-code comparison, not a side-by-side performance benchmark.

| Workflow | Available in this branch | Still different |
| --- | --- | --- |
| Main download list | Sort visible downloads by name, size, progress, status, speed, or connections; click again to reverse and a third time to restore default order. Sorting does not change queue priority. Keyboard selection follows the visible order. | Column picker, resizable columns, and custom toolbar layout. |
| Download properties | View the source, destination and name from right-click or the details panel. Pause to edit. Rename without losing partial bytes; explicit confirmation is required to restart after changing source or folder. | Per-download descriptions, secure credential profiles, and a browser-driven refresh flow for expired links. |
| Queue controls | Create an empty queue, assign pending files, set concurrency, reorder, and start or stop one queue. Stop preserves bytes and clears that queue’s pending start. Right-click removes a download from its queue without deleting the record or saved bytes. | Main toolbar queue shortcuts, drag-and-drop between queues, and richer queue management. |
| Scheduling | One-time start, manual start/stop, and delayed execution when the app is next running. | Repeating days and times, end times, Windows startup/wake behavior, and post-download actions. |
| Folder organization | Global default, one-time override, separate installer folder, file-type filters. | User-defined categories with folder and extension rules. |
| Browser integration | Optional Chromium extension sends reviewed links to the desktop app. | Browser-wide handoff, additional supported browsers, and authenticated download flows. |
| Advanced transfers | HTTP(S), verified resume when supported, parallel connections, retries and speed limit. | FTP, site mirroring, synchronization queues, and other advanced IDM tools are distinct projects. |

Do not treat matching labels or layout as proof of feature parity.
