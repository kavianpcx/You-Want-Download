package downloader

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"sync/atomic"
	"testing"
)

func TestBrowserPrefixContinuationExactTLSRange(t *testing.T) {
	prefix, suffix := []byte("publisher-pinned prefix"), []byte("matching suffix")
	all := append(bytes.Clone(prefix), suffix...)
	checksum := sha256.Sum256(all)
	etag := `"immutable"`
	for _, mode := range []string{"valid", "altered prefix", "full 200", "redirect", "wrong range", "altered suffix", "missing staging directory"} {
		t.Run(mode, func(t *testing.T) {
			var requests, servedSuffix atomic.Int64
			var unexpected atomic.Bool
			s := httptest.NewTLSServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				requests.Add(1)
				if r.Method != "GET" || r.URL.Path != "/file" || r.Header.Get("Range") != fmt.Sprintf("bytes=%d-%d", len(prefix), len(all)-1) || r.Header.Get("If-Match") != etag || r.Header.Get("Accept-Encoding") != "identity" {
					unexpected.Store(true)
				}
				w.Header().Set("ETag", etag)
				switch mode {
				case "full 200":
					w.Header().Set("Content-Length", fmt.Sprint(len(all)))
					w.WriteHeader(200)
					return
				case "redirect":
					http.Redirect(w, r, "/other", 302)
					return
				}
				start, end := len(prefix), len(all)-1
				if mode == "wrong range" {
					start--
					end--
				}
				w.Header().Set("Content-Range", fmt.Sprintf("bytes %d-%d/%d", start, end, len(all)))
				w.Header().Set("Content-Length", fmt.Sprint(len(suffix)))
				w.WriteHeader(206)
				body := bytes.Clone(suffix)
				if mode == "altered suffix" {
					body[0] ^= 1
				}
				n, _ := w.Write(body)
				servedSuffix.Add(int64(n))
			}))
			defer s.Close()
			pin := browserTransferPin{URL: s.URL + "/file", ETag: etag, Digest: hex.EncodeToString(checksum[:]), Size: int64(len(all))}
			root := t.TempDir()
			dir := root
			if mode == "missing staging directory" {
				dir += "/absent"
			}
			candidate := bytes.Clone(prefix)
			if mode == "altered prefix" {
				candidate[0] ^= 1
			}
			run := func() (string, error) {
				return continueBrowserPrefix(context.Background(), s.Client().Transport, pin, bytes.NewReader(candidate), int64(len(prefix)), sha256.Sum256(prefix), dir)
			}
			path, err := run()
			wantRequests := int64(1)
			if mode == "altered prefix" || mode == "missing staging directory" {
				wantRequests = 0
			}
			if requests.Load() != wantRequests || unexpected.Load() {
				t.Fatal("unexpected remote request", requests.Load(), unexpected.Load())
			}
			if mode == "valid" {
				if err != nil {
					t.Fatal(err)
				}
				got, readErr := os.ReadFile(path)
				if readErr != nil || !bytes.Equal(got, all) || servedSuffix.Load() != int64(len(suffix)) {
					t.Fatalf("invalid reconstructed file: %q, %v", got, readErr)
				}
				return
			}
			files, readErr := os.ReadDir(root)
			if err == nil || path != "" || readErr != nil || len(files) > 0 {
				t.Fatal("failed continuation left verified output", path, err, files, readErr)
			}
			if mode == "missing staging directory" {
				dir = root
				// Restore storage and rerun through the same continuation path.
				if _, err := run(); err != nil || requests.Load() != 1 || unexpected.Load() {
					t.Fatal("storage retry did not issue exactly one suffix request", err, requests.Load())
				}
			}
		})
	}
}
