package downloader

import (
	"bytes"
	"context"
	"crypto/sha256"
	"crypto/tls"
	"crypto/x509"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"sync/atomic"
	"testing"
	"time"
)

func TestHTTPSRoutesNegotiateMatchingWireProtocol(t *testing.T) {
	for _, proto := range []string{"h2", "http/1.1"} {
		t.Run(proto, func(t *testing.T) {
			data := bytes.Repeat([]byte{0x19, 0xad, 0x04, 0x63}, 300000)
			var requested atomic.Int32
			srv := httptest.NewUnstartedServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				if r.TLS == nil || r.TLS.NegotiatedProtocol != proto {
					t.Errorf("wrong protocol: %s (%+v)", r.Proto, r.TLS)
				}
				if r.Header.Get("Range") != "bytes=0-0" {
					requested.Add(1)
				}
				w.Header().Set("ETag", `"https-stable"`)
				w.Header().Set("Content-Type", "application/octet-stream")
				http.ServeContent(w, r, "https-test.bin", time.Time{}, bytes.NewReader(data))
			}))
			srv.EnableHTTP2 = proto == "h2"
			srv.TLS = &tls.Config{MinVersion: tls.VersionTLS12, NextProtos: []string{proto}}
			srv.StartTLS()
			defer srv.Close()

			// Force the template to have an ALPN list, like an already-used default
			// transport, and trust only the fixture certificate rather than skipping TLS.
			roots := x509.NewCertPool()
			roots.AddCert(srv.Certificate())
			base := &http.Transport{TLSClientConfig: &tls.Config{RootCAs: roots, NextProtos: []string{"h2", "http/1.1"}}, ForceAttemptHTTP2: true}
			transport := newDownloadTransport(base)
			defer transport.CloseIdleConnections()
			dir := t.TempDir()
			e := New(filepath.Join(dir, "state.json"), dir)
			j := &Job{ID: "https", URL: srv.URL, Target: filepath.Join(dir, "test.bin"), Directory: dir, FileName: "test.bin", Status: "downloading", SHA256: fmt.Sprintf("%x", sha256.Sum256(data))}
			e.jobs = []*Job{j}
			settings := e.Snapshot().Settings
			settings.Segments = 2
			ctx, cancel := context.WithTimeout(context.Background(), 8*time.Second)
			defer cancel()
			if err := e.downloadWithRoutes(ctx, j, settings, []downloadRoute{{client: &http.Client{Transport: transport}, label: "fixture"}}); err != nil {
				t.Fatal(err)
			}
			got, err := os.ReadFile(j.Target)
			if err != nil || !bytes.Equal(got, data) || !j.Verified || requested.Load() != 2 {
				t.Fatalf("HTTPS file incorrect: bytes=%d requests=%d error=%v", len(got), requested.Load(), err)
			}
		})
	}
}
