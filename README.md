<div align="center">

# You Want Download

<img src="build/appicon.png" alt="" width="76" height="76">

**A compact, free, open-source download manager for Windows and Linux.**

Parallel HTTP/HTTPS · Resume · Named queues · Batch URL review · Verified in-app Windows updates

[**Download the latest release**](https://github.com/kavianpcx/You-Want-Download/releases/latest) · [Report a problem](https://github.com/kavianpcx/You-Want-Download/issues) · [MIT License](LICENSE)

</div>

> **v0.6.4:** [Release notes and verification scope](docs/release-0.6.4.md). Refined selection, speed chart, search, queues, themed dropdowns, native browser Import and media source previews. Actual direct-file downloads and eligible Chromium handoff verified; YouTube acquisition remains unverified, Spotify is metadata-only, SoundCloud and Vimeo public previews do not guarantee downloadable originals.

> **v0.6.3 focused design update:** Refined Smart Download quality and format controls, source-dependent audio/video modes, and file-first queue settings. The v0.6.2 main interface and existing download capabilities are preserved. [Release notes and verification scope](docs/release-0.6.3.md).

> **v0.6.2 verified release:** Exact candidate [`3eaf8967`](https://github.com/kavianpcx/You-Want-Download/commit/3eaf8967d0d3d2784e953257373af91c6c6c97d9) was [published](https://github.com/kavianpcx/You-Want-Download/releases/tag/v0.6.2) with verified checksums. [20 required production outcomes](https://github.com/kavianpcx/You-Want-Download/actions/runs/51450432917) succeeded (16 original jobs plus exact-package [installer](https://github.com/kavianpcx/You-Want-Download/actions/runs/51451182259), [media and mixed review](https://github.com/kavianpcx/You-Want-Download/actions/runs/51451887838), and [textbox](https://github.com/kavianpcx/You-Want-Download/actions/runs/51452319922) recoveries). [Six controlled native playlist cases](https://github.com/kavianpcx/You-Want-Download/actions/runs/51450432961) and [two authorized-source jobs](https://github.com/kavianpcx/You-Want-Download/actions/runs/51450433041) passed. [Release notes and limitations](docs/release-0.6.2.md).

## Two interfaces, one download manager

**Original remains the default for new installations.** Your current interface choice is preserved. To try Version 2, open **Settings > Appearance > Version 2 > Apply and restart**. To switch back, choose **Original** in the same selector and apply the change. Both interfaces use the same download history, queues, and settings.

Version 2 has a compact Downloads toolbar, an adaptive Details panel, and a queue workspace that keeps files and scheduling accessible at small window sizes. The optional browser extension opens the independent native **Import from browser** window directly.

## Windows screenshots — v0.6.2 verified build

Genuine full-resolution native Windows captures from the exact candidate above, using a disposable QA library (100% display scaling). Original and Premium Version 2 remain free alternatives; screenshots do not prove every workflow, environment or media source.

| Original: Downloads | Premium Version 2: Downloads |
| --- | --- |
| ![Original compact download table](assets/ywd-0.6.2/original-downloads.png) | ![Premium Version 2 download list](assets/ywd-0.6.2/v2-downloads.png) |

| Original: licensed original media review | Premium Version 2: licensed original media review |
| --- | --- |
| ![Original media review with publisher original selected](assets/ywd-0.6.2/original-media-review.png) | ![Premium Version 2 media review with publisher original selected](assets/ywd-0.6.2/v2-media-review.png) |

| Collections | Queue timeline and settings |
| --- | --- |
| ![Virtual collections](assets/ywd-0.6.2/v2-collection.png) | ![Queue scheduling](assets/ywd-0.6.2/v2-queue.png) |

### v0.6.2 changes and verification boundaries

- Refined Smart Download intrinsic quality/format controls, media artwork and typography, queue row actions, weekday layout, and aligned Premium Version 2 transfer and Retry controls. Physical native textbox click, typing, editing, pasting and selection verified in four configurations.
- YouTube and YouTube Music live video/audio/playlist downloading remain unverified; controlled playlist fixtures are not provider proof. Spotify is metadata-only, including honest unavailable-content fallback.

- Mixed Files and Media links can be reviewed together and confirmed once. Where the source is Wikimedia Commons, **Original** selects the verified publisher original only; when it cannot be verified, the application explicitly reports that it is unavailable rather than silently substituting a derivative. Other genuinely available formats remain individually selectable.
- Media processing phases, protected source disclosure, collection counts, keyboard-friendly collection actions, the Smart Rule editor, compact queue navigation and file destination controls were refined. Ordinary direct-file downloading remains independent of optional media components.
- Actual licensed Wikimedia Commons original download and Spotify public episode metadata-only resolution passed the authorized Windows and Linux source tests. Spotify audio extraction, universal provider availability, advanced playlist/processing batch formats and all browser authentication/profile scenarios are **not** claimed. Scheduled media jobs and cross-restart draft retry are not promised.
- Actual native Windows installer and portable upgrade, Linux installed direct downloads, targeted browser ownership checks, and both interface styles were tested in CI. Windows files are unsigned in this candidate; do not disable operating-system security. Native DPI evidence is limited to 100%; other scaling configurations are not claimed verified.
- Existing releases and user data remain protected. See the [v0.6.2 release notes](docs/release-0.6.2.md) for detailed scope and limitations.

## Historical Windows screenshots — v0.6.0 verified build

Genuine native Windows captures from exact verified build [`0e85d59`](https://github.com/kavianpcx/You-Want-Download/actions/runs/51225725214), using a disposable QA library. All named CI jobs passed; screenshots do not prove every workflow, environment, or source.

| Original: Downloads | Premium Version 2: Downloads |
| --- | --- |
| ![Original compact download table](assets/ywd-0.6.0/original-downloads.png) | ![Premium Version 2 download list](assets/ywd-0.6.0/v2-downloads.png) |

| Queue timeline and settings | Interface and six-theme gallery |
| --- | --- |
| ![Queue scheduling](assets/ywd-0.6.0/v2-queues.png) | ![Theme and interface selector](assets/ywd-0.6.0/v2-appearance.png) |

A genuine authorized media transfer completed from the [Wikimedia Commons Big Buck Bunny clip](https://commons.wikimedia.org/wiki/File:Big_buck_bunny_ecu.ogv), © Blender Foundation, [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). The candidate verified the publisher SHA-1 and independently computed SHA-256. This is proof of one verified source, not a universal media-provider claim.

![Completed licensed media file in Premium Version 2](assets/ywd-0.6.0/v2-licensed-media-completed.png)

| Inline Smart Add URL (Original) | Inline Smart Add URL (Premium V2) |
| --- | --- |
| ![Original media review](assets/ywd-0.6.0/original-media-inline.png) | ![Premium V2 media review](assets/ywd-0.6.0/v2-media-inline.png) |

![Processed output history](assets/ywd-0.6.0/v2-media-history.png)

### v0.6.0 features and scope

- Optional Media workspace and Smart Add URL use a common link classification and explicit review path. Supported source formats are verified before admission; optional trusted tools are separate from base installation. Protected media, universal service support, arbitrary subtitles and live recording are not advertised. Spotify is recognized without protected audio extraction; provider playlists and scheduled media jobs are not universally supported. Actual original-byte download from the authorized Commons fixture and local generated audio/merge processing were verified; other providers remain source-specific.
- Virtual collections, tags and supported direct-download rules organize records without moving or deleting user files. Batch media review shows inspected items, selected items and source limits explicitly.
- Four traffic modes, real priority scheduling, per-file limits, weekly scheduling, configurable Original columns/toolbar, and optional Mini Mode. A traffic profile is not a system-wide bandwidth quota or gaming latency optimizer.
- Eligible browser link clicks can open one native desktop confirmation by default. Explicit Automatic or Browser-only interception preferences are available; opaque or unsupported requests retain a safe fallback. Browser-specific installation restrictions still apply.

## Historical Windows screenshots (v0.5.39)

| Original appearance | Premium V2 downloads |
| --- | --- |
| ![Original appearance](assets/ywd-0.5.39/original-appearance.webp) | ![Premium V2 downloads](assets/ywd-0.5.39/v2-downloads.webp) |

## Historical Windows screenshots (v0.5.38)

| Original: Appearance | Version 2: Downloads |
| --- | --- |
| ![Original: Appearance](assets/nova-0.5.38/original-appearance.webp) | ![Version 2: Downloads](assets/nova-0.5.38/v2-downloads.webp) |

<details>
<summary>More captures from the published Windows build</summary>

| Expanded archive and Details | Queues and scheduling |
| --- | --- |
| ![Expanded archive and Details](assets/nova-0.5.38/v2-details.webp) | ![Queues and scheduling](assets/nova-0.5.38/v2-queues.webp) |

| Native browser import | Compact Downloads at 800×560 |
| --- | --- |
| ![Native browser import](assets/nova-0.5.38/v2-import.webp) | ![Compact Downloads at 800×560](assets/nova-0.5.38/v2-compact.webp) |

| Version 2: six themes and interface selector | Updates |
| --- | --- |
| ![Version 2: six themes and interface selector](assets/nova-0.5.38/v2-settings.webp) | ![Updates](assets/nova-0.5.38/v2-updates.webp) |

</details>

### Download performance

In the [controlled v0.5.38 connection tests](https://github.com/kavianpcx/You-Want-Download/actions/runs/50681982604), a 1 GB file on a server limited to four concurrent streams had median useful speed of about **102 MB/s with four connections**, **88 MB/s with Auto**, and **73 MB/s with 64 configured connections**. All three read the exact source payload size. These results are specific to the test server; Auto or a lower manual limit can help on constrained servers.

Windows installers are not Authenticode-signed. Check [the release page](https://github.com/kavianpcx/You-Want-Download/releases/latest) for package checksums and browser limitations.

## Download / install

| Windows 10 / 11 x64 | File |
| --- | --- |
| Installer, user-selectable installation folder, Start Menu and uninstall entry | `You-Want-Download-X.Y.Z-x64-Setup.exe` |
| Standalone portable program, no installation | `You-Want-Download-X.Y.Z-Portable.exe` |

Get these from [GitHub Releases](https://github.com/kavianpcx/You-Want-Download/releases). Version 2 is included in stable releases beginning with 0.5.35, but remains off by default. Compare each download against the `SHA256SUMS.txt` on its release page. Microsoft **WebView2** is required; most current Windows systems have it. Binaries are **not digitally signed**, so Windows SmartScreen may show a warning. No accounts, advertising or telemetry.

**Updating from v0.4.3 or older:** quit the app and install or replace it with the current release once. Starting with v0.5.0, compatible Windows Setup and Portable copies can use **Updates → Check for updates → Download and install**. Starting with v0.5.3, the Windows installation can also offer an available update in a bottom-corner prompt. Choose **Update** to proceed or **Not now** to dismiss it. Pause or finish open downloads before restarting. The app verifies the official GitHub package before closing; old history/settings share the same profile. Linux and unsupported Windows layouts retain the release-page option.

### Linux (Debian / Ubuntu, x64)

Version-tagged releases built from commits containing the Linux release workflow include `You-Want-Download-X.Y.Z-linux-amd64.deb`. It targets Debian 12+ and Ubuntu 22.04+ and declares GTK3, WebKit2GTK 4.1, and `xdg-utils` as package dependencies. Install a downloaded package with:

```bash
sudo apt install ./You-Want-Download-X.Y.Z-linux-amd64.deb
```

The Linux build supports regular downloads. Selecting multiple adapters does not guarantee traffic will use each selected route; use **System default** unless your Linux routing policy is configured for source-based routing. Linux ARM64 and other package formats are not included yet.

## The simple workflow

1. **Copy** a direct `https://...` or `http://...` file URL.
2. Open You Want Download, click **Add URL** (`Ctrl+N`). The URL is **prefilled from the clipboard**, if valid and enabled in Settings.
3. For one link, click **Start download**. For several URLs pasted together (even in surrounding text), review which links to keep, choose a folder if needed, and start the selected downloads directly. No named queue or schedule is required.
4. **Advanced options** is optional: change file name, destination, start time, number of connections, or expected SHA-256 for this one file.

**Check links** is optional. It requests headers for eligible public links; no file is downloaded. A server that rejects HEAD, requires a browser login, or cannot be reached is shown as unconfirmed, not automatically marked invalid. Private-network links are not probed.

There is no continuous background clipboard watcher. The clipboard is read only when Add URL opens (or when you explicitly use **Tasks → Add from clipboard**, `Ctrl+Shift+V`). The app rejects clipboard content that is not a valid HTTP(S) URL. Only HTTP and HTTPS downloads are supported.

### Schedule a named queue

Under **Queues → Schedule**, choose **Once** or **Repeat on selected days**.
Then check **Start downloads at** and set the date or weekdays and time, and/or check
**Stop downloads at** and set a stop time. Mode selection alone does not schedule downloads.
Click **Save schedule** to apply the change.

## Download settings

The custom title bar has styled minimize, maximize/restore and close controls. Drag the title bar to move the window, double-click it to maximize or restore, and resize it from the window edges. Dropdown menus use a custom dark palette and support keyboard navigation. The compact in-app menu bar has working **Tasks / Downloads / View / Tools / Help** menus.

Under **Tools → Options / Settings**:

| Tab | Options and behavior |
| --- | --- |
| **General** | Auto-fill the Add URL box from clipboard on opening. |
| **Connection** | Save **1, 2, 4, 8, 10, 12, 16, 24, 32 or 64 connections per download**, choose **System default** or **Combine adapters**, and select available IPv4 network adapters. Fresh installs default to 8. Above 16, the app ramps up only for large files with verified byte ranges and no speed limit. The same setting applies to existing downloads when started or resumed. When a host rejects parallel requests but a normal download is verified, retry automatically with one connection without changing the app setting. |
| **Save To** | Default download folder; optionally store downloaded software installers (`.exe`, `.msi`, `.msix`, `.appx`) in their own directory. Does **not** silently install software or change Windows' installed-program paths. |
| **Downloads** | FIFO queue, 1–8 concurrent downloads, a minimum retry budget, and a bandwidth limit per file shared across its connections. |
| **Proxy / SOCKS** | Optional `http://`, `https://`, or `socks5://` proxy URL without credentials. Empty means use proxy environment settings. |

Settings are **persisted** in `downloads.json` and are used by all **new** downloads. Existing files keep the connection count they started with, preventing corrupted partial downloads. Individual tasks can override the default **before** downloading starts.

**Windows startup and updates:** Enable **Start with Windows** in **Settings → General** to launch the app at sign-in. If the app is minimized or in the tray when an update is found, Windows can show a small notification. Clicking it shows the confirmation card without switching to Updates. Nothing installs unless you choose **Update now**.

**Appearance and language:** Both interfaces support Classic, Cinema, Light, Pink, Matrix, and Pure Black and ten languages: English, فارسی, Español, Türkçe, العربية, Français, Deutsch, 日本語, 한국어, and 简体中文. V2 mirrors its interface for Persian and Arabic while preserving readable filenames, paths, and URLs. Original keeps its existing layout and save flow.

**Windows file icons:** The download list uses the icons registered in Windows for extensions like RAR, ZIP, HTML, and EXE. The exact icon depends on your installed file associations. The app does not open downloads or fetch logos from websites. If the system icon is unavailable, the built-in type icon stays visible.

**Working with the download list:** Use the Pause or Resume icon on a file without selecting it first. To act on several files, tick their boxes, Ctrl-click individual rows, or Shift-click a range. Right-click a file (or choose its **More actions** button) for **Open folder**, **Remove**, or **Add to queue**. In **Queues → Files in the queue → Add downloads**, search by file name and use **Select this page** or choose files individually. Completed files are excluded. Your selections stay checked across pages and searches; use **Clear selection** to reset. Import pauses running files and keeps their partial data. Reorder what starts next, set 1–8 simultaneous downloads and choose **Start**. The app-wide limit still applies. Reordering does not interrupt files already downloading.

**Add URL** shows your saved download folder and connections. **Choose another folder** overrides only that operation; it does not change Settings. Without an override, separate installer-folder routing still applies if enabled.

**Disk usage:** Links held in a queue create only history records, not download files or reserved file space. On Windows the app keeps this compact index in your profile, usually on C:. The payload, temporary parts, and any assembly file stay in the selected destination folder. Choose a folder on another drive under **Settings → Save To** to keep download data off C:; change the separate installer folder too if enabled. A completed entry remembers the final file’s path, not another copy. During multipart assembly the destination drive can temporarily need additional space.

**Resume after closing the app:** Unfinished downloads resume from saved parts when the server supports byte ranges and the file has not changed. Downloads you explicitly paused stay paused. If the origin no longer supports resuming that exact file, the app leaves the partial bytes and explains why it cannot continue safely.

**From the browser:** Right-click a single link and pick **Download with You Want Download…**. The app receives the URL without copying from the clipboard and shows its Add URL confirmation. Nothing is downloaded before you choose **Start download**. For multiple links, select them on the page and use the extension’s floating toolbar. It shows the number of unique links detected in that selection and opens the separate native **Import from browser** window directly. Review up to 200 links, then choose which to start or add to a queue.

See [named queues and selected-link review](docs/named-download-queues.md), [optional browser setup](docs/browser-extension.md) and [the IDM feature comparison](docs/feature-comparison.md). Start the optional browser setup from app Settings. The app supplies the extension; the browser still requires you to approve loading it. Browser integration does not intercept unrelated downloads. This is independent MIT-licensed software.

## Use multiple Internet connections

1. Connect independent Internet links in your operating system before opening the app. A simple setup is modem A over Ethernet and modem B over Wi-Fi. For multiple Wi-Fi networks, use one adapter per network (for example a USB Wi-Fi dongle). The app cannot connect a Wi-Fi adapter to another network.
2. Open **Settings → Connection → Combine adapters**. Keep automatic selection to consider up to 32 current IPv4 adapters, including VPNs and virtual adapters. No address is stored. To clear an existing manual filter, click **Use automatic selection**, then **Save settings**. If a route breaks during a download, the app briefly checks for a changed interface or address and retries once using the new routes if available. Resuming saved bytes still requires verified range support.
3. Start large direct HTTP(S) downloads. For one file, set **Connections per file** to the number of links you want to use, up to 32. The app can use fewer per file, and rotates each download’s initial requests across eligible links.
4. Select the download and open its details to see how many bytes each route has contributed in the current run.

Each Windows socket uses the IPv4 address and outgoing interface of its assigned adapter. Compatible routes pick up work from a shared queue, so a faster route can download more chunks. A failed chunk can resume on another compatible adapter. The app uses one route when the server only offers a full response or its file version cannot be verified across byte-range responses.

Combining applies to downloads inside the app. It requires a direct IPv4 route through each participating adapter and a server that supports consistent HTTP byte ranges. Use **System default** for explicit proxy downloads. Small files can use fewer connections. Adapters on the same uplink, metered plans and server or connection throttling affect practical throughput. The app uses the system DNS resolver. It does not change Windows routing tables. Actual multi-ISP throughput varies by system and server. Two radios on the same internet line do not create a second uplink. To confirm both are contributing, inspect per-adapter bytes during a large range-capable download; compare A, B and A+B for the same file and verify its checksum.

The routing approach was independently implemented. Related open-source projects include [ADM](https://github.com/StrStark/advance-download-manager) and [DualBond](https://github.com/bhutano/DualBond). [OpenMPTCProuter](https://github.com/Ysurac/openmptcprouter) uses a router and VPS for network-wide aggregation.

## Download safety and reliability

- Up to 32 simultaneous HTTP requests per file and up to 64 parts for eligible large files. Small files can use fewer connections; non-range servers use a single stream. More parts help balance work, but do not guarantee higher speeds.
- Pause/resume, restart recovery, scheduled start (per download), download queue and search/filters.
- Partial `.part` files are never exposed as finished downloads. Assembly uses a temporary destination, syncs, and then renames without overwriting an existing target.
- Validates HTTP status, `Content-Range`, body length and a strong ETag or qualifying Last-Modified date before combining byte ranges.
- Ordinary downloads never execute programs automatically. Only the explicit in-app Windows update action can run this app’s own verified Setup or Portable update.
- Enter a publisher-provided SHA-256 in Add URL → Advanced options to verify the file before publishing it in the destination folder.

## Build and test

Stack: Go 1.23+ (CI runs Go 1.24), Wails v2, Microsoft WebView2 on Windows, GTK3/WebKit2GTK 4.1 on Linux, static JavaScript/CSS UI with no frontend runtime dependencies, and an NSIS installer on Windows.

```bash
# Actual HTTP server / filesystem / route integration and data-corruption tests:
go test -race -count=1 ./internal/downloader

# Static UI syntax and Chromium click-through (requires playwright + Chromium):
node --check frontend/dist/app.js
python tests/ui_smoke.py

# Windows build:
go install github.com/wailsapp/wails/v2/cmd/wails@v2.10.1
wails build -platform windows/amd64 -webview2 embed -o You-Want-Download.exe

# Linux Debian/Ubuntu x64:
sudo apt install build-essential pkg-config libgtk-3-dev libwebkit2gtk-4.1-dev
wails build -platform linux/amd64 -tags webkit2_41 -o You-Want-Download
```

[GitHub Actions](.github/workflows/release.yml) runs Linux engine/UI tests and Windows downloader tests on branch pushes and pull requests into `main` or `master`. A matching `vX.Y.Z` tag runs those checks first, then builds Windows and Linux release assets in parallel before publishing them together. The Linux package targets Debian 12+ and Ubuntu 22.04+ x64. The UI test exercises navigation, all five top menus, clipboard prefill, a simple Add URL dialog, settings tabs, adapter selection, saving settings, and download actions against a **mocked OS bridge**. The download engine is separately tested with **real HTTP test servers**, including ten independently tagged HTTP clients and a route failure simulation. Neither test invents a measured live dual-ISP acceleration result. Windows installer behavior and Linux desktop integration still need field testing on their target systems.

Maintainers: see the [release guide](docs/RELEASING.md) for version and tag steps.

## What this version does not claim

Differential patch updates, BitTorrent/magnets, browser-wide interception, adaptive video capture, SOCKS credentials and full IDM/FDM feature parity are not available. Please [open an issue](https://github.com/kavianpcx/You-Want-Download/issues) for requests or bugs. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE) — free to use, share and improve. Not affiliated with Internet Download Manager or Free Download Manager.
