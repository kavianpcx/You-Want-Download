package downloader

import (
	"bytes"
	"context"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"testing"
	"time"
)

func TestAutomaticRoutesResumeAfterAdapterAddressChanges(t *testing.T) {
	data := bytes.Repeat([]byte("exact-byte-sequence"), 60000)
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("ETag", "\"same-content\"")
		tag := r.Header.Get("X-Test-Route")
		seenRange := r.Header.Get("Range")
		if seenRange != "bytes=0-0" {
			if tag == "old" {
				if !strings.HasPrefix(seenRange, "bytes=0-") {
					t.Errorf("wrong initial range: %q", seenRange)
				}
				w.Header().Set("Content-Range", "bytes 0-"+strconv.Itoa(len(data)-1)+"/"+strconv.Itoa(len(data)))
				w.Header().Set("Content-Length", strconv.Itoa(len(data)))
				w.WriteHeader(http.StatusPartialContent)
				_, _ = w.Write(data[:512])
				return
			}
			if !strings.HasPrefix(seenRange, "bytes=512-") {
				t.Errorf("failed to resume saved bytes: %q", seenRange)
			}
		}
		http.ServeContent(w, r, "file", time.Time{}, bytes.NewReader(data))
	}))
	defer server.Close()
	dir := t.TempDir()
	e := New(filepath.Join(dir, "state.json"), dir)
	job := &Job{ID: "moving-ip", Status: "downloading", URL: server.URL, Target: filepath.Join(dir, "file"), Directory: dir}
	settings := Settings{NetworkMode: "combine", Segments: 1}
	calls := 0
	discover := func() []NetworkLink {
		address := "192.0.2.10"
		if calls == 1 {
			address = "192.0.2.20"
		}
		return []NetworkLink{{ID: "Wi-Fi", Index: 7, Address: address}}
	}
	err := retryChangedLinks(context.Background(), settings, discover, func(links []NetworkLink) error {
		calls++
		label := "old"
		if calls == 2 {
			label = "new"
			if len(links) != 1 || links[0].Address != "192.0.2.20" {
				t.Fatalf("using stale links: %+v", links)
			}
		}
		client := &http.Client{Transport: taggedRoundTripper{base: http.DefaultTransport, tag: label}}
		return e.downloadWithRoutes(context.Background(), job, settings, []downloadRoute{{client: client, label: label}})
	})
	if err != nil || calls != 2 {
		t.Fatalf("expected one route refresh, got %d attempts, %v", calls, err)
	}
	got, err := os.ReadFile(job.Target)
	if err != nil || !bytes.Equal(got, data) {
		t.Fatalf("recovered file differs: %v", err)
	}
}

func TestRouteRefreshDoesNotOverrideExplicitAdapterFilter(t *testing.T) {
	ctx, cancel := context.WithTimeout(context.Background(), 80*time.Millisecond)
	defer cancel()
	settings := Settings{NetworkMode: "combine", Interfaces: []string{"Wi-Fi"}}
	calls := 0
	_ = retryChangedLinks(ctx, settings, func() []NetworkLink {
		if calls == 0 {
			return []NetworkLink{{ID: "Wi-Fi", Index: 7, Address: "192.0.2.10"}}
		}
		return []NetworkLink{{ID: "Ethernet", Index: 9, Address: "192.0.2.20"}}
	}, func(links []NetworkLink) error { calls++; return io.ErrUnexpectedEOF })
	if calls != 1 {
		t.Fatalf("unexpected use of unselected adapter: %d attempts", calls)
	}
}

func TestRouteRefreshDoesNotRepeatHTTPFailure(t *testing.T) {
	discovers, calls := 0, 0
	err := retryChangedLinks(context.Background(), Settings{NetworkMode: "combine", Segments: 1}, func() []NetworkLink {
		discovers++
		return []NetworkLink{{ID: "Wi-Fi", Index: 7, Address: "192.0.2.10"}}
	}, func(links []NetworkLink) error { calls++; return transferHTTPError{status: 404} })
	if discovers != 1 || calls != 1 || err == nil {
		t.Fatalf("HTTP error repeated: %d checks, %d runs, %v", discovers, calls, err)
	}
}
