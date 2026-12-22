package downloader

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strconv"
	"sync/atomic"
	"testing"
	"time"
)

func TestAdaptivePacingBacksOffAndCancels(t *testing.T) {
	pacing := newAdaptivePacer(32)
	for i := 0; i < 16; i++ {
		if err := pacing.acquire(context.Background()); err != nil {
			t.Fatal(err)
		}
	}
	pacing.release(false, true)
	if pacing.limit != 8 || pacing.active != 15 {
		t.Fatalf("failure should lower capacity without discarding in-flight transfers: %+v", pacing)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Millisecond)
	defer cancel()
	if err := pacing.acquire(ctx); err != context.DeadlineExceeded {
		t.Fatalf("blocked acquisition should be cancellable: %v", err)
	}
	for i := 0; i < 15; i++ {
		pacing.release(true, false)
	}
	if pacing.limit != 8 || pacing.active != 0 {
		t.Fatal("retried requests should not increase capacity")
	}
}

func TestLargeVerifiedDownloadUses32ConnectionBudget(t *testing.T) {
	const total = adaptiveMinPartSize * 28
	const validator = `"fixture"`
	block := bytes.Repeat([]byte{0x41, 0x2a, 0x20, 0x49}, 16*1024)
	digest := sha256.New()
	for off := int64(0); off < total; off += int64(len(block)) {
		digest.Write(block)
	}
	var active, peak, seen atomic.Int32
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var start, end int64
		if _, err := fmt.Sscanf(r.Header.Get("Range"), "bytes=%d-%d", &start, &end); err != nil || start < 0 || end < start || end >= total {
			t.Error("expected a bounded byte-range request")
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		w.Header().Set("ETag", validator)
		w.Header().Set("Content-Range", fmt.Sprintf("bytes %d-%d/%d", start, end, total))
		w.Header().Set("Content-Length", strconv.FormatInt(end-start+1, 10))
		if start != end {
			if r.Header.Get("If-Range") != validator {
				t.Error("expected strong range validator")
			}
			current := active.Add(1)
			defer active.Add(-1)
			for old := peak.Load(); current > old && !peak.CompareAndSwap(old, current); old = peak.Load() {
			}
			// A few connections complete first; the rest emulate slow
			// independent connections without an artificial elapsed-time assertion.
			if seen.Add(1) > 4 {
				time.Sleep(220 * time.Millisecond)
			}
		}
		w.WriteHeader(http.StatusPartialContent)
		for offset := start; offset <= end; {
			at := offset % int64(len(block))
			b := block[at : at+min(int64(len(block))-at, end-offset+1)]
			if _, err := w.Write(b); err != nil {
				return
			}
			offset += int64(len(b))
		}
	}))
	defer server.Close()
	e := newEngine(t, t.TempDir())
	settings := e.Snapshot().Settings
	if settings.Segments != DefaultConnections {
		t.Fatalf("fresh default is %d", settings.Segments)
	}
	testConnections(t, e, 32)
	id, err := e.Add(AddRequest{URL: server.URL + "/fixture.bin", SHA256: fmt.Sprintf("%x", digest.Sum(nil))})
	if err != nil {
		t.Fatal(err)
	}
	job := await(t, e, id)
	if !job.Verified || len(job.Parts) != 28 || peak.Load() <= 16 || peak.Load() > 28 {
		t.Fatalf("expected adaptive connection use above sixteen under the cap, verified output and 28 parts: peak %d, parts %d, verified %v", peak.Load(), len(job.Parts), job.Verified)
	}
	f, err := os.Open(job.Target)
	if err != nil {
		t.Fatal(err)
	}
	defer f.Close()
	got := sha256.New()
	if n, err := io.Copy(got, f); err != nil || n != total || !bytes.Equal(got.Sum(nil), digest.Sum(nil)) {
		t.Fatalf("published output mismatch: %d bytes, %v", n, err)
	}
}

func TestVerifiedRangesReach64ConcurrentRequests(t *testing.T)     { exerciseSocketLimit(t, 64, false) }
func TestLegacyDownloadUsesNewGlobalLimitWhenResumed(t *testing.T) { exerciseSocketLimit(t, 32, true) }

func exerciseSocketLimit(t *testing.T, limit int, legacy bool) {
	const total = adaptiveMinPartSize * 64
	const tag = `"large-file"`
	var active, peak atomic.Int32
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var first, last int64
		if _, err := fmt.Sscanf(r.Header.Get("Range"), "bytes=%d-%d", &first, &last); err != nil {
			http.Error(w, "Range required", 400)
			return
		}
		w.Header().Set("ETag", tag)
		w.Header().Set("Content-Range", fmt.Sprintf("bytes %d-%d/%d", first, last, total))
		w.Header().Set("Content-Length", strconv.FormatInt(last-first+1, 10))
		if first != last {
			if last-first+1 != adaptiveMinPartSize || r.Header.Get("If-Range") != tag {
				t.Error("unexpected part or validator")
			}
			n := active.Add(1)
			defer active.Add(-1)
			for old := peak.Load(); n > old && !peak.CompareAndSwap(old, n); old = peak.Load() {
			}
		}
		w.WriteHeader(http.StatusPartialContent)
		if first == last {
			_, _ = w.Write([]byte{0})
			return
		}
		// Ship validated headers, but keep the part open so real overlapping HTTP
		// requests can be counted without downloading 256 MiB in this pacing test.
		w.(http.Flusher).Flush()
		<-r.Context().Done()
	}))
	defer server.Close()
	dir := t.TempDir()
	var id string
	if legacy {
		id = "legacy-file"
		data, err := json.Marshal(map[string]any{
			"settings": Settings{Segments: 16, Concurrency: 3},
			"items": []map[string]any{{"id": id, "url": server.URL + "/large.bin", "status": "error", "connections": 16,
				"singleConnectionOffer": true, "directory": dir, "target": filepath.Join(dir, "large.bin"), "fileName": "large.bin"}},
		})
		if err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(filepath.Join(dir, "state.json"), data, 0600); err != nil {
			t.Fatal(err)
		}
	}
	e := newEngine(t, dir)
	testConnections(t, e, limit)
	if legacy {
		if err := e.Resume(id); err != nil {
			t.Fatal(err)
		}
		raw, err := os.ReadFile(filepath.Join(dir, "state.json"))
		if err != nil {
			t.Fatal(err)
		}
		// Traffic profiles legitimately persist their own connection limits. The
		// migration must remove only the legacy per-job override, not these
		// unrelated settings. Verify the original job still exists as well.
		var saved struct {
			Items []map[string]json.RawMessage `json:"items"`
		}
		if err := json.Unmarshal(raw, &saved); err != nil {
			t.Fatal(err)
		}
		if len(saved.Items) != 1 || string(saved.Items[0]["id"]) != `"legacy-file"` {
			t.Fatalf("legacy job missing from persisted state: %+v", saved.Items)
		}
		if _, present := saved.Items[0]["connections"]; present {
			t.Fatal("legacy per-job connection override persisted")
		}
	} else {
		var err error
		id, err = e.Add(AddRequest{URL: server.URL + "/large.bin"})
		if err != nil {
			t.Fatal(err)
		}
	}
	// Register a defer before httptest.Close waits on the active handlers.
	defer func() { _ = e.Pause(id) }()
	waitOnRestart(t, fmt.Sprintf("%d overlapping HTTP requests", limit), func() bool { return peak.Load() >= int32(limit) })
	if got := peak.Load(); got != int32(limit) {
		t.Fatalf("opened %d requests, want %d", got, limit)
	}
}
