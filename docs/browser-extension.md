# Optional Chromium browser extension

The extension gives you a **Send link(s) to You Want Download** context menu. It is not installed with the desktop app. It reads links within your highlighted selection only when you choose the menu action. It does not read browsing history, monitor downloads, or download anything automatically. No extension store listing or proprietary browser integration is required to try the unpacked prototype.

1. Open `chrome://extensions` in Chromium/Chrome (or `edge://extensions` in Edge), enable **Developer mode**, and choose **Load unpacked**. Select the repository's `browser-extension` directory. Only load an unpacked copy from a source you trust.
2. Right-click a link, or highlight a group of links or plain HTTP(S) URLs and right-click the selection. Choose **Send link(s) to You Want Download**.
3. Review the browser tab and click **Copy link for desktop** beside the desired URL. This replaces the clipboard only when you click it. Switch to You Want Download, choose **Add**, and review the prefilled URL (or paste it if clipboard autofill is off). Only submit in the desktop app when ready.

On restricted pages where the browser prevents reading the selection, right-click one link directly or select plain HTTP(S) URLs. The prototype lists up to 20 links; the clipboard fallback handles one at a time. Authenticated browser-only files may not work: the extension does not forward cookies, credentials, or request headers. URLs containing private tokens are shown and copied like other URLs; avoid sharing them or using clipboard synchronization when sensitive.

The extension uses context menus, session memory, and the optional native messaging connection. The newest menu request replaces the previous stored request, and the extension's session state does not persist across browser restarts. Already opened review tabs retain their rendered links until closed. Clipboard handoff does not need a native helper or local port.

## Set up from the Windows desktop app

1. Open **Options → General → Browser integration**, or use the one-time setup banner.
2. Select your installed Chrome or Edge and choose **Prepare and open browser**. You Want Download extracts its bundled extension into a stable, user-owned folder. When the build includes the bundled native helper, the app registers direct handoff for that browser only. It does not change browser policy or install the extension itself.
3. In the browser's Extensions page, enable **Developer mode**, choose **Load unpacked**, and select the folder shown in the app. **Copy folder path** is available if you need it. Follow the browser's own warnings or permissions. A managed browser may not permit unpacked extensions.

No separate archive or command line is needed for Windows builds that include the helper. Chrome and Edge control extension installation; there is not currently a store listing. To disable the integration, remove the extension in your browser. You can also remove the selected browser's native messaging registration shown below.

## Enable direct handoff (optional, manual local install)

Direct handoff goes through Chrome/Edge Native Messaging, not a localhost server. The helper accepts an allowlisted extension origin and a single bounded message, validates the selected HTTP(S) URLs without opening them, and puts the newest batch in the current user's local desktop inbox. It never uses browser cookies or starts a download. The desktop app needs the matching inbox review feature. Switch to it after sending, or open it within 15 minutes. A newer handoff replaces the older pending batch; an expired batch is discarded on reading. If desktop review cannot be reached, the clipboard instructions above work independently.

On Windows, the optional browser ZIP in Releases already includes the extension and a compiled host; copy the host executable into the location below instead of the Go build step. You can also build from source with Go 1.23 or later. Keep the executable and manifest in a stable location owned by your user. The helper's `--manifest` command prints a manifest using its trusted absolute executable path, or writes UTF-8 directly to a supplied output path.

**Windows (PowerShell):**

```powershell
$dir = "$env:LOCALAPPDATA\YouWantDownload\browser-host"
New-Item -ItemType Directory -Force $dir | Out-Null
go build -o "$dir\ywd-browser-host.exe" ./cmd/ywd-browser-host
& "$dir\ywd-browser-host.exe" --manifest "$dir\com.you_want_download.browser.json"
# Choose the browser(s) you explicitly want to connect:
reg.exe add "HKCU\Software\Google\Chrome\NativeMessagingHosts\com.you_want_download.browser" /ve /t REG_SZ /d "$dir\com.you_want_download.browser.json" /f
reg.exe add "HKCU\Software\Microsoft\Edge\NativeMessagingHosts\com.you_want_download.browser" /ve /t REG_SZ /d "$dir\com.you_want_download.browser.json" /f
```

**Linux (Chrome; for Chromium use `chromium` in place of `google-chrome`, for Edge use `microsoft-edge`):**

```sh
config="${XDG_CONFIG_HOME:-$HOME/.config}"
host="$config/YouWantDownload/browser-host"
manifests="$config/google-chrome/NativeMessagingHosts"
mkdir -p "$host" "$manifests"
go build -o "$host/ywd-browser-host" ./cmd/ywd-browser-host
"$host/ywd-browser-host" --manifest > "$manifests/com.you_want_download.browser.json"
```

Once registered, use the context menu, uncheck any links you don't want, and choose **Send selected links to desktop review**. Registration is per-user and is never performed silently. To disconnect, remove the browser's registration key on Windows or its manifest on Linux, and remove the extension in the browser. The unpacked extension uses a fixed development ID; an eventual Chrome Web Store/Edge Add-ons package needs submission, review and its verified production origin in the native-host manifest. This prototype does not ship a store listing or silently register the helper.
