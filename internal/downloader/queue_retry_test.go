package downloader

import (
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"sync/atomic"
	"testing"
	"time"
)

func TestQueueRetryOptInRetriesTransientHTTPFailure(t *testing.T) {
	var probes atomic.Int32
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("Range") == "bytes=0-0" && probes.Add(1) == 1 {
			http.Error(w, "try later", http.StatusServiceUnavailable)
			return
		}
		w.Header().Set("Content-Length", "7")
		_, _ = fmt.Fprint(w, "payload")
	}))
	defer server.Close()
	root := t.TempDir()
	e := New(filepath.Join(root, "state.json"), root)
	if err := e.Init(); err != nil {
		t.Fatal(err)
	}
	defer e.Close()
	queue, err := e.SaveBatch(BatchRequest{URLs: []string{server.URL + "/fixture.dat"}, QueueName: "Retry"})
	if err != nil {
		t.Fatal(err)
	}
	if err := e.SetQueueRetryLimit(queue, 1); err != nil {
		t.Fatal(err)
	}
	if _, err := e.StartQueue(queue); err != nil {
		t.Fatal(err)
	}
	deadline := time.Now().Add(10 * time.Second)
	sawPending := false
	for time.Now().Before(deadline) {
		j := e.Snapshot().Items[0]
		sawPending = sawPending || (j.QueueRetryAt != "" && j.Status == "queued")
		if j.Status == "completed" {
			data, err := os.ReadFile(j.Target)
			if err != nil || string(data) != "payload" || !sawPending || probes.Load() != 2 {
				t.Fatalf("completion data=%q, err=%v, pending=%t, probes=%d", data, err, sawPending, probes.Load())
			}
			return
		}
		time.Sleep(25 * time.Millisecond)
	}
	t.Fatalf("retry failed: %+v", e.Snapshot().Items[0])
}

func TestQueueRetryIsBoundedAndDisablingCancelsPending(t *testing.T) {
	root := t.TempDir()
	e := New(filepath.Join(root, "state.json"), root)
	qid, err := e.SaveBatch(BatchRequest{URLs: []string{"https://example.net/test.zip"}, QueueName: "Later"})
	if err != nil {
		t.Fatal(err)
	}
	j := e.jobs[0]
	j.Status, j.QueueHeld = "error", false
	now := time.Now()
	temporary := transferHTTPError{status: 429, retryAfter: "30"}
	if e.setQueueRetryLocked(j, temporary, now) {
		t.Fatal("enabled retries by default")
	}
	if err := e.SetQueueRetryLimit(qid, 1); err != nil {
		t.Fatal(err)
	}
	if e.setQueueRetryLocked(j, transferHTTPError{status: 404}, now) {
		t.Fatal("retried a permanent HTTP error")
	}
	if !e.setQueueRetryLocked(j, temporary, now) || e.setQueueRetryLocked(j, temporary, now) {
		t.Fatal("retry budget was not enforced")
	}
	when, err := time.Parse(time.RFC3339Nano, j.QueueRetryAt)
	if err != nil || when.Sub(now) != 30*time.Second {
		t.Fatal("did not respect Retry-After")
	}
	if err := e.SetQueueRetryLimit(qid, 0); err != nil {
		t.Fatal(err)
	}
	if j.QueueRetryAt != "" || j.Status != "error" {
		t.Fatal("pending automatic retry survived disabling it")
	}
}
