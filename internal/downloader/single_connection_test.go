package downloader

import (
	"bytes"
	"crypto/sha256"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"strconv"
	"sync/atomic"
	"testing"
)

func TestPlayRetriesExistingBrokenSingleStreamWithoutNewURL(t *testing.T) {
	data := bytes.Repeat([]byte{0xac, 0x93, 0x01, 0x7d}, 300000)
	var plain, ranged atomic.Int32
	const query = "token=local%2Fsigned"
	finish := make(chan struct{})
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.RawQuery != query || r.URL.Path != "/file.bin" {
			t.Errorf("original URL was not reused")
			w.WriteHeader(404)
			return
		}
		if r.Header.Get("Range") != "" {
			ranged.Add(1)
			w.WriteHeader(416)
			return
		}
		n := plain.Add(1)
		if n > 2 {
			w.WriteHeader(410)
			return
		}
		w.Header().Set("Content-Length", strconv.Itoa(len(data)))
		w.Header().Set("ETag", `"same"`)
		w.Header().Set("Content-Type", "application/octet-stream")
		w.WriteHeader(200)
		if n == 1 {
			_, _ = w.Write(data[:44000])
			return
		}
		w.(http.Flusher).Flush()
		select {
		case <-finish:
		case <-r.Context().Done():
			return
		}
		_, _ = w.Write(data)
	}))
	defer server.Close()
	defer close(finish)
	e := newEngine(t, t.TempDir())
	testConnections(t, e, 32)
	id, err := e.Add(AddRequest{URL: server.URL + "/file.bin?" + query, SHA256: fmt.Sprintf("%x", sha256.Sum256(data))})
	if err != nil {
		t.Fatal(err)
	}
	j := waitForDownloadError(t, e, id)
	if j.Downloaded != 44000 || !j.SingleConnection {
		t.Fatalf("first fallback did not save its prefix: %+v", j)
	}
	if err = e.Resume(id); err != nil {
		t.Fatal(err)
	}
	backup := backupPlainPath(j)
	waitOnRestart(t, "saved fallback prefix", func() bool { fi, err := os.Stat(backup); return err == nil && fi.Size() == 44000 })
	if got, err := os.ReadFile(backup); err != nil || !bytes.Equal(got, data[:44000]) {
		t.Fatalf("saved prefix is not byte-exact: %v", err)
	}
	finish <- struct{}{}
	j = await(t, e, id)
	got, err := os.ReadFile(j.Target)
	if err != nil || !bytes.Equal(data, got) || !j.Verified || plain.Load() != 2 || ranged.Load() != 2 || e.Snapshot().Settings.Segments != 32 {
		t.Fatalf("retry was not byte-exact or changed settings: %+v, ranged=%d, plain=%d, err=%v", j, ranged.Load(), plain.Load(), err)
	}
	waitOnRestart(t, "saved fallback cleanup", func() bool { _, err := os.Stat(backup); return os.IsNotExist(err) })
}

func TestMalformedRangesUseVerifiedFullResponse(t *testing.T) {
	data := bytes.Repeat([]byte{0, 1, 2, 3}, 400000)
	var plain atomic.Int32
	s := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("Range") != "" {
			w.Header().Set("Content-Range", "bytes 3-4/5")
			w.WriteHeader(206)
			_, _ = w.Write([]byte{3, 4})
			return
		}
		if plain.Add(1) > 1 {
			w.WriteHeader(410)
			return
		}
		w.Header().Set("Content-Length", strconv.Itoa(len(data)))
		w.Header().Set("Content-Type", "application/octet-stream")
		_, _ = w.Write(data)
	}))
	defer s.Close()
	e := newEngine(t, t.TempDir())
	id, err := e.Add(AddRequest{URL: s.URL + "/limited.bin"})
	if err != nil {
		t.Fatal(err)
	}
	j := await(t, e, id)
	got, err := os.ReadFile(j.Target)
	if err != nil || !bytes.Equal(got, data) || plain.Load() != 1 || !j.SingleConnection {
		t.Fatalf("expected exactly one byte-exact full GET: %d bytes, %d GETs, %v", len(got), plain.Load(), err)
	}
}

func TestOneUseFullResponseToRangeProbeIsNotDiscarded(t *testing.T) {
	data := bytes.Repeat([]byte{0x19, 0x10, 0x96}, 600000)
	var uses atomic.Int32
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.RawQuery != "sig=single%2Fuse" {
			t.Errorf("changed signed query: %q", r.URL.RawQuery)
			w.WriteHeader(400)
			return
		}
		if uses.Add(1) != 1 {
			w.WriteHeader(410)
			return
		}
		if r.Header.Get("Range") != "bytes=0-0" {
			t.Errorf("unexpected first request %q", r.Header.Get("Range"))
		}
		w.Header().Set("Content-Length", strconv.Itoa(len(data)))
		w.Header().Set("Content-Type", "application/octet-stream")
		_, _ = w.Write(data) // Ignores Range; this response contains the whole file.
	}))
	defer server.Close()
	e := newEngine(t, t.TempDir())
	id, err := e.Add(AddRequest{URL: server.URL + "/file.bin?sig=single%2Fuse", SHA256: fmt.Sprintf("%x", sha256.Sum256(data))})
	if err != nil {
		t.Fatal(err)
	}
	j := await(t, e, id)
	got, err := os.ReadFile(j.Target)
	if err != nil || !bytes.Equal(got, data) || uses.Load() != 1 || !j.Verified {
		t.Fatalf("download=%d, attempts=%d, verified=%t, err=%v", len(got), uses.Load(), j.Verified, err)
	}
}

func TestExplicitPlainRetrySkipsRangeProbe(t *testing.T) {
	var request, rangeBefore, rangeAfter atomic.Int32
	s := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("Range") != "" {
			if request.Load() == 0 {
				rangeBefore.Add(1)
				w.WriteHeader(503)
				return
			}
			rangeAfter.Add(1)
			w.WriteHeader(410)
			return
		}
		w.Header().Set("Content-Type", "application/octet-stream")
		_, _ = w.Write([]byte("exact plain download"))
	}))
	defer s.Close()
	e := newEngine(t, t.TempDir())
	id, err := e.Add(AddRequest{URL: s.URL + "/limited.bin"})
	if err != nil {
		t.Fatal(err)
	}
	waitForDownloadError(t, e, id)
	request.Store(1)
	if err := e.ResumePlain(id); err != nil {
		t.Fatal(err)
	}
	j := await(t, e, id)
	if got, err := os.ReadFile(j.Target); err != nil || string(got) != "exact plain download" || rangeBefore.Load() != 1 || rangeAfter.Load() != 0 {
		t.Fatalf("forced plain retry unexpectedly invoked Range: %s %v %d %d", got, err, rangeBefore.Load(), rangeAfter.Load())
	}
}
