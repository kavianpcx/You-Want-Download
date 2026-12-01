<div align="center">

# You Want Download

**A compact, free, open-source download manager for Windows.**

Parallel HTTP/HTTPS · Resume · FIFO queue · Clipboard Add URL · Multiple network adapters · Installer and portable

[**Download for Windows**](https://github.com/kavianpcx/You-Want-Download/releases/latest) · [Report a problem](https://github.com/kavianpcx/You-Want-Download/issues) · [MIT License](LICENSE)

</div>

![You Want Download v0.3.0 compact desktop interface: download table, real menus, progress bars, and connections](assets/app-preview-v0.3.webp)

*Screenshot of the actual shipped HTML/CSS interface exercised in Chromium with **sample transfers**, not an image of a live download or a screenshot of the Windows frame. The Windows app uses the **standard OS title bar** with the window icon and minimize, maximize, and close buttons.*

## Download / install

| Windows 10 / 11 x64 | File |
| --- | --- |
| Installer, user-selectable installation folder, Start Menu and uninstall entry | `You-Want-Download-0.4.1-x64-Setup.exe` |
| Standalone portable program, no installation | `You-Want-Download-0.4.1-Portable.exe` |

Get these from [GitHub Releases](https://github.com/kavianpcx/You-Want-Download/releases). Microsoft **WebView2** is required; most current Windows systems have it. Binaries are **not digitally signed**, so Windows SmartScreen may show a warning. No accounts, advertising or telemetry.

**Updating from v0.2, v0.3 or v0.4.0:** quit the old app, then install v0.4.1. Your download history and settings use the same Windows profile location. Jobs with a matching, verifiable HTTP validator can reuse saved parts. Partial transfers without a verifiable validator restart from the beginning. A SHA-256 checksum list is available with the release assets.

## The simple workflow

1. **Copy** a direct `https://...` or `http://...` file URL.
2. Open You Want Download, click **Add URL** (`Ctrl+N`). The URL is **prefilled from the clipboard**, if valid and enabled in Settings.
3. Click **Start download**. The app chooses the filename, destination folder, and connection count from your saved settings automatically.
4. **Advanced options** is optional: change file name, destination, start time, number of connections, or expected SHA-256 for this one file.

There is no continuous background clipboard watcher. The clipboard is read only when Add URL opens (or when you explicitly use **Tasks → Add from clipboard**, `Ctrl+Shift+V`). The app rejects clipboard content that is not a valid HTTP(S) URL. Only HTTP and HTTPS downloads are supported.

## Download settings

The custom title bar has styled minimize, maximize/restore and close controls. Drag the title bar to move the window, double-click it to maximize or restore, and resize it from the window edges. Dropdown menus use a custom dark palette and support keyboard navigation. The compact in-app menu bar has working **Tasks / Downloads / View / Tools / Help** menus.

Under **Tools → Options / Settings**:

| Tab | Options and behavior |
| --- | --- |
| **General** | Auto-fill the Add URL box from clipboard on opening. |
| **Connection** | Save **1, 2, 4, 8, 10, 12 or 16 default connections per file**, choose **System default** or **Combine adapters**, and select available IPv4 network adapters. |
| **Save To** | Default download folder; optionally store downloaded software installers (`.exe`, `.msi`, `.msix`, `.appx`) in their own directory. Does **not** silently install software or change Windows' installed-program paths. |
| **Downloads** | FIFO queue, 1–8 concurrent downloads, a minimum retry budget, and a bandwidth limit per file shared across its connections. |
| **Proxy / SOCKS** | Optional `http://`, `https://`, or `socks5://` proxy URL without credentials. Empty means use proxy environment settings. |

Settings are **persisted** in `downloads.json` and are used by all **new** downloads. Existing files keep the connection count they started with, preventing corrupted partial downloads. Individual tasks can override the default **before** downloading starts.

IDM has additional features (site logins, FTP, browser capture, video integration, category rules, sounds, advanced queue scheduler) that are **not present here**. This is independent MIT-licensed software, not IDM code or a visual copy.

## Use multiple Internet connections

1. Connect Windows to two or more independent Internet links. Wi-Fi plus USB tethering is one example.
2. Open **Settings → Connection → Combine adapters**. Select the adapters you want. Leaving the list unchecked considers up to 16 active IPv4 adapters, including VPNs and virtual adapters.
3. Set **Connections per file** to at least the number of links to use. For ten adapters, choose **10**, **12** or **16**. Start a large direct HTTP(S) download.
4. Select the download and open its details to see how many bytes each route has contributed in the current run.

Each Windows socket uses the IPv4 address and outgoing interface of its assigned adapter. Compatible routes pick up work from a shared queue, so a faster route can download more chunks. A failed chunk can resume on another compatible adapter. The app uses one route when the server only offers a full response or its file version cannot be verified across byte-range responses.

Combining applies to downloads inside the app. It requires a direct IPv4 route through each participating adapter and a server that supports consistent HTTP byte ranges. Use **System default** for explicit proxy downloads. Small files can use fewer connections. Adapters on the same uplink, metered plans and server or connection throttling affect practical throughput. The app uses the system DNS resolver. It does not change Windows routing tables. Actual multi-ISP throughput varies by system and server.

The routing approach was independently implemented. Related open-source projects include [ADM](https://github.com/StrStark/advance-download-manager) and [DualBond](https://github.com/bhutano/DualBond). [OpenMPTCProuter](https://github.com/Ysurac/openmptcprouter) uses a router and VPS for network-wide aggregation.

## Download safety and reliability

- Up to 16 simultaneous HTTP requests per file, with fewer connections for small files and a single stream for non-range servers.
- Pause/resume, restart recovery, scheduled start (per download), download queue and search/filters.
- Partial `.part` files are never exposed as finished downloads. Assembly uses a temporary destination, syncs, and then renames without overwriting an existing target.
- Validates HTTP status, `Content-Range`, body length and a strong ETag or qualifying Last-Modified date before combining byte ranges.
- Does not execute downloaded programs or change Windows installation paths.
- Enter a publisher-provided SHA-256 in Add URL → Advanced options to verify the file before publishing it in the destination folder.

## Build and test

Stack: Go 1.23+ (CI runs Go 1.24), Wails v2, Microsoft WebView2, static JavaScript/CSS UI with no frontend runtime dependencies, NSIS installer. The Windows shell replaces the much larger Electron-based v0.1 and keeps v0.2's compact architecture.

```bash
# Actual HTTP server / filesystem / route integration and data-corruption tests:
go test -race -count=1 ./internal/downloader

# Static UI syntax and Chromium click-through (requires playwright + Chromium):
node --check frontend/dist/app.js
python tests/ui_smoke.py

# Windows-only: after installing Wails CLI and dependencies:
go install github.com/wailsapp/wails/v2/cmd/wails@v2.10.1
wails build -platform windows/amd64 -webview2 embed -o You-Want-Download.exe
```

[GitHub Actions](.github/workflows/release.yml) runs Linux race/UI tests and Windows build checks on pushes and pull requests. Windows installer and portable packages are produced only for a `vX.Y.Z` tag that matches `wails.json`; the release job runs after those checks pass. The UI test exercises navigation, all five top menus, clipboard prefill, a simple Add URL dialog, settings tabs, adapter selection, saving settings, and download actions against a **mocked OS bridge**. The download engine is separately tested with **real HTTP test servers**, including ten independently tagged HTTP clients and a route failure simulation. Neither test invents a measured live dual-ISP acceleration result. A Windows GUI startup/native-caption smoke check runs when the CI runner has an interactive desktop; verify the installer and adapter speeds on real Windows hardware too.

Maintainers: see the [release guide](docs/RELEASING.md) for version and tag steps.

## What this version does not claim

Automatic in-place/differential patch updates, BitTorrent/magnets, browser-wide interception, adaptive video capture, SOCKS credentials, Windows startup integration, and full IDM/FDM feature parity are not available. Please [open an issue](https://github.com/kavianpcx/You-Want-Download/issues) for requests or bugs. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE) — free to use, share and improve. Not affiliated with Internet Download Manager or Free Download Manager.
