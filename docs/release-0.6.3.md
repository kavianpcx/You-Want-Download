# You Want Download v0.6.3

A small, focused interface refinement for the existing free and open-source download manager.

## Changes

- Improved the Smart Download confirmation in both Original and Premium Version 2. Media artwork, title, source, duration and known size are grouped; the available video/audio modes remain source-dependent.
- Refined quality radio controls with theme-aware selected, hover and keyboard-focus states. Long quality lists scroll and have a More/Fewer qualities control; all actual available qualities remain reachable, including lower resolutions. Format selection reflects the selected eligible stream rather than inventing unsupported options.
- Made audio-only conversion labels distinguish the output format from the source audio codec. Spotify remains metadata-only, not an unrestricted audio download service.
- Queue Details keeps files as the primary content and places schedule/settings alongside them at desktop widths. At compact sizes, a settings pane opens on demand. Start-only and overnight schedules and explicit save behavior remain supported.
- The Downloads screen, queue overview and other approved interface areas retain the v0.6.2 design. No redesign of the underlying direct-download engine, browser ownership or storage architecture is included.

## Verification and availability

The owner-approved preview passed focused renderer quality/format admissions and native Windows media interaction checks, including English and Persian. The release candidate is built and checked independently in the exact-package Windows and Linux workflow, including v0.6.2 installed and portable update paths. Only verified assets are published; compare their SHA-256 checksums in `SHA256SUMS.txt`.

The supported packages remain Windows x64 Setup and Portable, Linux amd64 DEB and the optional browser connector archive. Windows binaries are not digitally signed unless stated otherwise. Media format availability depends on the actual source and optional processing tools. No protected-media extraction or universal provider support is claimed. Historical versions and user data remain protected.
