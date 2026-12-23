package main

import (
	"context"
	"path/filepath"
	"runtime"
	"testing"

	"github.com/kavianpcx/You-Want-Download/internal/browserinbox"
	"github.com/kavianpcx/You-Want-Download/internal/downloader"
)

func TestAutomaticCaptureReturnsAuthoritativeBrowserReleaseOnPreflightFailure(t *testing.T) {
	dir := t.TempDir()
	t.Setenv("XDG_CONFIG_HOME", dir)
	t.Setenv("APPDATA", dir)
	if runtime.GOOS == "darwin" {
		t.Skip("capture unavailable on this platform")
	}
	e := downloader.New(filepath.Join(dir, "state.json"), dir)
	s := e.Snapshot().Settings
	s.ProxyURL = "http://example.test:8080"
	if err := e.UpdateSettings(s); err != nil {
		t.Fatal(err)
	}
	a := &App{engine: e, ctx: context.Background()}
	id := "10000000-0000-4000-8000-000000000001"
	_, err := browserinbox.HandleCaptureRequest(browserinbox.CaptureRequest{ID: id, Mode: "automatic", URL: "https://example.com/file.zip", Length: 100, MIME: "application/zip"})
	if err != nil {
		t.Fatal(err)
	}
	// No browser cancellation or remote request: configured proxy is not
	// supported by guarded capture and must never be silently bypassed.
	got, err := a.ConfirmBrowserCapture(id, BrowserCaptureOptions{Automatic: true})
	if err == nil || got.State != "browser" || len(e.Snapshot().Items) != 0 {
		t.Fatalf("automatic error returned stale state or admitted a job: %+v %v", got, err)
	}
	result, err := a.CancelBrowserCapture(id)
	if err != nil || result.State != "browser" {
		t.Fatalf("terminal release changed: %+v %v", result, err)
	}
}
