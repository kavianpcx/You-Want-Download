package downloader

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"testing"
	"time"
)

func TestTrafficModesRespectSavedCeilings(t *testing.T) {
	saved := Settings{Concurrency: 3, Segments: 16, SpeedLimitKiB: 1024, NetworkMode: "system", ProxyURL: "http://example.test"}
	background := trafficSettings(saved, TrafficBackground, TrafficProfiles{})
	if background.Concurrency != 1 || background.Segments != 2 || background.SpeedLimitKiB != 512 || background.ProxyURL != saved.ProxyURL {
		t.Fatalf("background = %+v", background)
	}
	boost := trafficSettings(saved, legacyTrafficBoost, TrafficProfiles{})
	if boost.Concurrency != 1 || boost.Segments != 16 || boost.SpeedLimitKiB != 1024 {
		t.Fatalf("boost = %+v", boost)
	}
	lower := Settings{Concurrency: 1, Segments: 1, SpeedLimitKiB: 128}
	if got := trafficSettings(lower, TrafficBackground, TrafficProfiles{}); got.Segments != 1 || got.SpeedLimitKiB != 128 {
		t.Fatalf("mode raised a manual cap: %+v", got)
	}
	lower.SpeedLimitKiB = 0
	if got := trafficSettings(lower, TrafficBackground, TrafficProfiles{}); got.SpeedLimitKiB != 512 {
		t.Fatalf("background unlimited cap = %+v", got)
	}
	if got := trafficSettings(saved, "future-or-invalid", TrafficProfiles{}); got.Concurrency != saved.Concurrency || got.Segments != saved.Segments || got.SpeedLimitKiB != saved.SpeedLimitKiB {
		t.Fatalf("unknown persisted mode did not default to manual: %+v", got)
	}
}

func TestTrafficModeAndPriorityDurableAtomic(t *testing.T) {
	root := t.TempDir()
	state := filepath.Join(root, "state.json")
	e := New(state, root)
	if err := e.SetTrafficMode("bogus"); err == nil {
		t.Fatal("invalid mode accepted")
	}
	// Use held jobs so no network request is possible while testing persistence.
	q, err := e.SaveBatch(BatchRequest{URLs: []string{"https://example.test/a", "https://example.test/b"}, QueueName: "Paused"})
	if err != nil {
		t.Fatal(err)
	}
	a, b := e.jobs[0].ID, e.jobs[1].ID
	if err = e.SetTrafficMode(TrafficBackground); err != nil {
		t.Fatal(err)
	}
	if got := e.TrafficState(); got.ConfiguredConcurrency != 3 || got.EffectiveConcurrency != 1 || got.ConfiguredConnections != DefaultConnections {
		t.Fatalf("manual preferences changed: %+v", got)
	}
	if err = e.SetDownloadPriority([]string{a, "missing"}, PriorityHigh); err == nil || e.jobs[0].Priority != "" {
		t.Fatal("partial selection accepted")
	}
	if err = e.SetDownloadPriority([]string{a, b}, PriorityHigh); err != nil {
		t.Fatal(err)
	}
	if err = os.Mkdir(state+".tmp", 0700); err != nil {
		t.Fatal(err)
	}
	if err = e.SetTrafficMode(TrafficMaximum); err == nil || e.TrafficState().Mode != TrafficBackground {
		t.Fatal("failed write did not roll back mode")
	}
	if err = e.SetDownloadPriority([]string{a, b}, PriorityLow); err == nil || e.jobs[0].Priority != PriorityHigh || e.jobs[1].Priority != PriorityHigh {
		t.Fatal("failed priority write did not roll back")
	}
	if err = os.Remove(state + ".tmp"); err != nil {
		t.Fatal(err)
	}
	if err = e.UpdateSettings(Settings{Concurrency: 2, Segments: 4}); err != nil {
		t.Fatal(err)
	}
	if e.TrafficState().Mode != TrafficBackground {
		t.Fatal("legacy preferences update reset mode")
	}
	next := New(state, root)
	if err = next.Init(); err != nil {
		t.Fatal(err)
	}
	defer next.Close()
	if got := next.TrafficState(); got.Mode != TrafficBackground || got.ConfiguredConcurrency != 2 || got.ConfiguredConnections != 4 {
		t.Fatalf("restart lost mode or manual preferences: %+v", got)
	}
	for _, j := range next.Snapshot().Items {
		if j.Priority != PriorityHigh || j.QueueID != q || !j.QueueHeld || j.Status != "held" {
			t.Fatalf("restart changed hold or priority: %+v", j)
		}
	}
	if err = next.SetTrafficMode(TrafficBalanced); err != nil {
		t.Fatal(err)
	}
	if got := next.TrafficState(); got.EffectiveConcurrency != 2 || got.EffectiveConnections != 4 || got.EffectiveSpeedLimitKiB != 0 {
		t.Fatalf("balanced failed to restore original preference: %+v", got)
	}
}

func TestPriorityUsesStableEligibleRankAndQueuePosition(t *testing.T) {
	a := &Job{ID: "first", QueueID: "q", QueuePosition: 2, Priority: PriorityHigh}
	b := &Job{ID: "second", QueueID: "q", QueuePosition: 1, Priority: PriorityHigh}
	c := &Job{ID: "normal", QueueID: "q", QueuePosition: 0}
	d := &Job{ID: "low", Priority: PriorityLow}
	e := &Job{ID: "global"}
	ready := []*Job{d, e, c, a, b}
	grouped := map[string][]*Job{"q": {c, a, b}}
	rankWaitingJobs(ready, grouped)
	if ready[0] != a || ready[1] != b || ready[2] != e || ready[3] != c || ready[4] != d {
		t.Fatalf("bad global rank: %+v", ready)
	}
	if grouped["q"][0] != b || grouped["q"][1] != a || grouped["q"][2] != c {
		t.Fatalf("priority ties did not preserve queue order")
	}
	if a.QueuePosition != 2 || b.QueuePosition != 1 || c.QueuePosition != 0 {
		t.Fatal("sorting mutated stored positions")
	}
}

func TestTrafficModesAndPriorityActualHTTPAdmission(t *testing.T) {
	requests := make(chan string, 10)
	// A gate guarantees that an active transfer is still running when the
	// mode changes. Its bytes and identity must be unaffected.
	gate := make(chan struct{})
	payload := []byte("actual payload")
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		requests <- r.URL.Path
		if r.URL.Path == "/active" {
			select {
			case <-gate:
			case <-r.Context().Done():
				return
			}
		}
		w.Header().Set("Content-Length", fmt.Sprint(len(payload)))
		_, _ = w.Write(payload)
	}))
	defer srv.Close()
	root := t.TempDir()
	state := filepath.Join(root, "state.json")
	// Configure fixture records before scheduler starts so order is deterministic.
	jobs := []*Job{
		{ID: "held", URL: srv.URL + "/held", FileName: "held", Directory: root, Target: filepath.Join(root, "held"), Status: "held", QueueHeld: true, Priority: PriorityHigh},
		{ID: "low", URL: srv.URL + "/low", FileName: "low", Directory: root, Target: filepath.Join(root, "low"), Status: "queued", Priority: PriorityLow},
		{ID: "hi2", URL: srv.URL + "/hi2", FileName: "hi2", Directory: root, Target: filepath.Join(root, "hi2"), Status: "queued", QueueID: "q", QueuePosition: 2, Priority: PriorityHigh},
		{ID: "hi1", URL: srv.URL + "/hi1", FileName: "hi1", Directory: root, Target: filepath.Join(root, "hi1"), Status: "queued", QueueID: "q", QueuePosition: 1, Priority: PriorityHigh},
		{ID: "active", URL: srv.URL + "/active", FileName: "active", Directory: root, Target: filepath.Join(root, "active"), Status: "queued", Priority: PriorityHigh},
	}
	cfg := Settings{Concurrency: 3, Segments: 4, DownloadDirectory: root, NetworkMode: "system"}
	raw, err := json.Marshal(downloadState{Snapshot: Snapshot{TrafficMode: legacyTrafficBoost, Items: jobs, Settings: cfg, Queues: []DownloadQueue{{ID: "q", Name: "Ranked", Concurrency: 1}}}})
	if err != nil {
		t.Fatal(err)
	}
	if err = os.WriteFile(state, raw, 0600); err != nil {
		t.Fatal(err)
	}
	e := New(state, root)
	if err = e.Init(); err != nil {
		t.Fatal(err)
	}
	defer e.Close()
	defer closeIfOpen(gate)
	nextRequest := func(want string) {
		t.Helper()
		select {
		case got := <-requests:
			if got != want {
				t.Fatalf("started %q before %q", got, want)
			}
		case <-time.After(5 * time.Second):
			t.Fatalf("timeout waiting for %q", want)
		}
	}
	nextRequest("/active")
	if err = e.SetTrafficMode(TrafficBackground); err != nil {
		t.Fatal(err)
	}
	if got := e.TrafficState(); got.ActiveCount != 1 || got.EffectiveConcurrency != 1 {
		t.Fatalf("mode state while active: %+v", got)
	}
	select {
	case got := <-requests:
		t.Fatalf("new transfer began or active transfer restarted: %q", got)
	case <-time.After(450 * time.Millisecond):
	}
	close(gate)
	nextRequest("/hi1")
	nextRequest("/hi2")
	nextRequest("/low")
	for _, name := range []string{"active", "hi1", "hi2", "low"} {
		waitAssignment(t, func() bool { job, err := e.Get(name); return err == nil && job.Status == "completed" }, "traffic transfer did not complete")
		raw, err := os.ReadFile(filepath.Join(root, name))
		if err != nil || !bytes.Equal(raw, payload) {
			t.Fatalf("payload %s was changed or lost: %v", name, err)
		}
	}
	select {
	case got := <-requests:
		t.Fatalf("unexpected network activity: %q", got)
	default:
	}
}

func closeIfOpen(c chan struct{}) {
	select {
	case <-c:
	default:
		close(c)
	}
}

// Range server fixture exercises the real per-file limiter and connection
// planning, not merely the effective-setting projection.
func TestBackgroundModeRealRangeTransfer(t *testing.T) {
	srv, _ := fixture(t, false)
	defer srv.Close()
	e := newEngine(t, t.TempDir())
	if err := e.UpdateSettings(Settings{Concurrency: 3, Segments: 8}); err != nil {
		t.Fatal(err)
	}
	if err := e.SetTrafficMode(TrafficBackground); err != nil {
		t.Fatal(err)
	}
	digest := sha256.Sum256(blob)
	started := time.Now()
	id, err := e.Add(AddRequest{URL: srv.URL + "/file.bin", SHA256: hex.EncodeToString(digest[:])})
	if err != nil {
		t.Fatal(err)
	}
	waitAssignment(t, func() bool {
		for _, j := range e.Snapshot().Items {
			if j.ID != id || j.TransferDiagnostics == nil {
				continue
			}
			d := j.TransferDiagnostics
			if d.ConfiguredMax != 2 || d.PeakHTTPRequests > 2 {
				t.Fatalf("background requests exceeded effective cap: %+v", d)
			}
			return d.BodyBytesRead > 0
		}
		return false
	}, "background transfer did not begin")
	job := await(t, e, id)
	if elapsed := time.Since(started); elapsed < 5*time.Second {
		t.Fatalf("background 512 KiB/s did not pace payload: %v", elapsed)
	}
	raw, err := os.ReadFile(job.Target)
	if err != nil || sha256.Sum256(raw) != digest || !job.Verified {
		t.Fatalf("background changed data or lost verification: %+v %v", job, err)
	}
	if got := e.TrafficState(); got.ConfiguredConnections != 8 || got.EffectiveConnections != 2 || got.ConfiguredSpeedLimitKiB != 0 || got.EffectiveSpeedLimitKiB != 512 {
		t.Fatalf("manual preferences lost: %+v", got)
	}
}
