package downloader

import (
	"io"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"reflect"
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

// Direct per-item confirmation and bulk confirmation must use the same timing
// policy. Queue membership is not permission to change the saved start/stop.
func TestIndividualQueueAdmissionPreservesScheduledAndStopOnlyQueues(t *testing.T) {
	var requests atomic.Int32
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		requests.Add(1)
		w.Header().Set("Content-Length", "5")
		if r.Method != "HEAD" {
			io.WriteString(w, "ready")
		}
	}))
	defer srv.Close()
	root := t.TempDir()
	e := New(filepath.Join(root, "state.json"), root)
	if err := e.Init(); err != nil {
		t.Fatal(err)
	}
	defer e.Close()
	for _, tc := range []struct {
		name        string
		start, stop string
	}{
		{"future", time.Now().Add(time.Hour).UTC().Format(time.RFC3339), time.Now().Add(2 * time.Hour).UTC().Format(time.RFC3339)},
		{"stop-only", "", time.Now().Add(time.Hour).UTC().Format(time.RFC3339)},
	} {
		q, err := e.CreateQueue(tc.name, 1)
		if err != nil {
			t.Fatal(err)
		}
		if _, err = e.Add(AddRequest{URL: srv.URL + "/" + tc.name + "-seed.bin", QueueID: q}); err != nil {
			t.Fatal(err)
		}
		if err = e.ScheduleQueueWindow(q, tc.start, tc.stop); err != nil {
			t.Fatal(err)
		}
		before := e.Snapshot().Queues
		req := AddRequest{URL: srv.URL + "/" + tc.name + ".bin", QueueID: q, Priority: PriorityHigh, FileName: tc.name + "-custom.bin", OperationID: "review-" + tc.name + "-0123456789"}
		id, err := e.Add(req)
		if err != nil {
			t.Fatal(err)
		}
		repeat, err := e.Add(req)
		if err != nil || repeat != id {
			t.Fatal(repeat, err)
		}
		j, err := e.Get(id)
		if err != nil || j.Status != "held" || !j.QueueHeld || j.QueueID != q || j.QueuePosition != 2 || j.Priority != PriorityHigh || j.FileName != req.FileName {
			t.Fatal(j, err)
		}
		if !reflect.DeepEqual(before, e.Snapshot().Queues) {
			t.Fatal("queue timing changed on individual admission")
		}
	}
	time.Sleep(100 * time.Millisecond)
	if requests.Load() != 0 {
		t.Fatal("individual scheduled/stop-only admission contacted the network")
	}
}

func TestIndividualRunningQueueAdmissionRespectsCapacity(t *testing.T) {
	var firstOnce, unblockOnce sync.Once
	first := make(chan struct{})
	unblock := make(chan struct{})
	var second atomic.Int32
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path == "/second.bin" {
			second.Add(1)
		}
		w.Header().Set("Content-Length", "5")
		if r.Method == "HEAD" {
			return
		}
		if r.URL.Path == "/first.bin" {
			firstOnce.Do(func() { close(first) })
			select {
			case <-unblock:
			case <-r.Context().Done():
				return
			}
		}
		io.WriteString(w, "ready")
	}))
	defer srv.Close()
	root := t.TempDir()
	e := New(filepath.Join(root, "state.json"), root)
	if err := e.Init(); err != nil {
		t.Fatal(err)
	}
	defer e.Close()
	defer unblockOnce.Do(func() { close(unblock) })
	q, err := e.CreateQueue("running", 1)
	if err != nil {
		t.Fatal(err)
	}
	if _, err = e.Add(AddRequest{URL: srv.URL + "/first.bin", QueueID: q}); err != nil {
		t.Fatal(err)
	}
	stop := time.Now().Add(time.Hour).UTC().Format(time.RFC3339)
	if err = e.ScheduleQueueWindow(q, "", stop); err != nil {
		t.Fatal(err)
	}
	if n, err := e.StartQueue(q); err != nil || n != 1 {
		t.Fatal(n, err)
	}
	select {
	case <-first:
	case <-time.After(5 * time.Second):
		t.Fatal("first queue transfer never started")
	}
	before := e.Snapshot().Queues
	id, err := e.Add(AddRequest{URL: srv.URL + "/second.bin", QueueID: q, Priority: PriorityHigh, FileName: "second.bin", OperationID: "review-running-0123456789"})
	if err != nil {
		t.Fatal(err)
	}
	j, err := e.Get(id)
	if err != nil || j.Status != "queued" || j.QueueHeld || j.QueuePosition != 2 || j.Priority != PriorityHigh {
		t.Fatal(j, err)
	}
	if !reflect.DeepEqual(before, e.Snapshot().Queues) {
		t.Fatal("running queue timing changed on admission")
	}
	time.Sleep(100 * time.Millisecond)
	if second.Load() != 0 {
		t.Fatal("queue concurrency was exceeded")
	}
	unblockOnce.Do(func() { close(unblock) })
	waitQueueFile(t, filepath.Join(root, "first.bin"))
	waitQueueFile(t, filepath.Join(root, "second.bin"))
	if second.Load() == 0 {
		t.Fatal("eligible queued item did not start when capacity opened")
	}
}
