package downloader

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"testing"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/browserinbox"
)

type captureFixtureTransport func(*http.Request) (*http.Response, error)

func (f captureFixtureTransport) RoundTrip(r *http.Request) (*http.Response, error) { return f(r) }
func TestCaptureDurableAdmissionReceiptAndActualBoundedFixture(t *testing.T) {
	clearMediaProxyEnv(t)
	srv, _ := fixture(t, false)
	defer srv.Close()
	c := browserinbox.CaptureReview{ID: "10000000-0000-4000-8000-000000000001", Mode: "ask", URL: "https://example.com/file.zip", Length: int64(len(blob)), ETag: `"v1"`, MIME: "application/octet-stream", Created: time.Now()}
	res, err := http.Head(srv.URL + "/file.zip")
	if err != nil {
		t.Fatal(err)
	}
	defer res.Body.Close()
	proof, err := assessCaptureHEAD(c, res, time.Now())
	if err != nil {
		t.Fatal(err)
	}
	dir := t.TempDir()
	state := filepath.Join(dir, "state.json")
	e := New(state, dir)
	q, err := e.CreateQueue("Held capture", 1)
	if err != nil {
		t.Fatal(err)
	}
	digest := sha256.Sum256(blob)
	arg := AddRequest{QueueID: q, Priority: PriorityHigh, SpeedLimitKiB: 1024, FileName: "chosen.zip", SHA256: hex.EncodeToString(digest[:])}
	id, err := e.AddBrowserCapture(c, proof, arg)
	if err != nil {
		t.Fatal(err)
	}
	duplicate, err := e.AddBrowserCapture(c, proof, AddRequest{})
	if err != nil || duplicate != id || len(e.Snapshot().Items) != 1 {
		t.Fatal("duplicate capture admitted", duplicate, err)
	}
	j, _ := e.Get(id)
	if j.BrowserCapture == nil || j.BrowserCapture.ETag != c.ETag || j.Status != "held" || j.QueueID != q || j.Priority != PriorityHigh || j.FileName != "chosen.zip" || j.SpeedLimitKiB != 1024 {
		t.Fatalf("capture options lost: %+v", j)
	}
	if err = e.Remove(id); err != nil {
		t.Fatal(err)
	}
	next := New(state, dir)
	if err = next.Init(); err != nil {
		t.Fatal(err)
	}
	defer next.Close()
	if duplicate, err = next.AddBrowserCapture(c, proof, arg); err != nil || duplicate != id || len(next.Snapshot().Items) != 0 {
		t.Fatal("receipt lost after history removal/restart")
	}
	// Test-only transport substitutes a controlled local range HTTP server
	// for the approved public address. Production public DNS/redirect guard
	// is never disabled or exposed to the UI.
	base := captureFixtureTransport(func(req *http.Request) (*http.Response, error) {
		if req.Header.Get("If-Match") != c.ETag {
			t.Fatal("strong validator was not applied")
		}
		clone := req.Clone(req.Context())
		fixtureReq, _ := http.NewRequestWithContext(req.Context(), req.Method, srv.URL+"/file.zip", nil)
		fixtureReq.Header = clone.Header
		return http.DefaultTransport.RoundTrip(fixtureReq)
	})
	client := &http.Client{Transport: &capturePinnedTransport{base: base, pin: proof.pin}}
	fixtureDir := t.TempDir()
	job := &Job{ID: "01234567890123456789012345678901", URL: c.URL, Directory: fixtureDir, Target: filepath.Join(fixtureDir, "file.zip"), FileName: "file.zip", Status: "downloading", SHA256: arg.SHA256, BrowserCapture: &proof.pin}
	fixtureEngine := New(filepath.Join(fixtureDir, "state.json"), fixtureDir)
	if err = fixtureEngine.downloadWithRoutes(context.Background(), job, Settings{Segments: 4, Retries: 1, NetworkMode: "system"}, []downloadRoute{{client: client, label: "fixture"}}); err != nil {
		t.Fatal(err)
	}
	output, err := os.ReadFile(job.Target)
	if err != nil || !bytes.Equal(output, blob) || !job.Verified || job.Status != "completed" {
		t.Fatal("controlled protected capture bytes not verified", err)
	}
}
func TestCaptureRejectsMetadataMismatchAndOversizedResponse(t *testing.T) {
	c := browserinbox.CaptureReview{ID: "10000000-0000-4000-8000-000000000002", Mode: "automatic", URL: "http://example.com/file.zip", Length: 80, ETag: `"v1"`, MIME: "application/zip", Created: time.Now()}
	header := func() http.Header {
		return http.Header{"Content-Type": []string{"application/zip"}, "Etag": []string{`"v1"`}}
	}
	good := &http.Response{StatusCode: 200, ContentLength: 80, Header: header()}
	p, err := assessCaptureHEAD(c, good, time.Now())
	if err != nil {
		t.Fatal(err)
	}
	for _, r := range []*http.Response{
		{StatusCode: 302, ContentLength: 80, Header: header()}, {StatusCode: 200, ContentLength: 81, Header: header()},
		{StatusCode: 200, ContentLength: 80, Header: http.Header{"Content-Type": []string{"application/zip"}, "Etag": []string{`"different"`}}},
		{StatusCode: 200, ContentLength: 80, Header: http.Header{"Content-Type": []string{"application/zip"}, "Etag": []string{`"v1"`}, "Vary": []string{"Cookie"}}},
		{StatusCode: 200, ContentLength: 80, Header: http.Header{"Content-Type": []string{"text/html"}, "Etag": []string{`"v1"`}}},
	} {
		if _, err = assessCaptureHEAD(c, r, time.Now()); err == nil {
			t.Fatalf("bad metadata accepted: %+v", r)
		}
	}
	for _, status := range []int{200, 206} {
		tr := &capturePinnedTransport{pin: p.pin, base: captureFixtureTransport(func(r *http.Request) (*http.Response, error) {
			h := header()
			h.Set("Content-Range", fmt.Sprintf("bytes 0-19/%d", 81))
			return &http.Response{StatusCode: status, ContentLength: 81, Header: h, Body: io.NopCloser(bytes.NewReader(make([]byte, 81)))}, nil
		})}
		req, _ := http.NewRequest(http.MethodGet, c.URL, nil)
		if _, err = tr.RoundTrip(req); err == nil {
			t.Fatal("changed length exposed to downloader")
		}
	}
}
