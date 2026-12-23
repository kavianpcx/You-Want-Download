package main

import (
	"bytes"
	"crypto/sha256"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"reflect"
	"sync/atomic"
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

func TestAppMixedMediaBatchDirectHashAndIdempotentAdmission(t *testing.T) {
	for _, name := range []string{"HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"} {
		t.Setenv(name, "")
	}
	var bodyGets atomic.Int32
	payload := bytes.Repeat([]byte("licensed deterministic fixture "), 4096)
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method == "GET" {
			bodyGets.Add(1)
		}
		if r.URL.Query().Get("sig") == "" {
			t.Error("signed query lost")
		}
		http.ServeContent(w, r, "fixture.zip", time.Time{}, bytes.NewReader(payload))
	}))
	defer server.Close()
	root := t.TempDir()
	dest := filepath.Join(root, "explicit-destination")
	engine := downloader.New(filepath.Join(root, "state.json"), root)
	if e := engine.Init(); e != nil {
		t.Fatal(e)
	}
	defer engine.Close()
	app := &App{engine: engine}
	defer app.cancelMediaBatchOnShutdown()
	links := []string{server.URL + "/fixture.zip?sig=One%2BCase", "https://open.spotify.com/track/unavailable", server.URL + "/fixture.zip?sig=Two%2BCase"}
	wait := func(token string) media.BatchSnapshot {
		deadline := time.Now().Add(5 * time.Second)
		for time.Now().Before(deadline) {
			snapshot, e := app.MediaBatch(token)
			if e != nil {
				t.Fatal(e)
			}
			if snapshot.State == "review" {
				return snapshot
			}
			time.Sleep(10 * time.Millisecond)
		}
		t.Fatal("metadata review did not finish")
		return media.BatchSnapshot{}
	}
	first, e := app.StartMixedMediaBatch(links)
	if e != nil {
		t.Fatal(e)
	}
	first = wait(first.Token)
	if !first.Mixed || first.Items[0].Status != "ready" || first.Items[1].Status != "unavailable" || first.Items[2].Status != "ready" {
		t.Fatal(first)
	}
	if _, e := app.PreviewMediaBatchRequest(first.Token, media.BatchRequest{Choices: []media.BatchChoice{{ID: "item-1"}}, Directory: dest}); e != nil {
		t.Fatal(e)
	}
	if len(engine.Snapshot().Items) != 0 || bodyGets.Load() != 0 {
		t.Fatal("review transferred payload")
	}
	if _, e = os.Stat(dest); !os.IsNotExist(e) {
		t.Fatal("review created destination", e)
	}
	if e = app.CancelMediaBatch(first.Token); e != nil {
		t.Fatal(e)
	}
	second, e := app.StartMixedMediaBatch(links)
	if e != nil {
		t.Fatal(e)
	}
	second = wait(second.Token)
	req := media.BatchRequest{Choices: []media.BatchChoice{{ID: "item-1"}, {ID: "item-3"}}, Directory: dest, DuplicateAction: "keep"}
	receipt, e := app.ConfirmMediaBatch(second.Token, req)
	if e != nil || len(receipt) != 2 || receipt[0].JobID == "" || receipt[1].JobID == "" || receipt[0].JobID == receipt[1].JobID {
		t.Fatal(receipt, e)
	}
	again, e := app.ConfirmMediaBatch(second.Token, req)
	if e != nil || !reflect.DeepEqual(again, receipt) || len(engine.Snapshot().Items) != 2 {
		t.Fatal(again, e)
	}
	deadline := time.Now().Add(12 * time.Second)
	for time.Now().Before(deadline) {
		jobs := engine.Snapshot().Items
		if len(jobs) == 2 && jobs[0].Status == "completed" && jobs[1].Status == "completed" {
			break
		}
		time.Sleep(20 * time.Millisecond)
	}
	for _, r := range receipt {
		job, e := engine.Get(r.JobID)
		if e != nil || job.Status != "completed" || job.Directory != dest || job.PublicMedia {
			t.Fatal(job, e)
		}
		actual, e := os.ReadFile(job.Target)
		if e != nil || sha256.Sum256(actual) != sha256.Sum256(payload) {
			t.Fatal(job.Target, e)
		}
	}
	if len(engine.Snapshot().Items) != 2 || bodyGets.Load() == 0 {
		t.Fatal("incorrect transfer count")
	}
	t.Logf("two accepted signed-query direct jobs via shared engine; SHA-256 %x; %d GETs, zero before confirmation", sha256.Sum256(payload), bodyGets.Load())
}
