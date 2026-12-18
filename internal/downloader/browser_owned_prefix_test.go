package downloader

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"sync/atomic"
	"testing"
	"time"
)

func TestBrowserOwnedPrefixDurableCommitAndExactContinuation(t *testing.T) {
	if !transferCacheSupported {
		t.Skip("owned transfer cache not available")
	}
	e, p, c, now := testBrowserPreparation(t)
	var requests atomic.Int64
	var unwanted atomic.Bool
	s := httptest.NewTLSServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		requests.Add(1)
		if r.URL.Path != "/file" || r.Header.Get("Range") != "bytes=2-2" || r.Header.Get("If-Match") != p.Pin.ETag {
			unwanted.Store(true)
		}
		w.Header().Set("ETag", p.Pin.ETag)
		w.Header().Set("Content-Range", "bytes 2-2/3")
		w.Header().Set("Content-Length", "1")
		w.WriteHeader(http.StatusPartialContent)
		_, _ = fmt.Fprint(w, "c")
	}))
	defer s.Close()
	p.Pin.URL = s.URL + "/file"
	c.URL = p.Pin.URL
	if err := e.prepareBrowserHandoff(now, p); err != nil {
		t.Fatal(err)
	}
	claim := browserOwnedPrefix{Size: 2, Digest: sha256.Sum256([]byte("ab"))}
	stage := func() error {
		return e.stageBrowserOwnedPrefix(context.Background(), now, p.Transaction, p.Browser, p.DownloadID, p.Pin, claim, bytes.NewReader([]byte("ab")))
	}
	if err := stage(); err != nil {
		t.Fatal(err)
	}
	if err := stage(); err != nil || len(e.jobs) != 0 || len(e.signal) != 0 || requests.Load() != 0 {
		t.Fatal("stage promoted ownership", err)
	}
	restore := func() *Engine {
		t.Helper()
		state, err := os.ReadFile(e.stateFile)
		if err != nil {
			t.Fatal(err)
		}
		var loaded downloadState
		if err := json.Unmarshal(state, &loaded); err != nil {
			t.Fatal(err)
		}
		restored := New(e.stateFile, e.downloadDir)
		restored.browserPreparations = loaded.BrowserPreparations
		restored.jobs = loaded.Items
		return restored
	}
	e = restore()
	c = approveForBrowserTest(t, e, c)
	bad := c
	bad.CannotResume = false
	if _, err := e.commitBrowserHandoff(now.Add(3*time.Second), bad); err == nil {
		t.Fatal("invalid ownership proof committed")
	}
	state := e.stateFile
	e.stateFile = e.downloadDir
	if _, err := e.commitBrowserHandoff(now.Add(3*time.Second), c); err == nil || len(e.jobs) != 0 || requests.Load() != 0 {
		t.Fatal("failed state write started work", err)
	}
	e.stateFile = state
	job := e.browserPreparations[0].prefixJob()
	path := e.partPath(job, 0)
	if err := os.WriteFile(path, []byte("XX"), 0600); err != nil {
		t.Fatal(err)
	}
	if _, err := e.commitBrowserHandoff(now.Add(3*time.Second), c); err == nil || len(e.jobs) != 0 || requests.Load() != 0 {
		t.Fatal("altered stored prefix committed", err)
	}
	if err := os.WriteFile(path, []byte("ab"), 0600); err != nil {
		t.Fatal(err)
	}
	id, err := e.commitBrowserHandoff(now.Add(3*time.Second), c)
	if err != nil {
		t.Fatal(err)
	}
	e = restore()
	again, err := e.commitBrowserHandoff(now.Add(4*time.Second), c)
	if err != nil || id != again || len(e.jobs) != 1 {
		t.Fatal("commit created duplicate native jobs", again, err)
	}
	j := e.jobs[0]
	if j.BrowserPin == nil || j.BrowserPin.Prefix.Digest != claim.Digest || j.Downloaded != 2 {
		t.Fatal("missing durable exact prefix", j)
	}
	j.Status = "downloading"
	if err := os.WriteFile(path, []byte("XY"), 0600); err != nil {
		t.Fatal(err)
	}
	if err := e.downloadOwnedBrowserPrefix(context.Background(), j, *j.BrowserPin, s.Client().Transport); err == nil || requests.Load() != 0 {
		t.Fatal("altered prefix caused network I/O", err)
	}
	if err := os.WriteFile(path, []byte("ab"), 0600); err != nil {
		t.Fatal(err)
	}
	if err := e.downloadOwnedBrowserPrefix(context.Background(), j, *j.BrowserPin, s.Client().Transport); err != nil {
		t.Fatal(err)
	}
	got, err := os.ReadFile(filepath.Join(p.Directory, p.FileName))
	if err != nil || string(got) != "abc" || requests.Load() != 1 || unwanted.Load() || !j.Verified || j.Status != "completed" || e.pendingCleanup[j.ID] == nil {
		t.Fatalf("unexpected owned completion: %q, %v, requests=%d unexpected=%t", got, err, requests.Load(), unwanted.Load())
	}
}

func TestBrowserOwnedPrefixAbortDoesNotRemoveUnknownOrBrowserRecords(t *testing.T) {
	if !transferCacheSupported {
		t.Skip("owned transfer cache not available")
	}
	e, p, _, now := testBrowserPreparation(t)
	if err := e.prepareBrowserHandoff(now, p); err != nil {
		t.Fatal(err)
	}
	claim := browserOwnedPrefix{Size: 2, Digest: sha256.Sum256([]byte("ab"))}
	stage := func() error {
		return e.stageBrowserOwnedPrefix(context.Background(), now, p.Transaction, p.Browser, p.DownloadID, p.Pin, claim, bytes.NewReader([]byte("ab")))
	}
	if err := stage(); err != nil {
		t.Fatal(err)
	}
	fakeSource := filepath.Join(p.Directory, "browser-source.bin.crdownload")
	if err := os.WriteFile(fakeSource, []byte("ab"), 0600); err != nil {
		t.Fatal(err)
	}
	bin := e.browserPreparations[0].prefixJob()
	path := e.partPath(bin, 0)
	if err := os.WriteFile(path, []byte("XY"), 0600); err != nil {
		t.Fatal(err)
	}
	if err := stage(); err == nil {
		t.Fatal("modified file was reused or overwritten")
	}
	if err := e.AbortBrowserHandoff(p.Transaction); err == nil {
		t.Fatal("unknown data reported removed")
	}
	if raw, err := os.ReadFile(path); err != nil || string(raw) != "XY" {
		t.Fatal("unknown file changed", string(raw), err)
	}
	if err := os.WriteFile(path, []byte("ab"), 0600); err != nil {
		t.Fatal(err)
	}
	if err := e.AbortBrowserHandoff(p.Transaction); err != nil {
		t.Fatal(err)
	}
	if _, err := os.Stat(path); !os.IsNotExist(err) {
		t.Fatal("owned verified part not removed", err)
	}
	if raw, err := os.ReadFile(fakeSource); err != nil || string(raw) != "ab" {
		t.Fatal("browser file changed", string(raw), err)
	}
}
