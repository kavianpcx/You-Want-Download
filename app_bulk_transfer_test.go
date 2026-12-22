package main

import (
	"bytes"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"sync/atomic"
	"testing"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/downloader"
)

func TestResumeAllDoesNotReleaseOrBlockOnHeldQueue(t *testing.T) {
	dir := t.TempDir()
	var heldRequests atomic.Int32
	payload := []byte("controlled bulk resume fixture")
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path == "/held.zip" {
			heldRequests.Add(1)
			t.Error("scheduled held item requested by global ResumeAll")
		}
		http.ServeContent(w, r, "fixture.zip", time.Time{}, bytes.NewReader(payload))
	}))
	defer server.Close()
	const heldID, normalID = "00000000000000000000000000000001", "00000000000000000000000000000002"
	schedule := time.Now().Add(time.Hour).Format(time.RFC3339)
	// Model an existing persisted record whose queue ownership takes
	// precedence over the paused status, ahead of the normal paused job.
	jobs := []*downloader.Job{
		{ID: heldID, QueueID: "schedule", QueueHeld: true, QueuePosition: 1, Status: "paused", URL: server.URL + "/held.zip", FileName: "held.zip", Directory: dir, Target: filepath.Join(dir, "held.zip")},
		{ID: normalID, Status: "paused", URL: server.URL + "/normal.zip", FileName: "normal.zip", Directory: dir, Target: filepath.Join(dir, "normal.zip")},
	}
	data, err := json.Marshal(map[string]any{
		"items":    jobs,
		"queues":   []downloader.DownloadQueue{{ID: "schedule", Name: "Scheduled", ScheduledAt: schedule, Concurrency: 1}},
		"settings": downloader.Settings{Concurrency: 1, Segments: 1, DownloadDirectory: dir, NetworkMode: "system"},
	})
	if err != nil {
		t.Fatal(err)
	}
	state := filepath.Join(dir, "state.json")
	if err = os.WriteFile(state, data, 0600); err != nil {
		t.Fatal(err)
	}
	engine := downloader.New(state, dir)
	if err = engine.Init(); err != nil {
		t.Fatal(err)
	}
	defer engine.Close()
	app := &App{engine: engine}
	if err = app.ResumeAll(); err != nil {
		t.Fatalf("global resume blocked by held queue: %v", err)
	}
	deadline := time.Now().Add(10 * time.Second)
	for time.Now().Before(deadline) {
		job, getErr := engine.Get(normalID)
		if getErr != nil {
			t.Fatal(getErr)
		}
		if job.Status == "completed" {
			break
		}
		time.Sleep(25 * time.Millisecond)
	}
	normal, err := engine.Get(normalID)
	if err != nil || normal.Status != "completed" {
		t.Fatalf("eligible paused job did not complete: %+v %v", normal, err)
	}
	got, err := os.ReadFile(normal.Target)
	if err != nil || string(got) != string(payload) {
		t.Fatalf("resumed file contents differ: %q %v", got, err)
	}
	held, err := engine.Get(heldID)
	if err != nil || !held.QueueHeld || held.Status != "paused" || heldRequests.Load() != 0 {
		t.Fatalf("held queue job changed: %+v requests=%d error=%v", held, heldRequests.Load(), err)
	}
	queues := engine.Snapshot().Queues
	if len(queues) != 1 || queues[0].ScheduledAt != schedule {
		t.Fatalf("global resume changed the pending schedule: %+v", queues)
	}

}
