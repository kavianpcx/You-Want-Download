package downloader

// Opt-in benchmark. No public endpoints, user data, or publish action.
import (
	"context"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"runtime"
	"strconv"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

type novaMeasuredTransport struct {
	inner                                http.RoundTripper
	payload, requests, ranges, throttled atomic.Int64
}
type novaMeteredBody struct {
	io.ReadCloser
	total *atomic.Int64
}

func (b novaMeteredBody) Read(buf []byte) (int, error) {
	n, err := b.ReadCloser.Read(buf)
	b.total.Add(int64(n))
	return n, err
}
func (m *novaMeasuredTransport) RoundTrip(r *http.Request) (*http.Response, error) {
	m.requests.Add(1)
	if r.Header.Get("Range") != "" {
		m.ranges.Add(1)
	}
	res, err := m.inner.RoundTrip(r)
	if err == nil {
		if res.StatusCode == 429 || res.StatusCode == 503 {
			m.throttled.Add(1)
		}
		res.Body = novaMeteredBody{res.Body, &m.payload}
	}
	return res, err
}
func novaPeak(peak *atomic.Int64, n int64) {
	for prev := peak.Load(); n > prev && !peak.CompareAndSwap(prev, n); prev = peak.Load() {
	}
}

func TestNovaConnectionMatrix(t *testing.T) {
	if os.Getenv("YWD_RUN_NOVA_MATRIX") != "1" {
		t.Skip("opt-in comparative benchmark")
	}
	sizes := []int64{10_000_000, 100_000_000, 1_000_000_000}
	reps := 3
	if s := os.Getenv("YWD_NOVA_REPETITIONS"); s != "" {
		n, err := strconv.Atoi(s)
		if err != nil || n < 1 {
			t.Fatal("invalid repetitions")
		}
		reps = n
	}
	profileFilter := os.Getenv("YWD_NOVA_PROFILE")
	sizeFilter := os.Getenv("YWD_NOVA_SIZE")
	// Offset-dependent payload; a 127-block cycle avoids alignment with common segments.
	const block = 32768
	pattern := make([]byte, 127*block+block)
	for i := 0; i < 127*block; i++ {
		pattern[i] = byte(i*111 + i/113 + i/block)
	}
	copy(pattern[127*block:], pattern[:block])
	for _, total := range sizes {
		if sizeFilter != "" && strconv.FormatInt(total, 10) != sizeFilter {
			continue
		}
		hash := sha256.New()
		for i := int64(0); i < total; {
			n := min(int64(block), total-i)
			p := i % int64(127*block)
			hash.Write(pattern[p : p+n])
			i += n
		}
		expected := fmt.Sprintf("%x", hash.Sum(nil))
		for _, profile := range []string{"range", "limited-4", "non-range"} {
			if profileFilter != "" && profileFilter != profile {
				continue
			}
			for repeat := 0; repeat < reps; repeat++ {
				modes := []int{1, 2, 4, 8, 16, 32, 64}
				if os.Getenv("YWD_NOVA_AUTO") == "1" {
					modes = append(modes, 0)
				}
				for index := range modes {
					// Reverse the numeric ordering on alternate repetitions.
					if repeat%2 == 1 && index < 7 {
						index = 6 - index
					}
					configured := modes[index]
					auto := configured == 0
					if auto {
						configured = 64
					}
					mode := strconv.Itoa(configured)
					if auto {
						mode = "Auto64"
					}
					t.Run(fmt.Sprintf("%d/%s/%d/%s", total, profile, repeat+1, mode), func(t *testing.T) {
						dir := t.TempDir()
						var act, peak, serving, servingPeak, connected, writtenBytes atomic.Int64
						server := httptest.NewUnstartedServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
							w.Header().Set("ETag", `"nova-fixture-v1"`)
							start, end := int64(0), total-1
							status := http.StatusOK
							rangeHeader := r.Header.Get("Range")
							if rangeHeader != "" && profile != "non-range" {
								if _, err := fmt.Sscanf(rangeHeader, "bytes=%d-%d", &start, &end); err != nil || start < 0 || end < start || end >= total {
									w.WriteHeader(416)
									return
								}
								status = http.StatusPartialContent
							}
							if start != end && r.Method != "HEAD" {
								n := act.Add(1)
								defer act.Add(-1)
								novaPeak(&peak, n)
								if profile == "limited-4" && n > 4 {
									w.Header().Set("Retry-After", "1")
									w.Header().Set("Content-Length", "0")
									w.WriteHeader(429)
									return
								}
								n = serving.Add(1)
								defer serving.Add(-1)
								novaPeak(&servingPeak, n)
								if profile == "limited-4" {
									// Fixed, bounded server latency to make concurrency contention deterministic.
									select {
									case <-r.Context().Done():
										return
									case <-time.After(35 * time.Millisecond):
									}
								}
							}
							if status == http.StatusPartialContent {
								w.Header().Set("Content-Range", fmt.Sprintf("bytes %d-%d/%d", start, end, total))
							}
							w.Header().Set("Content-Length", strconv.FormatInt(end-start+1, 10))
							w.WriteHeader(status)
							if r.Method == "HEAD" {
								return
							}
							for start <= end {
								if r.Context().Err() != nil {
									return
								}
								p := start % int64(127*block)
								n := min(int64(block), end-start+1)
								written, err := w.Write(pattern[p : p+n])
								writtenBytes.Add(int64(written))
								if err != nil {
									return
								}
								start += int64(written)
							}
						}))
						server.Config.ConnState = func(_ net.Conn, state http.ConnState) {
							if state == http.StateNew {
								connected.Add(1)
							}
						}
						server.Start()
						defer server.Close()
						client := server.Client()
						transport := &novaMeasuredTransport{inner: client.Transport}
						client.Transport = transport
						// This is an integrity matrix, not a 30-second throughput SLA.
						// A 1 GB case can need 2 GB of logical I/O; give it time to
						// assemble under shared-runner disk contention while recording
						// actual elapsed time and still requiring hash and cleanup.
						timeout := 30 * time.Second
						if total >= 1000000000 {
							timeout = 2 * time.Minute
						}
						ctx, cancel := context.WithTimeout(context.Background(), timeout)
						defer cancel()
						eng := New(filepath.Join(dir, "state.json"), dir)
						if err := eng.Init(); err != nil {
							t.Fatal(err)
						}
						defer eng.Close()
						job := &Job{ID: "6c30daf0a80148db8c768e9b91ce31ad", URL: server.URL, Status: "downloading", Directory: dir, Target: filepath.Join(dir, "data.bin"), SHA256: expected}
						setNewTransferLayout(job)
						if err := prepareTransferCache(job); err != nil {
							t.Fatal(err)
						}
						// Enroll the job as the public scheduler does; the single-stream
						// fallback verifies ownership before replacing its layout.
						eng.mu.Lock()
						eng.jobs = []*Job{job}
						eng.mu.Unlock()
						var sampledPeak atomic.Int64
						stop, stopped := make(chan struct{}), make(chan struct{})
						go func() {
							defer close(stopped)
							tick := time.NewTicker(25 * time.Millisecond)
							defer tick.Stop()
							for {
								select {
								case <-stop:
									return
								case <-tick.C:
									sum, _, _ := novaLogicalDisk(dir)
									novaPeak(&sampledPeak, sum)
								}
							}
						}()
						beforeCPU := novaCPUProcTicks()
						run := time.Now()
						settings := Settings{Segments: configured, Retries: 2}
						if auto {
							_ = json.Unmarshal([]byte(`{"segmentsAuto":true}`), &settings)
						}
						err := eng.downloadWithRoutes(ctx, job, settings, []downloadRoute{{client: client, label: "test"}})
						elapsed := time.Since(run)
						afterCPU := novaCPUProcTicks()
						close(stop)
						<-stopped
						cleanupStart := time.Now()
						if err == nil {
							if saveErr := eng.save(); saveErr != nil {
								t.Fatal(saveErr)
							}
							for time.Since(cleanupStart) < time.Second {
								_, _, files := novaLogicalDisk(dir)
								if files == 0 {
									break
								}
								time.Sleep(10 * time.Millisecond)
							}
						}
						cleanupMs := float64(time.Since(cleanupStart).Microseconds()) / 1000
						actualHash := ""
						if f, openErr := os.Open(job.Target); openErr == nil {
							h := sha256.New()
							_, _ = io.Copy(h, f)
							_ = f.Close()
							actualHash = fmt.Sprintf("%x", h.Sum(nil))
						}
						_, residual, residualFiles := novaLogicalDisk(dir)
						useful := job.Downloaded
						if actualHash == expected {
							useful = total
						}
						var ms runtime.MemStats
						runtime.ReadMemStats(&ms)
						result := map[string]any{"profile": profile, "source_bytes": total, "configured": configured, "mode": mode, "peak_served_body_requests": servingPeak.Load(), "sampled_peak_logical_output_and_temp_bytes": sampledPeak.Load(), "repetition": repeat + 1, "peak_server_transfer_handlers": peak.Load(), "accepted_transport_connections": connected.Load(), "http_requests": transport.requests.Load(), "range_requests": transport.ranges.Load(), "throttle_responses": transport.throttled.Load(), "http_response_body_bytes_read": transport.payload.Load(), "server_response_body_bytes_written": writtenBytes.Load(), "useful_bytes": useful, "residual_part_bytes": residual, "residual_part_files": residualFiles, "elapsed_ms": float64(elapsed.Microseconds()) / 1000, "persist_and_cleanup_wait_ms": cleanupMs, "process_heap_bytes_at_end": ms.HeapAlloc, "planned_segments": len(job.Parts), "verified": actualHash == expected, "sha256": actualHash}
						if beforeCPU >= 0 && afterCPU >= beforeCPU {
							result["process_cpu_user_plus_kernel_proc_ticks"] = afterCPU - beforeCPU
						}
						if elapsed > 0 {
							result["useful_bytes_per_second"] = float64(useful) / elapsed.Seconds()
						}
						if actualHash == expected {
							result["http_body_bytes_read_minus_file_size"] = transport.payload.Load() - total
						}
						if err != nil {
							result["result_error"] = err.Error()
						}
						raw, _ := json.Marshal(result)
						fmt.Printf("NOVA_MATRIX %s\n", raw)
						if os.Getenv("YWD_NOVA_REQUIRE_VERIFIED") == "1" && (actualHash != expected || err != nil || residualFiles != 0) {
							t.Error("candidate transfer did not pass byte integrity and cleanup")
						}
					})
				}
			}
		}
	}
}

// Linux /proc uses process user + kernel ticks. This is absent elsewhere,
// and is not labeled as an operating-system CPU percentage.
func novaCPUProcTicks() int64 {
	b, err := os.ReadFile("/proc/self/stat")
	if err != nil {
		return -1
	}
	v := strings.Fields(string(b[strings.LastIndexByte(string(b), ')')+1:]))
	if len(v) < 13 {
		return -1
	}
	u, e := strconv.ParseInt(v[11], 10, 64)
	if e != nil {
		return -1
	}
	k, e := strconv.ParseInt(v[12], 10, 64)
	if e != nil {
		return -1
	}
	return u + k
}

// novaLogicalDisk observes logical sizes at the sample instant, not physical allocation.
func novaLogicalDisk(dir string) (all, temporary int64, parts int) {
	var published os.FileInfo
	if fi, err := os.Stat(filepath.Join(dir, "data.bin")); err == nil && fi.Mode().IsRegular() {
		published = fi
		all += fi.Size()
	}
	_ = filepath.WalkDir(dir, func(path string, entry os.DirEntry, walkErr error) error {
		if walkErr != nil || entry.IsDir() || entry.Type()&os.ModeSymlink != 0 {
			return nil
		}
		rel, err := filepath.Rel(dir, path)
		if err != nil || rel == "data.bin" || !(strings.HasPrefix(rel, ".ywd-") || strings.HasPrefix(rel, "data.bin.")) {
			return nil
		}
		fi, err := entry.Info()
		if err != nil || !fi.Mode().IsRegular() || (published != nil && os.SameFile(published, fi)) {
			return nil
		}
		all += fi.Size()
		temporary += fi.Size()
		parts++
		return nil
	})
	return all, temporary, parts
}
