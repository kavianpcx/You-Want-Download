package downloader

// Explicit opt-in positive diagnostic for the official SSE deterministic
// transfer/integrity fixture: https://sse-testcenter.org/download.html.
// No transport substitution, browser-native synthetic acceptance, proxy bypass,
// external credentials, or weakened response rules. The backend runs the exact
// production VerifyBrowserCapture/AddBrowserCapture transfer path.
import (
	"context"
	"crypto/sha256"
	"encoding/binary"
	"encoding/hex"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"testing"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/browserinbox"
	"github.com/kavianpcx/You-Want-Download/internal/media"
)

func TestIndependentLiveSSECaptureBackend(t *testing.T) {
	if os.Getenv("YWD_QA_LIVE_SSE_CAPTURE") != "1" {
		t.Skip("explicit authorized public test source opt-in required")
	}
	for _, key := range []string{"HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"} {
		if os.Getenv(key) != "" {
			t.Skipf("configured route restriction %s; no proxy bypass", key)
		}
	}
	const raw = "https://sse-testcenter.org/download/1k.bin"
	const expectedSHA = "c437c3246ed9644c1b3918b8923f7b22220d8e1ca6398dd0f2bba34e620a105c"
	const n = 1024
	// Recompute deterministic publisher bytes before opening the source.
	expected := make([]byte, 0, n)
	for i := uint32(0); i < n/32; i++ {
		var index [4]byte
		binary.BigEndian.PutUint32(index[:], i)
		b := sha256.Sum256(index[:])
		expected = append(expected, b[:]...)
	}
	check := sha256.Sum256(expected)
	if hex.EncodeToString(check[:]) != expectedSHA {
		t.Fatal("publisher algorithm fixture pin mismatch")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 70*time.Second)
	defer cancel()
	client, e := media.PublicBrowserFileClient(raw)
	if e != nil {
		t.Fatal(e)
	}
	defer client.CloseIdleConnections()
	request, e := http.NewRequestWithContext(ctx, http.MethodHead, raw, nil)
	if e != nil {
		t.Fatal(e)
	}
	request.Header.Set("Accept-Encoding", "identity")
	request.Header.Set("User-Agent", "YouWantDownload/0.6")
	response, e := client.Do(request)
	if e != nil {
		t.Fatalf("production exact HEAD failed before admission: %v", e)
	}
	defer response.Body.Close()
	typ, attachment, metaErr := captureResponseMetadata(response)
	tag := response.Header.Get("ETag")
	if !browserinbox.StrongCaptureETag(tag) {
		tag = ""
	}
	// Only public fixture response facts, not raw cookies/credentials.
	t.Logf("actual production HEAD status=%d length=%d mime=%q strong_etag=%v attachment=%v vary=%v cookie=%v encoding=%q metadata_error=%v", response.StatusCode, response.ContentLength, typ, tag != "", attachment, len(response.Header.Values("Vary")) > 0, len(response.Header.Values("Set-Cookie")) > 0, response.Header.Get("Content-Encoding"), metaErr)
	if response.StatusCode != 200 || response.ContentLength != n || metaErr != nil {
		t.Fatalf("production exact HEAD did not qualify observed public source")
	}
	c := browserinbox.CaptureReview{ID: "10000000-0000-4000-8000-000000000003", Mode: "ask", URL: raw, Length: n, ETag: tag, MIME: typ, Attachment: attachment, Created: time.Now()}
	dir := t.TempDir()
	engine := New(filepath.Join(dir, "downloads.json"), dir)
	if e := engine.Init(); e != nil {
		t.Fatal(e)
	}
	defer engine.Close()
	proof, e := engine.VerifyBrowserCapture(ctx, c)
	if e != nil {
		t.Fatalf("actual VerifyBrowserCapture rejected eligible production HEAD: %v", e)
	}
	t.Logf("production VerifyBrowserCapture accepted exact pin bytes=%d", proof.pin.Length)
	// Inspect same representation with engine UA and its ordinary Range probe.
	// Read at most the fixture length + 1 and never accept a redirect/mismatch.
	req, e := http.NewRequestWithContext(ctx, http.MethodGet, raw, nil)
	if e != nil {
		t.Fatal(e)
	}
	req.Header.Set("Accept-Encoding", "identity")
	req.Header.Set("User-Agent", "YouWantDownload/0.4")
	req.Header.Set("Range", "bytes=0-0")
	if tag != "" {
		req.Header.Set("If-Match", tag)
	}
	sample, e := client.Do(req)
	if e != nil {
		t.Logf("actual production-policy range response unavailable: %v", e)
	} else {
		_, _, m := captureResponseMetadata(sample)
		data, readErr := io.ReadAll(io.LimitReader(sample.Body, n+1))
		sample.Body.Close()
		t.Logf("actual pre-admission range observation status=%d length=%d range=%q strong_etag_matches=%v metadata_error=%v bytes_observed=%d read_error=%v", sample.StatusCode, sample.ContentLength, sample.Header.Get("Content-Range"), tag != "" && sample.Header.Get("ETag") == tag, m, len(data), readErr)
	}
	// Reacquire proof if diagnostic observation took time. Production proof TTL
	// remains enforced; no stale synthetic receipt.
	proof, e = engine.VerifyBrowserCapture(ctx, c)
	if e != nil {
		t.Fatal(e)
	}
	id, e := engine.AddBrowserCapture(c, proof, AddRequest{Directory: dir, FileName: "1k.bin", Priority: PriorityNormal})
	if e != nil {
		t.Fatalf("actual AddBrowserCapture failed: %v", e)
	}
	repeated, e := engine.AddBrowserCapture(c, proof, AddRequest{})
	if e != nil || repeated != id || len(engine.Snapshot().Items) != 1 {
		t.Fatal("capture ownership receipt not idempotent")
	}
	deadline := time.Now().Add(45 * time.Second)
	last := ""
	for time.Now().Before(deadline) {
		row, e := engine.Get(id)
		if e != nil {
			t.Fatal(e)
		}
		if last != row.Status {
			last = row.Status
			t.Logf("durable actual capture status=%s bytes=%d error=%q", row.Status, row.Downloaded, row.Error)
		}
		switch row.Status {
		case "error":
			t.Fatalf("actual guarded transfer failure: %s", row.Error)
		case "completed":
			b, e := os.ReadFile(row.Target)
			if e != nil {
				t.Fatal(e)
			}
			sum := sha256.Sum256(b)
			if len(b) != n || row.Downloaded != n || hex.EncodeToString(sum[:]) != expectedSHA || len(engine.Snapshot().Items) != 1 || row.BrowserCapture == nil || row.BrowserCapture.URL != raw {
				t.Fatal("actual SSE captured output or unique pin mismatch")
			}
			t.Logf("actual guarded SSE capture completed one history row, bytes=%d sha256=%x", len(b), sum)
			return
		}
		time.Sleep(100 * time.Millisecond)
	}
	t.Fatal("actual captured SSE transfer did not complete within bounded wait")
}
