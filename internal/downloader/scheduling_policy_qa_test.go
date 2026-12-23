package downloader

// Independent integration acceptance of explicit first-download scheduling
// and queue/traffic invariants using a real local HTTP endpoint. The traffic
// package's own fairness unit tests cover the deterministic dispatch sequence.
import (
	"bytes"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"sync"
	"testing"
	"time"
)

func TestIndependentTrafficScheduleAndQueuePolicy(t *testing.T) {
	var mu sync.Mutex
	requests := map[string]int{}
	payload := []byte("independent held and scheduled policy payload")
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		mu.Lock()
		requests[r.URL.Path]++
		mu.Unlock()
		w.Header().Set("Content-Length", fmt.Sprint(len(payload)))
		if r.Method != http.MethodHead {
			_, _ = w.Write(payload)
		}
	}))
	defer srv.Close()
	seen := func(path string) int { mu.Lock(); defer mu.Unlock(); return requests[path] }
	root := t.TempDir()
	state := filepath.Join(root, "state.json")
	e := New(state, root)
	if err := e.Init(); err != nil {
		t.Fatal(err)
	}
	defer e.Close()
	if err := e.UpdateSettings(Settings{Concurrency: 3, Segments: 8, DownloadDirectory: root, NetworkMode: "system", SpeedLimitKiB: 1024}); err != nil {
		t.Fatal(err)
	}
	// The custom profile has higher requested caps but must respect saved limits.
	profiles := TrafficProfiles{Background: TrafficProfile{Concurrency: 1, Connections: 2, SpeedLimitKiB: 256}, Custom: TrafficProfile{Concurrency: 8, Connections: 32, SpeedLimitKiB: 2048}}
	if err := e.SetTrafficProfiles(profiles); err != nil {
		t.Fatal(err)
	}
	if err := e.SetTrafficMode("custom"); err != nil {
		t.Fatal(err)
	}
	config := e.TrafficState()
	if config.ConfiguredConcurrency != 3 || config.EffectiveConcurrency > 3 || config.ConfiguredConnections != 8 || config.EffectiveConnections > 8 || config.ConfiguredSpeedLimitKiB != 1024 || config.EffectiveSpeedLimitKiB > 1024 {
		t.Fatalf("traffic profile raised user caps or overwrote configuration: %+v", config)
	}
	q, err := e.CreateQueue("Held QA queue", 1)
	if err != nil {
		t.Fatal(err)
	}
	held, err := e.Add(AddRequest{URL: srv.URL + "/held", Priority: PriorityHigh, QueueID: q})
	if err != nil {
		t.Fatal(err)
	}
	future := time.Now().UTC().Add(2 * time.Hour).Format(time.RFC3339)
	standalone, err := e.Add(AddRequest{URL: srv.URL + "/future", Priority: PriorityLow, ScheduledAt: future})
	if err != nil {
		t.Fatal(err)
	}
	// Never implicitly release an existing named queue, even with priority high.
	if err = e.StartDownloadFirst(held, false); err == nil {
		t.Fatal("download-first released held named queue despite no consent")
	}
	if err = e.StartDownloadFirst(held, true); err == nil {
		t.Fatal("standalone schedule confirmation incorrectly overrode a named queue")
	}
	if err = e.StartDownloadFirst(standalone, false); err == nil {
		t.Fatal("download-first overrode future start without explicit consent")
	}
	if seen("/held") != 0 || seen("/future") != 0 {
		t.Fatal("ineligible transfers performed HTTP requests")
	}
	before, err := e.Get(held)
	if err != nil || before.QueueID != q || !before.QueueHeld || before.Priority != PriorityHigh {
		t.Fatalf("initial hold or priority lost: %+v %v", before, err)
	}
	if err = e.StartDownloadFirst(standalone, true); err != nil {
		t.Fatal(err)
	}
	first := await(t, e, standalone)
	got, err := os.ReadFile(first.Target)
	if err != nil || !bytes.Equal(got, payload) || seen("/future") == 0 {
		t.Fatal("explicit standalone override did not complete exact transfer", err)
	}
	if seen("/held") != 0 {
		t.Fatal("standalone override released a different named queue")
	}
	// Only explicit named queue action makes its member eligible.
	if _, err = e.StartQueue(q); err != nil {
		t.Fatal(err)
	}
	completed := await(t, e, held)
	got, err = os.ReadFile(completed.Target)
	if err != nil || !bytes.Equal(got, payload) || seen("/held") == 0 {
		t.Fatal("named queue start did not complete exact transfer", err)
	}
	t.Logf("custom effective %d files/%d connections/%d KiB/s; explicit standalone and named queue each transferred independently", config.EffectiveConcurrency, config.EffectiveConnections, config.EffectiveSpeedLimitKiB)
}
