package downloader

import (
	"os"
	"path/filepath"
	"reflect"
	"testing"
	"time"
)

func utcTime(t *testing.T, s string) time.Time {
	t.Helper()
	v, err := time.Parse(time.RFC3339, s)
	if err != nil {
		t.Fatal(err)
	}
	return v
}

func TestWeeklyWallClockTransitions(t *testing.T) {
	tests := []struct{ location, localTime, after, want string }{
		{"America/New_York", "02:30", "2026-03-07T12:00:00Z", "2026-03-15T06:30:00Z"}, // skip spring gap
		{"America/New_York", "01:30", "2026-10-31T12:00:00Z", "2026-11-01T05:30:00Z"}, // first fall occurrence
		{"America/New_York", "01:30", "2026-11-01T05:31:00Z", "2026-11-08T06:30:00Z"}, // not repeated
		{"Asia/Tehran", "10:30", "2026-12-05T05:00:00Z", "2026-12-06T07:00:00Z"},      // half-hour offset
	}
	for _, tc := range tests {
		clock, err := validateWeekly(WeeklyQueueRequest{LocalTime: tc.localTime, Weekdays: []int{0}, TimeZone: tc.location})
		if err != nil {
			t.Fatal(err)
		}
		if got := clock.next(utcTime(t, tc.after)); !got.Equal(utcTime(t, tc.want)) {
			t.Errorf("%+v => %v", tc, got)
		}
	}
	for _, input := range []WeeklyQueueRequest{
		{LocalTime: "8:00", Weekdays: []int{1}, TimeZone: "UTC"},
		{LocalTime: "24:00", Weekdays: []int{1}, TimeZone: "UTC"},
		{LocalTime: "08:00", Weekdays: nil, TimeZone: "UTC"},
		{LocalTime: "08:00", Weekdays: []int{1, 1}, TimeZone: "UTC"},
		{LocalTime: "08:00", Weekdays: []int{7}, TimeZone: "UTC"},
		{LocalTime: "08:00", Weekdays: []int{1}, TimeZone: "Local"},
		{LocalTime: "08:00", Weekdays: []int{1}, TimeZone: "../UTC"},
	} {
		if _, err := validateWeekly(input); err == nil {
			t.Errorf("accepted %+v", input)
		}
	}
}

func TestWeeklyQueueReleaseRollbackAndMissedOccurrence(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "state.json")
	e := New(path, dir)
	id, err := e.CreateQueue("Weekly", 2)
	if err != nil {
		t.Fatal(err)
	}
	input := WeeklyQueueRequest{LocalTime: "10:30", Weekdays: []int{5, 1}, TimeZone: "UTC"}
	now := utcTime(t, "2035-01-01T10:00:00Z") // Monday
	if err := e.scheduleQueueWeeklyAt(id, input, now); err != nil {
		t.Fatal(err)
	}
	q := e.Snapshot().Queues[0]
	if q.ScheduledAt != "" || q.WeeklySchedule.NextAt != "2035-01-01T10:30:00Z" || !reflect.DeepEqual(q.WeeklySchedule.Weekdays, []int{1, 5}) {
		t.Fatalf("unexpected schedule: %+v", q.WeeklySchedule)
	}
	q.WeeklySchedule.Weekdays[0] = 0
	if got := e.Snapshot().Queues[0].WeeklySchedule.Weekdays[0]; got != 1 {
		t.Fatalf("mutable snapshot: %v", got)
	}
	if _, err := e.SaveBatch(BatchRequest{URLs: []string{"https://example.net/weekly.zip"}, QueueID: id}); err != nil {
		t.Fatal(err)
	}
	e.runDueQueues(utcTime(t, "2035-01-01T10:32:00Z")) // missed startup, no catchup
	s := e.Snapshot()
	if !s.Items[0].QueueHeld || s.Queues[0].WeeklySchedule.NextAt != "2035-01-05T10:30:00Z" {
		t.Fatalf("missed slot started or was not advanced: %+v", s)
	}

	reopened := New(path, dir)
	if err := reopened.Init(); err != nil {
		t.Fatal(err)
	}
	s = reopened.Snapshot()
	if err := reopened.Close(); err != nil {
		t.Fatal(err)
	}
	if !s.Items[0].QueueHeld || s.Queues[0].WeeklySchedule.NextAt != "2035-01-05T10:30:00Z" {
		t.Fatalf("schedule did not persist: %+v", s)
	}
	due := utcTime(t, "2035-01-05T10:30:20Z")
	if err := os.Mkdir(path+".tmp", 0700); err != nil {
		t.Fatal(err)
	}
	e.runDueQueues(due)
	s = e.Snapshot()
	if !s.Items[0].QueueHeld || s.Queues[0].WeeklySchedule.NextAt != "2035-01-05T10:30:00Z" {
		t.Fatalf("failed persistence consumed occurrence: %+v", s)
	}
	if err := os.Remove(path + ".tmp"); err != nil {
		t.Fatal(err)
	}
	e.runDueQueues(due)
	s = e.Snapshot()
	if s.Items[0].QueueHeld || s.Items[0].Status != "queued" || s.Queues[0].WeeklySchedule.NextAt != "2035-01-08T10:30:00Z" {
		t.Fatalf("due slot failed to release and advance: %+v", s)
	}
	if _, err := e.SaveBatch(BatchRequest{URLs: []string{"https://example.net/next.zip"}, QueueID: id}); err != nil {
		t.Fatal(err)
	}
	e.runDueQueues(due)
	held := 0
	for _, j := range e.Snapshot().Items {
		if j.QueueHeld {
			held++
		}
	}
	if held != 1 {
		t.Fatal("second release in same occurrence")
	}
	if _, err := e.StartQueue(id); err != nil || e.Snapshot().Queues[0].WeeklySchedule == nil {
		t.Fatal("manual start removed the future weekly schedule")
	}
	if _, err := e.StopQueue(id); err != nil || e.Snapshot().Queues[0].WeeklySchedule != nil {
		t.Fatal("manual stop failed to clear the weekly schedule")
	}
	if err := e.scheduleQueueWeeklyAt(id, input, now); err != nil {
		t.Fatal(err)
	}
	if err := e.ScheduleQueue(id, time.Now().Add(time.Hour).Format(time.RFC3339)); err != nil {
		t.Fatal(err)
	}
	if q := e.Snapshot().Queues[0]; q.WeeklySchedule != nil || q.ScheduledAt == "" {
		t.Fatal("switching to one-time retained weekly policy")
	}
	if err := e.scheduleQueueWeeklyAt(id, input, now); err != nil {
		t.Fatal(err)
	}
	if q := e.Snapshot().Queues[0]; q.WeeklySchedule == nil || q.ScheduledAt != "" {
		t.Fatal("switching to weekly retained one-time schedule")
	}
	if err := e.ScheduleQueue(id, ""); err != nil || e.Snapshot().Queues[0].WeeklySchedule != nil {
		t.Fatal("clearing schedule failed")
	}
}
