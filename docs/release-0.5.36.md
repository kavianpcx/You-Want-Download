# You Want Download 0.5.36

**Version 2 is optional.** Original remains the default for new installs. Your existing interface selection is preserved. To try Version 2, open **Settings > Appearance > Version 2 > Apply and restart**. The same section provides **Back to Original design**.

- Refined Version 2 typography, transfer rows, multipart archives, Details, and queue scheduling. Narrow Windows layouts keep important actions accessible with compact navigation and a Details drawer.
- Restored the official application logo across the desktop and browser surfaces without changing the app's branding.
- Windows now displays registered file-type icons where a suitable local icon can be read safely, with bundled fallbacks. Visible archive parts refresh together after a registered icon changes and the window regains focus.
- Transfer Properties provides the actual file type, queue, recorded destination and known transfer metadata. For completed files that still exist, **Windows Properties** opens the actual system dialog. The Details inspector and menus make paths and links easier to copy.
- Retains direct browser import, the floating toolbar, progressive history, and efficient incremental updates. No download engine rewrite.

Windows x64 Setup and Portable, optional browser integration for supported Chromium browsers, and a Debian/Ubuntu amd64 package are attached. Compare downloads against **SHA256SUMS.txt**. Windows files are not digitally signed. Browser integration uses the bundled extension installation instructions. Icon appearance follows local Windows associations; unsupported resources fall back to bundled icons.

[Production CI](https://github.com/kavianpcx/You-Want-Download/actions/runs/49956819096) and [Windows distribution validation](https://github.com/kavianpcx/You-Want-Download/actions/runs/49956947260) cover clean setup, exact upgrade from 0.5.35, portable parity, retained settings/history/queue and V2 preference, browser native handoff, safe updater validation, and switching designs during a SHA-256-verified active transfer. These checks ran in isolated profiles on hosted Windows, not across every display configuration or third-party file association.

The [exact Debian package](https://github.com/kavianpcx/You-Want-Download/actions/runs/49957876334) also launched the desktop app in an isolated Ubuntu 24.04 runner.
