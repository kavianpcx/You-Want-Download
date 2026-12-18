# Nova first-click ownership QA and future browser-created handoff gate

These are test-only fixtures, not a feature claim. They change no packaged
permissions or extension registration. The packaged extension leaves all
already-created browser downloads under browser ownership.

## Controlled first click

Build the actual native host and the small loopback-only commit driver, then
run the Chromium fixture:

```sh
go build -o /tmp/ywd-ownership-native ./cmd/ywd-browser-host
go build -o /tmp/ywd-ownership-commit tests/fixtures/ownership/commit_review.go
python tests/nova_first_click_ownership.py \
  --browser /path/to/Chromium --native /tmp/ywd-ownership-native \
  --commit /tmp/ywd-ownership-commit
node tests/fixtures/ownership/existing-download-prototype.mjs
```

The Python test uses a genuine browser click and native download event
against a controlled 10 MiB server. The real selection/content script is
loaded into the test page and the native messaging browser route is replaced
by a fixture that frames packets to the **actual Go native helper**. The Go
driver consumes the production inbox and uses the production downloader
engine; consuming a packet and starting the engine stands in for a user's
explicit approval in the desktop review dialog. A closed loopback browser proxy (which never forwards) and explicit engine
loopback routing reach the same server and bytes. Server
counts are payload bytes successfully written, not packet captures.
This is not packaged Windows or a genuine installed-extension permissions
test. It does not measure large files, authentic CDN redirects, browser
restart, loss of a running desktop app, or Chromium security UX.

## Already-created browser download: design, not enabled

The [Chrome Downloads API](https://developer.chrome.com/docs/extensions/reference/api/downloads)
requires the downloads permission. A future adapter must request it by a
genuine user action, solely for a dedicated recognized-site capture setting.
DownloadItem metadata is a notification after a download begins, not proof
of the original HTTP request method, absence of cookies, replayability or
an exclusively associated user click. Chrome also explicitly documents
that the cancel call can finish after the download has completed, interrupted
otherwise, or disappeared. Its return value alone is not a cancellation receipt.

Safe initial scope is one owner-authorized first-party manifest or explicit
site integration with a documented stable credential-free HTTPS GET, a trusted
digest, no redirects and a browser-originated correlation token. Validate
browser family/channel, private mode, stable locally scoped profile identity,
exact browser download ID, first-party manifest association, final URL and
stable content identifier. A URL suffix or lack of a query string is not
proof. Keep other transfers entirely browser-owned; do not capture browser
cookies, authorization headers, private credentials, arbitrary local files,
or log private query tokens.

Durable protocol, assuming adapter-specific APIs can verify the exact state:

1. Persist the transaction ID, bound browser item and action intent before each
   effect. Pause only the eligible item and verify it is paused by this action.
2. Ask native to **prepare** by reserving a provisional ID and validating saved
   path and stable source metadata **without touching the payload**. An inbox
   review ACK is not prepare/commit authority. Respect native auto-launch policy.
3. Wait for explicit native review acceptance; abort provisional state on
   refusal, timeout or browser completion. Resume only if a fresh browser
   query establishes the original item still exists, is unchanged, and was
   paused by this transaction.
4. Ask the browser to cancel. After waiting for its event queue/API contract,
   verify this exact item is terminal **and** was cancelled by this action. Do
   not commit on missing, interrupted for unrelated reasons, ambiguous or
   already complete. Do not remove browser history or delete its files.
5. Persist the cancellation evidence, then send **commit** using the same
   transaction. Native must save the transaction→job mapping before a worker
   can start, and return the same job for retransmissions. A lost commit ACK
   calls for lookup/retry by the *same* ID, never a new YWD or browser download.
   Do not treat unknown ACK as permission to fall back.
6. If cancellation was confirmed but commit is conclusively impossible,
   surface a recovery card that explains the cancellation and offers a fresh
   user-chosen source. Don't silently resend an expired or one-use URL. A
   browser/desktop crash between the irreversible cancel and commit can't
   be made transactional by a generic API callback. Preserve that ambiguity
   explicitly; stop rather than lose or duplicate an unseen transfer.

Use a capped encrypted/OS-protected persistent journal (no secrets in logs),
a bounded lookup on app/worker startup or explicit retry, and expiration that
never silently discards pending recovery. Pin actual browser APIs in nightly
compatibility tests before showing a capability as verified. The pure JS
model asserts safety gates and stale/ambiguous/drop cases; it does not attempt
API operations or establish recoverability on real browser profiles.
