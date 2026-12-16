package downloader

import (
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strconv"
	"strings"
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

func TestUnattendedQueueRecoversSingleStreamAndContinuesPastRefusal(t *testing.T) {
	var ordinary atomic.Int32
	const recoverPath = "/retry.bin?token=queuelink"
	data := strings.Repeat("exact queue data", 20000)
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.URL.RequestURI() {
		case recoverPath:
			if r.Header.Get("Range") != "" {
				w.WriteHeader(416)
				return
			}
			req := ordinary.Add(1)
			if req > 2 {
				w.WriteHeader(410)
				return
			}
			w.Header().Set("Content-Length", strconv.Itoa(len(data)))
			w.Header().Set("ETag", `"queue-file"`)
			w.Header().Set("Content-Type", "application/octet-stream")
			w.WriteHeader(200)
			if req == 1 {
				_, _ = fmt.Fprint(w, data[:25000])
				return
			}
			_, _ = fmt.Fprint(w, data)
		case "/refused.bin":
			w.WriteHeader(http.StatusForbidden)
		case "/next.bin":
			w.Header().Set("Content-Type", "application/octet-stream")
			_, _ = fmt.Fprint(w, "next item")
		default:
			w.WriteHeader(http.StatusNotFound)
		}
	}))
	defer server.Close()
	e := newEngine(t, t.TempDir())
	settings := e.Snapshot().Settings
	settings.Concurrency = 1
	settings.Segments = 32
	if err := e.UpdateSettings(settings); err != nil {
		t.Fatal(err)
	}
	queue, err := e.SaveBatch(BatchRequest{URLs: []string{server.URL + recoverPath, server.URL + "/refused.bin", server.URL + "/next.bin"}, QueueName: "Unattended"})
	if err != nil {
		t.Fatal(err)
	}
	if _, err = e.StartQueue(queue); err != nil {
		t.Fatal(err)
	}
	var sawRetry, sawContinued bool
	waitOnRestart(t, "mixed unattended queue", func() bool {
		jobs := e.Snapshot().Items
		byName := map[string]*Job{}
		for _, j := range jobs {
			byName[j.FileName] = j
		}
		retry, denied, next := byName["retry.bin"], byName["refused.bin"], byName["next.bin"]
		if retry == nil || denied == nil || next == nil {
			return false
		}
		sawRetry = sawRetry || (retry.Status == "queued" && retry.QueueRetryAt != "")
		sawContinued = sawContinued || (next.Status == "completed" && retry.Status != "completed")
		return retry.Status == "completed" && denied.Status == "error" && next.Status == "completed"
	})
	if !sawRetry || !sawContinued || ordinary.Load() != 2 || e.Snapshot().Settings.Segments != 32 {
		t.Fatalf("unattended retry did not yield to other files: retry=%v continued=%v full=%d", sawRetry, sawContinued, ordinary.Load())
	}
	for _, j := range e.Snapshot().Items {
		if j.FileName != "retry.bin" {
			continue
		}
		output, err := os.ReadFile(j.Target)
		if err != nil || string(output) != data {
			t.Fatalf("queued output changed: %d bytes %v", len(output), err)
		}
	}
}

func TestOnlyFinalErrorsReachDownloadNotificationObserver(t *testing.T) {
	var attempts atomic.Int32
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path == "/missing.bin" {
			w.WriteHeader(404)
			return
		}
		if attempts.Add(1) == 1 {
			w.WriteHeader(503)
			return
		}
		w.Header().Set("Content-Type", "application/octet-stream")
		_, _ = fmt.Fprint(w, "recovered")
	}))
	defer server.Close()
	e := newEngine(t, t.TempDir())
	events := make(chan FinalFailure, 4)
	e.SetOnFinalFailure(func(f FinalFailure) { events <- f })
	q, err := e.SaveBatch(BatchRequest{URLs: []string{server.URL + "/missing.bin", server.URL + "/ok.bin"}, QueueName: "Alerts"})
	if err != nil {
		t.Fatal(err)
	}
	if err = e.SetQueueRetryLimit(q, 1); err != nil {
		t.Fatal(err)
	}
	if _, err = e.StartQueue(q); err != nil {
		t.Fatal(err)
	}
	var failure FinalFailure
	select {
	case failure = <-events:
	case <-time.After(5 * time.Second):
		t.Fatal("missing terminal error")
	}
	if failure.Name != "missing.bin" || failure.Reason != "unavailable" {
		t.Fatalf("incorrect final failure: %+v", failure)
	}
	waitOnRestart(t, "the other queued file recovered", func() bool {
		for _, j := range e.Snapshot().Items {
			if j.FileName == "ok.bin" {
				return j.Status == "completed"
			}
		}
		return false
	})
	select {
	case stale := <-events:
		t.Fatalf("temporary retry announced as final: %+v", stale)
	default:
	}
	if got := e.StillFailed(map[string]FinalFailure{failure.ID: failure}); len(got) != 1 {
		t.Fatalf("terminal job disappeared: %v", got)
	}
	if err := e.Remove(failure.ID); err != nil {
		t.Fatal(err)
	}
	if got := e.StillFailed(map[string]FinalFailure{failure.ID: failure}); len(got) != 0 {
		t.Fatalf("removed job still announces: %v", got)
	}
}
