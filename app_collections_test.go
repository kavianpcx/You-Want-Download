package main

import (
	"encoding/json"
	"os"
	"path/filepath"
	"reflect"
	"testing"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/collections"
	"github.com/kavianpcx/You-Want-Download/internal/downloader"
)

func TestCollectionBridgePreservesExistingDownloadsAndSchedule(t *testing.T) {
	root := t.TempDir()
	dir := filepath.Join(root, "YouWantDownload")
	if err := os.MkdirAll(dir, 0700); err != nil {
		t.Fatal(err)
	}
	target := filepath.Join(root, "complete.mp4")
	payload := []byte("existing completed media fixture")
	if err := os.WriteFile(target, payload, 0600); err != nil {
		t.Fatal(err)
	}
	queuedFile := filepath.Join(root, "future.zip")
	total := int64(len(payload))
	future := time.Now().Add(48 * time.Hour).UTC().Format(time.RFC3339)
	jobs := []*downloader.Job{{ID: "complete-job", FileName: "complete.mp4", Target: target, Directory: root, Status: "completed", URL: "https://example.test/complete.mp4", Total: &total, Downloaded: total}, {ID: "held-job", FileName: "future.zip", Target: queuedFile, Directory: root, Status: "paused", URL: "https://example.test/future.zip", QueueID: "queue", QueueHeld: true, QueuePosition: 1}}
	q := downloader.DownloadQueue{ID: "queue", Name: "Future", Concurrency: 1, ScheduledAt: future}
	state, err := json.Marshal(map[string]any{"items": jobs, "queues": []downloader.DownloadQueue{q}, "settings": downloader.Settings{Concurrency: 3, Segments: 4, DownloadDirectory: root, NetworkMode: "system"}})
	if err != nil {
		t.Fatal(err)
	}
	path := filepath.Join(dir, "downloads.json")
	if err = os.WriteFile(path, state, 0600); err != nil {
		t.Fatal(err)
	}
	engine := downloader.New(path, root)
	if err = engine.Init(); err != nil {
		t.Fatal(err)
	}
	defer engine.Close()
	app := &App{engine: engine, startupConfig: root}
	before := engine.Snapshot()
	if data, err := app.ListCollections(); err != nil || len(data) != 0 {
		t.Fatalf("unexpected first launch data: %+v %v", data, err)
	}
	id, err := app.SaveCollection(collections.Input{Name: "Collection", Kind: collections.Manual})
	if err != nil {
		t.Fatal(err)
	}
	if err = app.SetCollectionItems(id, []string{"complete-job", "held-job"}, true); err != nil {
		t.Fatal(err)
	}
	smart, err := app.SaveCollection(collections.Input{Name: "Completed media", Kind: collections.Smart, Rule: collections.Rule{FileTypes: []string{"video"}, Statuses: []string{"completed"}}})
	if err != nil {
		t.Fatal(err)
	}
	data, err := app.ListCollections()
	if err != nil || len(data) != 2 || data[0].ID != id || data[0].Count != 2 || data[1].ID != smart || !reflect.DeepEqual(data[1].JobIDs, []string{"complete-job"}) {
		t.Fatalf("wrong bridge result: %+v %v", data, err)
	}
	if err = app.DeleteCollection(id); err != nil {
		t.Fatal(err)
	}
	after := engine.Snapshot()
	if !reflect.DeepEqual(before, after) {
		t.Fatalf("collection action changed download/queue state:\n%+v\n%+v", before, after)
	}
	if content, err := os.ReadFile(target); err != nil || string(content) != string(payload) {
		t.Fatalf("completed file was modified: %q %v", content, err)
	}
	if raw, err := os.ReadFile(path); err != nil || !reflect.DeepEqual(raw, state) {
		t.Fatalf("collection writes modified original downloads.json: %v", err)
	}
}

func TestCollectionBridgeRejectsMissingEngineOrConfig(t *testing.T) {
	if _, err := (&App{}).ListCollections(); err == nil {
		t.Fatal("unavailable engine accepted")
	}
	a := &App{engine: downloader.New("", t.TempDir())}
	if _, err := a.ListCollections(); err == nil {
		t.Fatal("missing data root accepted")
	}
}
