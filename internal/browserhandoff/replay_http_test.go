package browserhandoff

import (
	"context"
	"crypto/ed25519"
	"crypto/rand"
	"crypto/tls"
	"crypto/x509"
	"fmt"
	"io"
	"math/big"
	"net"
	"net/http"
	"net/http/httptest"
	"net/netip"
	"strconv"
	"sync/atomic"
	"testing"
	"time"
)

type replayTransportFunc func(*http.Request) (*http.Response, error)

func (f replayTransportFunc) RoundTrip(req *http.Request) (*http.Response, error) { return f(req) }

type bodyNotRead struct {
	t      *testing.T
	closed bool
}

func (b *bodyNotRead) Read([]byte) (int, error) {
	b.t.Error("metadata transport read a payload")
	return 0, io.EOF
}
func (b *bodyNotRead) Close() error { b.closed = true; return nil }

func protectedCandidateForTest(t *testing.T, e evidence) Candidate {
	t.Helper()
	p, status := PrepareReplayPlan(e.now, e.c, e.a, e.d, e.q, e.p)
	if status != MayProbe {
		t.Fatal(status)
	}
	body := &bodyNotRead{t: t}
	x, err := verifyProtectedReplay(context.Background(), p, replayTransportFunc(func(req *http.Request) (*http.Response, error) {
		if req.Method != http.MethodHead || req.URL.String() != e.a.URL || req.Body != nil ||
			req.Header.Get("If-Match") != p.tag || req.Header.Get("Accept-Encoding") != "identity" ||
			req.Header.Get("Cookie") != "" || req.Header.Get("Authorization") != "" || req.Header.Get("Referer") != "" {
			t.Fatalf("unprotected request: %s %s %v", req.Method, req.URL, req.Header)
		}
		return &http.Response{StatusCode: 200, ContentLength: e.a.Size, Header: e.r.Headers, Body: body,
			TLS: &tls.ConnectionState{VerifiedChains: [][]*x509.Certificate{{{}}}}}, nil
	}), func() time.Time { return e.now })
	if err != nil || !body.closed {
		t.Fatalf("protected fixture: %v close=%v", err, body.closed)
	}
	return x
}

func TestProtectedReplayRejectsUnsafeFirstResponse(t *testing.T) {
	for _, tc := range []struct {
		name   string
		mutate func(*http.Response)
	}{
		{"redirect", func(r *http.Response) { r.StatusCode = 302; r.Header.Set("Location", "https://other.example/file") }},
		{"precondition", func(r *http.Response) { r.StatusCode = 412 }},
		{"missing-chain", func(r *http.Response) { r.TLS = nil }},
		{"length", func(r *http.Response) { r.ContentLength = 9 }},
		{"stream", func(r *http.Response) { r.TransferEncoding = []string{"chunked"} }},
		{"varied", func(r *http.Response) { r.Header.Set("Vary", "Cookie") }},
		{"credentials", func(r *http.Response) { r.Header.Set("Set-Cookie", "server=value") }},
		{"compressed", func(r *http.Response) { r.Uncompressed = true }},
		{"weak", func(r *http.Response) { r.Header.Set("ETag", `W/"fixed-v1"`) }},
	} {
		t.Run(tc.name, func(t *testing.T) {
			e := knownArtifact()
			p, status := PrepareReplayPlan(e.now, e.c, e.a, e.d, e.q, e.p)
			if status != MayProbe {
				t.Fatal(status)
			}
			body := &bodyNotRead{t: t}
			attempts := 0
			x, err := verifyProtectedReplay(context.Background(), p, replayTransportFunc(func(req *http.Request) (*http.Response, error) {
				attempts++
				metadata := &http.Response{StatusCode: 200, ContentLength: e.a.Size, Header: e.r.Headers, Body: body,
					TLS: &tls.ConnectionState{VerifiedChains: [][]*x509.Certificate{{{}}}}}
				tc.mutate(metadata)
				return metadata, nil
			}), func() time.Time { return e.now })
			if err == nil || x != (Candidate{}) || !body.closed || attempts != 1 {
				t.Fatalf("accepted unsafe response or retried: %v %v %v", err, x, attempts)
			}
		})
	}
}

func TestProtectedReplayRealTLSHeadNoRequestBodyNoGet(t *testing.T) {
	e := knownArtifact()
	delta := time.Now().UTC().Sub(e.now)
	e.now = e.now.Add(delta)
	e.d.Started = e.d.Started.Add(delta)
	e.q.Time = e.q.Time.Add(delta)
	e.p.At = e.p.At.Add(delta)
	plan, status := PrepareReplayPlan(e.now, e.c, e.a, e.d, e.q, e.p)
	if status != MayProbe {
		t.Fatal(status)
	}
	var count atomic.Int32
	srv := httptest.NewUnstartedServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		count.Add(1)
		b, err := io.ReadAll(r.Body)
		if r.Method != http.MethodHead || len(b) != 0 || err != nil || r.Host != "downloads.example" ||
			r.Header.Get("If-Match") != plan.tag || r.Header.Get("Accept-Encoding") != "identity" ||
			r.Header.Get("Cookie") != "" || r.Header.Get("Authorization") != "" || r.Header.Get("Referer") != "" {
			t.Errorf("unsafe real metadata request: %s %s %s %v", r.Method, r.Host, b, r.Header)
			w.WriteHeader(400)
			return
		}
		w.Header().Set("ETag", plan.tag)
		w.Header().Set("Content-Length", strconv.FormatInt(plan.artifact.Size, 10))
		w.WriteHeader(http.StatusOK)
	}))
	cert, roots := replayTLSFixture(t, "downloads.example")
	srv.TLS = &tls.Config{Certificates: []tls.Certificate{cert}, MinVersion: tls.VersionTLS12}
	srv.StartTLS()
	defer srv.Close()
	// The production dialer never maps a public host to loopback. This
	// test-only transport fixture supplies a confined socket and test root
	// while exercising genuine certificate/host checks and HTTP framing.
	transport := &http.Transport{TLSClientConfig: &tls.Config{RootCAs: roots, MinVersion: tls.VersionTLS12}, DialContext: func(ctx context.Context, network, addr string) (net.Conn, error) {
		if addr != "downloads.example:443" {
			return nil, fmt.Errorf("unexpected destination %q", addr)
		}
		return (&net.Dialer{}).DialContext(ctx, network, srv.Listener.Addr().String())
	}}
	defer transport.CloseIdleConnections()
	got, err := verifyProtectedReplay(context.Background(), plan, transport, time.Now)
	if err != nil || !got.PreparedFor(time.Now().UTC(), e.d.Browser, e.d.ID) || count.Load() != 1 {
		t.Fatalf("real TLS protected HEAD: %v, %#v, request count %d", err, got, count.Load())
	}
}

func replayTLSFixture(t *testing.T, host string) (tls.Certificate, *x509.CertPool) {
	t.Helper()
	pub, private, err := ed25519.GenerateKey(rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	now := time.Now()
	template := &x509.Certificate{SerialNumber: big.NewInt(1), NotBefore: now.Add(-time.Hour), NotAfter: now.Add(time.Hour),
		BasicConstraintsValid: true, IsCA: true, KeyUsage: x509.KeyUsageCertSign | x509.KeyUsageDigitalSignature,
		DNSNames: []string{host}, ExtKeyUsage: []x509.ExtKeyUsage{x509.ExtKeyUsageServerAuth}}
	der, err := x509.CreateCertificate(rand.Reader, template, template, pub, private)
	if err != nil {
		t.Fatal(err)
	}
	root, err := x509.ParseCertificate(der)
	if err != nil {
		t.Fatal(err)
	}
	roots := x509.NewCertPool()
	roots.AddCert(root)
	return tls.Certificate{Certificate: [][]byte{der}, PrivateKey: private}, roots
}

func TestReplayGuardRejectsLocalMixedDNSAndUnapprovedPlan(t *testing.T) {
	for _, bad := range []string{"127.0.0.1", "169.254.169.254", "10.0.0.1", "100.64.0.1", "192.0.2.1", "0.0.0.0", "255.255.255.255", "::1"} {
		if publicIPv4Only([]netip.Addr{netip.MustParseAddr("93.184.216.34"), netip.MustParseAddr(bad)}) {
			t.Fatalf("unsafe mixed DNS accepted: %s", bad)
		}
	}
	if !publicIPv4Only([]netip.Addr{netip.MustParseAddr("93.184.216.34")}) {
		t.Fatal("public IPv4 not recognized")
	}
	if c, err := VerifyProtectedReplay(context.Background(), ReplayPlan{}, true); err == nil || c != (Candidate{}) {
		t.Fatal("zero raw input reached protected route")
	}
	e := knownArtifact()
	p, _ := PrepareReplayPlan(e.now, e.c, e.a, e.d, e.q, e.p)
	if c, err := VerifyProtectedReplay(context.Background(), p, false); err == nil || c != (Candidate{}) {
		t.Fatal("no approved native direct route accepted")
	}
}
