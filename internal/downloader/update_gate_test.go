package downloader

import (
	"context"
	"path/filepath"
	"testing"
	"time"
)

func TestUpdaterGateDoesNotStartScheduledOrHeldJobs(t *testing.T) {
	dir := t.TempDir()
	e := New(filepath.Join(dir, "downloads.json"), dir)
	e.jobs = []*Job{
		{ID: "held", QueueID: "queue", QueueHeld: true, Status: "held"},
		{ID: "future", Status: "queued", ScheduledAt: time.Now().Add(time.Hour).Format(time.RFC3339)},
	}
	if !e.FreezeForUpdate() {
		t.Fatal("held/future jobs should not prevent update")
	}
	e.queues = []DownloadQueue{{ID: "queue", Name: "Night", ScheduledAt: time.Now().Add(-time.Hour).Format(time.RFC3339)}}
	e.pump()
	if e.jobs[0].Status != "held" || !e.jobs[0].QueueHeld || len(e.active) != 0 {
		t.Fatal("queue released while update is armed")
	}
	if _, err := e.StartQueue("queue"); err == nil {
		t.Fatal("manual release during update should fail")
	}
	e.UnfreezeAfterUpdateFailure()
	if _, err := e.StartQueue("queue"); err != nil {
		t.Fatal("update failure did not restore queue operation", err)
	}
	if e.FreezeForUpdate() {
		t.Fatal("eligible queued work must block an update")
	}
	e.jobs = nil
	_, cancel := context.WithCancel(context.Background())
	defer cancel()
	e.active["unfinished"] = cancel
	if e.FreezeForUpdate() {
		t.Fatal("in-flight request must block an update")
	}
}
