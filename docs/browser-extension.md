# Optional Chromium browser extension

After setup, right-click a direct HTTP(S) download link and choose **Download with You Want Download…**. The desktop app opens its Add dialog with that exact link and your saved settings. Choose another folder if you want, then select **Start download** or cancel. Review does not open a browser tab or touch the clipboard. If the desktop app is closed, the latest request waits locally for up to 15 minutes; open the app to review it.

For several files, highlight the links and choose **Review selected links in You Want Download**, or use **Review file links on this page**. With the native helper, the desktop review opens directly. It shows each file’s icon, extension and URL; file types are inferred from the URL, not verified content. Tick the rows you want, then choose **Start now** or **Add to queue**. Downloads saved to a queue stay on hold until you start it. If the desktop helper is unavailable, an already open selection panel shows what to do. Otherwise the extension icon shows **!** with instructions in its tooltip. It does not open a review tab.

The extension does not watch or interrupt normal browser downloads. It acts on its context menu commands, the selection button on sites where you allow access, or ordinary file clicks only on tabs where you turn the latter on. It starts no download on its own. It forwards no cookies, credentials, or request headers, so browser-only authenticated files may not work. Browser-restricted pages may allow right-clicking a direct link but prevent reading a highlighted selection.

## Set up from the Windows desktop app

1. In the desktop app, open **Settings → General → Browser integration → Set up in browser**.
2. Select your installed browser and choose **Set up extension**. On a browser with guided local setup, YWD prepares the bundled files and registers the matching desktop connector for your user account.
3. Follow the in-dialog browser instructions. On personal Chrome for Windows, use **Copy address and open browser** if needed, paste the address, then enable **Developer mode** and **Load unpacked**. Select the app-prepared folder. No browser settings are changed on your behalf.
4. Right-click the extension's browser-toolbar icon and choose **Test desktop connection**. The tooltip confirms whether the native host replied; send a link to verify actual desktop review with YWD open. Repair the native connector from the same desktop dialog if needed. You do not need to reload the extension to retry ordinary connectivity.

No separate archive or command line is needed for Windows builds that include the helper. The browser controls extension installation; there is not currently a store listing. To disable the integration, remove the extension in your browser. You can also remove the selected browser's native messaging registration shown below.

## Manual setup for unpacked extensions

Open `chrome://extensions` in Chromium/Chrome (or `edge://extensions` in Edge), enable **Developer mode**, and choose **Load unpacked**. Select the repository's `browser-extension` directory. Only load an unpacked copy from a source you trust. If you already installed this unpacked extension, use the browser's Reload action after preparing the updated package to see the new menus.

## Enable direct handoff (optional, manual local install)

Direct handoff goes through Chrome/Edge Native Messaging, not a localhost server. The helper accepts an allowlisted extension origin and a single bounded message, validates the selected HTTP(S) URLs without opening them, and puts the review request in the current user's local desktop inbox. It never uses browser cookies or starts a download. The desktop app needs the matching inbox review feature. A running Windows app reopens from its tray when the helper sends a valid review. If you have fully quit the app, open it within 15 minutes to review the last link. New direct-link requests carry a transaction ID and cannot open multiple reviews if repeated within the receipt lifetime. Legacy requests without IDs still use the one-item inbox. Expired requests are not opened. If desktop review cannot be reached, you can copy the links manually and paste them into **Add URLs** in the desktop app.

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

Once registered, use the context menu to open desktop review, then tick the files you want there. Registration is per-user and is never performed silently. To disconnect, remove the browser's registration key on Windows or its manifest on Linux, and remove the extension in the browser. The unpacked extension uses a fixed development ID; an eventual Chrome Web Store/Edge Add-ons package needs submission, review and its verified production origin in the native-host manifest. This prototype does not ship a store listing or silently register the helper.

## Button next to a selection

Once Chrome grants the extension access to a site, no toolbar toggle is required for selection. Highlight one or more links and click the logo beside the selection. The button recognizes selected links to public-looking HTTP(S) addresses, including URLs written as plain text when the selection contains no clickable links. It does not read editable fields or show on browser-internal pages, and ignores local addresses. Review accepts up to 200 links at once. If site access is limited, try **Review selected links in You Want Download** from the right-click menu.

One link opens desktop confirmation; several open the desktop review list when the helper is available. If handoff fails, the same control shows instructions; click the logo to retry, without opening a new tab. Nothing downloads until you confirm it in the desktop app. Drag the dotted edge to move the box. Press Escape or × to dismiss it. The logo is on by default for sites Chrome allows. To turn it off or back on, right-click the extension’s toolbar icon and toggle **Show logo when selecting links**. The × dismisses only the current selection. Turning off the logo also lets ordinary file clicks stay in Chrome, without any injected popup. Clicking the toolbar icon itself still controls direct-file clicks on the current tab. The optional button does not capture normal downloads or browser authentication.

## Click a direct file without copying

The toolbar switch also handles ordinary left-clicks on unambiguous file links in the current tab: an explicit download link or a URL ending in a recognized file extension (including common image, video, archive, document and subtitle formats). This opens a prefilled desktop confirmation, not a transfer. Browser actions that open a new tab (including Ctrl/Cmd-click), ordinary pages, active text selections, editable content, custom buttons, and the browser's own downloads aren't intercepted. Click the extension icon again to turn this off. The switch is off in other tabs and resets when you leave the site.

If the desktop helper definitively rejects a direct link, an **Open in browser** prompt offers a separate click. If delivery could have succeeded but its acknowledgment was lost, check YWD first; the extension never starts a competing browser transfer automatically.

### If setup doesn't open your browser

Use **Manual setup** for the selected browser. Unsupported or unverified detected browsers do not get an automatic installation claim. For a trusted Chromium development package, open the exact Extensions address, choose **Load unpacked**, and select the extracted directory, not the ZIP or the manifest. Use the browser’s one-time **Reload** only when its unpacked source has changed and the browser has not picked up the new code. YWD does not change policy, Developer Mode, or extension settings. See [Browser distribution and ownership limits](browser-integration-nova.md) and [the separate Firefox build](firefox-extension-distribution.md).

Selection review needs no toolbar click on Chrome-approved sites. To optionally intercept direct file clicks, pin You Want Download and click its icon on the current page. The badge shows **ON** when one-click file review is enabled in that tab. New tabs start disabled; same-site navigation and reloads keep the current tab enabled. A managed browser may block unpacked installations. This app does not change policy or silently install the extension.

**Keep reviewing links in this tab:** Once the toolbar badge says **ON**, You Want Download also reviews direct-file clicks after reloads or while you move around the same site in that tab. Leaving that exact site, closing the tab, or turning the badge off ends the opt-in. The add-on does not watch other tabs or ordinary browser navigation, and the desktop app still asks before downloading.

## Media links and browser status in 0.6

For a media page, choose **Review media from this page in You Want Download…** from the page, video, or audio context menu. This forwards the exact HTTP(S) page address to the same desktop link-review route as Add URL, with a durable request identity. It does not inspect the player, extract private stream addresses, send browser cookies, or start a download. Desktop classification and supported media configuration still require confirmation. Direct media-file links retain the ordinary file-download route. Availability depends on the desktop resolver and your authorized source access.

The desktop's browser picker distinguishes recognized browser families from installations detected at supported Windows paths. Detection is not a profile inventory. The **Refresh browser status** control repeats detection and checks the selected browser connection. Guided setup is available for supported Chrome, Edge, Brave, Vivaldi and Chromium variants; detection-only entries (including Opera GX and Arc) are not installation claims. Firefox, Waterfox, Floorp and Zen require a compatible signed Gecko package; the bundled Chromium extension cannot be installed into them. For recognized browsers on non-Windows systems, automatic detection is explicitly unavailable; manual local setup is the documented route.

Each browser profile controls whether the extension is installed and approved. An existing native host registration means only that the connector is configured. **Recently verified** means a process-attributed native connection was observed within the last two minutes, not that every profile or every download source works. Send a reviewed link to verify actual handoff. No browser profile's settings, policy, passwords, cookies or protected extension state are edited or read to infer compatibility. An existing browser-owned download remains owned by the browser until a separately verified safe acceptance procedure exists; a review receipt alone never authorizes cancellation.
