package downloader

import (
	"bytes"
	"crypto/sha256"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

func waitForDownloadError(t *testing.T, e *Engine, id string) *Job {
	t.Helper()
	for deadline := time.Now().Add(5 * time.Second); time.Now().Before(deadline); {
		j, err := e.Get(id)
		if err != nil {
			t.Fatal(err)
		}
		if j.Status == "error" {
			return j
		}
		if j.Status == "completed" {
			t.Fatal("broken stream completed")
		}
		time.Sleep(15 * time.Millisecond)
	}
	t.Fatal("download error did not surface")
	return nil
}

func TestInterruptedDownloadKeepsPartialAndResumesOnlyWithRange(t *testing.T) {
	const prefix = 73_019
	const validator = `"fixture-unchanged"`
	data := bytes.Repeat([]byte{0x02, 0x4a, 0x28, 0x19}, 256*1024)
	digest := fmt.Sprintf("%x", sha256.Sum256(data))
	for _, supportsRange := range []bool{false, true} {
		t.Run(fmt.Sprintf("range=%t", supportsRange), func(t *testing.T) {
			var bodies atomic.Int32
			var recovered atomic.Bool
			server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				w.Header().Set("ETag", validator)
				rangeHeader := r.Header.Get("Range")
				if rangeHeader == "bytes=0-0" {
					if supportsRange {
						http.ServeContent(w, r, "fixture.bin", time.Time{}, bytes.NewReader(data))
					} else {
						w.Header().Set("Content-Length", strconv.Itoa(len(data)))
						w.WriteHeader(http.StatusOK)
						_, _ = w.Write(data)
					}
					return
				}
				index := bodies.Add(1)
				if recovered.Load() {
					if !supportsRange || index != 2 || rangeHeader != fmt.Sprintf("bytes=%d-%d", prefix, len(data)-1) || r.Header.Get("If-Range") != validator {
						t.Errorf("unsafe restart after error: request %d, Range=%q, If-Range=%q", index, rangeHeader, r.Header.Get("If-Range"))
					}
					http.ServeContent(w, r, "fixture.bin", time.Time{}, bytes.NewReader(data))
					return
				}
				// Return a valid header and deliberately disconnect mid-stream.
				if supportsRange {
					w.Header().Set("Content-Range", fmt.Sprintf("bytes 0-%d/%d", len(data)-1, len(data)))
					w.Header().Set("Content-Length", strconv.Itoa(len(data)))
					w.WriteHeader(http.StatusPartialContent)
				} else {
					w.Header().Set("Content-Length", strconv.Itoa(len(data)))
					w.WriteHeader(http.StatusOK)
				}
				if index == 1 {
					_, _ = w.Write(data[:prefix])
				}
			}))
			defer server.Close()
			dir := t.TempDir()
			state := filepath.Join(dir, "downloads.json")
			engine := New(state, dir)
			if err := engine.Init(); err != nil {
				t.Fatal(err)
			}
			defer engine.Close()
			if supportsRange {
				settings := engine.Snapshot().Settings
				settings.Retries = 0 // Force the observable Failed → Resume path.
				if err := engine.UpdateSettings(settings); err != nil {
					t.Fatal(err)
				}
			}
			testConnections(t, engine, 1)
			id, err := engine.Add(AddRequest{URL: server.URL + "/fixture.bin", SHA256: digest})
			if err != nil {
				t.Fatal(err)
			}
			j := waitForDownloadError(t, engine, id)
			part := engine.partPath(j, 0)
			checkPrefix := func(j *Job) {
				t.Helper()
				got, err := os.ReadFile(part)
				if err != nil || !bytes.Equal(got, data[:prefix]) || j.Downloaded != prefix {
					t.Fatalf("saved prefix lost: file %d bytes, progress %d, error %v", len(got), j.Downloaded, err)
				}
			}
			checkPrefix(j)
			if bodies.Load() != 1 || (!supportsRange && !strings.Contains(j.Error, "downloaded bytes were kept")) {
				t.Fatalf("error handling: data requests=%d error=%q", bodies.Load(), j.Error)
			}
			if err := engine.Close(); err != nil {
				t.Fatal(err)
			}
			restored := New(state, dir)
			if err := restored.Init(); err != nil {
				t.Fatal(err)
			}
			defer restored.Close()
			recovered.Store(true)
			if err := restored.Resume(id); err != nil {
				t.Fatal(err)
			}
			if !supportsRange {
				checkPrefix(waitForDownloadError(t, restored, id))
				if bodies.Load() != 1 {
					t.Fatal("resume re-fetched a non-range body")
				}
				return
			}
			finished := await(t, restored, id)
			got, err := os.ReadFile(finished.Target)
			if err != nil || !bytes.Equal(got, data) || !finished.Verified || bodies.Load() != 2 {
				t.Fatalf("resumed file was not byte-exact: %d bytes, verified %v, requests %d, err %v", len(got), finished.Verified, bodies.Load(), err)
			}
		})
	}
}
