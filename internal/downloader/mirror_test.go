package downloader

import (
	"bytes"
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

func TestVerifiedMirrorContinuesFromAnotherHTTPServer(t *testing.T) {
	const prefix = 48 * 1024
	const originalTag = `"origin-Etag-1"`
	const mirrorTag = `"mirror-Etag-2"`
	data := bytes.Repeat([]byte("original mirror fixture data"), 6500)
	var expired, continued, redirected, allowOriginal, originalContinued atomic.Bool
	var originalRejected atomic.Int32
	blocked := make(chan struct{}, 1)
	rangeData := func(w http.ResponseWriter, r *http.Request, tag string, origin bool) {
		var start, end int
		if _, err := fmt.Sscanf(r.Header.Get("Range"), "bytes=%d-%d", &start, &end); err != nil || start < 0 || end < start || end >= len(data) {
			t.Error("wrong request range")
			w.WriteHeader(400)
			return
		}
		if !origin {
			if start == prefix {
				if r.Header.Get("If-Range") != mirrorTag {
					t.Error("did not send mirror-specific validator")
				}
				continued.Store(true)
			} else if start != prefix-16*1024 || end != prefix-1 || r.Header.Get("If-Range") != "" {
				t.Error("unexpected verification request or cross-origin validator")
			}
		} else if expired.Load() && !allowOriginal.Load() {
			originalRejected.Add(1)
			w.WriteHeader(http.StatusForbidden)
			return
		}
		if origin && start == prefix {
			if r.Header.Get("If-Range") != originalTag {
				t.Error("did not use the original validator for fallback")
			}
			originalContinued.Store(true)
		}
		if !origin && r.URL.Query().Get("mode") == "blocking" && start == prefix {
			select {
			case blocked <- struct{}{}:
			default:
			}
			<-r.Context().Done()
			return
		}
		body := data[start : end+1]
		mode := r.URL.Query().Get("mode")
		if mode == "wrong-content" && start == prefix {
			body = bytes.Repeat([]byte("x"), len(body))
		}
		if mode == "wrong-overlap" && start == prefix-16*1024 {
			body = bytes.Repeat([]byte("x"), len(body))
		}
		if mode == "no-range" {
			w.Write(body)
			return
		}
		w.Header().Set("ETag", tag)
		w.Header().Set("Content-Range", fmt.Sprintf("bytes %d-%d/%d", start, end, len(data)))
		w.Header().Set("Content-Length", fmt.Sprint(len(body)))
		w.WriteHeader(http.StatusPartialContent)
		if origin && end > 0 && !allowOriginal.Load() {
			expired.Store(true)
			w.Write(body[:prefix])
			return
		}
		w.Write(body)
	}
	original := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { rangeData(w, r, originalTag, true) }))
	defer original.Close()
	mirror := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path == "/expired" {
			w.WriteHeader(http.StatusForbidden)
			return
		}
		if r.URL.Path == "/redirect" {
			http.Redirect(w, r, "/other", http.StatusFound)
			return
		}
		if r.URL.Path == "/other" {
			redirected.Store(true)
		}
		rangeData(w, r, mirrorTag, false)
	}))
	defer mirror.Close()
	dir := t.TempDir()
	e := newEngine(t, dir)
	originalURL := original.URL + "/source"
	sum := fmt.Sprintf("%x", sha256.Sum256(data))
	testConnections(t, e, 1)
	id, err := e.Add(AddRequest{URL: originalURL, FileName: "file.zip", SHA256: sum})
	if err != nil {
		t.Fatal(err)
	}
	awaitError := func(engine *Engine) *Job {
		t.Helper()
		for until := time.Now().Add(10 * time.Second); time.Now().Before(until); {
			j, _ := engine.Get(id)
			if j.Status == "error" {
				return j
			}
			time.Sleep(10 * time.Millisecond)
		}
		j, _ := engine.Get(id)
		t.Fatalf("did not reach error status: %+v", j)
		return nil
	}
	j := awaitError(e)
	if j.Downloaded != prefix || j.Validator != originalTag {
		t.Fatalf("expected partial file: %+v", j)
	}
	partPath := e.partPath(j, 0)
	preserved := func(engine *Engine) {
		t.Helper()
		old, _ := engine.Get(id)
		part, err := os.ReadFile(partPath)
		if err != nil || !bytes.Equal(part, data[:prefix]) || old.URL != originalURL || old.Downloaded != prefix || old.Validator != originalTag {
			t.Fatalf("original parts and identity not preserved: %+v, %v", old, err)
		}
		if _, err := os.Stat(old.Target); !os.IsNotExist(err) {
			t.Fatal("unverified file published")
		}
	}
	arg := DownloadEdit{URL: mirror.URL + "/moved", FileName: j.FileName, Directory: dir, KeepPartial: true}
	// Prove the trusted digest is an input gate, not inferred from some mirror.
	e.mu.Lock()
	live, _ := e.findLocked(id)
	live.SHA256 = ""
	e.mu.Unlock()
	if _, err = e.EditDownload(id, arg); err == nil {
		t.Fatal("accepted mirror without original digest")
	}
	e.mu.Lock()
	live.SHA256 = sum
	e.mu.Unlock()
	for _, suffix := range []string{"/moved?mode=no-range", "/moved?mode=wrong-overlap", "/redirect"} {
		arg.URL = mirror.URL + suffix
		if _, err = e.EditDownload(id, arg); err == nil {
			t.Fatalf("accepted unsafe mirror %s", suffix)
		}
		preserved(e)
	}
	arg.URL = mirror.URL + "/expired?token=redacted-secret-fixture"
	if _, err = e.EditDownload(id, arg); err == nil || !strings.Contains(err.Error(), "HTTP 403") || strings.Contains(err.Error(), "redacted-secret-fixture") {
		t.Fatalf("expected a safe, specific refusal, got %v", err)
	}
	preserved(e)
	if redirected.Load() {
		t.Fatal("followed mirror redirect")
	}
	arg.URL = mirror.URL + "/moved?mode=wrong-content"
	if got, err := e.EditDownload(id, arg); err != nil || got != id {
		t.Fatal("stage mirror", got, err)
	}
	staged, _ := e.Get(id)
	if staged.MirrorURL != arg.URL || staged.MirrorValidator != mirrorTag || staged.Status != "paused" || continued.Load() {
		t.Fatal("mirror was not staged without transfer", staged)
	}
	rejectedBefore := originalRejected.Load()
	if err = e.Resume(id); err != nil {
		t.Fatal(err)
	}
	bad := awaitError(e)
	if !strings.Contains(bad.Error, "does not match the trusted SHA-256") ||
		!strings.Contains(bad.Error, "the original link could not resume") || !continued.Load() ||
		bad.MirrorURL != "" || originalRejected.Load() <= rejectedBefore {
		t.Fatal("expected final checksum refusal", bad)
	}
	preserved(e)
	arg.URL = mirror.URL + "/moved?mode=blocking"
	if got, err := e.EditDownload(id, arg); err != nil || got != id {
		t.Fatal("stage blocking mirror", got, err)
	}
	if err = e.Resume(id); err != nil {
		t.Fatal(err)
	}
	select {
	case <-blocked:
	case <-time.After(5 * time.Second):
		t.Fatal("alternate server was not reached")
	}
	if err = e.Pause(id); err != nil {
		t.Fatal(err)
	}
	for until := time.Now().Add(5 * time.Second); ; {
		e.mu.Lock()
		active := e.active[id] != nil
		e.mu.Unlock()
		if !active {
			break
		}
		if time.Now().After(until) {
			t.Fatal("cancelled mirror still active")
		}
		time.Sleep(10 * time.Millisecond)
	}
	preserved(e)
	if temps, err := filepath.Glob(filepath.Join(dir, ".ywd-"+id+"-mirror-*.tmp")); err != nil || len(temps) != 0 {
		t.Fatalf("cancelled mirror leaked candidate output: %v, %v", temps, err)
	}
	// Discard the alternate choice without deleting bytes or contacting the old server.
	arg.URL = originalURL
	if got, err := e.EditDownload(id, arg); err != nil || got != id {
		t.Fatal("restore original", got, err)
	}
	cleared, _ := e.Get(id)
	if cleared.MirrorURL != "" || cleared.MirrorValidator != "" || cleared.DirectRefresh {
		t.Fatal("mirror was not cleared", cleared)
	}
	preserved(e)
	arg.URL = mirror.URL + "/moved"
	if got, err := e.EditDownload(id, arg); err != nil || got != id {
		t.Fatal("stage valid mirror again", got, err)
	}
	if err = e.Close(); err != nil {
		t.Fatal(err)
	}
	reopened := New(filepath.Join(dir, "state.json"), dir)
	if err = reopened.Init(); err != nil {
		t.Fatal(err)
	}
	defer reopened.Close()
	continued.Store(false)
	if err = reopened.Resume(id); err != nil {
		t.Fatal(err)
	}
	complete := await(t, reopened, id)
	got, err := os.ReadFile(complete.Target)
	if err != nil || !bytes.Equal(got, data) || !continued.Load() || !complete.Verified || complete.URL != arg.URL || complete.MirrorURL != "" {
		t.Fatal("cross-origin resume failed", complete, err)
	}
	// If the old server has become available, a failed full-file verification
	// at the mirror resumes from the original part without a second click.
	expired.Store(false)
	originalURL = original.URL + "/fallback"
	testConnections(t, reopened, 1)
	id, err = reopened.Add(AddRequest{URL: originalURL, FileName: "fallback.zip", SHA256: sum})
	if err != nil {
		t.Fatal(err)
	}
	j = awaitError(reopened)
	partial := reopened.partPath(j, 0)
	if err = reopened.ResumeOriginalLink(id, original.URL+"/not-this-file", ""); err == nil {
		t.Fatal("resumed against a stale claim")
	}
	allowOriginal.Store(true)
	if err = reopened.ResumeOriginalLink(id, originalURL, ""); err != nil {
		t.Fatal(err)
	}
	fallback := await(t, reopened, id)
	got, err = os.ReadFile(fallback.Target)
	if err != nil || !bytes.Equal(got, data) || !originalContinued.Load() || !fallback.Verified || fallback.URL != originalURL {
		t.Fatal("original fallback did not resume at the saved offset", fallback, err)
	}
	waitForCompletedCleanup(t, reopened, id)
	if _, err := os.Stat(partial); !os.IsNotExist(err) {
		t.Fatal("old part was not removed after verification")
	}

	expired.Store(false)
	allowOriginal.Store(false)
	originalContinued.Store(false)
	originalURL = original.URL + "/fallback-from-corruption"
	testConnections(t, reopened, 1)
	id, err = reopened.Add(AddRequest{URL: originalURL, FileName: "corrupt-mirror.zip", SHA256: sum})
	if err != nil {
		t.Fatal(err)
	}
	j = awaitError(reopened)
	arg = DownloadEdit{URL: mirror.URL + "/moved?mode=wrong-content", FileName: j.FileName, Directory: dir, KeepPartial: true}
	if _, err = reopened.EditDownload(id, arg); err != nil {
		t.Fatal(err)
	}
	allowOriginal.Store(true)
	if err = reopened.Resume(id); err != nil {
		t.Fatal(err)
	}
	fallback = await(t, reopened, id)
	got, err = os.ReadFile(fallback.Target)
	if err != nil || !bytes.Equal(got, data) || !originalContinued.Load() || !fallback.Verified || fallback.URL != originalURL {
		t.Fatal("automatic fallback after mirror checksum mismatch failed", fallback, err)
	}

}

func TestMirrorCleanupLeavesOriginalAndRecentFiles(t *testing.T) {
	dir := t.TempDir()
	id := newID()
	original := filepath.Join(dir, ".ywd-"+id+"-0.part")
	stale := filepath.Join(dir, ".ywd-"+id+"-mirror-123.tmp")
	recent := filepath.Join(dir, ".ywd-"+id+"-mirror-456.tmp")
	unknown := filepath.Join(dir, ".ywd-"+newID()+"-mirror-123.tmp")
	malformed := filepath.Join(dir, ".ywd-"+id+"-mirror-a.tmp")
	for _, file := range []string{original, stale, recent, unknown, malformed} {
		if err := os.WriteFile(file, []byte("fixture"), 0600); err != nil {
			t.Fatal(err)
		}
		if file != recent {
			old := time.Now().Add(-48 * time.Hour)
			if err := os.Chtimes(file, old, old); err != nil {
				t.Fatal(err)
			}
		}
	}
	cleanStaleMirrorCandidates([]*Job{{ID: id, Directory: dir, MirrorURL: "http://example.test/mirror"}})
	if _, err := os.Stat(stale); !os.IsNotExist(err) {
		t.Fatalf("stale candidate was not removed: %v", err)
	}
	for _, file := range []string{original, recent, unknown, malformed} {
		if _, err := os.Stat(file); err != nil {
			t.Fatal(err)
		}
	}
}
