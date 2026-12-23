//go:build ywd_playlist_qa

package main

import (
	"crypto/sha256"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/downloader"
	"github.com/kavianpcx/You-Want-Download/internal/media"
)

func TestPlaylistQAFixtureRealAdmission(t *testing.T) {
	t.Setenv("YWD_PLAYLIST_QA", "deterministic-v1")
	t.Setenv("GITHUB_ACTIONS", "true")
	t.Setenv("RUNNER_ENVIRONMENT", "github-hosted")
	for _, k := range []string{"HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"} {
		t.Setenv(k, "")
	}
	root := t.TempDir()
	log := filepath.Join(root, "fixture-log.tsv")
	t.Setenv("YWD_PLAYLIST_QA_LOG", log)
	dest := filepath.Join(root, "downloads")
	engine := downloader.New(filepath.Join(root, "items.json"), dest)
	if err := engine.Init(); err != nil {
		t.Fatal(err)
	}
	defer engine.Close()
	a := &App{engine: engine}
	defer a.cancelMediaBatchOnShutdown()
	watch := "https://www.youtube.com/watch?v=YWDQA000002&list=YWDQAPL000010"
	first, err := a.ResolveMedia(watch, "qa-watch")
	if err != nil || !first.Result.CanResolveCollection || len(first.Result.Items) != 0 || len(first.Result.Formats) != 2 {
		t.Fatal(first, err)
	}
	for _, n := range []int{100, 1000, 10} {
		raw := fmt.Sprintf("https://www.youtube.com/playlist?list=YWDQAPL%06d", n)
		c, e := a.ResolveMediaCollection(raw, fmt.Sprintf("qa-collection-%d", n))
		if e != nil || len(c.Result.Items) != n || c.Result.CollectionCount != n {
			t.Fatal(n, e)
		}
	}
	collection, err := a.ResolveMediaCollection(watch, "qa-selected")
	if err != nil || len(collection.Result.Items) != 10 {
		t.Fatal(collection, err)
	}
	links := make([]string, 0, 10)
	for _, item := range collection.Result.Items {
		links = append(links, item.URL)
	}
	waitReview := func(b media.BatchSnapshot) media.BatchSnapshot {
		t.Helper()
		until := time.Now().Add(10 * time.Second)
		for b.State != "review" && time.Now().Before(until) {
			time.Sleep(10 * time.Millisecond)
			var e error
			b, e = a.MediaBatch(b.Token)
			if e != nil {
				t.Fatal(e)
			}
		}
		if b.State != "review" {
			t.Fatal("did not reach review", b.State)
		}
		return b
	}
	batch, err := a.StartMediaBatch(links, collection.Token)
	if err != nil {
		t.Fatal(err)
	}
	batch = waitReview(batch)
	if batch.Items[2].Status != "unavailable" {
		t.Fatal("expected transient metadata failure", batch.Items[2])
	}
	retried, err := a.RetryMediaBatch(batch.Token)
	if err != nil {
		t.Fatal(err)
	}
	batch = waitReview(retried)
	if batch.Items[2].Status != "ready" || batch.Items[1].ID != "item-2" || batch.Items[6].ID != "item-7" {
		t.Fatal("retry changed IDs")
	}
	req := media.BatchRequest{Directory: dest, Choices: []media.BatchChoice{{ID: batch.Items[1].ID}, {ID: batch.Items[6].ID, FormatID: "qa-webm"}}}
	preview, err := a.PreviewMediaBatchRequest(batch.Token, req)
	if err != nil || len(preview) != 2 || preview[0].FileName != "QA track 0002.mp4" || preview[1].FileName != "QA track 0007.webm" || preview[0].PlanToken == "" {
		t.Fatal(preview, err)
	}
	raw, _ := os.ReadFile(log)
	if len(engine.Snapshot().Items) != 0 || (strings.Contains(string(raw), "GET\t") || strings.Contains(string(raw), "GET-probe\t") || strings.Contains(string(raw), "HEAD\t")) {
		t.Fatal("preconfirmation transfer")
	}
	req.PlanToken = preview[0].PlanToken
	receipts, err := a.ConfirmMediaBatch(batch.Token, req)
	if err != nil || len(receipts) != 2 || receipts[0].JobID == "" || receipts[1].JobID == "" {
		t.Fatal(receipts, err)
	}
	duplicate, err := a.ConfirmMediaBatch(batch.Token, req)
	if err != nil || len(duplicate) != 2 || duplicate[0].JobID != receipts[0].JobID || duplicate[1].JobID != receipts[1].JobID {
		t.Fatal("receipt retry duplicated", duplicate, err)
	}
	deadline := time.Now().Add(20 * time.Second)
	for _, want := range []struct {
		id, name, hash string
		position       int
	}{
		{receipts[0].JobID, "QA track 0002.mp4", "433e5c3f2768486a03462de7bfc5454a87725f32a13c6da2f9a296e1b3722aae", 2},
		{receipts[1].JobID, "QA track 0007.webm", "5f7450fa8560a249bec83307b6946808f6dc15fdb6ca41f0917e367c00166445", 7},
	} {
		for {
			j, e := engine.Get(want.id)
			if e != nil {
				t.Fatal(e)
			}
			if j.Status == "completed" {
				raw, e := os.ReadFile(j.Target)
				if e != nil || fmt.Sprintf("%x", sha256.Sum256(raw)) != want.hash || j.FileName != want.name || j.MediaGroupIndex != want.position || j.MediaGroupTotal != 2 || !j.PublicMedia {
					t.Fatal(j, e)
				}
				break
			}
			if j.Status == "failed" || time.Now().After(deadline) {
				t.Fatal("actual downloader did not complete", j)
			}
			time.Sleep(20 * time.Millisecond)
		}
	}
	if len(engine.Snapshot().Items) != 2 {
		t.Fatal("unexpected admission count")
	}
}
