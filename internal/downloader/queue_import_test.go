package downloader

import (
	"bytes"
	"crypto/sha256"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"sync/atomic"
	"testing"
)

func TestImportActiveQueueDownloadPersistsBeforePausingAndResumes(t *testing.T) {
	payload := bytes.Repeat([]byte("queue-import-test"), 8192)
	const first = 32768
	var attempts atomic.Int32
	var resumedFrom atomic.Int64
	var canceled atomic.Int32
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var start, end int
		if n, _ := fmt.Sscanf(r.Header.Get("Range"), "bytes=%d-%d", &start, &end); n != 2 || start < 0 || end < start || end >= len(payload) {
			http.Error(w, "unexpected range", http.StatusBadRequest)
			return
		}
		w.Header().Set("ETag", "\"queue-import-01\"")
		w.Header().Set("Content-Range", fmt.Sprintf("bytes %d-%d/%d", start, end, len(payload)))
		w.Header().Set("Content-Length", fmt.Sprint(end-start+1))
		w.WriteHeader(http.StatusPartialContent)
		if end == 0 {
			_, _ = w.Write(payload[:1]) // validation probe
			return
		}
		if attempts.Add(1) == 1 {
			_, _ = w.Write(payload[:first])
			w.(http.Flusher).Flush()
			<-r.Context().Done()
			canceled.Add(1)
			return
		}
		resumedFrom.Store(int64(start))
		_, _ = w.Write(payload[start : end+1])
	}))
	defer srv.Close()
	root := t.TempDir()
	path := filepath.Join(root, "state.json")
	e := New(path, root)
	if err := e.Init(); err != nil {
		t.Fatal(err)
	}
	defer e.Close()
	q, err := e.CreateQueue("Later", 1)
	if err != nil {
		t.Fatal(err)
	}
	testConnections(t, e, 1)
	id, err := e.Add(AddRequest{URL: srv.URL + "/fixture.bin", SHA256: fmt.Sprintf("%x", sha256.Sum256(payload))})
	if err != nil {
		t.Fatal(err)
	}
	waitAssignment(t, func() bool {
		j, err := e.Get(id)
		return err == nil && j.Status == "downloading" && j.Downloaded == first
	}, "waiting for initial bytes")

	if _, err := e.AssignQueue(QueueAssignment{IDs: []string{id}, QueueID: q}); err == nil {
		t.Fatal("moved an active transfer without consent")
	}
	if err := os.Mkdir(path+".tmp", 0700); err != nil {
		t.Fatal(err)
	}
	move := QueueAssignment{IDs: []string{id}, QueueID: q, PauseActive: true}
	if _, err := e.AssignQueue(move); err == nil {
		t.Fatal("failed save reported successful import")
	}
	if j, _ := e.Get(id); j.QueueID != "" || j.QueueHeld || j.Status != "downloading" || j.Downloaded != first || canceled.Load() != 0 {
		t.Fatalf("failed import changed active transfer: %+v", j)
	}
	if err := os.Remove(path + ".tmp"); err != nil {
		t.Fatal(err)
	}
	if queue, err := e.AssignQueue(move); err != nil || queue != q {
		t.Fatalf("explicit import failed: %s %v", queue, err)
	}
	waitAssignment(t, func() bool {
		e.mu.Lock()
		defer e.mu.Unlock()
		return e.active[id] == nil && canceled.Load() == 1
	}, "active transfer did not pause")
	if j, _ := e.Get(id); j.QueueID != q || !j.QueueHeld || j.Status != "held" || j.Downloaded != first || j.Speed != 0 || attempts.Load() != 1 {
		t.Fatalf("import should hold exactly the same partial transfer: %+v", j)
	}
	if err := e.Close(); err != nil {
		t.Fatal(err)
	}
	reopened := New(path, root)
	if err := reopened.Init(); err != nil {
		t.Fatal(err)
	}
	defer reopened.Close()
	if j, _ := reopened.Get(id); j.Status != "held" || !j.QueueHeld || j.Downloaded != first || attempts.Load() != 1 {
		t.Fatalf("import not durable, or auto-started: %+v", j)
	}
	if count, err := reopened.StartQueue(q); err != nil || count != 1 {
		t.Fatalf("could not resume the queue: %d %v", count, err)
	}
	waitAssignment(t, func() bool {
		j, err := reopened.Get(id)
		return err == nil && j.Status == "completed" && j.Verified
	}, "queued transfer didn't resume and verify")
	if resumedFrom.Load() != first || attempts.Load() != 2 {
		t.Fatalf("moved download didn't resume at the original position: offset=%d attempts=%d", resumedFrom.Load(), attempts.Load())
	}
	got, err := os.ReadFile(filepath.Join(root, "fixture.bin"))
	if err != nil || !bytes.Equal(got, payload) {
		t.Fatalf("resumed file changed: size=%d err=%v", len(got), err)
	}
}
