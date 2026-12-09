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
