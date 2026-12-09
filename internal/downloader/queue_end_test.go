package downloader

import (
	"os"
	"path/filepath"
	"testing"
)

func TestOneTimeQueueEndPersistsAndHoldsOnlyItsDownloads(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "state.json")
	e := New(path, dir)
	a, err := e.SaveBatch(BatchRequest{URLs: []string{"https://example.net/a"}, QueueName: "This"})
	if err != nil {
		t.Fatal(err)
	}
	b, err := e.SaveBatch(BatchRequest{URLs: []string{"https://example.net/b"}, QueueName: "Other"})
	if err != nil {
		t.Fatal(err)
	}
	if _, err := e.StartQueue(b); err != nil {
		t.Fatal(err)
	}
	now := utcTime(t, "2035-01-01T22:00:00Z")
	start := "2035-01-01T23:00:00Z"
	stop := "2035-01-02T03:00:00Z"
	if err := e.scheduleQueueWindowAt(a, start, start, now); err == nil {
		t.Fatal("equal start/end accepted")
	}
	if err := e.scheduleQueueWindowAt(a, start, stop, now); err != nil {
		t.Fatal(err)
	}
	e.runDueQueues(utcTime(t, start))
	s := e.Snapshot()
	if s.Queues[0].ScheduledAt != "" || s.Queues[0].StopAt != stop {
		t.Fatalf("window not armed: %+v", s.Queues[0])
	}
	j := e.jobs[1]
	if j.QueueID != a || j.QueueHeld {
		t.Fatalf("unexpected start: %+v", j)
	}
	j.Status = "downloading"
	j.Parts = []Part{{Start: 0, End: 8}}
	name := e.partPath(j, 0)
	if err := os.WriteFile(name, []byte("partial"), 0600); err != nil {
		t.Fatal(err)
	}
	cancelled := false
	e.active[j.ID] = func() { cancelled = true }
	if err := os.Mkdir(path+".tmp", 0700); err != nil {
		t.Fatal(err)
	}
	e.runDueQueues(utcTime(t, stop))
	if cancelled || j.QueueHeld || e.Snapshot().Queues[0].StopAt != stop {
		t.Fatal("failed persistence consumed stop")
	}
	if err := os.Remove(path + ".tmp"); err != nil {
		t.Fatal(err)
	}
	e.runDueQueues(utcTime(t, stop))
	s = e.Snapshot()
	data, err := os.ReadFile(name)
	if !cancelled || !j.QueueHeld || j.Status != "held" || s.Items[0].QueueHeld || s.Queues[0].StopAt != "" || err != nil || string(data) != "partial" {
		t.Fatalf("stop incorrect: %+v", s)
	}
	e.runDueQueues(utcTime(t, "2035-01-02T04:00:00Z"))
	if !j.QueueHeld {
		t.Fatal("one-time window repeated")
	}
}

func TestMissedOneTimeWindowDoesNotStart(t *testing.T) {
	dir := t.TempDir()
	e := New(filepath.Join(dir, "state.json"), dir)
	id, err := e.SaveBatch(BatchRequest{URLs: []string{"https://example.net/a"}, QueueName: "Window"})
	if err != nil {
		t.Fatal(err)
	}
	if err := e.scheduleQueueWindowAt(id, "2035-01-01T08:00:00Z", "2035-01-01T10:00:00Z", utcTime(t, "2035-01-01T01:00:00Z")); err != nil {
		t.Fatal(err)
	}
	e.runDueQueues(utcTime(t, "2035-01-01T11:00:00Z"))
	s := e.Snapshot()
	if !s.Items[0].QueueHeld || s.Queues[0].ScheduledAt != "" || s.Queues[0].StopAt != "" {
		t.Fatalf("missed window: %+v", s)
	}
}

func TestWeeklyOvernightEndPreservesNextStart(t *testing.T) {
	dir := t.TempDir()
	e := New(filepath.Join(dir, "state.json"), dir)
	id, err := e.SaveBatch(BatchRequest{URLs: []string{"https://example.net/a"}, QueueName: "Window"})
	if err != nil {
		t.Fatal(err)
	}
	q := WeeklyQueueRequest{LocalTime: "23:00", EndLocalTime: "02:00", Weekdays: []int{1}, TimeZone: "Asia/Tehran"}
	if err := e.scheduleQueueWeeklyAt(id, q, utcTime(t, "2035-01-01T16:00:00Z")); err != nil {
		t.Fatal(err)
	}
	e.runDueQueues(utcTime(t, "2035-01-01T19:30:10Z"))
	s := e.Snapshot()
	if s.Items[0].QueueHeld || s.Queues[0].StopAt != "2035-01-01T22:30:00Z" || s.Queues[0].WeeklySchedule.NextAt != "2035-01-08T19:30:00Z" {
		t.Fatalf("bad overnight start: %+v", s)
	}
	e.runDueQueues(utcTime(t, "2035-01-01T22:30:00Z"))
	s = e.Snapshot()
	if !s.Items[0].QueueHeld || s.Queues[0].StopAt != "" || s.Queues[0].WeeklySchedule.NextAt != "2035-01-08T19:30:00Z" {
		t.Fatalf("cutoff erased recurrence: %+v", s)
	}
	e.runDueQueues(utcTime(t, "2035-01-08T19:30:00Z"))
	if e.Snapshot().Items[0].QueueHeld {
		t.Fatal("future occurrence did not resume")
	}
}

func TestWeeklyEndOnlyAndSpringForwardCutoff(t *testing.T) {
	dir := t.TempDir()
	e := New(filepath.Join(dir, "state.json"), dir)
	id, err := e.SaveBatch(BatchRequest{URLs: []string{"https://example.net/a"}, QueueName: "End only"})
	if err != nil {
		t.Fatal(err)
	}
	q := WeeklyQueueRequest{EndLocalTime: "18:00", Weekdays: []int{1}, TimeZone: "UTC"}
	if err := e.scheduleQueueWeeklyAt(id, q, utcTime(t, "2035-01-01T10:00:00Z")); err != nil {
		t.Fatal(err)
	}
	if _, err := e.StartQueue(id); err != nil {
		t.Fatal(err)
	}
	e.runDueQueues(utcTime(t, "2035-01-02T05:00:00Z"))
	s := e.Snapshot()
	if !s.Items[0].QueueHeld || s.Queues[0].WeeklySchedule.NextAt != "2035-01-08T18:00:00Z" {
		t.Fatalf("missed stop failed to hold: %+v", s)
	}

	clock, err := validateWeekly(WeeklyQueueRequest{LocalTime: "01:45", EndLocalTime: "02:30", Weekdays: []int{0}, TimeZone: "America/New_York"})
	if err != nil {
		t.Fatal(err)
	}
	got := clock.weeklyEnd(utcTime(t, "2026-03-08T06:45:00Z"), "02:30")
	if !got.Equal(utcTime(t, "2026-03-08T07:00:00Z")) {
		t.Fatalf("spring-forward cutoff = %s", got)
	}
}
