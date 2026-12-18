# Browser integration: Windows, local packages and transfer ownership

The Browser Integration dialog remains under **Settings → General** in both
interfaces. There is one selected browser and one shared setup backend. Setup
preparation, a native-host registry entry, and genuine extension connectivity
are distinct. Browser detection or a successful process launch is not a
connection result.

## Distribution and verification boundaries

| Browser family | Zero-cost route | Windows acceptance gate |
| --- | --- | --- |
| Google Chrome on a personal PC | Prepare the trusted, bundled extension and guide the user through the browser's own unpacked-development flow. Chrome does not offer direct personal Windows installs for arbitrary self-hosted CRX files. | Actual installed channel, correct management address, user completes required browser steps, real native handshake. |
| Microsoft Edge | Guided unpacked flow is the conservative fallback. Microsoft documents an external extension registry mechanism for appropriate packaged extensions; availability for a particular ordinary installation and signed/packed artifact must be verified before enabling that route. | Cold and warm Edge, profile selection, actual supported consent, handshake. |
| Firefox | A Mozilla-signed, unlisted XPI can be installed from a local file with browser consent. An unsigned candidate is a developer-test artifact, not a local production installer. | Genuine signed XPI; regular Firefox and ESR CI runs; correct Mozilla native-host registration; actual upgrade. |
| Other Chromium and Gecko channels/derivatives | Discovery is separate from compatibility. A portable binary or a known product executable does not prove that the correct native-host registration and installation mechanism work. | Record exact browser version and which install, handshake, first download and recovery cases passed. Keep untested entries labelled untested. |

Official requirements: [Chrome distribution](https://developer.chrome.com/docs/extensions/how-to/distribute),
[Microsoft Edge alternatives](https://learn.microsoft.com/en-us/microsoft-edge/extensions/developer-guide/alternate-distribution-options),
[Mozilla self-distribution](https://extensionworkshop.com/documentation/publish/self-distribution/),
and [Mozilla native messaging](https://developer.mozilla.org/en-US/docs/Mozilla/Add-ons/WebExtensions/Native_messaging).
No developer accounts need to be purchased and no store listing is part of this
stage. A release XPI still needs Mozilla signing. An unpacked Chromium package
may need a legitimate user reload when its *source code* changes; a new click
uses a new native helper invocation and does not require routinely reloading
the worker to reconnect.

## Download safety

The observed source-level duplicate paths were a bubbling direct-link
listener, which gave site-level handlers a chance to start an independent
transfer, and an in-flight check that let the second same-link click fall
through to the browser. The direct-click route now claims eligible, explicitly
enabled link clicks early and deduplicates in-flight duplicates. Native
requests with the same UUID and submitted links have at most one review; a new
user action has a new ID, even when the URL is identical. The acknowledgment
means the selected URLs were accepted for **review**, not that a transfer was
started or even that the desktop is running.

A submitted or timed-out native request cannot be presumed absent; do not
blindly fall back to the browser or repeat the request. Definite rejection
leaves browser fallback available. A browser-owned download must not be
cancelled just because the inbox accepted a review. The Chromium
[downloads API](https://developer.chrome.com/docs/extensions/reference/api/downloads)
can pause and cancel transfers with permission, but its download item does
not attest that a request is a replayable, unauthenticated GET. This stage does
not silently enable that permission or intercept arbitrary download events.
Blob/data URLs, signed or session-dependent resources and unsupported browser
downloads should remain with the browser. Independent browser pause/cancel,
native prepare/commit/recovery and end-to-end traffic numbers must not be
reported as verified by the explicit-link tests.

A crash between claiming a pending review and its presentation can interrupt
that review; the durable receipt prevents duplicate delivery in the bounded
window, not exactly-once UI presentation across crashes.
