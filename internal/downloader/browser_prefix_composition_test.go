package downloader

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/binary"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"sync/atomic"
	"testing"
)

// TestComposedChromiumPrefixSuffix consumes only the disposable Chrome
// fixture's corpus. It passes bytes to the real suffix assembler directly,
// not through production ownership or cancellation authority.
func TestComposedChromiumPrefixSuffix(t *testing.T) {
	path := os.Getenv("YWD_NOVA_CHROME_PREFIX_FILE")
	if path == "" {
		t.Skip("requires disposable Chrome prefix fixture")
	}
	const prefixSize = 65536
	if !filepath.IsAbs(path) || filepath.Base(path) != "cooperative.bin" {
		t.Fatal("unexpected composition fixture path")
	}
	info, err := os.Lstat(path)
	if err != nil || !info.Mode().IsRegular() || info.Size() != prefixSize {
		t.Fatal("unexpected composition fixture type or size")
	}
	file, err := os.Open(path)
	if err != nil {
		t.Fatal("cannot read composition fixture")
	}
	opened, statErr := file.Stat()
	if statErr != nil || !os.SameFile(info, opened) {
		file.Close()
		t.Fatal("composition fixture changed before reading")
	}
	prefix, readErr := io.ReadAll(io.LimitReader(file, prefixSize+1))
	closeErr := file.Close()
	if readErr != nil || closeErr != nil || len(prefix) != prefixSize {
		t.Fatal("composition fixture read failed")
	}
	var raw [4]byte
	corpus := make([]byte, 0, 8192*sha256.Size)
	for i := 0; i < 8192; i++ {
		binary.BigEndian.PutUint32(raw[:], uint32(i))
		chunk := sha256.Sum256(raw[:])
		corpus = append(corpus, chunk[:]...)
	}
	prefixHash := sha256.Sum256(corpus[:prefixSize])
	if sha256.Sum256(prefix) != prefixHash {
		t.Fatal("composition fixture prefix digest differs")
	}
	fullHash := sha256.Sum256(corpus)
	const etag = `"controlled-bounded-prefix-v1"`
	first, last := prefixSize, len(corpus)-1
	suffix := corpus[first:]
	var requests, served atomic.Int64
	var wrong atomic.Bool
	server := httptest.NewTLSServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		requests.Add(1)
		if r.Method != "GET" || r.URL.Path != "/file" || r.URL.RawQuery != "" || r.Header.Get("Range") != fmt.Sprintf("bytes=%d-%d", first, last) || r.Header.Get("If-Match") != etag || r.Header.Get("Accept-Encoding") != "identity" || r.Header.Get("Authorization") != "" || r.Header.Get("Cookie") != "" {
			wrong.Store(true)
			w.WriteHeader(http.StatusBadRequest)
			return
		}
		w.Header().Set("ETag", etag)
		w.Header().Set("Content-Range", fmt.Sprintf("bytes %d-%d/%d", first, last, len(corpus)))
		w.Header().Set("Content-Length", fmt.Sprint(len(suffix)))
		w.WriteHeader(http.StatusPartialContent)
		n, _ := w.Write(suffix)
		served.Add(int64(n))
	}))
	defer server.Close()
	digest := hex.EncodeToString(fullHash[:])
	pin := browserTransferPin{URL: server.URL + "/file", ETag: etag, Digest: digest, Size: int64(len(corpus))}
	staged, err := continueBrowserPrefix(context.Background(), server.Client().Transport, pin, bytes.NewReader(prefix), prefixSize, prefixHash, t.TempDir())
	if err != nil {
		t.Fatal("native suffix assembler refused the fixture")
	}
	whole, err := os.ReadFile(staged)
	if err != nil || len(whole) != len(corpus) || sha256.Sum256(whole) != fullHash || wrong.Load() || requests.Load() != 1 || served.Load() != int64(len(suffix)) {
		t.Fatal("composition did not reconstruct exact bytes with one suffix")
	}
	result, err := json.Marshal(map[string]any{
		"prefix_bytes": len(prefix), "suffix_bytes": served.Load(),
		"suffix_first": first, "suffix_last": last, "suffix_request_count": requests.Load(),
		"duplicate_bytes": len(prefix) + int(served.Load()) - len(whole),
		"whole_bytes":     len(whole), "whole_sha256": digest,
	})
	if err != nil {
		t.Fatal("cannot marshal composition evidence")
	}
	fmt.Printf("NOVA_COMPOSED_SUFFIX=%s\n", result)
}
