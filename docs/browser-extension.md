# Optional Chromium browser extension

After setup, right-click a direct HTTP(S) download link and choose **Download with You Want Download…**. The desktop app opens its Add dialog with that exact link and your saved settings. Choose another folder if you want, then select **Start download** or cancel. Review does not open a browser tab or touch the clipboard. If the desktop app is closed, the latest request waits locally for up to 15 minutes; open the app to review it.

For several files, highlight the links and choose **Review selected links in You Want Download**, or use **Review file links on this page**. With the native helper, the desktop review opens directly. It shows each file’s icon, extension and URL; file types are inferred from the URL, not verified content. Tick the rows you want, then choose **Start now** or **Add to queue**. Downloads saved to a queue stay on hold until you start it. If the desktop helper is unavailable, an already open selection panel shows what to do. Otherwise the extension icon shows **!** with instructions in its tooltip. It does not open a review tab.

The extension does not watch or interrupt normal browser downloads. It acts on explicit context menu commands, the optional selection button on sites where you allow access, or narrowly eligible direct-file clicks under the selected capture mode. The default asks before downloading; automatic mode requires an explicit user choice. It forwards no cookies, credentials, or request headers, so browser-only authenticated files may not work. Browser-restricted pages may allow right-clicking a direct link but prevent reading a highlighted selection.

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

One link opens desktop confirmation; several open the desktop review list when the helper is available. If handoff fails, the same control shows instructions; click the logo to retry, without opening a new tab. Nothing downloads until you confirm it in the desktop app. Drag the dotted edge to move the box. Press Escape or × to dismiss it. The logo is on by default for sites Chrome allows. To turn it off or back on, right-click the extension’s toolbar icon and toggle **Show logo when selecting links**. The × dismisses only the current selection. Turning off the logo hides batch selection only. To change single-click capture, use the browser extension icon’s independent capture-mode commands or pause capture on the current tab. The optional button does not capture normal downloads or browser authentication.

## Click a direct file without copying

Right-click the You Want Download browser toolbar icon to choose one of three profile-wide modes:

- **Ask before downloading** (default for sites where the extension is already authorized): a qualifying direct-file click opens the native Import review immediately after its eligibility check. Choose the options and confirm once in the desktop app.
- **Download automatically**: explicitly enable this mode to let qualifying links use the available saved desktop defaults. The desktop must independently verify the anonymous direct file before accepting it; no browser copy starts automatically on rejection.
- **Use browser download manager**: ordinary file clicks remain completely browser-owned. Explicit selected-link and media-review commands remain available.

One-click capture is deliberately narrow: a genuine unmodified left click on an explicit same-origin download link, a recognized plain file path, no query strings, credentials, fragments, unusual ports, redirects or observed Vary response, and an anonymous HEAD response with a valid length and attachment or recognized downloadable MIME. The check sends no cookies or authorization headers and no file body. It does not intercept ordinary navigation based on a filename extension alone. Browser-only authentication, uncertain server metadata, unsupported download mechanisms, delegated application navigation, restricted pages, or expiring/signed links are not advertised as universally transferable.

A failed eligibility check offers an explicit **Open in browser** action rather than replaying the click automatically. A submitted review uses a durable request ID; repeated clicks while pending check its status, and a lost acknowledgment is retried using the same ID. An uncertain acceptance must be checked in YWD rather than starting a competing browser transfer. If review is still pending, a small Waiting for desktop review status offers a deliberate release request; only after the desktop authoritatively releases the exact transaction does the Open in browser link become available. Canceling the desktop Import is terminal and does not start a browser download. Automatic-mode failures offer the explicit browser fallback only after a definitive browser-authorized state.

On Windows, a running primary app can be woken through its existing local event. If it is fully closed, the helper can launch only the exact last recorded local executable whose size and SHA-256 still match, after successful native integration setup. If that path is missing, relocated, replaced, or unavailable, open YWD manually; a pending review does not prove that the window appeared. Linux continues to require manual opening when closed. An existing profile that explicitly disabled the old combined selection/direct-interception toggle preserves its opt-out as Browser-only mode; fresh profiles default to Ask.

Clicking the toolbar icon pauses capture only in the current tab and origin; the **OFF** badge indicates that override. Click again to restore the profile mode. Switching origins or closing the tab clears its override. This does not grant browser site access or alter browser security settings.

### If setup doesn't open your browser

Use **Manual setup** for the selected browser. Unsupported or unverified detected browsers do not get an automatic installation claim. For a trusted Chromium development package, open the exact Extensions address, choose **Load unpacked**, and select the extracted directory, not the ZIP or the manifest. Use the browser’s one-time **Reload** only when its unpacked source has changed and the browser has not picked up the new code. YWD does not change policy, Developer Mode, or extension settings. See [Browser distribution and ownership limits](browser-integration-nova.md) and [the separate Firefox build](firefox-extension-distribution.md).

Selection review remains independently available on Chrome-approved sites. A managed browser may block unpacked installations. This app does not change policy or silently install the extension.

## Media links and browser status in 0.6

For a media page, choose **Review media from this page in You Want Download…** from the page, video, or audio context menu. This forwards the exact HTTP(S) page address to the same desktop link-review route as Add URL, with a durable request identity. It does not inspect the player, extract private stream addresses, send browser cookies, or start a download. Desktop classification and supported media configuration still require confirmation. Direct media-file links retain the ordinary file-download route. Availability depends on the desktop resolver and your authorized source access.

The desktop's browser picker distinguishes recognized browser families from installations detected at supported Windows paths. Detection is not a profile inventory. The **Refresh browser status** control repeats detection and checks the selected browser connection. Guided setup is available for supported Chrome, Edge, Brave, Vivaldi and Chromium variants; detection-only entries (including Opera GX and Arc) are not installation claims. Firefox, Waterfox, Floorp and Zen require a compatible signed Gecko package; the bundled Chromium extension cannot be installed into them. For recognized browsers on non-Windows systems, automatic detection is explicitly unavailable; manual local setup is the documented route.

Each browser profile controls whether the extension is installed and approved. An existing native host registration means only that the connector is configured. **Recently verified** means a process-attributed native connection was observed within the last two minutes, not that every profile or every download source works. Send a reviewed link to verify actual handoff. No browser profile's settings, policy, passwords, cookies or protected extension state are edited or read to infer compatibility. An existing browser-owned download remains owned by the browser until a separately verified safe acceptance procedure exists; a review receipt alone never authorizes cancellation.
