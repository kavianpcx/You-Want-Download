## Queue controls
- **Downloads → right-click → Add to queue** keeps the original menu visible and opens the queue picker on its right. With no existing queue, choose **Create queue**, enter a name in the picker, and press Enter.
- You can add running downloads directly. They pause without deleting partial data, and can resume when the queue starts if the source supports resuming.
- Queue names, limits, retry fields and import search use the app theme. The queue picker, file-order controls and schedule actions have matching icons.

## Connection changes
- **Combine adapters** automatically uses current eligible IPv4 adapters if no manual filter is set. Use **Use automatic selection** and save to clear a previously saved filter.
- If a transfer fails during a network change, the app checks for newly available adapter addresses and can retry once. Existing partial data still undergoes the same source and byte-range checks. This cannot create a second Wi-Fi connection or guarantee higher speed.

## Browser review
- On Chromium-family browsers, explicitly enable click-to-review with the extension toolbar icon. The setting now survives reloads and navigation on the same origin in that tab. It switches off when visiting a different origin, closing the tab, or turning it off in the toolbar.
- Direct file links open a confirmation in You Want Download, with no transfer until you choose Start. Normal navigation is unaffected and the extension does not forward browser cookies, credentials, or request headers.

## Optional Windows background mode
- On first launch, choose whether to **Start with Windows**, or change it in **Settings → General**. Nothing runs at sign-in without consent.
- With the option enabled, closing the window keeps the app in the Windows notification area. Right-click its icon and select **Exit You Want Download** to quit fully.
- A valid browser handoff wakes the running Windows app and opens download review, including when its window is hidden.

## Downloads layout
- Download sizes, speeds, connection counts and progress use aligned numeric columns and more space between values at smaller window widths.
- The **Add to queue** chooser stays compact, and the Updates entry has a new package icon.
- The library sidebar puts its counts in separate badges with room around the labels.

## Replace an expired download link
- For a stopped download with saved bytes, open **Properties**, replace the expired download URL and choose **Verify and resume**. Keep the same destination folder and file name. If the check passes, the app continues the download automatically. A file held in a queue instead offers **Verify and save link**, so its schedule is respected. This supports refreshed signed query links for the same file.
- The app verifies the file before keeping the old bytes. An unverifiable source is rejected without discarding the partial download. A verification error stays in Properties; a transfer error stays in the file details.

## Interface review and notifications
- Short confirmation toasts clear after about three seconds. Settings errors stay next to Save; update offers are not automatically dismissed.
- Settings and Updates each use one clear page heading. Narrow download lists prioritize readable file names.
- With a trusted publisher SHA-256 saved on the original download, you can also verify a link from an alternate server and resume from saved parts. The finished file is only published after a full SHA-256 match. A failed alternate download does not destroy original parts.
- If the replacement fails verification, **Verify and resume** tries the original link once. A failed whole-file checksum on a mirror also falls back once. If both links fail, the saved original parts remain available and an error explains why the resume failed.
