# You Want Download V2 test release

This is an opt-in Windows x64 pre-release for testing. It is not offered through stable-channel automatic updates. The packaged app reports version 0.5.34. Original remains the default interface on new installations.

To try the new design, open **Settings > Appearance > Version 2 > Apply and restart**. The same settings page lets you return to Original.

- V2 adds a refreshed downloads view, multipart groups and a Details inspector, queue and settings workspaces, and six themes.
- A compact browser toolbar shows the count of selected, deduplicated links and opens native Import directly. The native review supports up to 200 links.
- Startup shows the shell early and progressively loads history. The download list uses virtualization and updates live transfer details without reconstructing the whole list.
- The optional browser integration is included separately. Follow the setup instructions in that archive. Windows binaries are not digitally signed. Verify downloaded artifacts against `SHA256SUMS.txt`.

See the release page for the scope of distribution and stability testing. This is not a claim of validation on every Windows configuration.

## Distribution and validation

- Download **Windows x64 Setup**, **Windows x64 Portable**, the optional **Chrome/Edge integration ZIP**, or the **Debian/Ubuntu amd64 package**. Check the published `SHA256SUMS.txt` before using any package.
- Build commit: `463653e25d5ddb6c61270d3d54dfd64e91c3931c`. [Production packaging run](https://github.com/kavianpcx/You-Want-Download/actions/runs/49924986319) and [versioned distribution verification](https://github.com/kavianpcx/You-Want-Download/actions/runs/49926596034).
- The installed 0.5.34 bytes passed clean setup, upgrade from public 0.5.33 with retained history/settings/queues, Original-to-V2-to-Original restarts, and browser native-host registration. Isolated updater tests used the actual setup package and verified hash rejection, installation, and restart without offering this pre-release through the public stable channel.
- The 0.5.34 package passed direct native handoff in Chrome and Edge, including 180 and 200 links after browser restart respectively. Browser tests use controlled link pages rather than live third-party sites. See also the [native screenshot run](https://github.com/kavianpcx/You-Want-Download/actions/runs/49927082539).
- [Two-hour Windows stability run](https://github.com/kavianpcx/You-Want-Download/actions/runs/49920732706) remains independent of this opt-in release. Results are not assumed. Physical multi-monitor, high-DPI and consumer hardware coverage is limited.
