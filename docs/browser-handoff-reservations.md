# Browser-created transfer handoff: reservation capability only

This receipt does not change ordinary direct-link review. The Chromium
optional permissions are only available in the separately invoked review
page, not through this reservation. Browser-created downloads are never
paused, cancelled, or claimed by this capability. No network probe or
downloader job is created by a reservation. A positive reservation reply means only that the native
helper accepted a short-lived inbox receipt. It is not consent, ownership,
proof of replayability, or evidence that a browser transfer was interrupted.

The [Chromium Downloads API](https://developer.chrome.com/docs/extensions/reference/api/downloads)
exposes download state and URLs but does not attest the method, request
body, cookies, or verified digest for arbitrary page-initiated downloads.
A clean-looking HTTPS URL alone is not evidence that replay is equivalent
or that network/credentials risks are absent. An independent trusted
eligibility mechanism must be established before opt-in activation. Do
not fall back to replay of arbitrary downloads or pass raw credentials.

The native Chromium framing now accepts a distinct `handoffReservation`
object with `action` (`reserve`, `status`, or `abort`), a UUIDv4 `id`,
and a lowercase SHA-256 `fingerprint` of the proposed intent. This records
only an opaque fingerprint and UTC creation time; a request is never
forwarded to the legacy link queue, nor is a raw URL stored. The same
identifier and fingerprint are idempotent across helper invocations.
A conflicting fingerprint fails closed. Reserve and abort publish complete
records atomically without replacing existing state; abort is a tombstone
and cannot reopen the reservation. Expired records are not valid and are
retained for a day on the bounded, low-rate QA path. If local publication
cannot be made atomic, the request fails. Neither `commit` nor a
browser-generated cancellation claim is accepted.

Before activation, implement guarded user opt-in, independent replay
eligibility, exact browser instance/download identity, real pause and
cancellation proof, a durable commit integrated with the exact downloader
job ID, and reconcile ambiguous outcomes on browser/native restart.
Measure original-browser and desktop payloads at the same origin; the
same source bytes must not be downloaded by both during an ownership
transition. Exercise first download, reconnect without routine reload,
negative eligibility, refusal, expiry, retry and browser-side abort in a
genuine Chromium installation with packaged desktop binaries. Unit tests
of the native reservation or of the pure state model are not approval to
cancel a real download or evidence of passing those gates.
