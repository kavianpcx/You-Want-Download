package main

import (
	"bytes"
	"crypto/sha256"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"reflect"
	"strings"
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
	req := media.BatchRequest{Choices: []media.BatchChoice{{ID: "item-1"}, {ID: "item-3"}}, Directory: dest}
	// The separate failed Spotify discovery is unselected; only the second
	// same-basename signed URL blocks the default filename policy. Trace IDs
	// before choosing any collision resolution, and prove no premature admission.
	blocked, err := app.PreviewMediaBatchRequest(second.Token, req)
	if err != nil || len(blocked) != 2 || blocked[0].ID != "item-1" || !blocked[0].Eligible ||
		blocked[1].ID != "item-3" || blocked[1].Eligible || !strings.Contains(blocked[1].Message, "conflicts with another selected item") ||
		blocked[0].PlanToken != "" || blocked[1].PlanToken != "" {
		t.Fatal("wrong collision versus unavailable identity", blocked, err)
	}
	if len(engine.Snapshot().Items) != 0 || bodyGets.Load() != 0 {
		t.Fatal("blocked preview admitted a transfer")
	}
	req.DuplicateAction = "keep"
	plan, err := app.PreviewMediaBatchRequest(second.Token, req)
	if err != nil || len(plan) != 2 || plan[0].FileName != "fixture.zip" || plan[1].FileName != "fixture (1).zip" || plan[0].FinalPath == plan[1].FinalPath {
		t.Fatal(plan, err)
	}
	if _, err = os.Stat(dest); !os.IsNotExist(err) {
		t.Fatal("collision preview created destination", err)
	}
	req.PlanToken = plan[0].PlanToken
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

func TestAppBatchHoldQueuePersistAndNoPayloadBeforeExplicitStart(t *testing.T) {
	for _, name := range []string{"HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"} {
		t.Setenv(name, "")
	}
	var gets atomic.Int32
	payload := bytes.Repeat([]byte("batch-timing"), 1024)
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method == "GET" {
			gets.Add(1)
		}
		http.ServeContent(w, r, "file.zip", time.Time{}, bytes.NewReader(payload))
	}))
	defer server.Close()
	root := t.TempDir()
	state := filepath.Join(root, "state.json")
	e := downloader.New(state, root)
	if err := e.Init(); err != nil {
		t.Fatal(err)
	}
	a := &App{engine: e}
	queue, err := e.CreateQueue("Later", 1)
	if err != nil {
		t.Fatal(err)
	}
	add := func(links []string, req media.BatchRequest) []media.BatchReceipt {
		b, err := a.StartMixedMediaBatch(links)
		if err != nil {
			t.Fatal(err)
		}
		deadline := time.Now().Add(5 * time.Second)
		for b.State != "review" && time.Now().Before(deadline) {
			time.Sleep(10 * time.Millisecond)
			b, err = a.MediaBatch(b.Token)
			if err != nil {
				t.Fatal(err)
			}
		}
		if b.State != "review" {
			t.Fatal(b)
		}
		req.Choices = []media.BatchChoice{{ID: b.Items[0].ID}, {ID: b.Items[1].ID}}
		p, err := a.PreviewMediaBatchRequest(b.Token, req)
		if err != nil || len(p) != 2 || !p[0].Eligible || !p[1].Eligible {
			t.Fatal(p, err)
		}
		if gets.Load() != 0 {
			t.Fatal("preview transferred payload")
		}
		req.PlanToken = p[0].PlanToken
		r, err := a.ConfirmMediaBatch(b.Token, req)
		if err != nil || len(r) != 2 || r[0].JobID == "" || r[1].JobID == "" {
			t.Fatal(r, err)
		}
		again, err := a.ConfirmMediaBatch(b.Token, req)
		if err != nil || !reflect.DeepEqual(r, again) {
			t.Fatal(again, err)
		}
		return r
	}
	held := add([]string{server.URL + "/one.zip", server.URL + "/two.zip"}, media.BatchRequest{Hold: true, Directory: root})
	queued := add([]string{server.URL + "/three.zip", server.URL + "/four.zip"}, media.BatchRequest{QueueID: queue, Directory: root})
	if err = a.ResumeAll(); err != nil {
		t.Fatal(err)
	}
	time.Sleep(250 * time.Millisecond)
	if gets.Load() != 0 {
		t.Fatal("held jobs transferred before explicit start")
	}
	a.cancelMediaBatchOnShutdown()
	e.Close()
	e = downloader.New(state, root)
	if err = e.Init(); err != nil {
		t.Fatal(err)
	}
	defer e.Close()
	a = &App{engine: e}
	if err = a.ResumeAll(); err != nil {
		t.Fatal(err)
	}
	time.Sleep(250 * time.Millisecond)
	if gets.Load() != 0 {
		t.Fatal("restart or Resume all released hold")
	}
	for _, r := range append(held, queued...) {
		j, err := e.Get(r.JobID)
		if err != nil || j.Status != "held" || j.Downloaded != 0 || j.ReviewOperationID == "" {
			t.Fatal(j, err)
		}
	}
	if err = a.StartDownloadFirst(held[0].JobID, false); err != nil {
		t.Fatal(err)
	}
	waitComplete := func(id string) {
		deadline := time.Now().Add(10 * time.Second)
		for time.Now().Before(deadline) {
			j, err := e.Get(id)
			if err != nil {
				t.Fatal(err)
			}
			if j.Status == "completed" {
				data, err := os.ReadFile(j.Target)
				if err != nil || sha256.Sum256(data) != sha256.Sum256(payload) {
					t.Fatal(err)
				}
				return
			}
			time.Sleep(20 * time.Millisecond)
		}
		t.Fatal("job didn't finish", id)
	}
	waitComplete(held[0].JobID)
	for _, r := range []media.BatchReceipt{held[1], queued[0], queued[1]} {
		j, _ := e.Get(r.JobID)
		if j.Status != "held" {
			t.Fatal("unrelated job started", j)
		}
	}
	if _, err = a.StartQueue(queue); err != nil {
		t.Fatal(err)
	}
	waitComplete(queued[0].JobID)
	waitComplete(queued[1].JobID)
	j, _ := e.Get(held[1].JobID)
	if j.Status != "held" {
		t.Fatal("manual hold was released with queue", j)
	}
}

func TestAppDirectBatchJoinsExistingScheduleWithoutStarting(t *testing.T) {
	var payloadGets atomic.Int32
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method == "GET" {
			payloadGets.Add(1)
		}
		http.ServeContent(w, r, "file.zip", time.Time{}, bytes.NewReader([]byte("fixture")))
	}))
	defer server.Close()
	root := t.TempDir()
	e := downloader.New(filepath.Join(root, "state.json"), root)
	if err := e.Init(); err != nil {
		t.Fatal(err)
	}
	defer e.Close()
	a := &App{engine: e}
	defer a.cancelMediaBatchOnShutdown()
	q, err := e.CreateQueue("Scheduled", 1)
	if err != nil {
		t.Fatal(err)
	}
	if _, err = e.Add(downloader.AddRequest{URL: server.URL + "/seed.zip", QueueID: q}); err != nil {
		t.Fatal(err)
	}
	scheduled := time.Now().UTC().Add(time.Hour).Format(time.RFC3339)
	if err = e.ScheduleQueue(q, scheduled); err != nil {
		t.Fatal(err)
	}
	b, err := a.StartMixedMediaBatch([]string{server.URL + "/one.zip", server.URL + "/two.zip"})
	if err != nil {
		t.Fatal(err)
	}
	deadline := time.Now().Add(5 * time.Second)
	for b.State != "review" && time.Now().Before(deadline) {
		time.Sleep(10 * time.Millisecond)
		b, err = a.MediaBatch(b.Token)
		if err != nil {
			t.Fatal(err)
		}
	}
	if b.State != "review" {
		t.Fatal(b)
	}
	req := media.BatchRequest{Choices: []media.BatchChoice{{ID: b.Items[0].ID}, {ID: b.Items[1].ID}}, Directory: root, QueueID: q, Priority: "high"}
	p, err := a.PreviewMediaBatchRequest(b.Token, req)
	if err != nil || len(p) != 2 || !p[0].Eligible || !p[1].Eligible {
		t.Fatal(p, err)
	}
	req.PlanToken = p[0].PlanToken
	r, err := a.ConfirmMediaBatch(b.Token, req)
	if err != nil || len(r) != 2 {
		t.Fatal(r, err)
	}
	for _, x := range r {
		j, err := e.Get(x.JobID)
		if err != nil || j.QueueID != q || !j.QueueHeld || j.Status != "held" || j.Priority != "high" || j.ReviewOperationID == "" {
			t.Fatal(j, err)
		}
	}
	retry, err := a.ConfirmMediaBatch(b.Token, req)
	if err != nil || !reflect.DeepEqual(retry, r) {
		t.Fatal(retry, err)
	}
	time.Sleep(100 * time.Millisecond)
	snap := e.Snapshot()
	if payloadGets.Load() != 0 || len(snap.Items) != 3 || snap.Queues[0].ScheduledAt != scheduled {
		t.Fatal("scheduled batch mutated timing or started", snap)
	}
}
