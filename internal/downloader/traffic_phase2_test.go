package downloader

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"testing"
	"time"
)

func TestNextTrafficProfilesPersistAndRespectGlobalLimits(t *testing.T) {
	dir := t.TempDir()
	state := filepath.Join(dir, "state.json")
	e := New(state, dir)
	cfg := e.settings
	cfg.Concurrency = 3
	cfg.Segments = 16
	cfg.SegmentsAuto = true
	cfg.SpeedLimitKiB = 2048
	if err := e.UpdateSettings(cfg); err != nil {
		t.Fatal(err)
	}
	p := TrafficProfiles{
		Background: TrafficProfile{Concurrency: 2, Connections: 3, SpeedLimitKiB: 256, Adaptive: false},
		Custom:     TrafficProfile{Concurrency: 5, Connections: 32, SpeedLimitKiB: 4096, Adaptive: true},
	}
	if err := e.SetTrafficProfiles(p); err != nil {
		t.Fatal(err)
	}
	for _, test := range []struct {
		mode                      string
		count, connections, speed int
		adaptive                  bool
	}{
		{TrafficBalanced, 3, 16, 2048, true}, {TrafficMaximum, 3, 16, 2048, false},
		{TrafficBackground, 2, 3, 256, false}, {TrafficCustom, 3, 16, 2048, true},
	} {
		if err := e.SetTrafficMode(test.mode); err != nil {
			t.Fatal(err)
		}
		s := e.TrafficState()
		if s.ConfiguredConcurrency != 3 || s.ConfiguredConnections != 16 || s.ConfiguredSpeedLimitKiB != 2048 || !s.ConfiguredAdaptive || s.EffectiveConcurrency != test.count || s.EffectiveConnections != test.connections || s.EffectiveSpeedLimitKiB != test.speed || s.EffectiveAdaptive != test.adaptive {
			t.Fatalf("profile %s wrong: %+v", test.mode, s)
		}
	}
	invalid := p
	invalid.Custom.SpeedLimitKiB = -1
	if err := e.SetTrafficProfiles(invalid); err == nil || e.TrafficState().Profiles != p {
		t.Fatal("invalid custom cap accepted")
	}
	if err := os.Mkdir(state+".tmp", 0700); err != nil {
		t.Fatal(err)
	}
	updated := p
	updated.Background.Concurrency = 1
	if err := e.SetTrafficProfiles(updated); err == nil || e.TrafficState().Profiles != p {
		t.Fatal("profile failed-write rollback broken")
	}
	if err := os.Remove(state + ".tmp"); err != nil {
		t.Fatal(err)
	}
	next := New(state, dir)
	if err := next.Init(); err != nil {
		t.Fatal(err)
	}
	defer next.Close()
	if got := next.TrafficState(); got.Profiles != p || got.Mode != TrafficCustom {
		t.Fatalf("restart lost mode/profile: %+v", got)
	}
	if got := storedTrafficProfiles(TrafficProfiles{}, cfg, legacyTrafficBoost); got.Custom.Concurrency != 1 || storedTrafficMode(legacyTrafficBoost) != TrafficCustom {
		t.Fatalf("legacy focus migration changed previous restriction: %+v", got)
	}
}

func TestNextPriorityFairnessRealHTTPAndQueueLimits(t *testing.T) {
	requests := make(chan string, 30)
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		requests <- r.URL.Path
		w.Header().Set("Content-Length", "5")
		_, _ = w.Write([]byte("ready"))
	}))
	defer srv.Close()
	dir := t.TempDir()
	state := filepath.Join(dir, "state.json")
	var jobs []*Job
	for _, p := range []string{PriorityHigh, PriorityNormal, PriorityLow} {
		for i := 1; i <= 8; i++ {
			name := fmt.Sprintf("%s%d", p, i)
			jobs = append([]*Job{{ID: name, URL: srv.URL + "/" + name, FileName: name, Directory: dir, Target: filepath.Join(dir, name), Status: "queued", Priority: storedPriority(p)}}, jobs...)
		}
	}
	// Held/future/queued retry jobs may not enter any priority dispatch lane.
	future := time.Now().Add(time.Hour).UTC().Format(time.RFC3339Nano)
	for _, name := range []string{"held", "scheduled", "retry"} {
		j := &Job{ID: name, URL: srv.URL + "/" + name, FileName: name, Directory: dir, Target: filepath.Join(dir, name), Status: "queued", Priority: PriorityHigh, FirstRequested: true}
		switch name {
		case "held":
			j.QueueHeld = true
		case "scheduled":
			j.ScheduledAt = future
		case "retry":
			j.QueueRetryAt = future
		}
		jobs = append(jobs, j)
	}
	raw, err := json.Marshal(downloadState{Snapshot: Snapshot{TrafficMode: TrafficBalanced, Items: jobs, Settings: Settings{Concurrency: 1, Segments: 1, DownloadDirectory: dir, NetworkMode: "system"}}})
	if err != nil {
		t.Fatal(err)
	}
	if err = os.WriteFile(state, raw, 0600); err != nil {
		t.Fatal(err)
	}
	e := New(state, dir)
	if err = e.Init(); err != nil {
		t.Fatal(err)
	}
	defer e.Close()
	want := []string{"/high1", "/high2", "/high3", "/high4", "/normal1", "/normal2", "/low1", "/high5", "/high6", "/high7", "/high8", "/normal3", "/normal4", "/low2"}
	for _, path := range want {
		select {
		case got := <-requests:
			if got != path {
				t.Fatalf("expected %q got %q", path, got)
			}
		case <-time.After(5 * time.Second):
			t.Fatalf("timed out %s", path)
		}
	}
	// First request bypasses rank once, but repeated requests never suppress
	// the next weighted dispatch. Queue capacity may block an explicit job.
	blocked := &Job{ID: "blocked", QueueID: "q", Priority: PriorityHigh, FirstRequested: true}
	explicit := &Job{ID: "explicit", Priority: PriorityLow, FirstRequested: true}
	high := &Job{ID: "high", Priority: PriorityHigh}
	otherFirst := &Job{ID: "otherFirst", Priority: PriorityLow, FirstRequested: true}
	w := newFairWaiting([]*Job{blocked, explicit, high, otherFirst}, map[string][]*Job{"q": {blocked}})
	cursor := 0
	prior := false
	limits, active := map[string]int{"q": 1}, map[string]int{"q": 1}
	if got := w.next(&cursor, &prior, limits, active); got != explicit || !prior {
		t.Fatalf("expected legal explicit first; got %+v", got)
	}
	if got := w.next(&cursor, &prior, limits, active); got != high || prior {
		t.Fatalf("explicit swallowed fairness: %+v", got)
	}
	if got := w.next(&cursor, &prior, limits, active); got != otherFirst {
		t.Fatalf("next permitted explicit missing: %+v", got)
	}
	if got := w.next(&cursor, &prior, limits, active); got != nil {
		t.Fatalf("queue limit bypassed: %+v", got)
	}
}

func TestNextStartFirstAndAtomicRuleQueuePriority(t *testing.T) {
	dir := t.TempDir()
	e := New(filepath.Join(dir, "state.json"), dir)
	q, err := e.CreateQueue("Rule", 2)
	if err != nil {
		t.Fatal(err)
	}
	id, err := e.Add(AddRequest{URL: "https://example.test/file", QueueID: q, Priority: PriorityLow})
	if err != nil {
		t.Fatal(err)
	}
	j, _ := e.Get(id)
	if j.Status != "held" || !j.QueueHeld || j.QueueID != q || j.QueuePosition != 1 || j.Priority != PriorityLow {
		t.Fatalf("rule routing not atomic: %+v", j)
	}
	if err = e.StartDownloadFirst(id, true); err == nil {
		t.Fatal("named hold bypass")
	}
	future := time.Now().Add(time.Hour).UTC().Format(time.RFC3339)
	if err = e.ScheduleQueue(q, future); err != nil {
		t.Fatal(err)
	}
	if _, err = e.Add(AddRequest{URL: "https://example.test/another", QueueID: q, RequireUnscheduledQueue: true}); err == nil {
		t.Fatal("automatic rule inserted into scheduled queue")
	}
	if _, err = e.Add(AddRequest{URL: "https://example.test/missing", QueueID: "missing"}); err == nil {
		t.Fatal("missing queue accepted")
	}
	if _, err = e.Add(AddRequest{URL: "https://example.test/inval", Priority: "extreme"}); err == nil {
		t.Fatal("invalid priority accepted")
	}
	if _, err = e.Add(AddRequest{URL: "https://example.test/media", PublicMedia: true, QueueID: q}); err == nil {
		t.Fatal("guarded signed media allowed deferred routing")
	}
	id, err = e.Add(AddRequest{URL: "https://example.test/scheduled", ScheduledAt: future, Priority: PriorityHigh})
	if err != nil {
		t.Fatal(err)
	}
	if err = e.Pause(id); err != nil {
		t.Fatal(err)
	}
	if err = e.Resume(id); err != nil {
		t.Fatal(err)
	}
	j, _ = e.Get(id)
	if j.ScheduledAt != future {
		t.Fatal("ordinary resume silently removed future schedule")
	}
	if err = e.StartDownloadFirst(id, false); !errors.Is(err, errScheduledFirst) {
		t.Fatalf("confirmation not requested: %v", err)
	}
	j, _ = e.Get(id)
	if j.ScheduledAt != future || j.FirstRequested {
		t.Fatal("rejected schedule override mutated state")
	}
	if err = e.StartDownloadFirst(id, true); err != nil {
		t.Fatal(err)
	}
	j, _ = e.Get(id)
	if j.ScheduledAt != "" || !j.FirstRequested || j.Status != "queued" || j.Priority != PriorityHigh {
		t.Fatalf("confirmed start first: %+v", j)
	}
	e.mu.Lock()
	actual, _ := e.findLocked(id)
	actual.QueueRetryAt = future
	e.mu.Unlock()
	if err = e.StartDownloadFirst(id, true); err == nil {
		t.Fatal("future retry delay bypassed")
	}
	if len(e.Snapshot().Items) != 2 {
		t.Fatal("rejected Add made entries")
	}
}

func TestNextDigestGeneratedVerifiedMismatchAndOwnedCleanup(t *testing.T) {
	payload := bytes.Repeat([]byte("verified payload"), 256)
	hash := sha256.Sum256(payload)
	actual := hex.EncodeToString(hash[:])
	bad := hex.EncodeToString(make([]byte, 32))
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Length", fmt.Sprint(len(payload)))
		_, _ = w.Write(payload)
	}))
	defer srv.Close()
	dir := t.TempDir()
	e := newEngine(t, dir)
	for _, tc := range []struct {
		name, expected, state string
		verified              bool
	}{
		{"generated", "", verificationNotRequested, false}, {"match", actual, verificationMatch, true},
		{"mismatch", bad, verificationMismatch, false},
	} {
		id, err := e.Add(AddRequest{URL: srv.URL + "/" + tc.name, FileName: tc.name, SHA256: tc.expected})
		if err != nil {
			t.Fatal(err)
		}
		if tc.state == verificationMismatch {
			j := waitForDownloadError(t, e, id)
			if j.ActualSHA256 != actual || j.VerificationState != verificationMismatch || j.Verified || j.FailedAt == "" || j.CompletedAt != "" {
				t.Fatalf("mismatch/terminal evidence wrong: %+v", j)
			}
			if _, err = os.Stat(j.Target); !os.IsNotExist(err) {
				t.Fatal("unverified file published")
			}
			if sizes, count, err := e.partialSizes(j, j.Parts); err != nil || count != int64(len(payload)) || len(sizes) == 0 {
				t.Fatal("recoverable mismatched bytes not retained", count, err)
			}
			preview, err := e.PreviewTemporaryCleanup()
			if err != nil || preview.ProtectedDownloads < 1 {
				t.Fatal("cleanup failed to protect mismatch", preview, err)
			}
			if _, err = e.ConfirmTemporaryCleanup(preview.Token); err != nil {
				t.Fatal(err)
			}
			if _, count, err := e.partialSizes(j, j.Parts); err != nil || count != int64(len(payload)) {
				t.Fatal("manual cleanup removed recoverable mismatch", count, err)
			}
		} else {
			job := await(t, e, id)
			if job.ActualSHA256 != actual || job.VerificationState != tc.state || job.Verified != tc.verified || job.CompletedAt == "" || job.FailedAt != "" {
				t.Fatalf("generated/verified digest confused: %+v", job)
			}
			if got, err := os.ReadFile(job.Target); err != nil || !bytes.Equal(got, payload) {
				t.Fatalf("output corrupted: %v", err)
			}
		}
	}
	old := Job{SHA256: actual, Verified: true, Status: "completed"}
	normalizeVerification(&old)
	if old.VerificationState != verificationMatch || old.CompletedAt != "" || old.ActualSHA256 != "" {
		t.Fatal("invented historical digest or timestamp")
	}
}
