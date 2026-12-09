package downloader

import (
	"os"
	"path/filepath"
	"testing"
	"time"
)

func TestRenameAndDeleteQueueKeepMembersAndBytes(t *testing.T) {
	root := t.TempDir()
	config := filepath.Join(root, "state.json")
	e := New(config, root)
	id, err := e.SaveBatch(BatchRequest{URLs: []string{"https://example.test/one.zip"}, QueueName: "Work"})
	if err != nil {
		t.Fatal(err)
	}
	other, err := e.CreateQueue("Personal", 1)
	if err != nil {
		t.Fatal(err)
	}
	if err = e.ScheduleQueue(id, time.Now().Add(time.Hour).Format(time.RFC3339)); err != nil {
		t.Fatal(err)
	}
	if err = e.RenameQueue(id, " personal "); err == nil {
		t.Fatal("duplicate name accepted")
	}
	job := e.Snapshot().Items[0]
	if err = os.WriteFile(job.Target, []byte("saved bytes"), 0600); err != nil {
		t.Fatal(err)
	}
	if err = e.RenameQueue(id, "  Evening  "); err != nil {
		t.Fatal(err)
	}
	snap := e.Snapshot()
	if snap.Queues[0].ID != id || snap.Queues[0].Name != "Evening" || snap.Queues[0].ScheduledAt == "" || snap.Items[0].QueueID != id {
		t.Fatal(snap)
	}
	if err = e.DeleteQueue(id); err != nil {
		t.Fatal(err)
	}
	snap = e.Snapshot()
	if len(snap.Queues) != 1 || snap.Queues[0].ID != other || len(snap.Items) != 1 || snap.Items[0].Status != "paused" || snap.Items[0].QueueID != "" || snap.Items[0].Target != job.Target {
		t.Fatal(snap)
	}
	contents, err := os.ReadFile(job.Target)
	if err != nil || string(contents) != "saved bytes" {
		t.Fatalf("file changed: %q, %v", contents, err)
	}
	if err = e.Close(); err != nil {
		t.Fatal(err)
	}
	restored := New(config, root)
	if err = restored.Init(); err != nil {
		t.Fatal(err)
	}
	defer restored.Close()
	if next := restored.Snapshot(); len(next.Queues) != 1 || next.Items[0].Status != "paused" {
		t.Fatal(next)
	}
}
