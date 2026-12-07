## What's new

- Adds a Debian/Ubuntu amd64 package alongside the established Windows x64 Setup and Portable executables.
- Keeps normal downloader, queue, pause/resume, and configuration on Linux. Use **System default** networking unless your Linux routing policy is configured for source-based routing; multi-adapter routing is not guaranteed on Linux.
- Releases include SHA-256 checksums for all three downloads. Download a package for your operating system and verify its checksum before running it.

## Install

- **Windows x64:** run Setup or start the Portable executable. Microsoft WebView2 is required; the binaries are unsigned and SmartScreen may warn. Quit the old app before updating; its download history and settings stay in the same Windows profile location.
- **Debian 12 / Ubuntu 22.04 and compatible newer desktop systems (amd64):** use `sudo apt install ./You-Want-Download-0.4.2-linux-amd64.deb` from the directory containing the download.

Thanks to [HoomanJCode](https://github.com/HoomanJCode) for the initial [Linux packaging and release workflow](https://github.com/kavianpcx/You-Want-Download/pull/2).
