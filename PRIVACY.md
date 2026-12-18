# Privacy policy

You Want Download stores its own settings and download history on your device. It does not require an account. We found no project-operated analytics or automatic crash-report upload in the audited desktop or extension source. Network requests described below are still visible to the receiving services, and this policy does not cover what those services collect independently.

## Download traffic and local records

- The desktop application sends HTTP(S) requests to download sources and their redirects, or through a configured or system proxy where applicable. When you ask it to check candidate links or metadata, it can contact those sites before transferring the full file. Remote sites, CDNs, proxies and network providers can see information inherent to the connection, such as your network address, request headers and the URL they receive. Plain HTTP does not encrypt that connection.
- Settings, download URLs, filenames, local paths, history and queues are stored under the current user's configuration directory in `YouWantDownload` (normally `%APPDATA%\YouWantDownload` on Windows and `$XDG_CONFIG_HOME/YouWantDownload`, or `~/.config/YouWantDownload`, on Linux). These are local files, not a separately encrypted vault. Download links can contain private query parameters or tokens. Avoid posting raw settings, history or logs in public issues.
- Downloads and reusable partial files are written to the selected destination. Windows file icons are resolved locally. The clipboard is read for an explicit clipboard action or when opening Add URL with the applicable setting enabled, not monitored in the background.

## Update checks and third-party services

- A manual check or the app's automatic update checks contact the project's [GitHub Releases](https://github.com/kavianpcx/You-Want-Download/releases) manifest and permitted GitHub asset hosts. The current build checks soon after startup and periodically while running. The update request identifies itself as the You Want Download updater and does not send download history. Applying an update downloads the selected release artifact and checks its expected size and SHA-256. A checksum is not a publisher signature.
- Links to the repository, documentation and releases can open your default browser. GitHub handles requests under its [privacy statement](https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement).
- The Windows application uses Microsoft Edge WebView2 for its desktop interface; the current Windows build includes Microsoft's WebView2 bootstrapper for systems without the runtime. Microsoft's runtime, bootstrapper and any browser you use are separate components with their own behavior and privacy terms. See the [Microsoft privacy statement](https://privacy.microsoft.com/privacystatement). Linux uses the system WebKitGTK installation.

## Optional browser extension

- Installing the extension is optional and requires your action in your browser. The extension inspects selected links and, when invoked, file links on a page; it can also offer review of directly clicked file links on a tab where you enable that behavior. It runs on allowed HTTP(S) pages to display its selection button. Use the extension settings to turn the selection button off or disable/remove the extension in your browser.
- Selected HTTP(S) addresses are passed to the desktop through the current user's local Native Messaging helper, not a project-operated server. The helper does not request the selected URLs, copy browser cookies, or start a download. The app opens a review where you choose which files to transfer. With the app closed, the latest pending selection can remain in the local inbox; the app discards an expired item when it reads the inbox (the review validity window is 15 minutes). A connection test sends no selected URLs.
- Preparing browser setup can create a local folder, native host and per-user registration. The app may refresh its own previously prepared files. To remove an optional browser installation and its registration, follow the [browser setup and disconnect guide](docs/browser-extension.md). This is separate from the current Windows app uninstaller.

## Removal and questions

The Windows uninstaller removes installed application files and app shortcuts, but intentionally preserves downloads and configuration. Optional browser integration may remain. To erase local configuration yourself, close both the browser extension and desktop app and make a backup before removing app data; removing it can lose history, queues, settings and the metadata needed to resume downloads. For privacy or security concerns, see [SECURITY.md](SECURITY.md).
