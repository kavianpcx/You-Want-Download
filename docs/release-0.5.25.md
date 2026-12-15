## You Want Download 0.5.25

- Replaced the default browser prompt with a themed confirmation for removing downloads or clearing completed history. Cancel is selected first, and removing completed entries leaves the completed files on disk.
- Retry certain rejected byte-range probes with a plain GET. Servers that accept regular downloads but reject range probes can still download in a single stream. Saved partial data is not overwritten when safe resume is unavailable.
- Clarified access and expired-link errors. The downloader does not import cookies or other credentials from Chrome; a browser-session-only link still needs to be downloaded in the browser or replaced with a fresh direct URL.
