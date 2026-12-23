package downloader

import (
	"io"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"reflect"
	"sync/atomic"
	"testing"
	"time"
)

func TestReviewStandaloneHoldAcrossRestartAndLostAcknowledgement(t *testing.T) {
	var calls atomic.Int32
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		calls.Add(1)
		w.Header().Set("Content-Length", "5")
		if r.Method != "HEAD" {
			io.WriteString(w, "ready")
		}
	}))
	defer server.Close()
	root := t.TempDir()
	state := filepath.Join(root, "state.json")
	e := New(state, root)
	if err := e.Init(); err != nil {
		t.Fatal(err)
	}
	req := ReviewedDownloadsRequest{URLs: []string{server.URL + "/a.bin", server.URL + "/b.bin"}, Directory: root, Hold: true, OperationID: "review-test-0123456789"}
	ids, err := e.AddReviewedDownloads(req)
	if err != nil {
		t.Fatal(err)
	}
	if len(ids) != 2 {
		t.Fatal(ids)
	}
	if err = e.Resume(ids[0]); err == nil {
		t.Fatal("generic resume released held job")
	}
	time.Sleep(100 * time.Millisecond)
	if calls.Load() != 0 {
		t.Fatal("held request transferred")
	}
	e.Close()
	e = New(state, root)
	if err = e.Init(); err != nil {
		t.Fatal(err)
	}
	defer e.Close()
	repeated, err := e.AddReviewedDownloads(req)
	if err != nil || !reflect.DeepEqual(repeated, ids) {
		t.Fatal(repeated, err)
	}
	changed := req
	changed.URLs = []string{server.URL + "/changed.bin"}
	if _, err = e.AddReviewedDownloads(changed); err == nil {
		t.Fatal("stale operation accepted changed request")
	}
	if calls.Load() != 0 || len(e.Snapshot().Items) != 2 {
		t.Fatal("unexpected admission or traffic")
	}
	if err = e.StartDownloadFirst(ids[0], false); err != nil {
		t.Fatal(err)
	}
	waitQueueFile(t, filepath.Join(root, "a.bin"))
	j, err := e.Get(ids[1])
	if err != nil || j.Status != "held" || !j.QueueHeld || j.QueueID != "" {
		t.Fatal(j, err)
	}
}
