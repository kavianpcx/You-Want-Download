# Startup recovery and incremental history bridge

## What blocked startup

The previous UI awaited a full State response before rendering usable data. State cloned every transfer, including nested range and route metadata, and the Wails bridge serialized the entire snapshot before JavaScript could commit the first visible rows. Engine changes could also emit additional complete snapshots during this first serialization. The Windows Wails frontend runs OnStartup and RPC dispatch in separate goroutines; an RPC could observe an uninitialized engine (or before recovery had finished) and report a misleading empty history.

The existing storage format is a JSON snapshot. Engine initialization still reads that file in full and checks partial downloads before permitting any job or queue mutation. Its scheduler, state recovery, integrity verification, and persistence format were not changed. This candidate stages bridge serialization, not disk reads. A database migration is neither necessary for the measured bridge bottleneck nor included in this work.

## Initialization priorities

| Phase | Work |
| --- | --- |
| Before the native window | Read the saved Original/V2 preference and a tiny hint for the committed theme. Allocate the engine and its recovery gate without loading history. Set the native window and WebView2 initial background for that theme. |
| First renderer work | Load current language and appearance preferences, bind the UI and backend events, render available shell controls, and request initial recovery-dependent state. The V2 watchdog starts independently of recovery so a broken renderer is not masked by slow recovery. |
| Recovery | Validate the actual stored snapshot and recover existing jobs. Wait only in operations that require the engine, e.g. history state, writes, and update installation eligibility. On failure report the real error, rather than silently presenting empty history or overwriting the failed input on quit. |
| First bounded result | OpenHistory returns preferences, actual queues, snapshot item count, version/capabilities and up to 32 jobs. There is no request to a remote metadata source. |
| Progressive bridge hydration | HistoryPage returns up to 256 additional records, always from that same ordered snapshot. The renderer determines the requested batch size within that cap. |
| Lease close | CloseHistory releases the single retained snapshot. When mutations occurred during hydration, one authoritative live state is emitted. A 30-second ceiling also releases an abandoned snapshot. |
| Normal operation | Existing engine events and incremental renderer updates resume. Queue schedules and transfer recovery remain active during UI hydration. |

Original still uses the full State renderer path. Neither presentation is installed as the default in place of Original. The native theme hint follows the committed theme only, not a reversible preview. An upgrade from a version that lacked the hint can use the native fallback color on its first launch, before the saved UI theme has synchronized once.

The bootstrap bridge uses one immutable seed, bounded response pages, stable identities, and serialized expiry/close. Concurrent changes during its short lifetime are coalesced, not discarded; progress/history data can be stale during hydration, and a final full refresh is still needed when the engine changed. This is not a permanent per-job backend event protocol. The 30-second lease is a memory and recovery safeguard, not an artificial loading duration. On ordinary shutdown no retained bootstrap snapshot is emitted or kept.

## Measured backend work

`go test -run '^$' -bench '^BenchmarkStartupHistoryBridgeJSON$' -benchtime=150ms -count=3 .` on Linux amd64, hosted AMD EPYC 9V74, Go 1.24.12. This isolates Go snapshot cloning plus initial JSON encoding, not WebView transfer, native process startup, cold storage reads, or user interaction. Both paths use the same isolated fixtures and current recovery engine; legacy-full invokes State and first-page invokes OpenHistory, serializes the seed, then closes it. These are medians of the three Go benchmark repeated-run estimates; not per-launch medians or p95s. Byte measurements exclude Wails envelope overhead. Temp file paths contribute to payload length.

| Jobs | Legacy first response | Staged first response | Legacy median | Staged median |
| ---: | ---: | ---: | ---: | ---: |
| 0 | 350 B | 377 B | 0.000976 ms | 0.001256 ms |
| 10 | 3,590 B | 3,617 B | 0.009480 ms | 0.010540 ms |
| 100 | 32,851 B | 10,778 B | 0.078994 ms | 0.039317 ms |
| 1,000 | 326,352 B | 10,812 B | 1.201 ms | 0.189 ms |
| 5,000 | 1,630,352 B | 10,811 B | 5.607 ms | 0.997 ms |
| 10,000 | 3,270,353 B | 10,845 B | 11.963 ms | 2.061 ms |

At 10,000 jobs, the sampled first response is about 99.7% smaller and synchronous Go cloning/serialization cost is about 83% lower. Initial Go allocations fell from median 9,849,328 to 3,947,535 bytes per measured operation. Some of these allocations are the immutable snapshot retained until hydration closes, so these numbers are **not** process peak-memory or leak measurements. Tiny histories incur small control metadata overhead and do not gain response-size improvement. Total transfer across all pages is not expected to shrink; this optimization avoids a large first payload and its parse/render burst.

See `design-v2-startup-bridge.json` for the same measurements. Native WebView2 paint, event dispatch, whole process tree memory, idle load, usable response time, and cold/warm startup require separate native evidence. Disk pagination, transfer scheduling, and network retry behavior are not affected by these API changes.
