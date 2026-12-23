package main

import (
	"path/filepath"
	"testing"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/downloader"
	"github.com/kavianpcx/You-Want-Download/internal/media"
)

func TestAppMediaBatchTokenAndUnavailableNoAdmission(t *testing.T) {
	for _, name := range []string{"HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"} {
		t.Setenv(name, "")
	}
	app := NewApp()
	root := t.TempDir()
	app.engine = downloader.New(filepath.Join(root, "state.json"), root)
	defer app.cancelMediaBatchOnShutdown()
	// A fabricated collection token cannot authorize selected URLs.
	link := "https://open.spotify.com/track/fixture"
	if _, e := app.StartMediaBatch([]string{link}, "not-a-live-collection"); e == nil {
		t.Fatal("unrecognized collection token")
	}
	b, e := app.StartMediaBatch([]string{link, "https://example.test/ordinary.zip"}, "")
	if e != nil {
		t.Fatal(e)
	}
	if _, e = app.MediaBatch("unknown-token"); e == nil {
		t.Fatal("unknown token retrieved a review")
	}
	deadline := time.Now().Add(5 * time.Second)
	for b.State != "review" && time.Now().Before(deadline) {
		time.Sleep(2 * time.Millisecond)
		b, e = app.MediaBatch(b.Token)
		if e != nil {
			t.Fatal(e)
		}
	}
	if b.State != "review" || len(b.Items) != 2 || b.Items[0].Status != "unavailable" || b.Items[1].Status != "unavailable" {
		t.Fatal(b)
	}
	choices := []media.BatchChoice{{ID: b.Items[0].ID}, {ID: b.Items[1].ID}}
	if _, e = app.ConfirmMediaBatch(b.Token, media.BatchRequest{Choices: choices}); e == nil {
		t.Fatal("restricted or ordinary file admitted via media batch")
	}
	if len(app.engine.Snapshot().Items) != 0 {
		t.Fatal("jobs started without valid confirmation")
	}
	if e = app.CancelMediaBatch(b.Token); e != nil {
		t.Fatal(e)
	}
	if _, e = app.ConfirmMediaBatch(b.Token, media.BatchRequest{Choices: choices}); e == nil {
		t.Fatal("cancelled review admitted")
	}
}
