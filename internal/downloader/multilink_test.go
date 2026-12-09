package downloader

import (
	"bytes"
	"context"
	"crypto/sha256"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

func TestTenRouteDownloadAndFailure(t *testing.T) {
	payload := bytes.Repeat(blob, 6)
	tests := []struct {
		name string
		fail bool
	}{
		{"all_routes", false},
		{"one_route_drops_after_probe", true},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			var failures atomic.Int32
			server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				if tt.fail && r.Header.Get("X-Test-Route") == "adapter-0" && r.Header.Get("Range") != "bytes=0-0" {
					failures.Add(1)
					w.WriteHeader(http.StatusServiceUnavailable)
					return
				}
				w.Header().Set("ETag", `"payload"`)
				http.ServeContent(w, r, "data.bin", time.Time{}, bytes.NewReader(payload))
			}))
			defer server.Close()
			var routes []downloadRoute
			for i := range 10 {
				name := fmt.Sprintf("adapter-%d", i)
				routes = append(routes, downloadRoute{
					client: &http.Client{Transport: taggedRoundTripper{base: http.DefaultTransport, tag: name}},
					label:  name,
				})
			}
			dir := t.TempDir()
			engine := New(filepath.Join(dir, "state.json"), dir)
			job := &Job{ID: "ten", Status: "downloading", URL: server.URL, Directory: dir,
				Target: filepath.Join(dir, "data.bin"), FileName: "data.bin", Connections: 10,
				SHA256: fmt.Sprintf("%x", sha256.Sum256(payload))}
			if err := engine.downloadWithRoutes(context.Background(), job, Settings{Retries: 0}, routes); err != nil {
				t.Fatal(err)
			}
			expectedRoutes := 10
			if tt.fail {
				expectedRoutes--
				if failures.Load() == 0 {
					t.Fatal("expected route failure")
				}
			}
			if len(job.Routes) != expectedRoutes || len(job.Parts) <= job.Connections || !job.Verified {
				t.Fatalf("routes=%v parts=%d verified=%v", job.Routes, len(job.Parts), job.Verified)
			}
			var transferred int64
			for _, route := range job.Routes {
				transferred += route.Bytes
			}
			got, err := os.ReadFile(job.Target)
			if err != nil || transferred != int64(len(payload)) || !bytes.Equal(got, payload) {
				t.Fatalf("download differed from source: disk=%d tracked=%d want=%d err=%v", len(got), transferred, len(payload), err)
			}
		})
	}
}

func TestWeakValidatorUsesFullStream(t *testing.T) {
	var ranges atomic.Int32
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if header := r.Header.Get("Range"); header != "" && header != "bytes=0-0" {
			ranges.Add(1)
		}
		w.Header().Set("ETag", `W/"weak"`)
		http.ServeContent(w, r, "file.bin", time.Time{}, bytes.NewReader(blob))
	}))
	defer server.Close()
	e := newEngine(t, t.TempDir())
	id, err := e.Add(AddRequest{URL: server.URL, Connections: 16})
	if err != nil {
		t.Fatal(err)
	}
	checkFile(t, await(t, e, id))
	if ranges.Load() != 0 {
		t.Fatal("weak validator should use a single full response")
	}
}

func TestChecksumMismatchKeepsTargetUnpublished(t *testing.T) {
	server, _ := fixture(t, false)
	dir := t.TempDir()
	engine := New(filepath.Join(dir, "state.json"), dir)
	if _, err := engine.Add(AddRequest{URL: server.URL, SHA256: "not-a-digest"}); err == nil {
		t.Fatal("invalid checksum accepted")
	}
	job := &Job{ID: "mismatch", URL: server.URL, Status: "downloading", Connections: 4,
		Directory: dir, Target: filepath.Join(dir, "file.bin"), SHA256: strings.Repeat("0", 64)}
	routes := []downloadRoute{{client: server.Client(), label: "system"}}
	err := engine.downloadWithRoutes(context.Background(), job, Settings{}, routes)
	if err == nil || !strings.Contains(err.Error(), "SHA-256 mismatch") || job.Verified {
		t.Fatalf("expected checksum error, got %v", err)
	}
	if _, err := os.Stat(job.Target); !os.IsNotExist(err) {
		t.Fatalf("final file should be absent, stat error=%v", err)
	}
}

func TestSpeedLimitBudgetSharedAndCancelable(t *testing.T) {
	limiter := &transferLimiter{bytesPerSecond: 1024}
	results := make(chan error, 2)
	start := time.Now()
	for range 2 {
		go func() { results <- limiter.wait(context.Background(), 64) }()
	}
	for range 2 {
		if err := <-results; err != nil {
			t.Fatal(err)
		}
	}
	if time.Since(start) < 120*time.Millisecond {
		t.Fatal("limiter allowed the two workers to exceed their shared budget")
	}
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	if err := limiter.wait(ctx, 64); err != context.Canceled {
		t.Fatalf("expected cancellation, got %v", err)
	}
}

func TestTwentyFourAdaptersShareTwoDownloads(t *testing.T) {
	payload := bytes.Repeat([]byte("route-fixture"), 650000)
	sum := fmt.Sprintf("%x", sha256.Sum256(payload))
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("ETag", `"same-file"`)
		http.ServeContent(w, r, "payload.bin", time.Time{}, bytes.NewReader(payload))
	}))
	defer server.Close()
	dir := t.TempDir()
	e := New(filepath.Join(dir, "state.json"), dir)
	settings := Settings{NetworkMode: "combine", DownloadDirectory: dir, Concurrency: 2, Segments: 12}
	var routes []downloadRoute
	for i := range 24 {
		name := fmt.Sprintf("adapter-%02d", i)
		settings.Interfaces = append(settings.Interfaces, name)
		routes = append(routes, downloadRoute{label: name, client: &http.Client{Transport: taggedRoundTripper{base: http.DefaultTransport, tag: name}}})
	}
	if err := e.UpdateSettings(settings); err != nil {
		t.Fatal(err)
	}
	for i := len(settings.Interfaces); i < 32; i++ {
		settings.Interfaces = append(settings.Interfaces, fmt.Sprintf("adapter-%02d", i))
	}
	if err := e.UpdateSettings(settings); err != nil {
		t.Fatalf("32 selected adapters: %v", err)
	}
	settings.Interfaces = append(settings.Interfaces, "33rd adapter")
	if err := e.UpdateSettings(settings); err == nil {
		t.Fatal("expected adapter cap to reject 33 selected adapters")
	}
	contributed := make(map[string]bool)
	for i := range 2 {
		name := fmt.Sprintf("file%d", i)
		job := &Job{ID: name, Status: "downloading", URL: server.URL, Directory: dir, Target: filepath.Join(dir, name),
			Connections: 12, SHA256: sum}
		if err := e.downloadWithRoutes(context.Background(), job, settings, routes); err != nil {
			t.Fatal(err)
		}
		if !job.Verified || len(job.Routes) != 12 {
			t.Fatalf("file %d: verified=%t, contributing routes=%v", i, job.Verified, job.Routes)
		}
		for _, route := range job.Routes {
			if route.Bytes <= 0 || contributed[route.Label] {
				t.Fatalf("file %d: expected new route with payload bytes, got %+v", i, route)
			}
			contributed[route.Label] = true
		}
	}
	if len(contributed) != 24 {
		t.Fatalf("expected 24 contributing routes, got %d", len(contributed))
	}
}
