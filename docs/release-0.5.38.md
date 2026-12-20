# You Want Download 0.5.38: YD Nova

- New Concept B branding and a lightweight Windows installer and uninstaller.
- Improved interrupted-transfer recovery, HTTP range validation, and cleanup of application-owned temporary files. Existing compatible partial downloads are preserved.
- Optional Auto connection management. In controlled tests, 64 connections were slower than Auto or four connections on a server that allowed only four streams; use Auto or a lower manual limit if a server slows down. No duplicate file payload was observed in the tested scenarios. This is not a universal speed claim.
- More stable progress indicators, clearer download selections and transfer segments, and improved browser setup and native import.
- With opt-in direct-file review, an eligible Chrome link creates one YWD job after confirmation. Downloads that cannot safely be handed off remain browser-owned. Moving an already-started browser download into YWD and broader automatic extension installation are not part of this release.
- Original remains the default for new installations. Premium V2 is optional in **Settings → Appearance → Version 2 → Apply and restart**.

Windows Setup and Portable are **not Authenticode-signed**. SHA-256 checksums identify the distributed files; they are not publisher signatures. The browser package is a local Chrome-family extension package, not a store listing or a signed Firefox XPI.

[Package and regression CI](https://github.com/kavianpcx/You-Want-Download/actions/runs/50681982604) · [Exact Windows/Chrome ownership test](https://github.com/kavianpcx/You-Want-Download/actions/runs/50695148185)
