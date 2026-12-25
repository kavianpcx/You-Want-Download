package downloader

import (
	"bytes"
	"context"
	"crypto/sha256"
	"fmt"
	"net"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"sync/atomic"
	"syscall"
	"testing"
	"time"
)

type failedDialTransport struct{ calls atomic.Int32 }

func (f *failedDialTransport) RoundTrip(*http.Request) (*http.Response, error) {
	f.calls.Add(1)
	return nil, &net.OpError{Op: "dial", Net: "tcp4", Err: syscall.ENETUNREACH}
}

// Two workers starting subsequent parts should share the knowledge of a
// recent dial failure. The server still sees only the exact requested ranges.
// This models independent routes; it does not claim two physical ISPs.
func TestMultiRouteAvoidsRepeatedUnreachableDial(t *testing.T) {
	payload := bytes.Repeat([]byte("exact route payload;"), 20000)
	total := int64(len(payload))
	expected := fmt.Sprintf("%x", sha256.Sum256(payload))
	var served atomic.Int64
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var start, end int64
		if _, err := fmt.Sscanf(r.Header.Get("Range"), "bytes=%d-%d", &start, &end); err != nil || start < 0 || end < start || end >= total {
			t.Errorf("unexpected range %q", r.Header.Get("Range"))
			w.WriteHeader(400)
			return
		}
		served.Add(end - start + 1)
		w.Header().Set("ETag", `"same-payload"`)
		http.ServeContent(w, r, "file.bin", time.Time{}, bytes.NewReader(payload))
	}))
	defer srv.Close()
	dir := t.TempDir()
	e := New(filepath.Join(dir, "state.json"), dir)
	raw := &failedDialTransport{}
	routes := []downloadRoute{
		{client: &http.Client{Transport: raw}, label: "unreachable"},
		{client: srv.Client(), label: "healthy"},
	}
	j := &Job{ID: "health", URL: srv.URL, Directory: dir, FileName: "out.bin",
		Target: filepath.Join(dir, "out.bin"), Total: &total, Validator: `"same-payload"`, SHA256: expected, Status: "downloading"}
	for i := 0; i < 2; i++ {
		j.Parts = append(j.Parts, Part{Start: int64(i)*total/2, End: int64(i+1)*total/2-1})
	}
	gate := &rangeRetryGate{}
	for i, p := range j.Parts {
		route, err := e.fetchPart(context.Background(), j, i, p, 0, true, routes, 0, 0, nil, nil, gate)
		if err != nil || route != 1 {
			t.Fatalf("part %d: route %d, error %v", i, route, err)
		}
	}
	if err := e.assemble(context.Background(), j); err != nil {
		t.Fatal(err)
	}
	output, err := os.ReadFile(j.Target)
	if err != nil || fmt.Sprintf("%x", sha256.Sum256(output)) != expected || served.Load() != total || !j.Verified {
		t.Fatalf("file incorrect: err=%v bytes=%d served=%d verified=%v", err, len(output), served.Load(), j.Verified)
	}
	t.Logf("verified SHA256=%s payload=%d server_range_bytes=%d dial_failures=%d", expected, total, served.Load(), raw.calls.Load())
	if raw.calls.Load() != 1 {
		t.Fatalf("known unreachable route was redialed by another worker: %d attempts", raw.calls.Load())
	}
}
