# Held Chromium prefix verification

Chrome's reported bytes received is not a network receipt. In the hosted
lifecycle fixture it was zero when the controlled server had already
written 131,072 bytes to its socket. That state does not authorize a byte-zero
desktop GET, nor establish how many of those bytes exist in the browser's
partial file.

The native verifier in this candidate opens only an exact relative
destination issued by a fresh app-owned lease, under a user-approved local
Windows volume. It checks the complete ancestry with non-reparse directory
handles, verifies that the exact Chrome download filename equals the issued
destination, and only considers that single known .crdownload path. It
rejects unrecognized temporary layouts, unrelated absolute paths, reparse
points, hard-link sources, expired pauses, and locks that prevent a
read-only snapshot. The Chrome-reported progress count is not an input.
Windows sharing excludes concurrent writes, deletion and rename while
verifying. If Chrome keeps a write handle while paused, the operation
correctly declines. We never search the Downloads folder for alternate
partials.

The observed stable length is not a content guarantee. A bounded private
prefix copy requires an independently trusted prefix SHA-256 for precisely
that byte count, in addition to the complete artifact's SHA-256 and exact
size. The source remains untouched, and the destination is atomically
published without replacing a prior staged copy. The copy cannot create a
job, cancel the browser or turn an observation into a protected replay.
A full-file digest alone cannot authenticate an arbitrary incomplete prefix.

Run the genuine hosted Windows diagnostic after compiling the native test
binary with Go on Windows:

    go test -c -o browser-prefix-test.exe ./internal/browserhandoff
    python tests/nova_windows_browser_held_prefix.py --browser <pinned Chrome for Testing chrome.exe> --native-test browser-prefix-test.exe --extension-manifest browser-extension/manifest.json --output <isolated evidence path>

The fixture uses one disposable Chromium profile and local fixture, without
Playwright taking over its managed download directory. It records
browser-reported progress, actual Windows locked file size where available,
pinned prefix validation, and server socket writes separately. It resumes
the exact same browser item (never cancels) and verifies final browser
SHA-256. A lack of stable shareable file is an explicit fail-closed result,
not a zero-length proof. The actual Windows test must run before claiming any
held-prefix support.

An independently verified local prefix is useful for data integrity, but
does not generally prove how many further payload bytes have been buffered
or discarded in the browser/transport. To assert no duplicated payload in a
live handoff, independently prove exact transport coverage and its stable
mapped continuation offset (or use a cooperatively synchronized source);
then establish separately authorized terminal browser ownership before
resuming from that pinned offset. No production transfer changes were
enabled here.
