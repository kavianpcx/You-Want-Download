package downloader

import (
	"bytes"
	"crypto/sha256"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

const restartPrefix = 64 * 1024

type restartFetch struct{ Range, IfRange string }

func restartFixture(t *testing.T) (*httptest.Server, []byte, *atomic.Int32, chan restartFetch) {
	t.Helper()
	payload := bytes.Repeat([]byte("resume integrity: persisted bytes and non-repeating tail\n"), 16*1024)
	phase := &atomic.Int32{}
	seen := make(chan restartFetch, 16)
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		mode := phase.Load()
		etag := `"original"`
		if mode == 2 {
			etag = `"updated!"`
		}
		if mode != 3 {
			w.Header().Set("ETag", etag)
		}
		raw := r.Header.Get("Range")
		if mode == 4 || raw == "" {
			if raw != "bytes=0-0" {
				seen <- restartFetch{raw, r.Header.Get("If-Range")}
			}
			w.Header().Set("Content-Length", fmt.Sprint(len(payload)))
			_, _ = w.Write(payload)
			return
		}
		var lo, hi int
		if _, err := fmt.Sscanf(raw, "bytes=%d-%d", &lo, &hi); err != nil || lo < 0 || hi < lo || hi >= len(payload) {
			http.Error(w, "bad fixture Range", http.StatusRequestedRangeNotSatisfiable)
			return
		}
		w.Header().Set("Content-Range", fmt.Sprintf("bytes %d-%d/%d", lo, hi, len(payload)))
		w.Header().Set("Content-Length", fmt.Sprint(hi-lo+1))
		w.WriteHeader(http.StatusPartialContent)
		if raw == "bytes=0-0" {
			_, _ = w.Write(payload[:1])
			return
		}
		seen <- restartFetch{raw, r.Header.Get("If-Range")}
		if mode == 0 {
			_, _ = w.Write(payload[lo : lo+restartPrefix])
			w.(http.Flusher).Flush()
			<-r.Context().Done()
			return
		}
		_, _ = w.Write(payload[lo : hi+1])
	}))
	t.Cleanup(server.Close)
	return server, payload, phase, seen
}

func waitOnRestart(t *testing.T, what string, fn func() bool) {
	t.Helper()
	for deadline := time.Now().Add(8 * time.Second); time.Now().Before(deadline); {
		if fn() {
			return
		}
		time.Sleep(10 * time.Millisecond)
	}
	t.Fatalf("timed out waiting for %s", what)
}

func verifyRestartRequest(t *testing.T, seen chan restartFetch, start, end int) {
	t.Helper()
	select {
	case got := <-seen:
		want := restartFetch{fmt.Sprintf("bytes=%d-%d", start, end), `"original"`}
		if got != want {
			t.Fatalf("transfer after restart = %+v, want %+v", got, want)
		}
	case <-time.After(5 * time.Second):
		t.Fatal("no resumed range")
	}
}

func startResumable(t *testing.T, dir, url string, sum [32]byte) (*Engine, string) {
	t.Helper()
	e := New(filepath.Join(dir, "state.json"), dir)
	if err := e.Init(); err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = e.Close() })
	testConnections(t, e, 1)
	id, err := e.Add(AddRequest{URL: url, SHA256: fmt.Sprintf("%x", sum)})
	if err != nil {
		t.Fatal(err)
	}
	return e, id
}

func reopenDownloads(t *testing.T, dir string) *Engine {
	t.Helper()
	e := New(filepath.Join(dir, "state.json"), dir)
	if err := e.Init(); err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = e.Close() })
	return e
}

func checkRestartedPayload(t *testing.T, e *Engine, id string, payload []byte) {
	t.Helper()
	j := await(t, e, id)
	got, err := os.ReadFile(j.Target)
	if err != nil || !bytes.Equal(got, payload) || !j.Verified {
		t.Fatalf("resumed payload differs or was not verified: bytes=%d job=%+v err=%v", len(got), j, err)
	}
}

func TestRestartRetainsPausedAndActiveIntent(t *testing.T) {
	for _, pause := range []bool{false, true} {
		t.Run(fmt.Sprint("paused=", pause), func(t *testing.T) {
			server, payload, phase, seen := restartFixture(t)
			dir := t.TempDir()
			e, id := startResumable(t, dir, server.URL+"/video.bin", sha256.Sum256(payload))
			verifyRestartRequest(t, seen, 0, len(payload)-1)
			waitOnRestart(t, "saved byte prefix", func() bool {
				j, _ := e.Get(id)
				return j.Downloaded == restartPrefix
			})
			if pause {
				if err := e.Pause(id); err != nil {
					t.Fatal(err)
				}
			}
			if err := e.Close(); err != nil {
				t.Fatal(err)
			}
			phase.Store(1)
			e = reopenDownloads(t, dir)
			if pause {
				j, _ := e.Get(id)
				if j.Status != "paused" || j.Downloaded != restartPrefix || j.Speed != 0 {
					t.Fatalf("paused download wasn't retained: %+v", j)
				}
				select {
				case got := <-seen:
					t.Fatalf("paused download requested bytes: %+v", got)
				case <-time.After(300 * time.Millisecond):
				}
				if err := e.Resume(id); err != nil {
					t.Fatal(err)
				}
			}
			verifyRestartRequest(t, seen, restartPrefix, len(payload)-1)
			checkRestartedPayload(t, e, id, payload)
		})
	}
}

func TestRestartAfterProcessKill(t *testing.T) {
	if os.Getenv("YWD_TEST_RESTART_CHILD") == "1" {
		dir, url := os.Getenv("YWD_TEST_RESTART_DIR"), os.Getenv("YWD_TEST_RESTART_URL")
		e := New(filepath.Join(dir, "state.json"), dir)
		if err := e.Init(); err != nil {
			t.Fatal(err)
		}
		testConnections(t, e, 1)
		if _, err := e.Add(AddRequest{URL: url, SHA256: os.Getenv("YWD_TEST_RESTART_HASH")}); err != nil {
			t.Fatal(err)
		}
		// The parent terminates this process without Engine.Close().
		time.Sleep(30 * time.Second)
		return
	}
	server, payload, phase, seen := restartFixture(t)
	dir := t.TempDir()
	child := exec.Command(os.Args[0], "-test.run=^TestRestartAfterProcessKill$")
	child.Env = append(os.Environ(), "YWD_TEST_RESTART_CHILD=1", "YWD_TEST_RESTART_DIR="+dir,
		"YWD_TEST_RESTART_URL="+server.URL+"/video.bin",
		fmt.Sprintf("YWD_TEST_RESTART_HASH=%x", sha256.Sum256(payload)))
	var output bytes.Buffer
	child.Stdout, child.Stderr = &output, &output
	if err := child.Start(); err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() {
		if child.ProcessState == nil {
			_ = child.Process.Kill()
			_ = child.Wait()
			if output.Len() > 0 {
				t.Log(output.String())
			}
		}
	})
	verifyRestartRequest(t, seen, 0, len(payload)-1)
	waitOnRestart(t, "part bytes in killed process", func() bool {
		pattern := filepath.Join(dir, ".ywd-*.part")
		if transferCacheSupported {
			pattern = filepath.Join(dir, transferCacheName, "*", ".ywd-*.part")
		}
		names, _ := filepath.Glob(pattern)
		if len(names) != 1 {
			return false
		}
		info, err := os.Stat(names[0])
		return err == nil && info.Size() == restartPrefix
	})
	if err := child.Process.Kill(); err != nil {
		t.Fatal(err)
	}
	if err := child.Wait(); err == nil {
		t.Fatal("test process exited successfully instead of being killed")
	}
	phase.Store(1)
	e := reopenDownloads(t, dir)
	items := e.Snapshot().Items
	if len(items) != 1 {
		t.Fatalf("lost persisted download: %+v", items)
	}
	verifyRestartRequest(t, seen, restartPrefix, len(payload)-1)
	checkRestartedPayload(t, e, items[0].ID, payload)
}

func TestRestartRejectsUnsafeServerChangesAndKeepsPartial(t *testing.T) {
	for mode, label := range map[int32]string{2: "changed-validator", 3: "missing-validator", 4: "ignored-ranges"} {
		t.Run(label, func(t *testing.T) {
			server, payload, phase, seen := restartFixture(t)
			dir := t.TempDir()
			e, id := startResumable(t, dir, server.URL+"/video.bin", sha256.Sum256(payload))
			verifyRestartRequest(t, seen, 0, len(payload)-1)
			waitOnRestart(t, "saved byte prefix", func() bool { j, _ := e.Get(id); return j.Downloaded == restartPrefix })
			if err := e.Close(); err != nil {
				t.Fatal(err)
			}
			phase.Store(mode)
			e = reopenDownloads(t, dir)
			waitOnRestart(t, "integrity refusal", func() bool { j, _ := e.Get(id); return j.Status == "error" })
			j, _ := e.Get(id)
			if j.Downloaded != restartPrefix || !strings.Contains(j.Error, "downloaded bytes were kept") || !strings.Contains(j.Error, "start over") {
				t.Fatalf("expected actionable error with original progress: %+v", j)
			}
			if _, err := os.Stat(j.Target); !os.IsNotExist(err) {
				t.Fatalf("unsafe final output was published: %v", err)
			}
			got, err := os.ReadFile(e.partPath(j, 0))
			if err != nil || !bytes.Equal(got, payload[:restartPrefix]) {
				t.Fatalf("partial data was lost or modified: len=%d err=%v", len(got), err)
			}
			select {
			case got := <-seen:
				t.Fatalf("started transferring an unverified representation: %+v", got)
			default:
			}
			// A temporary server outage must not destroy the possibility of later resume.
			phase.Store(1)
			if err := e.Resume(id); err != nil {
				t.Fatal(err)
			}
			verifyRestartRequest(t, seen, restartPrefix, len(payload)-1)
			checkRestartedPayload(t, e, id, payload)
		})
	}
}
