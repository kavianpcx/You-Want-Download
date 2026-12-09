This release includes the previously tested 0.5.6 preview changes and the follow-up fixes below. The preview was never a public release.

## Downloads and connections
- Tick download checkboxes for batch actions without opening Details. Click the file itself for details. The panel and scrollbars use the app theme.
- Press **Ctrl+V** on the app surface to review copied links directly. Existing text fields keep their normal paste behavior. Review batches of up to 200 URLs, remove duplicates and invalid entries, then start only the checked links. Direct HTTP(S) downloads do not require a recognized file extension.
- **Connection → Combine adapters** supports up to 32 active IPv4 adapters. A single file still uses at most 16 connections, and the server must support safe byte ranges. To use different Wi-Fi networks at once, connect each through its own adapter first.

## Queue scheduler
- **Queues** lists queues on the left. **Schedule** and **Files in the queue** keep calendar controls separate from the file table, which shows size, live status and time left. Set up to eight simultaneous downloads with the stepper; the app-wide limit still applies.
- Schedule a one-time start or pick weekdays and a local time. No downloads start merely from opening the scheduler or making unsaved changes.
- The scheduler runs only while the app can run. It does not wake the machine, sync remote folders, or execute shutdown commands.

- Each queue can opt in to **Retry temporary failures automatically**, with a per-file cap. Pending attempts wait and respect server-requested delays; permanent errors and integrity failures are not retried by this setting.

## Updates
- The desktop app can show a notice when a newer release is detected at startup.
- On compatible Windows Setup and Portable builds, an approved in-app update shows actual transferred bytes and a percentage when the total is known. Verification still runs before installation. If in-app installation is unavailable, the notice links to the release page.

## Browser add-on
- Click the extension's toolbar button to opt in on the current page. The smaller selection button and eligible direct-file clicks open a prefilled confirmation. Ordinary page navigation is unchanged, and the extension never starts a download before you confirm.
- The original right-click menu still works. For an existing unpacked extension, use the app's browser setup to refresh the files and reload the extension in Chrome or Edge.

## Windows Setup
- Setup offers **Create a desktop shortcut**. The Start Menu shortcut is always installed. An unpacked Portable EXE does not run Setup.
- In **Settings → General**, opt in to launch minimized at Windows sign-in. Opening the app normally or receiving an accepted browser download review can bring its window back.
