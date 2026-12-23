package main

import (
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"github.com/kavianpcx/You-Want-Download/internal/media"
	"github.com/kavianpcx/You-Want-Download/internal/mediajobs"
	"os"
	"path/filepath"
	"reflect"
	"strings"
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

func TestLogicalMediaCollectionMembershipIsVirtualAndSafe(t *testing.T) {
	root := t.TempDir()
	const parentID = "000000000000000000000000000000aa"
	const sourceID = "000000000000000000000000000000bb"
	const normalID = "ordinary-job"
	identity := strings.Repeat("a", 64)
	mediaRoot := filepath.Join(root, "YouWantDownload", "media-jobs")
	sourceDir := filepath.Join(mediaRoot, "work", parentID)
	if err := os.MkdirAll(sourceDir, 0700); err != nil {
		t.Fatal(err)
	}
	sourcePath := filepath.Join(sourceDir, "source.mp4")
	normalPath := filepath.Join(root, "normal.zip")
	output := filepath.Join(root, "result.flac")
	payload := []byte("retained")
	for _, path := range []string{sourcePath, normalPath, output} {
		if err := os.WriteFile(path, payload, 0600); err != nil {
			t.Fatal(err)
		}
	}
	total := int64(len(payload))
	jobs := []*downloader.Job{
		{ID: sourceID, PublicMedia: true, MediaIdentity: identity, ExpectedMediaBytes: total, Status: "completed", URL: "https://media.example/source.mp4", FileName: "source.mp4", Directory: sourceDir, Target: sourcePath, Total: &total, Downloaded: total},
		{ID: normalID, Status: "completed", URL: "https://files.example/normal.zip", FileName: "normal.zip", Directory: root, Target: normalPath, Total: &total, Downloaded: total},
	}
	statePath := filepath.Join(root, "downloads.json")
	state, err := json.Marshal(map[string]any{"items": jobs, "settings": downloader.Settings{Concurrency: 1, Segments: 1, DownloadDirectory: root, NetworkMode: "system"}})
	if err != nil {
		t.Fatal(err)
	}
	if err = os.WriteFile(statePath, state, 0600); err != nil {
		t.Fatal(err)
	}
	when := time.Now().Format(time.RFC3339)
	parent := mediajobs.Job{ID: parentID, Identity: strings.Repeat("b", 64), Title: "Authorized logical audio", Source: "fixture", Mode: "audio-only", OutputFormat: "flac", Destination: output, SourceDirectory: sourceDir, State: "completed", CreatedAt: when, UpdatedAt: when, Receipt: &media.ProcessingResult{Path: output, SizeBytes: total, SHA256: fmt.Sprintf("%x", sha256.Sum256(payload))}, Children: []mediajobs.Child{{ID: sourceID, Identity: identity, FormatID: "source", Name: "source.mp4", Role: "source", ExpectedBytes: total}}, FFmpeg: media.TrustedProcessingTool{Kind: "ffmpeg", Path: filepath.Join(root, "ffmpeg"), SHA256: strings.Repeat("c", 64)}, FFprobe: media.TrustedProcessingTool{Kind: "ffprobe", Path: filepath.Join(root, "ffprobe"), SHA256: strings.Repeat("d", 64)}}
	data, err := json.Marshal(map[string]any{"version": 1, "jobs": []mediajobs.Job{parent}})
	if err != nil {
		t.Fatal(err)
	}
	journal := filepath.Join(mediaRoot, "jobs.json")
	if err = os.WriteFile(journal, data, 0600); err != nil {
		t.Fatal(err)
	}
	a := &App{startupConfig: root, engine: downloader.New(statePath, root)}
	if err = a.engine.Init(); err != nil {
		t.Fatal(err)
	}
	defer a.engine.Close()
	defer a.stopMediaJobs()
	before := a.engine.Snapshot()
	logical := mediaOutputPrefix + parentID
	manual, err := a.SaveCollection(collections.Input{Name: "Selected outputs", Kind: collections.Manual})
	if err != nil {
		t.Fatal(err)
	}
	if err = a.SetCollectionItems(manual, []string{logical, normalID}, true); err != nil {
		t.Fatal(err)
	}
	if err = a.SetCollectionItems(manual, []string{sourceID}, true); err == nil {
		t.Fatal("verified protected source admitted")
	}
	fake := mediaOutputPrefix + strings.Repeat("f", 32)
	for _, include := range []bool{false, true} {
		if err = a.SetCollectionItems(manual, []string{fake}, include); err == nil {
			t.Fatal("invented synthetic ID admitted")
		}
	}
	smart, err := a.SaveCollection(collections.Input{Name: "Audio", Kind: collections.Smart, Rule: collections.Rule{FileTypes: []string{"music"}, Statuses: []string{"completed"}, Query: "Authorized logical"}})
	if err != nil {
		t.Fatal(err)
	}
	defs, err := a.ListCollections()
	if err != nil {
		t.Fatal(err)
	}
	if len(defs) != 2 || defs[0].ID != manual || !reflect.DeepEqual(defs[0].JobIDs, []string{logical, normalID}) || defs[1].ID != smart || !reflect.DeepEqual(defs[1].JobIDs, []string{logical}) {
		t.Fatal(defs)
	}
	if err = a.SetDownloadTags([]string{logical}, []string{"Audio"}, true); err != nil {
		t.Fatal(err)
	}
	if err = a.SetDownloadCategory([]string{logical}, "Music"); err != nil {
		t.Fatal(err)
	}
	tags, err := a.ListDownloadTags()
	if err != nil || len(tags) != 1 || !reflect.DeepEqual(tags[0].JobIDs, []string{logical}) {
		t.Fatal(tags, err)
	}
	cats, err := a.ListDownloadCategories()
	if err != nil || len(cats) != 1 || !reflect.DeepEqual(cats[0].JobIDs, []string{logical}) {
		t.Fatal(cats, err)
	}
	if err = a.SetDownloadTags([]string{fake}, []string{"Invented"}, true); err == nil {
		t.Fatal("invented tag ID")
	}
	if err = a.SetDownloadCategory([]string{sourceID}, "Hidden"); err == nil {
		t.Fatal("protected child category")
	}
	v, err := a.ListVirtualCollections()
	if err != nil {
		t.Fatal(err)
	}
	for _, x := range v {
		if x.ID == "virtual:music" && !reflect.DeepEqual(x.JobIDs, []string{logical}) {
			t.Fatal(x)
		}
	}
	if err = a.SetCollectionItems(manual, []string{logical}, false); err != nil {
		t.Fatal(err)
	}
	if err = a.SetDownloadTags([]string{logical}, []string{"Audio"}, false); err != nil {
		t.Fatal(err)
	}
	if err = a.SetDownloadCategory([]string{logical}, ""); err != nil {
		t.Fatal(err)
	}
	if err = a.DeleteCollection(manual); err != nil {
		t.Fatal(err)
	}
	if !reflect.DeepEqual(before, a.engine.Snapshot()) {
		t.Fatal("organization mutated engine")
	}
	for _, path := range []string{sourcePath, normalPath, output} {
		if b, e := os.ReadFile(path); e != nil || !reflect.DeepEqual(b, payload) {
			t.Fatal(path, b, e)
		}
	}
	if b, e := os.ReadFile(journal); e != nil || !reflect.DeepEqual(b, data) {
		t.Fatal("organization modified media journal", e)
	}
	// Corrupt store in a reopened App: ordinary organization remains usable.
	a.stopMediaJobs()
	if e := os.WriteFile(journal, []byte("{broken"), 0600); e != nil {
		t.Fatal(e)
	}
	broken := &App{startupConfig: root, engine: a.engine}
	id, e := broken.SaveCollection(collections.Input{Name: "Ordinary", Kind: collections.Manual})
	if e != nil {
		t.Fatal(e)
	}
	if e = broken.SetCollectionItems(id, []string{normalID}, true); e != nil {
		t.Fatal(e)
	}
	if e = broken.SetCollectionItems(id, []string{logical}, true); e == nil {
		t.Fatal("unavailable synthetic admitted")
	}
	if e = broken.SetCollectionItems(id, []string{sourceID}, true); e == nil {
		t.Fatal("unverified possible source admitted")
	}
	defs, e = broken.ListCollections()
	if e != nil {
		t.Fatal(e)
	}
	found := false
	for _, d := range defs {
		if d.ID == id {
			found = reflect.DeepEqual(d.JobIDs, []string{normalID})
		}
	}
	if !found {
		t.Fatal(defs)
	}
	direct := &downloader.Job{ID: "direct-media", PublicMedia: true, Directory: root, Target: filepath.Join(root, "independent.webm")}
	fallback := collectionJobs(append(jobs, direct), nil, false, mediaRoot)
	var ids []string
	for _, j := range fallback {
		ids = append(ids, j.ID)
	}
	if !reflect.DeepEqual(ids, []string{normalID, "direct-media"}) {
		t.Fatal(ids)
	}
}
