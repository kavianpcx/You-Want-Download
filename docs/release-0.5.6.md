## Queue scheduler
- **Queues** lists queues on the left. **Schedule** and **Files in the queue** keep calendar controls separate from the file table, which shows size, live status and time left. Set up to eight simultaneous downloads with the stepper; the app-wide limit still applies.
- Schedule a one-time start or pick weekdays and a local time. No downloads start merely from opening the scheduler or making unsaved changes.
- The scheduler runs only while the app can run. It does not wake the machine, sync remote folders, or execute shutdown commands.

- Each queue can opt in to **Retry temporary failures automatically**, with a per-file cap. Pending attempts wait and respect server-requested delays; permanent errors and integrity failures are not retried by this setting.

## Updates
- The desktop app can show a notice when a newer release is detected at startup.
- On compatible Windows Setup and Portable builds, an approved in-app update shows actual transferred bytes and a percentage when the total is known. Verification still runs before installation. If in-app installation is unavailable, the notice links to the release page.

## Browser add-on
- Click the extension's toolbar button to enable the selection button on the current page. Select direct HTTP(S) download links and click **Download with You Want Download** to open confirmation; the extension does not start downloads by itself.
- The original right-click menu still works. For an existing unpacked extension, use the app's browser setup to refresh the files and reload the extension in Chrome or Edge.

## Windows Setup
- Setup offers **Create a desktop shortcut**. The Start Menu shortcut is always installed. An unpacked Portable EXE does not run Setup.
