package downloader

import (
	"bytes"
	"context"
	"crypto/sha256"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strconv"
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

func TestNewRangeLayoutHasIndependentPartCeiling(t *testing.T) {
	large := int64(768 << 20)
	small := int64(512 << 10)
	for _, tt := range []struct {
		size     *int64
		ranges   bool
		workers  int
		adaptive bool
		routes   int
		parts    int
	}{
		{&large, true, 16, false, 1, 16},
		{&large, true, 32, true, 1, 64},
		{&large, true, 32, true, 24, 64},
		{&large, false, 32, false, 24, 1},
		{nil, true, 32, true, 1, 1},
		{&small, true, 16, false, 2, 1},
	} {
		if got := plannedRangeParts(tt.size, tt.ranges, tt.workers, tt.adaptive, tt.routes); got != tt.parts {
			t.Errorf("workers %d, routes %d, supported %v: got %d parts, want %d", tt.workers, tt.routes, tt.ranges, got, tt.parts)
		}
	}
}

// A paced loopback origin gates concurrent data requests. No elapsed-time
// assertion or dependency on external bandwidth; file identity is SHA-256.
func TestExactByteRangesAt16And32Connections(t *testing.T) {
	const validator = `"verified-range-fixture"`
	for _, cap := range []int{16, 32} {
		t.Run(strconv.Itoa(cap), func(t *testing.T) {
			total := int64(16 << 20)
			parts := 16
			if cap == 32 {
				total = 128 << 20
				parts = MaxRangeParts
			}
			// A prime-length bank varies across all part boundaries. A
			// missing, repeated or swapped part must not match the digest.
			const blockSize int64 = 32 << 10
			bank := make([]byte, 127*blockSize)
			for i := range bank {
				bank[i] = byte(i*119 + i/227 + i/int(blockSize))
			}
			window := func(offset, limit int64) []byte {
				start := offset % int64(len(bank))
				n := min(blockSize-offset%blockSize, limit-offset)
				return bank[start : start+n]
			}
			original := sha256.New()
			for i := int64(0); i < total; i += blockSize {
				original.Write(window(i, total))
			}
			gate := make(chan struct{})
			var unlock sync.Once
			var received, blocked, peak atomic.Int32
			server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				var start, end int64
				if _, err := fmt.Sscanf(r.Header.Get("Range"), "bytes=%d-%d", &start, &end); err != nil ||
					start < 0 || end < start || end >= total {
					t.Errorf("invalid requested range: %q", r.Header.Get("Range"))
					http.Error(w, "invalid range", http.StatusBadRequest)
					return
				}
				index := int32(0)
				if start != end {
					index = received.Add(1)
					if r.Header.Get("If-Range") != validator || end-start+1 != total/int64(parts) {
						t.Errorf("unverified or incorrectly sized range: %q, validator %q",
							r.Header.Get("Range"), r.Header.Get("If-Range"))
					}
				}
				// For cap 32, eight clean completed requests allow both ramp
				// increments. Hold the remaining requests until full concurrency.
				if index != 0 && (cap == 16 || index > 8) {
					n := blocked.Add(1)
					for prev := peak.Load(); prev < n && !peak.CompareAndSwap(prev, n); prev = peak.Load() {
					}
					if n == int32(cap) {
						unlock.Do(func() { close(gate) })
					}
					select {
					case <-gate:
					case <-r.Context().Done():
						blocked.Add(-1)
						return
					}
					// Measure concurrent requests waiting for bytes, not delayed handler cleanup.
					blocked.Add(-1)
				}
				w.Header().Set("ETag", validator)
				w.Header().Set("Content-Range", fmt.Sprintf("bytes %d-%d/%d", start, end, total))
				w.Header().Set("Content-Length", strconv.FormatInt(end-start+1, 10))
				w.WriteHeader(http.StatusPartialContent)
				for start <= end {
					chunk := window(start, end+1)
					if _, err := w.Write(chunk); err != nil {
						return
					}
					start += int64(len(chunk))
				}
			}))
			defer server.Close()
			// This guards deadlocks, not throughput. At the old 12 s guard a
			// contended Windows worker reached exactly 32 concurrent requests
			// and all 64 ranges but was canceled before verification completed.
			ctx, cancel := context.WithTimeout(context.Background(), 45*time.Second)
			defer cancel()
			dir := t.TempDir()
			engine := New(filepath.Join(dir, "state.json"), dir)
			job := &Job{ID: "budget", URL: server.URL, Status: "downloading",
				Directory: dir, Target: filepath.Join(dir, "data.bin"), SHA256: fmt.Sprintf("%x", original.Sum(nil))}
			routes := []downloadRoute{{client: server.Client(), label: "first"}}
			if cap == 32 {
				// Two simulated compatible routes; this exercises balancing,
				// not actual multi-ISP routing hardware.
				routes = append(routes, downloadRoute{client: server.Client(), label: "second"})
			}
			if err := engine.downloadWithRoutes(ctx, job, Settings{Segments: cap}, routes); err != nil {
				t.Fatalf("transfer: %v (peak %d, requests %d)", err, peak.Load(), received.Load())
			}
			f, err := os.Open(job.Target)
			if err != nil {
				t.Fatal(err)
			}
			defer f.Close()
			got := sha256.New()
			n, err := io.Copy(got, f)
			if err != nil || n != total || !bytes.Equal(original.Sum(nil), got.Sum(nil)) || !job.Verified {
				t.Fatalf("published bytes do not match: %d bytes, verified %v, %v", n, job.Verified, err)
			}
			if len(job.Parts) != parts || received.Load() != int32(parts) || peak.Load() != int32(cap) {
				t.Fatalf("want %d parts and peak %d: planned %d, requested %d, peak %d", parts, cap, len(job.Parts), received.Load(), peak.Load())
			}
		})
	}
}
