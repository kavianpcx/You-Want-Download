package downloader

import (
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

func TestBatchReviewRejectsInvalidAndEquivalentDuplicates(t *testing.T) {
	rows, err := ReviewBatch([]string{" https://Example.net:443#top ", "https://example.net/", "file:///tmp/x", "https://u:p@example.net", "https://:443", "https://example.net/?id=2", "https://example.net/" + strings.Repeat("x", 8192)})
	if err != nil {
		t.Fatal(err)
	}
	for i, want := range []bool{false, true, true, true, true, false, true} {
		if (rows[i].Error != "") != want {
			t.Errorf("row %d: error=%q want invalid=%v", i, rows[i].Error, want)
		}
	}
	if _, err := ReviewBatch(make([]string, 201)); err == nil {
		t.Fatal("unbounded batch accepted")
	}
}

func TestQueueConsentSelectionAndMissedScheduleAfterRestart(t *testing.T) {
	var first, later atomic.Int32
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path == "/first" {
			first.Add(1)
		} else {
			later.Add(1)
		}
		w.Header().Set("Content-Length", "5")
		if r.Method != "HEAD" {
			_, _ = fmt.Fprint(w, "ready")
		}
	}))
	defer server.Close()
	root := t.TempDir()
	file := filepath.Join(root, "state.json")
	selectedFolder := filepath.Join(root, "selected")
	e := New(file, root)
	if err := e.Init(); err != nil {
		t.Fatal(err)
	}
	defer func() { _ = e.Close() }()
	if _, err := ReviewBatch([]string{server.URL + "/first", server.URL + "/scheduled"}); err != nil {
		t.Fatal(err)
	}
	if _, err := e.SaveBatch(BatchRequest{URLs: []string{server.URL + "/first", "javascript:bad"}, QueueName: "Rejected"}); err == nil {
		t.Fatal("mixed invalid batch saved")
	}
	if len(e.Snapshot().Items) != 0 || len(e.Snapshot().Queues) != 0 {
		t.Fatal("invalid batch made partial changes")
	}
	firstID, err := e.SaveBatch(BatchRequest{URLs: []string{server.URL + "/first"}, QueueName: "First", Directory: selectedFolder})
	if err != nil {
		t.Fatal(err)
	}
	secondID, err := e.SaveBatch(BatchRequest{URLs: []string{server.URL + "/scheduled"}, QueueName: "Second"})
	if err != nil {
		t.Fatal(err)
	}
	if _, err = e.SaveBatch(BatchRequest{URLs: []string{server.URL + "/fresh", server.URL + "/scheduled#fragment"}, QueueID: secondID}); err == nil {
		t.Fatal("repeat link accepted")
	}
	if len(e.Snapshot().Items) != 2 {
		t.Fatal("duplicate append made partial changes")
	}
	for _, job := range e.Snapshot().Items {
		if !job.QueueHeld || job.Status != "held" || e.Resume(job.ID) == nil || e.Pause(job.ID) == nil {
			t.Fatalf("held job could bypass named queue: %+v", job)
		}
	}
	time.Sleep(500 * time.Millisecond)
	if first.Load() != 0 || later.Load() != 0 {
		t.Fatal("held downloads made an HTTP request")
	}
	if count, err := e.StartQueue(firstID); err != nil || count != 1 {
		t.Fatalf("first start: %d %v", count, err)
	}
	waitQueueFile(t, filepath.Join(selectedFolder, "first"))
	if later.Load() != 0 {
		t.Fatal("starting first queue also released the second")
	}
	t1 := time.Now().Add(900 * time.Millisecond).In(time.FixedZone("Test/Local", 12600))
	if err = e.ScheduleQueue(secondID, t1.Format(time.RFC3339Nano)); err != nil {
		t.Fatal(err)
	}
	if got := e.Snapshot().Queues[1].ScheduledAt; got != t1.UTC().Format(time.RFC3339Nano) {
		t.Fatalf("schedule not normalized: %s", got)
	}
	if err = e.ScheduleQueue(secondID, ""); err != nil {
		t.Fatal(err)
	}
	if later.Load() != 0 {
		t.Fatal("canceling a schedule released downloads")
	}
	if err = e.ScheduleQueue(secondID, t1.Format(time.RFC3339Nano)); err != nil {
		t.Fatal(err)
	}
	if _, err = e.SaveBatch(BatchRequest{URLs: []string{server.URL + "/unconsented"}, QueueID: secondID}); err == nil {
		t.Fatal("queued links appended to previously approved schedule")
	}
	if err = e.Close(); err != nil {
		t.Fatal(err)
	}
	time.Sleep(time.Until(t1) + 100*time.Millisecond)
	if later.Load() != 0 {
		t.Fatal("schedule ran while app was closed")
	}
	reopened := New(file, root)
	if err = reopened.Init(); err != nil {
		t.Fatal(err)
	}
	defer reopened.Close()
	waitQueueFile(t, filepath.Join(root, "scheduled"))
	snapshot := reopened.Snapshot()
	if len(snapshot.Queues) != 2 || snapshot.Queues[1].ScheduledAt != "" {
		t.Fatalf("due one-shot schedule did not persist its consumption: %+v", snapshot.Queues)
	}
	if got := later.Load(); got < 1 {
		t.Fatal("missed schedule did not run at resume")
	}
}

func TestQueueSaveFailureNeverReleasesJobs(t *testing.T) {
	root := t.TempDir()
	file := filepath.Join(root, "state.json")
	e := New(file, root)
	if err := e.Init(); err != nil {
		t.Fatal(err)
	}
	defer e.Close()
	id, err := e.SaveBatch(BatchRequest{URLs: []string{"https://example.net/file"}, QueueName: "Only"})
	if err != nil {
		t.Fatal(err)
	}
	// Simulate persistence failure with a directory at the standard temporary path.
	if err = os.Mkdir(file+".tmp", 0700); err != nil {
		t.Fatal(err)
	}
	if count, err := e.StartQueue(id); err == nil || count != 0 {
		t.Fatalf("expected rollback: %d %v", count, err)
	}
	if !e.Snapshot().Items[0].QueueHeld {
		t.Fatal("failed save released a job")
	}
	if err = os.Remove(file + ".tmp"); err != nil {
		t.Fatal(err)
	}
}

func waitQueueFile(t *testing.T, path string) {
	t.Helper()
	until := time.Now().Add(8 * time.Second)
	for time.Now().Before(until) {
		if data, err := os.ReadFile(path); err == nil && string(data) == "ready" {
			return
		}
		time.Sleep(30 * time.Millisecond)
	}
	t.Fatalf("no complete download at %s", path)
}
