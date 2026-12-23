package main

import (
	"encoding/json"
	"github.com/kavianpcx/You-Want-Download/internal/downloader"
	"github.com/kavianpcx/You-Want-Download/internal/media"
	"github.com/kavianpcx/You-Want-Download/internal/mediajobs"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestMediaJobsBridgeDoesNotCreateIdleStoreOrAcceptInvalidToken(t *testing.T) {
	// The ordinary application may run with a configured system proxy; turn it
	// off for this entirely local bridge-validation fixture, without networking.
	for _, k := range []string{"HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"} {
		t.Setenv(k, "")
	}
	root := t.TempDir()
	a := &App{startupConfig: root}
	a.engine = downloader.New(filepath.Join(root, "downloads.json"), filepath.Join(root, "Downloads"))
	if e := a.engine.Init(); e != nil {
		t.Fatal(e)
	}
	defer a.engine.Close()
	defer a.stopMediaJobs()
	a.startMediaJobs()
	jobs, e := a.ListMediaJobs()
	if e != nil || len(jobs) != 0 {
		t.Fatal(jobs, e)
	}
	if _, e = os.Stat(filepath.Join(root, "YouWantDownload", "media-jobs")); !os.IsNotExist(e) {
		t.Fatal("ordinary startup created media job storage", e)
	}
	if _, e = a.StartMediaProcessing("invented", MediaProcessOptions{FormatID: "injected", Mode: "audio-only", OutputFormat: "flac"}); e == nil {
		t.Fatal("untrusted processing token accepted")
	}
	if _, e = a.PreviewMediaProcessingFilename("invented", MediaProcessOptions{FormatID: "injected", Mode: "audio-only", OutputFormat: "flac"}); e == nil {
		t.Fatal("invalid preview token accepted")
	}
	if len(a.engine.Snapshot().Items) != 0 {
		t.Fatal("invalid media request created a transfer")
	}
	if e = a.CancelMediaJob("invented"); e == nil {
		t.Fatal("invalid parent cancellation accepted")
	}
}

func TestOrdinaryHistoryRemovalPreservesMediaParentSources(t *testing.T) {
	root := t.TempDir()
	const parentID = "000000000000000000000000000000aa"
	const sourceID = "000000000000000000000000000000bb"
	const normalID = "000000000000000000000000000000cc"
	identity := strings.Repeat("a", 64)
	mediaRoot := filepath.Join(root, "YouWantDownload", "media-jobs")
	sourceDir := filepath.Join(mediaRoot, "work", parentID)
	if err := os.MkdirAll(sourceDir, 0700); err != nil {
		t.Fatal(err)
	}
	sourcePath := filepath.Join(sourceDir, "source.mp4")
	normalPath := filepath.Join(root, "file.zip")
	for _, path := range []string{sourcePath, normalPath} {
		if err := os.WriteFile(path, []byte("retained"), 0600); err != nil {
			t.Fatal(err)
		}
	}
	total := int64(8)
	jobs := []*downloader.Job{
		{ID: sourceID, PublicMedia: true, MediaIdentity: identity, ExpectedMediaBytes: 8, Status: "completed", URL: "https://media.example/source.mp4", FileName: "source.mp4", Directory: sourceDir, Target: sourcePath, Total: &total, Downloaded: 8},
		{ID: normalID, Status: "completed", URL: "https://media.example/file.zip", FileName: "file.zip", Directory: root, Target: normalPath, Total: &total, Downloaded: 8},
	}
	state := filepath.Join(root, "downloads.json")
	data, err := json.Marshal(map[string]any{"items": jobs, "settings": downloader.Settings{Concurrency: 1, Segments: 1, DownloadDirectory: root, NetworkMode: "system"}})
	if err != nil {
		t.Fatal(err)
	}
	if err = os.WriteFile(state, data, 0600); err != nil {
		t.Fatal(err)
	}
	parent := mediajobs.Job{ID: parentID, Identity: strings.Repeat("b", 64), Title: "Retained fixture", Source: "fixture", Mode: "audio-only", OutputFormat: "flac", Destination: filepath.Join(root, "result.flac"), SourceDirectory: sourceDir, State: "paused", Children: []mediajobs.Child{{ID: sourceID, Identity: identity, FormatID: "source", Name: "source.mp4", Role: "source", ExpectedBytes: 8}}, FFmpeg: media.TrustedProcessingTool{Kind: "ffmpeg", Path: filepath.Join(root, "ffmpeg"), SHA256: strings.Repeat("c", 64)}, FFprobe: media.TrustedProcessingTool{Kind: "ffprobe", Path: filepath.Join(root, "ffprobe"), SHA256: strings.Repeat("d", 64)}}
	data, err = json.Marshal(map[string]any{"version": 1, "jobs": []mediajobs.Job{parent}})
	if err != nil {
		t.Fatal(err)
	}
	if err = os.WriteFile(filepath.Join(mediaRoot, "jobs.json"), data, 0600); err != nil {
		t.Fatal(err)
	}
	a := &App{startupConfig: root, engine: downloader.New(state, root)}
	if err = a.engine.Init(); err != nil {
		t.Fatal(err)
	}
	defer a.engine.Close()
	defer a.stopMediaJobs()
	if err = a.Remove(sourceID); err == nil || !strings.Contains(err.Error(), "media processing job") {
		t.Fatalf("protected removal: %v", err)
	}
	if err = a.ClearCompleted(); err != nil {
		t.Fatal(err)
	}
	if _, err = a.engine.Get(sourceID); err != nil {
		t.Fatal("protected source history removed", err)
	}
	if _, err = a.engine.Get(normalID); err == nil {
		t.Fatal("ordinary history not cleared")
	}
	for _, path := range []string{sourcePath, normalPath} {
		if got, err := os.ReadFile(path); err != nil || string(got) != "retained" {
			t.Fatal(path, got, err)
		}
	}
	parents, err := a.ListMediaJobs()
	if err != nil || len(parents) != 1 || parents[0].State != "paused" || !parents[0].CanRetry {
		t.Fatal(parents, err)
	}
}

// A global ordinary transfer operation must not start a paused protected child.
// A durable parent stays the sole owner of its internal source.
func TestGlobalTransferActionsKeepPausedMediaChild(t *testing.T) {
	root := t.TempDir()
	const parentID = "000000000000000000000000000000aa"
	const sourceID = "000000000000000000000000000000bb"
	identity := strings.Repeat("a", 64)
	mediaRoot := filepath.Join(root, "YouWantDownload", "media-jobs")
	sourceDir := filepath.Join(mediaRoot, "work", parentID)
	if err := os.MkdirAll(sourceDir, 0700); err != nil {
		t.Fatal(err)
	}
	state := filepath.Join(root, "downloads.json")
	source := &downloader.Job{ID: sourceID, PublicMedia: true, MediaIdentity: identity, ExpectedMediaBytes: 8, Status: "paused", URL: "https://media.example/source.mp4", FileName: "source.mp4", Directory: sourceDir, Target: filepath.Join(sourceDir, "source.mp4")}
	// Invalid network host is never contacted: a protected child must remain held.
	data, err := json.Marshal(map[string]any{"items": []*downloader.Job{source}, "settings": downloader.Settings{Concurrency: 1, Segments: 1, DownloadDirectory: root, NetworkMode: "system"}})
	if err != nil {
		t.Fatal(err)
	}
	if err = os.WriteFile(state, data, 0600); err != nil {
		t.Fatal(err)
	}
	parent := mediajobs.Job{ID: parentID, Identity: strings.Repeat("b", 64), Title: "Paused protected fixture", Source: "fixture", Mode: "audio-only", OutputFormat: "flac", Destination: filepath.Join(root, "result.flac"), SourceDirectory: sourceDir, State: "paused", Children: []mediajobs.Child{{ID: sourceID, Identity: identity, FormatID: "source", Name: "source.mp4", Role: "source", ExpectedBytes: 8}}, FFmpeg: media.TrustedProcessingTool{Kind: "ffmpeg", Path: filepath.Join(root, "ffmpeg"), SHA256: strings.Repeat("c", 64)}, FFprobe: media.TrustedProcessingTool{Kind: "ffprobe", Path: filepath.Join(root, "ffprobe"), SHA256: strings.Repeat("d", 64)}}
	data, err = json.Marshal(map[string]any{"version": 1, "jobs": []mediajobs.Job{parent}})
	if err != nil {
		t.Fatal(err)
	}
	if err = os.WriteFile(filepath.Join(mediaRoot, "jobs.json"), data, 0600); err != nil {
		t.Fatal(err)
	}
	a := &App{startupConfig: root, engine: downloader.New(state, root)}
	if err = a.engine.Init(); err != nil {
		t.Fatal(err)
	}
	defer a.engine.Close()
	defer a.stopMediaJobs()
	if err = a.ResumeAll(); err != nil {
		t.Fatal(err)
	}
	if current, checkErr := a.engine.Get(sourceID); checkErr != nil || current.Status != "paused" || current.Downloaded != 0 {
		t.Fatalf("global resume released protected child: %+v %v", current, checkErr)
	}
	if err = a.PauseAll(); err != nil {
		t.Fatal(err)
	}
	job, err := a.engine.Get(sourceID)
	if err != nil || job.Status != "paused" || job.Downloaded != 0 {
		t.Fatalf("protected paused source changed: %+v %v", job, err)
	}
	parents, err := a.ListMediaJobs()
	if err != nil || len(parents) != 1 || parents[0].State != "paused" {
		t.Fatalf("parent changed: %+v %v", parents, err)
	}
}
