package downloader

import (
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"sync/atomic"
	"testing"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/media"
)

func clearMediaProxyEnv(t *testing.T) {
	t.Helper()
	for _, name := range []string{"HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"} {
		t.Setenv(name, "")
	}
}

func TestPublicMediaRejectsPrivateAndProxyBeforeCreate(t *testing.T) {
	clearMediaProxyEnv(t)
	root := t.TempDir()
	e := New(filepath.Join(root, "state.json"), root)
	invalid := []string{"https://127.0.0.1/video.mp4", "https://[::1]/video.mp4", "http://example.test/video.mp4", "https://example.test:444/video.mp4", "https://u:p@example.test/video.mp4", "https://host.local/video.mp4"}
	dir := filepath.Join(root, "must-not-create")
	for _, raw := range invalid {
		if _, err := e.Add(AddRequest{URL: raw, PublicMedia: true, Directory: dir}); err == nil {
			t.Fatalf("untrusted computed URL accepted: %s", raw)
		}
	}
	if _, err := os.Stat(dir); !os.IsNotExist(err) {
		t.Fatalf("validation failure created destination: %v", err)
	}
	for _, cfg := range []Settings{{NetworkMode: "combine"}, {NetworkMode: "system", ProxyURL: "http://example.test:8080"}} {
		if err := validatePublicMediaTransfer("https://example.test/video.mp4", cfg); !errors.Is(err, errMediaRouting) {
			t.Fatalf("unsupported route not rejected: %+v %v", cfg, err)
		}
	}
	t.Setenv("HTTPS_PROXY", "http://example.test:8080")
	if _, err := e.Add(AddRequest{URL: "https://example.test/video.mp4", PublicMedia: true, Directory: dir}); !errors.Is(err, errMediaRouting) {
		t.Fatalf("environment proxy silently bypassed: %v", err)
	}
	if len(e.Snapshot().Items) != 0 {
		t.Fatal("rejected media requests made history entries")
	}
}

func TestPublicMediaRedirectGuardRejectsLocalAndDowngrade(t *testing.T) {
	client := media.NewPublicMediaClient()
	before, _ := http.NewRequest(http.MethodGet, "https://example.test/signed?secret=do-not-leak", nil)
	for _, location := range []string{
		"https://127.0.0.1/video.mp4", "https://[::ffff:127.0.0.1]/x",
		"http://example.org/video.mp4", "https://192.168.1.1/video.mp4",
		"https://host.local/video.mp4", "https://example.test:444/video.mp4",
	} {
		next, _ := http.NewRequest(http.MethodGet, location, nil)
		if err := client.CheckRedirect(next, []*http.Request{before}); err == nil {
			t.Fatalf("unsafe redirect accepted: %s", location)
		}
		// Even a manually bypassed redirect check must not allow initial request.
		if _, err := client.Transport.RoundTrip(next); err == nil {
			t.Fatalf("unsafe initial RoundTrip accepted: %s", location)
		}
	}
	next, _ := http.NewRequest(http.MethodGet, "https://public.example/video.mp4", nil)
	next.Header.Set("Referer", before.URL.String())
	next.Header.Set("Authorization", "Bearer must-not-leak")
	next.Header.Set("Cookie", "private")
	next.Header.Set("Range", "bytes=0-10")
	if err := client.CheckRedirect(next, []*http.Request{before}); err != nil {
		t.Fatal(err)
	}
	if next.Header.Get("Referer") != "" || next.Header.Get("Authorization") != "" || next.Header.Get("Cookie") != "" || next.Header.Get("Range") != "bytes=0-10" {
		t.Fatalf("redirect credential stripping altered safe transfer or exposed secret: %+v", next.Header)
	}
}

func TestPublicMediaJobGuardSurvivesRestartAndRelink(t *testing.T) {
	clearMediaProxyEnv(t)
	var requests atomic.Int32
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		requests.Add(1)
		w.Header().Set("Content-Length", "5")
		_, _ = w.Write([]byte("ready"))
	}))
	defer srv.Close()
	root := t.TempDir()
	state := filepath.Join(root, "state.json")
	e := New(state, root)
	// Deferred media is deliberately unsupported until safe re-resolution
	// exists. Persist a normal direct guarded request before starting the scheduler.
	if _, err := e.Add(AddRequest{URL: "https://example.test/media.mp4", PublicMedia: true, ScheduledAt: time.Now().Add(time.Hour).Format(time.RFC3339)}); err == nil {
		t.Fatal("deferred signed media accepted without a re-resolution contract")
	}
	id, err := e.Add(AddRequest{URL: "https://example.test/media.mp4", PublicMedia: true})
	if err != nil {
		t.Fatal(err)
	}
	if err = e.Pause(id); err != nil {
		t.Fatal(err)
	}
	q, err := e.CreateQueue("Later", 1)
	if err != nil {
		t.Fatal(err)
	}
	if _, err = e.AssignQueue(QueueAssignment{IDs: []string{id}, QueueID: q}); err == nil {
		t.Fatal("guarded media assigned to deferred queue")
	}

	next := New(state, root)
	if err = next.Init(); err != nil {
		t.Fatal(err)
	}
	if job, err := next.Get(id); err != nil || !job.PublicMedia || job.Status != "paused" {
		t.Fatalf("durable restriction missing: %+v %v", job, err)
	}
	// Both replacement edit and guarded validator-refresh (mirror) reject before
	// reaching ordinary unguarded network routes.
	edit := DownloadEdit{URL: srv.URL + "/must-not-hit", Directory: root, FileName: "media.mp4", Restart: true}
	if _, err = next.EditDownload(id, edit); !errors.Is(err, errMediaRelink) {
		t.Fatalf("unguarded relink accepted: %v", err)
	}
	edit.Restart = false
	edit.KeepPartial = true
	if _, err = next.EditDownload(id, edit); !errors.Is(err, errMediaRelink) {
		t.Fatalf("unguarded mirror accepted: %v", err)
	}
	if err = next.Close(); err != nil {
		t.Fatal(err)
	}
	// Model an invalid old/corrupt record from a previous build. Its persisted
	// PublicMedia flag is retained, and restarting must stay fail-closed.
	raw, err := os.ReadFile(state)
	if err != nil {
		t.Fatal(err)
	}
	var saved downloadState
	if err = json.Unmarshal(raw, &saved); err != nil {
		t.Fatal(err)
	}
	saved.Items[0].URL = srv.URL + "/must-not-hit"
	saved.Items[0].Status = "queued"
	saved.Items[0].ScheduledAt = ""
	changed, err := json.Marshal(saved)
	if err != nil {
		t.Fatal(err)
	}
	if err = os.WriteFile(state, changed, 0600); err != nil {
		t.Fatal(err)
	}
	restarted := New(state, root)
	if err = restarted.Init(); err != nil {
		t.Fatal(err)
	}
	defer restarted.Close()
	rejected := waitForDownloadError(t, restarted, id)
	if !rejected.PublicMedia || requests.Load() != 0 {
		t.Fatalf("restart discarded guard or attempted protected endpoint: %v, %d", rejected, requests.Load())
	}
	// Same local fixture remains usable through the explicit ordinary file path.
	standard, err := restarted.Add(AddRequest{URL: srv.URL + "/ordinary"})
	if err != nil {
		t.Fatal(err)
	}
	job := await(t, restarted, standard)
	raw, err = os.ReadFile(job.Target)
	if err != nil || !bytes.Equal(raw, []byte("ready")) || requests.Load() < 1 {
		t.Fatalf("normal direct-file workflow regressed: %s %v", raw, err)
	}
	if job.PublicMedia {
		t.Fatal("ordinary jobs were silently changed")
	}
	t.Log(fmt.Sprintf("guarded restart status %s; explicit ordinary file completed", rejected.Status))
}
