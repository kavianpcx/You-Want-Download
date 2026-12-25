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

func TestMultiRouteCooldownDoesNotSkipAllRoutesOrServerDeadlines(t *testing.T) {
	gate := &rangeRetryGate{}
	now := time.Now()
	broken := &net.OpError{Op: "dial", Net: "tcp4", Err: syscall.ENETUNREACH}
	gate.noteDialFailure(0, broken, now)
	tried := []bool{false, false}
	if got := gate.chooseRoute(0, tried, now); got != 1 {
		t.Fatalf("healthy route not preferred: %d", got)
	}
	gate.noteDialFailure(1, broken, now)
	if got := gate.chooseRoute(0, tried, now); got != 0 {
		t.Fatalf("all cooling: expected bounded retry of original route, got %d", got)
	}
	tried[0] = true
	if got := gate.chooseRoute(0, tried, now); got != 1 {
		t.Fatalf("untried path was lost: %d", got)
	}
	tried[0] = false
	if got := gate.chooseRoute(0, tried, now.Add(routeDialCooldown)); got != 0 {
		t.Fatalf("cooldown did not expire: %d", got)
	}
	gate = &rangeRetryGate{}
	for _, err := range []error{
		transferHTTPError{status: http.StatusTooManyRequests, retryAfter: "5"},
		transferHTTPError{status: http.StatusServiceUnavailable},
		context.Canceled,
		&net.OpError{Op: "dial", Net: "tcp4", Err: &net.DNSError{Err: "failed lookup"}},
	} {
		gate.noteDialFailure(0, err, now)
		if got := gate.chooseRoute(0, tried, now); got != 0 {
			t.Fatalf("non-route error caused route cooldown: %v", err)
		}
	}
}

func TestMultiRouteNativeAdapterSocketBinding(t *testing.T) {
	links := AvailableLinks()
	if len(links) == 0 {
		t.Skip("runner does not expose an eligible non-loopback IPv4 adapter")
	}
	// The hosting runner may expose only one NIC. Verify the actual OS
	// socket path without claiming separate physical links or throughput.
	link := links[0]
	listener, err := net.Listen("tcp4", net.JoinHostPort(link.Address, "0"))
	if err != nil {
		t.Fatalf("local adapter listener: %v", err)
	}
	srv := httptest.NewUnstartedServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		address, _, err := net.SplitHostPort(r.RemoteAddr)
		if err != nil || address != link.Address {
			t.Error("socket did not use the explicitly bound source address")
		}
		w.Header().Set("ETag", `"native-binding"`)
		http.ServeContent(w, r, "file.bin", time.Time{}, bytes.NewReader(blob))
	}))
	srv.Listener.Close()
	srv.Listener = listener
	srv.Start()
	defer srv.Close()
	dir := t.TempDir()
	e := New(filepath.Join(dir, "state.json"), dir)
	settings := Settings{NetworkMode: "combine", Interfaces: []string{link.ID}, Segments: 4, Retries: 0}
	routes, clean, err := e.clientsForLinks(settings, selectedLinks(settings, links))
	if err != nil || len(routes) != 1 {
		t.Fatalf("expected one explicitly selected actual adapter, got %d: %v", len(routes), err)
	}
	defer clean()
	expected := fmt.Sprintf("%x", sha256.Sum256(blob))
	j := &Job{ID: "native-nic", URL: srv.URL, Directory: dir, FileName: "out.bin", Target: filepath.Join(dir, "out.bin"),
		SHA256: expected, Status: "downloading"}
	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Second)
	defer cancel()
	if err := e.downloadWithRoutes(ctx, j, settings, routes); err != nil {
		t.Fatal(err)
	}
	output, err := os.ReadFile(j.Target)
	if err != nil || fmt.Sprintf("%x", sha256.Sum256(output)) != expected || !j.Verified ||
		len(j.Routes) != 1 || j.Routes[0].Bytes != int64(len(blob)) {
		t.Fatalf("native socket result corrupt or unaccounted: %v", err)
	}
	t.Logf("native adapter-bound transfer verified: eligible adapters=%d, payload=%d SHA256=%s (local endpoint, not dual-ISP)", len(links), len(output), expected)
}
