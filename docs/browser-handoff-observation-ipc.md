# Scoped browser handoff observation IPC

This stage adds a bounded native claim channel; it cannot start or cancel
either transfer. There is no default interception or additional extension
permission. A browser without an exact approved observation stays in control.

1. An in-process desktop controller can mint a 90-second offer only from a
   sealed, matching candidate. The artifact fingerprint covers the exact URL,
   strong ETag, size and independently pinned SHA-256. The receipt binds the
   browser name, live process ID/generation, transaction, exact download ID
   and a hash of the receiving extension's private per-profile session key.
   The desktop supplies the peer from a previously verified observation;
   browser JSON cannot create an offer. The token and profile secret are
   not stored in plain text. Repeated reads do not create jobs.
2. The native Chromium route accepts just one framed `handoffOfferClaim`
   object of at most 1,024 bytes. All five members are required: nonce,
   profileKey, transaction, downloadId, artifactFingerprint. Unknown,
   mixed-route, null or untrusted frames fail closed. Firefox and non-Windows
   helpers never get a positive observation.
3. The Windows helper checks its exact packaged host registration and live
   process ancestry for every offer. Previous connection status is not
   identity. Existing checks enforce current SID, same Windows logon
   session, approved executable location and creation time. The recipient
   must additionally prove possession of the profiled offer and match the
   exact transaction, download and artifact.
4. A successful response is strictly `observed-only`. It carries no approval
   token, grants no browser effect, and does not enqueue a desktop job.
   Native framing, offer matching and in-engine commit are separate boundaries.
   A candidate must never route its observation receipt into the browser cancel,
   native approval, or native commit paths.

The local suite exercises invalid or absent identity, recycled browser PID,
foreign profile, mismatched download ID/transaction/fingerprint, oversized or
mixed frames, expiry, bounded storage, no raw secret in receipts, and no
download queue effects. A real compiled helper without trusted Windows
browser ancestry rejects a validly framed inquiry. Windows helper and inbox
tests cross-compile; a genuine registered Windows receiving profile must still
exercise the positive route. The user-facing producer UI, the per-profile
extension capability exchange, an independently verified protected replay result and a
live pause/cancel/commit bridge must still be connected and tested before any
browser-owner transfer is enabled.

## Deliberate user intake now available

On eligible registered Windows Chromium installations, the extension action
“Review one published file…” opens an isolated extension page. Opening it does
not request the downloads permission, download any file, or observe
unrelated history. A user deliberately enters one public queryless HTTPS URL
and presses Start in browser; only then does Chrome request its optional
permission. There is one browser-created download, identified by its returned
ID, exact URL, same extension owner, safe status, and non-private profile.
If registration, permission, ID, URL, or review verification fails, the
default browser behavior is unchanged; the page does not attempt another
download or switch ownership.

The browser provides a random review code (not the private profile
capability). Under Settings → General → Browser Integration → Manual setup →
Review a published file, the user supplies that code and a SHA-256 and exact
byte count from a publisher they independently trust. The native Windows
question shows the actual URL and values and defaults to No. An affirmative
answer alone issues a response for that exact app-selected browser, process
generation, profile key, download ID, and independently entered pin. Returning
the response to the same extension page consumes one observation marker.
An exact lost-response retry is read-only and idempotent. Nothing uses the pin
to replay, pause, or cancel the live browser transfer here.

Intake storage uses an atomic fixed slot per five-minute time bucket, a hard
bound across one-shot native host processes. It cannot replace another live
review on collision. A short-lived receipt in an older bucket keeps its full
TTL; files from older buckets are pruned on new intake. Renderer input
cannot supply the browser URL, download ID, or publisher hash from the
browser automatically; the confirmed desktop file pin is in a separate
namespace from replay eligibility on purpose.

tests/nova_handoff_pair_ui.py runs the real page in Chromium with mocked
browser/native APIs and verifies click/permission discipline and safe
negative cases. tests/windows_nova_browser_artifact_review.py is the hosted
exact Windows acceptance entry point: use the exact packaged app, helper and
extension with the pinned full Chrome for Testing binary. It explicitly
uses an immutable small public LICENSE from the owner's commit, verifies
genuine browser bytes independently, runs actual native No and Yes UI, and
asserts no desktop transfer. Until that separate test executes successfully,
there is no real Windows pair acceptance. It intentionally cannot certify an
exclusive activated desktop transfer; that still requires observed anonymous
GET correlation, a real protected replay result and verified zero-overlap
ownership reconciliation. The protected HEAD client and optional collector
are tested independently; neither is an activated transfer.

## Protected preparation for fresh paired evidence

A same-profile paired browser may now submit a separate bounded metadata
frame only after observing the app-issued review response. It must still be
the exact same browser-created item, in progress and unpaused, and its
privileged collector must have seen the matching anonymous GET at the
unchanged URL. Missing, stale, redirected, cached or completed observations
are not preparation signals. The app persists its independently-entered
pin locally during the native approval, not in the browser response. No
browser URL, credentials, header arrays, approval fields or action requests
are accepted in the metadata frame. The only response representation
values are the strong ETag and exact byte count; they are bound to the exact
app-reviewed artifact and stored for the short-lived metadata check.

The desktop manual review panel's separate Check protected replay action
loads the live exact intake, pin and authenticated observation, checks the
selected route, and issues one conditional HEAD from a sealed plan. It
declines if the browser proof ages out, the native peer changes, the network
route is unsupported, the target cannot be reserved, or TLS/ETag/size differ.
Only a successful existing downloader-engine reservation shows “Prepared.
Browser still owns the download.” A prepared receipt is inert across
restarts. The initial paired code or a native “evidence received” response
does not authorize cancellation or create a desktop download.

There is still no production cancel or commit actor on this flow. Before
activating one, connect a separate explicit final app approval capability,
persist the exact requested cancel effect before invoking the browser,
verify the same-ID Chrome terminal event/result (including non-resumable
state), then perform idempotent native commit. A lost cancel response without
durable terminal evidence must not be interpreted as success; recover by
keeping the desktop inert and giving the user honest browser status. Verify
the exact executable's real browser proof, protected preparation and failure
recovery before any release claim.
