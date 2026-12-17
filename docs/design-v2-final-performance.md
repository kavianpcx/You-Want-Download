# Final QA: performance scope and measurement

## Backend bottlenecks

An isolated Go benchmark on Linux amd64 (Go 1.24.12, AMD EPYC 9V74, three runs, 10,000 synthetic completed files) splits the path into:

| Phase | Median wall time/op | Approx. allocated B/op |
|---|---:|---:|
| Cached durable JSON file read | 0.73 ms | 3.19 MB |
| Durable JSON decode | 29.0 ms | 6.55 MB |
| Snapshot clone under the engine lock | 1.23 ms | 3.92 MB |
| Full event serialization, clone excluded | 7.60 ms | 3.39 MB |

The full-state payload in this fixture is 3,180,344 bytes. These timings do not include recovery validation, scheduling, bridge transport, JS parsing, renderer work, or cold OS storage. A profile containing active segmented transfers can have more expensive snapshots.

The current engine reads durable history as a unit and clones job and queue state before publishing; the frontend computes derived sort/group state separately. The existing bounded first startup response avoids putting a full payload on the bridge before first rows. It does not avoid full disk reads or all later event serialization. Existing bootstrap event coalescing and incremental DOM updates stay in place. A future revision could send authoritative keyed deltas with sequence numbers and full recovery on revision gaps, or compact and index old history; neither is justified as an unmeasured change in this pass. A bounded disk cache in a unit benchmark is not an operating-system slow-storage simulation.

Reproduce: `go test -run '^$' -bench '^BenchmarkHistoryBackendPhases' -benchmem -count=3 -benchtime=250ms .`.

## Windows repeated transfer comparison

Each same-runner pair alternates version order, uses a disposable profile with 1,000 historical items and four simultaneous real HTTP downloads (four 16 MiB deterministic files), one segment per download and 35 ms throttling between writes. All four outputs must have exact SHA-256 contents and terminal completion persisted. Report server write interval (first long request through last successful write), elapsed to observed durable completion, and the difference. The latter includes client drain, persistence and polling; server throughput is not a network packet-arrival timestamp, line-rate benchmark or public-internet estimate.

Four paired trials per design produce medians, ranges and paired differences. These are descriptive estimates, not statistical proof of no regression. Compare versions in the same shard; different hosted runners must not be used as if hardware and load were identical.

The harness samples the complete attributable process tree, independently tracking main/WebView2/other groups, post-hydration idle snapshots, and post-navigation retained memory. Surviving process CPU time may undercount churn. The first pair's 120-view-switch soak and short settling interval do not establish long-term memory behavior. A bounded CPU workload is not system-wide memory or slow-storage pressure. No test intentionally exhausts the runner.
