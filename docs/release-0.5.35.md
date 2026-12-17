# You Want Download 0.5.35

Design Version 2 is available as an optional interface. Original remains the default for new installs. To switch, open **Settings > Appearance > Version 2 > Apply and restart**. Choose **Back to Original design** in the same section to return.

- Downloads: clearer names, file metadata, errors, transfer figures, and status text. The download list keeps its existing actions, grouping and efficient incremental rendering.
- Queues: clearer schedule labels and helper text, aligned time and numeric controls, improved focus indicators, and better filename and icon alignment.
- Appearance: Original and Version 2 now have distinct layout previews, localized descriptions, clear default and active states, and a more explicit restart confirmation. Interface preference and restart behavior are unchanged.
- Carries forward V2’s early application shell, progressive history, and direct browser-to-application import. Downloader and updater logic were not modified by the typography changes.

Windows x64 Setup and Portable, optional Chrome/Edge integration, and the Debian/Ubuntu amd64 package are attached. Verify assets against `SHA256SUMS.txt`. Windows executables are not digitally signed. Preview extension installation uses the browser's unpacked-extension workflow.

See the [Windows and Linux production package run](https://github.com/kavianpcx/You-Want-Download/actions/runs/49935012339), [versioned distribution verification](https://github.com/kavianpcx/You-Want-Download/actions/runs/49935080970), and [actual Windows appearance captures](https://github.com/kavianpcx/You-Want-Download/actions/runs/49935177998). Tests use controlled transfers and hosted Windows runners, not every consumer Windows setup.
