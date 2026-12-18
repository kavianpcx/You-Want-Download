# Optional Chromium browser extension

After setup, right-click a direct HTTP(S) download link and choose **Download with You Want Download…**. The desktop app opens its Add dialog with that exact link and your saved settings. Choose another folder if you want, then select **Start download** or cancel. Review does not open a browser tab or touch the clipboard. If the desktop app is closed, the latest request waits locally for up to 15 minutes; open the app to review it.

For several files, highlight the links and choose **Review selected links in You Want Download**, or use **Review file links on this page**. With the native helper, the desktop review opens directly. It shows each file’s icon, extension and URL; file types are inferred from the URL, not verified content. Tick the rows you want, then choose **Start now** or **Add to queue**. Downloads saved to a queue stay on hold until you start it. If the desktop helper is unavailable, an already open selection panel shows what to do. Otherwise the extension icon shows **!** with instructions in its tooltip. It does not open a review tab.

The extension does not watch or interrupt normal browser downloads. It acts on its context menu commands, the selection button on sites where you allow access, or ordinary file clicks only on tabs where you turn the latter on. It starts no download on its own. It forwards no cookies, credentials, or request headers, so browser-only authenticated files may not work. Browser-restricted pages may allow right-clicking a direct link but prevent reading a highlighted selection.

## Set up from the Windows desktop app

1. In the desktop app, open **Settings → General → Browser integration → Set up in browser**.
2. Select **Chrome** (or your installed Chromium-family browser) and choose **Prepare extension folder**. The app extracts the bundled extension locally, registers the direct handoff helper for that browser when available, and confirms the prepared version without opening a browser tab.
3. Choose **Copy address and open browser**, then paste the copied address into the browser’s address bar and press Enter. If the browser is already open, you can use **Copy address** directly. Chromium restricts launching the Extensions page from an external program; the app does not simulate browser keystrokes or alter browser security. In the extensions page, enable **Developer mode**, choose **Load unpacked**, and select the prepared folder. If you already loaded it, choose **Reload**. The desktop app does not change browser policy or Developer mode.
4. Right-click the extension icon and choose **Test desktop connection**. The icon tooltip tells you whether the native host replied. When the icon is not showing **ON** for direct-file review, the badge also shows **OK** or **!**. A native-host reply does not mean the desktop app is running. Then keep You Want Download open and send a file link to verify the native review. No setup step starts a download.

No separate archive or command line is needed for Windows builds that include the helper. The browser controls extension installation; there is not currently a store listing. To disable the integration, remove the extension in your browser. You can also remove the selected browser's native messaging registration shown below.

## Manual setup for unpacked extensions

Open `chrome://extensions` in Chromium/Chrome (or `edge://extensions` in Edge), enable **Developer mode**, and choose **Load unpacked**. Select the repository's `browser-extension` directory. Only load an unpacked copy from a source you trust. If you already installed this unpacked extension, use the browser's Reload action after preparing the updated package to see the new menus.

## Enable direct handoff (optional, manual local install)

Direct handoff goes through Chrome/Edge Native Messaging, not a localhost server. The helper accepts an allowlisted extension origin and a single bounded message, validates the selected HTTP(S) URLs without opening them, and puts the newest batch in the current user's local desktop inbox. It never uses browser cookies or starts a download. The desktop app needs the matching inbox review feature. A running Windows app reopens from its tray when the helper sends a valid review. If you have fully quit the app, open it within 15 minutes to review the last link. A newer handoff replaces the older pending batch; an expired batch is discarded on reading. If desktop review cannot be reached, you can copy the links manually and paste them into **Add URLs** in the desktop app.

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

If the desktop helper or extension can't accept the link, an **Open in browser** prompt appears on the same page. This requires a separate click; the extension never starts the transfer for you.

### If setup doesn't open your browser

On Windows, **Settings → General → Browser integration** detects standard installations of Chrome, Edge, Brave, Vivaldi and Chromium. Pick the browser you are actually using. For a portable build, a nonstandard folder or Linux, choose **Other or portable browser (manual)** to extract the extension folder without opening or registering anything. Open that browser's Extensions page yourself, then use **Load unpacked** and select the extracted directory, not the ZIP or the manifest file. If the extension is already installed, **Reload** its card after preparing the bundle. Check the extension version shown in the desktop setup dialog against its version on the Extensions page. If the legacy browser tab still appears, close it. Re-prepare the extension in the app, reload its card (or load the prepared folder if you originally used a ZIP elsewhere), then reload the original web page before retrying. When the updated app opens, it refreshes older extension files and a previously configured helper in its own prepared folder. If Chrome is already open, click **Reload** on the extension card once and refresh the original page to remove any old unmarked UI; there is no need to restart all of Chrome. If Chrome was pointed at a folder extracted from a ZIP elsewhere, load the app-prepared folder instead, once. The app does not change Chrome’s extension settings or silently replace the installation source. This is a Chromium extension; Firefox and Safari aren't supported by this package.

Selection review needs no toolbar click on Chrome-approved sites. To optionally intercept direct file clicks, pin You Want Download and click its icon on the current page. The badge shows **ON** when one-click file review is enabled in that tab. New tabs start disabled; same-site navigation and reloads keep the current tab enabled. A managed browser may block unpacked installations. This app does not change policy or silently install the extension.

**Keep reviewing links in this tab:** Once the toolbar badge says **ON**, You Want Download also reviews direct-file clicks after reloads or while you move around the same site in that tab. Leaving that exact site, closing the tab, or turning the badge off ends the opt-in. The add-on does not watch other tabs or ordinary browser navigation, and the desktop app still asks before downloading.
