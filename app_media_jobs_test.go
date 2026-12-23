package main

import (
	"github.com/kavianpcx/You-Want-Download/internal/downloader"
	"os"
	"path/filepath"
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
