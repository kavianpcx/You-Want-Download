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

## Desktop storage boundary

The downloader now provides an internal, in-process queue boundary. It is
not exported through Wails or the native message handler; the browser inbox
reservation capability alone cannot call it. The sequence is:

1. Reserve with a sealed, recently assessed candidate and the actual
   chosen destination. This writes one reversible durable receipt and checks
   target availability, without network, a job row, or scheduler release.
2. Persist an exact per-transaction desktop user approval capability in a
   trusted UI controller. The Go boundary refuses wrong browser/download
   identity, stale preparation, and terminal or aborted reservations. The
   capability cannot be synthesized from a browser-inbox receipt.
3. Only a trusted browser mediator may submit terminal proof paired with
   that approval capability. It must observe the original extension-owned
   item, exact same-ID cancellation call/event, interrupted USER_CANCELED
   state and inability to resume. Browser 'paused' may remain true after
   cancellation; it is not proof of terminal state. Ordinary external JSON
   is not eligible proof.
4. Save the pinned job and committed receipt together before exposing work
   to the scheduler. Duplicate acknowledgments return the same durable job
   ID, including after a lost response. A save error rolls back both and
   remains retryable with the same valid proof. Abort remains durable.
5. The guarded transfer disallows redirected requests, mirrors, changes of
   origin, credential forwarding, environment or application proxies, and
   unsupported routes. The initial mode only connects to validated public
   IPv4 DNS results using normal certificate verification. Each request
   carries the exact If-Match, accepts only the pinned representation, and
   uses the existing complete-file SHA-256 verification before publication.

The desktop backend and browser decision fixture do not yet constitute a
live supported end-to-end entry point: trusted pin provisioning, policy
storage/consent UI, permission state, direct extension↔desktop mediator,
a measured replay HEAD transport and exact cross-process event attribution
must be implemented and tested before enabling cancellation. Report both
the number of already-delivered browser bytes and any desktop replay
bytes; exclusive ownership does not imply zero repeated payload.

## Protected metadata and optional browser observation

A successful in-process replay preflight now uses one real conditional
HEAD rather than accepting a browser-supplied replay fact. The caller must
hold a sealed plan from independent pinning, explicit exact-origin consent
and verified browser request attribution, and must explicitly authorize the
protected direct route. The transport is bounded, credential-free, does
not follow redirects, does not read a response body and does not fall back
to GET. It checks normal verified TLS, the same strong ETag and exact
length, and stops on redirects, changed representations, cache/encoding
ambiguity, proxies or non-public DNS results. This pinned direct IPv4
socket policy is also reused by the durable downloader. A preflight
success only authorizes the preparation capability; it never pauses or
cancels the browser. Synthetically filling ReplayFact cannot produce an
engine-usable Candidate.

The paired Windows Chromium page optionally offers a concrete experiment
for its one user-initiated browser download. The user must deliberately
grant observation for that exact HTTPS origin. It sends a fresh random
correlation header containing no URL, digest, session key or artifact
secret. Genuine webRequest events must see the same extension initiator,
exact GET, correlation header and request ID on a matching strong,
identity-coded network response. Unexpected headers, cookies, referrer,
redirects, cached/ambiguous responses or absence of that attribution fail
closed. Header values are not exported or logged. A positive UI report is
just local browser observation, not a desktop approval or a replay/cancel
decision. The ordinary unchecked path sends no correlation header and does
not request the observation permission.

The hosted Chromium association fixture uses one real local HTTP request
and the packaged collector. It reports whether Chrome actually exposed
exact attribution or why the proof remained unavailable. Loopback HTTP is
intentionally excluded from production replay eligibility, even if the
browser attribution test passes. The real TLS Go test independently
exercises conditional HEAD with a pinned test root/socket and exactly
one operation. Neither is evidence of an activated transfer. Keep the
browser in control until genuine browser attribution, protected replay,
desktop final approval, cancellation, and durable recovery are connected
and verified together.
