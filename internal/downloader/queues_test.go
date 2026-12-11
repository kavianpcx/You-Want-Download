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

func TestAssignQueuePersistsJobsAndEnforcesConfiguredConcurrency(t *testing.T) {
	var running, peak, requested atomic.Int32
	gate := make(chan struct{}, 10)
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Length", "5")
		if r.Header.Get("Range") == "bytes=0-0" {
			_, _ = fmt.Fprint(w, "ready")
			return
		}
		n := running.Add(1)
		defer running.Add(-1)
		for m := peak.Load(); n > m; m = peak.Load() {
			if peak.CompareAndSwap(m, n) {
				break
			}
		}
		requested.Add(1)
		select {
		case <-r.Context().Done():
			return
		case <-gate:
			_, _ = fmt.Fprint(w, "ready")
		}
	}))
	defer server.Close()
	root := t.TempDir()
	file := filepath.Join(root, "state.json")
	e := New(file, root)
	if err := e.Init(); err != nil {
		t.Fatal(err)
	}
	defer e.Close()
	var ids []string
	for _, name := range []string{"a", "b", "c", "d"} {
		id, err := e.Add(AddRequest{URL: server.URL + "/" + name, Connections: 1, ScheduledAt: time.Now().Add(time.Hour).Format(time.RFC3339)})
		if err != nil {
			t.Fatal(err)
		}
		ids = append(ids, id)
	}
	existing, err := e.Get(ids[0])
	if err != nil {
		t.Fatal(err)
	}
	if _, err = e.AssignQueue(QueueAssignment{IDs: []string{ids[0], "missing"}, QueueName: "Atomic", Concurrency: 1}); err == nil {
		t.Fatal("missing ID accepted")
	}
	if len(e.Snapshot().Queues) != 0 {
		t.Fatal("partial queue created")
	}
	if err = os.Mkdir(file+".tmp", 0700); err != nil {
		t.Fatal(err)
	}
	if _, err = e.AssignQueue(QueueAssignment{IDs: ids, QueueName: "Storage failure", Concurrency: 3}); err == nil {
		t.Fatal("failed save reported success")
	}
	if err = os.Remove(file + ".tmp"); err != nil {
		t.Fatal(err)
	}
	if j, _ := e.Get(ids[0]); j.QueueHeld || j.QueueID != "" || j.ScheduledAt != existing.ScheduledAt {
		t.Fatalf("save failure changed job: %+v", j)
	}
	id, err := e.AssignQueue(QueueAssignment{IDs: ids[:3], QueueName: "Movies", Concurrency: 1})
	if err != nil {
		t.Fatal(err)
	}
	if _, err = e.AssignQueue(QueueAssignment{IDs: ids[3:], QueueID: id}); err != nil {
		t.Fatal(err)
	}
	if len(e.Snapshot().Items) != 4 {
		t.Fatal("assignment created duplicate jobs")
	}
	if j, _ := e.Get(ids[0]); j.Target != existing.Target || j.ScheduledAt != "" || j.Connections != existing.Connections || !j.QueueHeld {
		t.Fatalf("wrong held job: %+v", j)
	}
	if requestCount := requested.Load(); requestCount != 0 {
		t.Fatalf("assignment started downloads: %d", requestCount)
	}
	if n, err := e.StartQueue(id); err != nil || n != 4 {
		t.Fatalf("start: %d %v", n, err)
	}
	waitAssignment(t, func() bool { return requested.Load() >= 1 }, "first file started")
	time.Sleep(140 * time.Millisecond)
	if requested.Load() != 1 || peak.Load() != 1 {
		t.Fatalf("serial limit ignored: requests=%d peak=%d", requested.Load(), peak.Load())
	}

	if _, err = e.AssignQueue(QueueAssignment{IDs: []string{ids[0], ids[3]}, QueueName: "Another", Concurrency: 1}); err == nil {
		t.Fatal("active reassignment allowed")
	}
	if len(e.Snapshot().Queues) != 1 {
		t.Fatal("rejected active assignment created a queue")
	}
	if err = e.SetQueueConcurrency(id, 3); err != nil {
		t.Fatal(err)
	}
	waitAssignment(t, func() bool { return requested.Load() >= 3 }, "increased limit filled")
	time.Sleep(140 * time.Millisecond)
	if requested.Load() != 3 || peak.Load() != 3 {
		t.Fatalf("concurrency limit ignored: requests=%d peak=%d", requested.Load(), peak.Load())
	}
	for i := 0; i < 4; i++ {
		gate <- struct{}{}
	}
	for _, name := range []string{"a", "b", "c", "d"} {
		waitQueueFile(t, filepath.Join(root, name))
	}
	if err = e.Close(); err != nil {
		t.Fatal(err)
	}
	reopen := New(file, root)
	if err = reopen.Init(); err != nil {
		t.Fatal(err)
	}
	defer reopen.Close()
	saved := reopen.Snapshot()
	if len(saved.Queues) != 1 || saved.Queues[0].Concurrency != 3 {
		t.Fatalf("queue config did not persist: %+v", saved.Queues)
	}
}

func waitAssignment(t *testing.T, done func() bool, context string) {
	t.Helper()
	until := time.Now().Add(5 * time.Second)
	for time.Now().Before(until) {
		if done() {
			return
		}
		time.Sleep(10 * time.Millisecond)
	}
	t.Fatal(context)
}

func TestQueuePriorityRetainedAcrossRestartAndObservedByScheduler(t *testing.T) {
	requests := make(chan string, 8)
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Length", "5")
		if r.Header.Get("Range") != "bytes=0-0" {
			requests <- r.URL.Path
		}
		_, _ = fmt.Fprint(w, "ready")
	}))
	defer server.Close()
	root := t.TempDir()
	file := filepath.Join(root, "state.json")
	e := New(file, root)
	if err := e.Init(); err != nil {
		t.Fatal(err)
	}
	defer e.Close()
	q, err := e.SaveBatch(BatchRequest{URLs: []string{server.URL + "/first", server.URL + "/second"}, QueueName: "Ranked"})
	if err != nil {
		t.Fatal(err)
	}
	q2, err := e.SaveBatch(BatchRequest{URLs: []string{server.URL + "/other"}, QueueName: "Other"})
	if err != nil {
		t.Fatal(err)
	}
	ids := map[string]string{}
	for _, j := range e.Snapshot().Items {
		ids[j.FileName] = j.ID
	}
	if err := e.MoveQueueJob(q2, ids["second"], -1); err == nil {
		t.Fatal("wrong queue accepted")
	}
	if err := e.MoveQueueJob(q, ids["first"], -1); err == nil {
		t.Fatal("out-of-bound move accepted")
	}
	if err := os.Mkdir(file+".tmp", 0700); err != nil {
		t.Fatal(err)
	}
	if err := e.MoveQueueJob(q, ids["second"], -1); err == nil {
		t.Fatal("persistence failure accepted")
	}
	if err := os.Remove(file + ".tmp"); err != nil {
		t.Fatal(err)
	}
	if j, _ := e.Get(ids["first"]); j.QueuePosition != 1 {
		t.Fatalf("position not restored: %+v", j)
	}
	if err := e.MoveQueueJob(q, ids["second"], -1); err != nil {
		t.Fatal(err)
	}
	if _, err := e.SaveBatch(BatchRequest{URLs: []string{server.URL + "/third"}, QueueID: q}); err != nil {
		t.Fatal(err)
	}
	if err := e.Close(); err != nil {
		t.Fatal(err)
	}
	next := New(file, root)
	if err := next.Init(); err != nil {
		t.Fatal(err)
	}
	defer next.Close()
	if n, err := next.StartQueue(q); n != 3 || err != nil {
		t.Fatalf("start: %d %v", n, err)
	}
	for _, want := range []string{"/second", "/first", "/third"} {
		select {
		case got := <-requests:
			if got != want {
				t.Fatalf("started %q before %q", got, want)
			}
		case <-time.After(5 * time.Second):
			t.Fatalf("no request for %q", want)
		}
	}
	for _, name := range []string{"second", "first", "third"} {
		waitQueueFile(t, filepath.Join(root, name))
	}
	select {
	case got := <-requests:
		t.Fatalf("unexpected request %q", got)
	default:
	}
}

func TestCreateEmptyQueueSurvivesRestart(t *testing.T) {
	root := t.TempDir()
	state := filepath.Join(root, "state.json")
	e := New(state, root)
	if err := e.Init(); err != nil {
		t.Fatal(err)
	}
	for _, name := range []string{" ", "name\ncontrol"} {
		if _, err := e.CreateQueue(name, 2); err == nil {
			t.Fatal("invalid queue name accepted")
		}
	}
	if _, err := e.CreateQueue("Movies", 9); err == nil {
		t.Fatal("invalid concurrency accepted")
	}
	if err := os.Mkdir(state+".tmp", 0700); err != nil {
		t.Fatal(err)
	}
	if _, err := e.CreateQueue("Movies", 2); err == nil || len(e.Snapshot().Queues) != 0 {
		t.Fatal("failed save was not rolled back")
	}
	if err := os.Remove(state + ".tmp"); err != nil {
		t.Fatal(err)
	}
	id, err := e.CreateQueue("  Movies  ", 2)
	if id == "" || err != nil {
		t.Fatalf("create queue = %q, %v", id, err)
	}
	if _, err := e.CreateQueue("movies", 1); err == nil {
		t.Fatal("duplicate case-insensitive name accepted")
	}
	if err := e.Close(); err != nil {
		t.Fatal(err)
	}
	reopened := New(state, root)
	if err := reopened.Init(); err != nil {
		t.Fatal(err)
	}
	defer reopened.Close()
	got := reopened.Snapshot()
	if len(got.Queues) != 1 || got.Queues[0] != (DownloadQueue{ID: id, Name: "Movies", Concurrency: 2}) || len(got.Items) != 0 {
		t.Fatalf("unexpected restored state: queues=%+v items=%+v", got.Queues, got.Items)
	}
}

func TestStopQueueHoldsOnlyItsDownloadsAndSurvivesRestart(t *testing.T) {
	root := t.TempDir()
	path := filepath.Join(root, "queue.json")
	e := New(path, root)
	qid, err := e.SaveBatch(BatchRequest{URLs: []string{"https://example.net/a", "https://example.net/b"}, QueueName: "Movies"})
	if err != nil {
		t.Fatal(err)
	}
	other, err := e.SaveBatch(BatchRequest{URLs: []string{"https://example.net/c"}, QueueName: "Other"})
	if err != nil {
		t.Fatal(err)
	}
	if _, err := e.StartQueue(qid); err != nil {
		t.Fatal(err)
	}
	cancelled := false
	var activeID string
	for _, j := range e.jobs {
		if j.QueueID == qid && activeID == "" {
			activeID = j.ID
			j.Status = "downloading"
			e.active[j.ID] = func() { cancelled = true }
		}
	}
	if err := os.Mkdir(path+".tmp", 0700); err != nil {
		t.Fatal(err)
	}
	if _, err := e.StopQueue(qid); err == nil || cancelled {
		t.Fatal("failed commit should not cancel an active download")
	}
	if err := os.Remove(path + ".tmp"); err != nil {
		t.Fatal(err)
	}
	count, err := e.StopQueue(qid)
	if err != nil || count != 2 || !cancelled {
		t.Fatalf("stop: %d / %v / cancelled %t", count, err, cancelled)
	}
	for _, j := range e.Snapshot().Items {
		if !j.QueueHeld || j.Status != "held" {
			t.Fatalf("unexpected status: %+v", j)
		}
	}
	if err := e.ScheduleQueue(other, time.Now().Add(time.Hour).Format(time.RFC3339)); err != nil {
		t.Fatal(err)
	}
	if count, err := e.StopQueue(other); count != 0 || err != nil {
		t.Fatalf("empty stop: %d / %v", count, err)
	}
	reopen := New(path, root)
	if err := reopen.Init(); err != nil {
		t.Fatal(err)
	}
	defer reopen.Close()
	for _, q := range reopen.Snapshot().Queues {
		if q.ScheduledAt != "" {
			t.Fatal("stopped queue still scheduled")
		}
	}
	for _, j := range reopen.Snapshot().Items {
		if !j.QueueHeld || j.Status != "held" {
			t.Fatalf("stopped download auto-started: %+v", j)
		}
	}
}

func TestRemoveFromQueueKeepsJobAndPartialBytes(t *testing.T) {
	root := t.TempDir()
	e := New(filepath.Join(root, "state.json"), root)
	qid, err := e.SaveBatch(BatchRequest{URLs: []string{"https://example.net/download"}, QueueName: "Later"})
	if err != nil {
		t.Fatal(err)
	}
	job := e.jobs[0]
	job.Parts = []Part{{Start: 0, End: 8}}
	name := e.partPath(job, 0)
	if err := os.WriteFile(name, []byte("saved"), 0600); err != nil {
		t.Fatal(err)
	}
	if err := e.RemoveFromQueue([]string{job.ID, "missing"}); err == nil || job.QueueID != qid {
		t.Fatal("invalid batch was not atomic")
	}
	if err := e.RemoveFromQueue([]string{job.ID, job.ID}); err != nil {
		t.Fatal(err)
	}
	got, err := e.Get(job.ID)
	data, readErr := os.ReadFile(name)
	if err != nil || readErr != nil || got.QueueID != "" || got.QueueHeld || got.Status != "paused" || string(data) != "saved" {
		t.Fatalf("unexpected detached job: %+v / %v / %v / %q", got, err, readErr, data)
	}
}

func TestManualBrowserBatchStaysHeldAndRejectsTimedQueue(t *testing.T) {
	var requests atomic.Int32
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		requests.Add(1)
		w.Header().Set("Content-Length", "5")
		if r.Method != "HEAD" {
			_, _ = fmt.Fprint(w, "ready")
		}
	}))
	defer server.Close()
	root := t.TempDir()
	e := New(filepath.Join(root, "state.json"), root)
	if err := e.Init(); err != nil {
		t.Fatal(err)
	}
	defer e.Close()
	file := server.URL + "/archive.rar?signature=exact%2B!"
	id, err := e.SaveBatch(BatchRequest{URLs: []string{file}, QueueName: "Browser", ManualOnly: true})
	if err != nil {
		t.Fatal(err)
	}
	jobs := e.Snapshot().Items
	if len(jobs) != 1 || jobs[0].URL != file || !jobs[0].QueueHeld || jobs[0].Status != "held" {
		t.Fatalf("unexpected held jobs: %+v", jobs)
	}
	timed, err := e.SaveBatch(BatchRequest{URLs: []string{server.URL + "/week.zip"}, QueueName: "Timed"})
	if err != nil {
		t.Fatal(err)
	}
	if err = e.ScheduleQueueWeekly(timed, WeeklyQueueRequest{LocalTime: "10:17", Weekdays: []int{int(time.Now().UTC().AddDate(0, 0, 2).Weekday())}, TimeZone: "UTC"}); err != nil {
		t.Fatal(err)
	}
	if _, err = e.SaveBatch(BatchRequest{URLs: []string{server.URL + "/extra.zip"}, QueueID: timed, ManualOnly: true}); err == nil {
		t.Fatal("manually held download appended to an automatic schedule")
	}
	if got := len(e.Snapshot().Items); got != 2 {
		t.Fatalf("unexpected queue mutation: %d items", got)
	}
	time.Sleep(250 * time.Millisecond)
	if requests.Load() != 0 {
		t.Fatal("queue assignment made network requests before explicit start")
	}
	if n, err := e.StartQueue(id); err != nil || n != 1 {
		t.Fatalf("explicit start: %d %v", n, err)
	}
	waitQueueFile(t, filepath.Join(root, "archive.rar"))
}
