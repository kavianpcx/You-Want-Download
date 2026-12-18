package downloader

import (
	"bytes"
	"crypto/sha256"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

func TestHeldBatchStoresOnlyMetadataInTheConfigDirectory(t *testing.T) {
	root := t.TempDir()
	profile := filepath.Join(root, "profile")
	defaultDir := filepath.Join(profile, "Downloads")
	chosen := filepath.Join(root, "chosen-downloads")
	state := filepath.Join(profile, "app", "downloads.json")
	e := New(state, defaultDir)
	if err := e.Init(); err != nil {
		t.Fatal(err)
	}
	defer e.Close()
	var requests atomic.Int32
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		requests.Add(1)
		w.Header().Set("Content-Length", "20000000000")
		w.WriteHeader(http.StatusOK)
	}))
	defer srv.Close()
	qid, err := e.CreateQueue("Held downloads", 1)
	if err != nil {
		t.Fatal(err)
	}
	for batch := range 3 {
		links := make([]string, maxBatchLinks)
		for i := range links {
			links[i] = fmt.Sprintf("%s/item-%04d.bin", srv.URL, batch*len(links)+i)
		}
		if _, err := e.SaveBatch(BatchRequest{URLs: links, Directory: chosen, QueueID: qid, ManualOnly: true}); err != nil {
			t.Fatal(err)
		}
	}
	if err := e.Close(); err != nil {
		t.Fatal(err)
	}
	e = New(state, defaultDir)
	if err := e.Init(); err != nil {
		t.Fatal(err)
	}
	defer e.Close()
	got := e.Snapshot().Items
	if len(got) != 3*maxBatchLinks {
		t.Fatalf("unexpected number of saved jobs: %d", len(got))
	}
	for _, j := range got {
		if j.Status != "held" || j.Downloaded != 0 || j.Total != nil || len(j.Parts) != 0 || filepath.Dir(j.Target) != chosen {
			t.Fatalf("holding a link prepared data rather than just metadata: %+v", j)
		}
	}
	for _, dir := range []string{defaultDir, chosen} {
		entries, err := os.ReadDir(dir)
		if err != nil || len(entries) != 0 {
			t.Fatalf("payload allocation under %s: %v, %v", dir, entries, err)
		}
	}
	info, err := os.Stat(state)
	if err != nil {
		t.Fatal(err)
	}
	t.Logf("%d held jobs, %d HTTP requests, %d bytes of JSON metadata", len(got), requests.Load(), info.Size())
	if requests.Load() != 0 || info.Size() <= 0 || info.Size() > 1024*1024 {
		t.Fatalf("expected metadata only; requests=%d state bytes=%d", requests.Load(), info.Size())
	}
}

type pauseStorageResponse struct {
	http.ResponseWriter
	ready <-chan struct{}
}

func (w pauseStorageResponse) Write(p []byte) (int, error) {
	if len(p) < 2 {
		return w.ResponseWriter.Write(p)
	}
	split := min(len(p)/2, 16*1024)
	first, err := w.ResponseWriter.Write(p[:split])
	if err != nil {
		return first, err
	}
	w.ResponseWriter.(http.Flusher).Flush()
	<-w.ready
	rest, err := w.ResponseWriter.Write(p[split:])
	return first + rest, err
}

func TestVerifiedDownloadHasOneCopyAtTheChosenDestination(t *testing.T) {
	for _, connections := range []int{1, 4} {
		t.Run(fmt.Sprint(connections), func(t *testing.T) {
			dir := t.TempDir()
			chosen := filepath.Join(dir, "chosen")
			defaultDir := filepath.Join(dir, "profile", "Downloads")
			cfg := filepath.Join(dir, "profile", "app")
			state := filepath.Join(cfg, "downloads.json")
			release := make(chan struct{})
			var once sync.Once
			resume := func() { once.Do(func() { close(release) }) }
			srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				w.Header().Set("ETag", `"storage-fixture"`)
				http.ServeContent(pauseStorageResponse{w, release}, r, "exact.bin", time.Time{}, bytes.NewReader(blob))
			}))
			defer srv.Close()
			defer resume()
			e := New(state, defaultDir)
			if err := e.Init(); err != nil {
				t.Fatal(err)
			}
			defer e.Close()
			testConnections(t, e, connections)
			id, err := e.Add(AddRequest{URL: srv.URL + "/exact.bin", Directory: chosen, SHA256: fmt.Sprintf("%x", sha256.Sum256(blob))})
			if err != nil {
				t.Fatal(err)
			}
			waitOnRestart(t, "part bytes on the chosen destination", func() bool {
				tempDir := chosen
				if transferCacheSupported {
					tempDir = filepath.Join(chosen, transferCacheName, id)
				}
				matches, err := filepath.Glob(filepath.Join(tempDir, ".ywd-"+id+"-*.part"))
				if err != nil {
					t.Fatal(err)
				}
				var sum int64
				for _, path := range matches {
					if info, err := os.Stat(path); err == nil {
						sum += info.Size()
					}
				}
				if sum >= int64(len(blob)) {
					t.Fatalf("download was preallocated rather than only writing received bytes: %d", sum)
				}
				return sum > 0
			})
			if items, err := os.ReadDir(defaultDir); err != nil || len(items) != 0 {
				t.Fatalf("partial data was stored in the profile download directory: %v, %v", items, err)
			}
			if _, err := os.Stat(filepath.Join(chosen, "exact.bin")); !os.IsNotExist(err) {
				t.Fatalf("unfinished file was visible as final: %v", err)
			}
			resume()
			j := await(t, e, id)
			waitForCompletedCleanup(t, e, id)
			if err := e.Close(); err != nil {
				t.Fatal(err)
			}
			if !j.Verified || len(j.Parts) != connections || j.Target != filepath.Join(chosen, "exact.bin") {
				t.Fatalf("unexpected result: %+v", j)
			}
			got, err := os.ReadFile(j.Target)
			if err != nil || !bytes.Equal(got, blob) {
				t.Fatalf("unexpected final payload: %v", err)
			}
			if transferCacheSupported {
				root := filepath.Join(chosen, transferCacheName)
				entries, err := os.ReadDir(root)
				if err != nil || len(entries) != 0 {
					t.Fatalf("owned cache did not drain: %v %v", entries, err)
				}
				if err := os.Remove(root); err != nil {
					t.Fatal(err)
				}
			}
			for dir, expected := range map[string][]string{chosen: {"exact.bin"}, defaultDir: {}, cfg: {"downloads.json"}} {
				entries, err := os.ReadDir(dir)
				if err != nil || len(entries) != len(expected) {
					t.Fatalf("unexpected files in %s: %v, %v", dir, entries, err)
				}
				for i, entry := range entries {
					if entry.Name() != expected[i] || !entry.Type().IsRegular() {
						t.Fatalf("unexpected file in %s: %v", dir, entry)
					}
				}
			}
		})
	}
}
