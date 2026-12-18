# Replay eligibility gate

`internal/browserhandoff` implements a pure fail-closed eligibility check
for a future explicitly opted-in, origin-scoped handoff. It consumes typed
facts, not native messages, and makes no desktop or browser state changes.
Its sole positive result is `may-prepare`, not authority to cancel. It is
not wired to a browser listener; no browser permissions are added here.

An active browser-owned download remains untouched unless all evidence is
available:

1. Exact user opt-in for this browser instance, profile and origin.
2. An in-progress, non-private Chromium download with a genuine
   `safe` browser verdict and an unchanged, non-query HTTPS URL.
3. Independently exact correlation between the privileged webRequest
   stream and the download's identity. Observe the actual GET and the
   complete header set including restricted fields. Reject uncertainty,
   cookies, authorization, a referrer, unexpected headers, any request body,
   redirects, cache, and ambiguous or stale request identifiers.
4. An independent, locally trusted artifact manifest pinning exact URL,
   origin, size and digest. A server saying that some bytes have a digest
   during the same network flow does not establish such a pin.
5. The observed response should give one strong ETag and fixed size.
   Independently compare these with a credential-free, nonredirecting,
   TLS-verified conditional HEAD on the approved origin, respecting public
   routing. Keep content coding at identity; reject Cookie-based variation,
   general Vary, partial/encoded responses and missing fields. Conditional
   HEAD cannot guarantee a future GET; the real downloader still needs to
   enforce the condition, coding, expected size and SHA-256 during transfer
   and before publication.

[Chromium webRequest](https://developer.chrome.com/docs/extensions/reference/api/webRequest)
documents that observing several headers, including Cookie, requires
`extraHeaders`, and subresource monitoring may need host access for both
the destination and initiator. The
[Downloads API](https://developer.chrome.com/docs/extensions/reference/api/downloads)
provides the persistent download ID, not an authoritative webRequest
request ID binding. Do not equate exact URI and similar timestamps with
exact ownership. Until the privileged collector can demonstrate an
independent unique binding, leave the original in the browser. Do not add a
global permission fallback. See [HTTP Semantics, RFC 9110](https://www.rfc-editor.org/rfc/rfc9110.html)
for strong validators and If-Match semantics.

The guard tests positive eligibility and negative classes including absent
scope, POST, cookies, signed URLs, blob/data, stale evidence, duplicate
ETags, racing/ambiguous correlation and changed representations. These
tests exercise the decision gate, not real Chromium traffic or permission
behavior. End-to-end acceptance still requires the actual privileged
observer, independently validated replay client, browser pause/verified
cancel, durable desktop commit, expected-hash enforcement and recovery.
