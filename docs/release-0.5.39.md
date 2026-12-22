# You Want Download v0.5.39

- The Windows installer and uninstaller use a shared native visual design. Setup exposes readable live progress and keeps technical details behind **Show details**. Upgrade rollback and removal preserve user data.
- The queue overview groups downloads by queue. Queue details keep scheduling and the file table together. Drag the start, stop or full interval on the timeline, or edit the times directly. Clearing a schedule is distinct from stopping released or active queue items.
- Original and Premium Version 2 remain available, with distinct Classic, Cinema, Light, Pink, Matrix and Pure Black themes. Pink retains visible captions for **Add URL**, download confirmation, folder selection, queue start/stop and **Check for updates**. Schedule options use theme-aware text and input colors. Functional icons keep the same meaning in each theme.
- Browser discovery distinguishes an installed browser from a verified connection. Use **Settings → General → Browser Integration**. Chrome-family local setup may require manual steps. Recognized or detected browsers are not necessarily installed, supported, or connected. Some browser logos use the generic fallback when distribution rights are unclear; Firefox-family installation is not offered without a signed production package.
- Download rows retain their identity during ordinary progress updates. Unknown sizes and retry states remain distinct from measured progress. Browser import keeps explicit hidden selections and identifies them before starting.
- Downloads without a verified safe handoff stay with the browser. The browser package is a locally distributed extension, not a store listing or a signed Firefox XPI.

Windows Setup and Portable are **not Authenticode-signed**. SHA-256 checksums identify the distributed files; they are not publisher signatures. If Windows shows an unknown-publisher warning, verify that the file came from this release and compare its checksum; do not turn off Windows protections.

Package formats: Windows Setup and Portable, a local Windows browser bundle, and Debian/Ubuntu amd64. Use the same Windows package type when upgrading so the app retains its existing settings and data location.
