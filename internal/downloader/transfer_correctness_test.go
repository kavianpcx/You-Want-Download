package downloader

import (
	"bytes"
	"crypto/sha256"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

func TestRangeBackoffWaitsForServerAndKeepsUsefulCoverage(t *testing.T) {
	data := bytes.Repeat([]byte{0xd3, 0x4a, 0x07, 0xa2}, 1024*1024)
	var requests, body atomic.Int64
	var retriedAt time.Time
	var mu sync.Mutex
	s := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var start, end int
		if _, err := fmt.Sscanf(r.Header.Get("Range"), "bytes=%d-%d", &start, &end); err != nil {
			t.Errorf("unexpected plain transfer")
			w.WriteHeader(500)
			return
		}
		w.Header().Set("ETag", `"rate-test"`)
		if start != end {
			n := requests.Add(1)
			mu.Lock()
			if n == 1 {
				retriedAt = time.Now().Add(time.Second)
			} else if time.Now().Before(retriedAt) {
				t.Error("request restarted before Retry-After elapsed")
			}
			mu.Unlock()
			if n == 1 {
				w.Header().Set("Retry-After", "1")
				w.WriteHeader(429)
				return
			}
		}
		w.Header().Set("Content-Range", fmt.Sprintf("bytes %d-%d/%d", start, end, len(data)))
		w.Header().Set("Content-Length", strconv.Itoa(end-start+1))
		w.WriteHeader(206)
		n, _ := w.Write(data[start : end+1])
		body.Add(int64(n))
	}))
	defer s.Close()
	e := newEngine(t, t.TempDir())
	testConnections(t, e, 1)
	id, err := e.Add(AddRequest{URL: s.URL + "/test.bin", SHA256: fmt.Sprintf("%x", sha256.Sum256(data))})
	if err != nil {
		t.Fatal(err)
	}
	j := await(t, e, id)
	got, err := os.ReadFile(j.Target)
	if err != nil || !bytes.Equal(data, got) || !j.Verified || j.Downloaded != int64(len(data)) || requests.Load() != 2 || body.Load() != int64(len(data))+1 {
		t.Fatalf("downloaded %d, received %d, requests %d, verified %v, read %v", j.Downloaded, body.Load(), requests.Load(), j.Verified, err)
	}
}

func TestInterruptedRangesDoNotAutomaticallyRedownloadFile(t *testing.T) {
	data := bytes.Repeat([]byte{0x71}, 4*1024*1024)
	var plain atomic.Int64
	var dropped atomic.Bool
	s := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var start, end int
		if _, err := fmt.Sscanf(r.Header.Get("Range"), "bytes=%d-%d", &start, &end); err != nil {
			plain.Add(1)
			w.Header().Set("ETag", `"transient"`)
			w.Write(data)
			return
		}
		w.Header().Set("ETag", `"transient"`)
		w.Header().Set("Content-Range", fmt.Sprintf("bytes %d-%d/%d", start, end, len(data)))
		w.Header().Set("Content-Length", strconv.Itoa(end-start+1))
		w.WriteHeader(206)
		if end-start > 65536 && dropped.CompareAndSwap(false, true) {
			w.Write(data[start : start+65536])
			return
		}
		w.Write(data[start : end+1])
	}))
	defer s.Close()
	e := newEngine(t, t.TempDir())
	settings := e.Snapshot().Settings
	settings.Segments = 4
	settings.Retries = 0
	if err := e.UpdateSettings(settings); err != nil {
		t.Fatal(err)
	}
	id, err := e.Add(AddRequest{URL: s.URL + "/test.bin", SHA256: fmt.Sprintf("%x", sha256.Sum256(data))})
	if err != nil {
		t.Fatal(err)
	}
	j := waitForDownloadError(t, e, id)
	if j.Downloaded < 65536 || plain.Load() != 0 {
		t.Fatalf("prefix %d, redundant full requests %d", j.Downloaded, plain.Load())
	}
	if err = e.Resume(id); err != nil {
		t.Fatal(err)
	}
	j = await(t, e, id)
	got, err := os.ReadFile(j.Target)
	if err != nil || !bytes.Equal(data, got) || !j.Verified || plain.Load() != 0 {
		t.Fatalf("incorrect resume: %v, full requests %d", err, plain.Load())
	}
}

func TestContinuousRangePlanRejectsEqualLengthOverlapAndGap(t *testing.T) {
	if !continuousRangePlan([]Part{{0, 3}, {4, 8}, {9, 11}}, 12) {
		t.Fatal("valid inclusive coverage rejected")
	}
	if continuousRangePlan([]Part{{0, 3}, {3, 7}, {9, 11}}, 12) {
		t.Fatal("overlap and gap with identical aggregate length accepted")
	}
}

func TestChangedRepresentationDoesNotRetryOrPublish(t *testing.T) {
	const size = 1024 * 1024
	var workers, plain atomic.Int64
	s := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		switch r.Header.Get("Range") {
		case "bytes=0-0":
			w.Header().Set("ETag", `"old"`)
			w.Header().Set("Content-Range", "bytes 0-0/1048576")
			w.Header().Set("Content-Length", "1")
			w.WriteHeader(206)
			w.Write([]byte{0})
		case "":
			plain.Add(1)
			w.Header().Set("ETag", `"old"`)
			w.Write(bytes.Repeat([]byte{0}, size))
		default:
			workers.Add(1)
			w.Header().Set("ETag", `"new"`)
			// A resource may respond with its new complete representation
			// when If-Range identifies a previously served version.
			w.WriteHeader(200)
			w.Write(bytes.Repeat([]byte{0x3c}, size))
		}
	}))
	defer s.Close()
	e := newEngine(t, t.TempDir())
	testConnections(t, e, 2)
	id, err := e.Add(AddRequest{URL: s.URL + "/changed.bin"})
	if err != nil {
		t.Fatal(err)
	}
	j := waitForDownloadError(t, e, id)
	if j.Downloaded != 0 || workers.Load() > 2 || plain.Load() != 0 || !strings.Contains(j.Error, "validator changed") {
		t.Fatalf("changed file was retried or accepted: %+v, workers %d, plain %d", j, workers.Load(), plain.Load())
	}
	if _, err := os.Stat(j.Target); !os.IsNotExist(err) {
		t.Fatalf("unexpected published target: %v", err)
	}
}

// A chunked HTTP response can deliver the expected byte count but still fail
// HTTP message framing: a disconnect before the terminal chunk is not an EOF.
func TestRangeResumeRequiresCompleteHTTPFraming(t *testing.T) {
	const size = 1024 * 1024
	data := bytes.Repeat([]byte{0x71}, size)
	var incomplete, missingByte atomic.Int64
	s := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		rangeHeader := r.Header.Get("Range")
		switch rangeHeader {
		case "bytes=0-0":
			w.Header().Set("ETag", `"chunked"`)
			w.Header().Set("Content-Range", "bytes 0-0/1048576")
			w.Header().Set("Content-Length", "1")
			w.WriteHeader(206)
			_, _ = w.Write(data[:1])
		case "bytes=0-1048575":
			conn, out, err := w.(http.Hijacker).Hijack()
			if err != nil {
				t.Error(err)
				return
			}
			defer conn.Close()
			incomplete.Add(1)
			_, _ = fmt.Fprintf(out, "HTTP/1.1 206 Partial Content\r\nConnection: close\r\nTransfer-Encoding: chunked\r\nContent-Range: bytes 0-1048575/1048576\r\nETag: \"chunked\"\r\n\r\n%x\r\n", size)
			_, _ = out.Write(data)
			_, _ = out.WriteString("\r\n") // not followed by a zero-size terminal chunk
			_ = out.Flush()
		case "bytes=1048575-1048575":
			missingByte.Add(1)
			w.Header().Set("ETag", `"chunked"`)
			w.Header().Set("Content-Range", "bytes 1048575-1048575/1048576")
			w.Header().Set("Content-Length", "1")
			w.WriteHeader(206)
			_, _ = w.Write(data[size-1:])
		default:
			t.Errorf("unexpected Range %q", rangeHeader)
			w.WriteHeader(500)
		}
	}))
	defer s.Close()
	e := newEngine(t, t.TempDir())
	settings := e.Snapshot().Settings
	settings.Segments = 1
	settings.Retries = 0
	if err := e.UpdateSettings(settings); err != nil {
		t.Fatal(err)
	}
	id, err := e.Add(AddRequest{URL: s.URL + "/chunked.bin", SHA256: fmt.Sprintf("%x", sha256.Sum256(data))})
	if err != nil {
		t.Fatal(err)
	}
	failed := waitForDownloadError(t, e, id)
	if failed.Downloaded != size-1 || incomplete.Load() != 1 {
		t.Errorf("unconfirmed segment must leave exactly one byte incomplete; got %d from %d responses", failed.Downloaded, incomplete.Load())
	}
	if err = e.Resume(id); err != nil {
		t.Fatal(err)
	}
	finished := await(t, e, id)
	if missingByte.Load() != 1 || !finished.Verified || finished.Downloaded != size {
		t.Fatalf("resume did not validate the missing byte: requests %d, verified %v, progress %d", missingByte.Load(), finished.Verified, finished.Downloaded)
	}
}
