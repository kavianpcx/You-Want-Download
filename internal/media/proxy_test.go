package media

import (
	"context"
	"io"
	"net/http"
	"net/url"
	"strings"
	"testing"
	"time"
)

func TestExtractorProxyRejectsUnauthenticatedAndLocalTargets(t *testing.T) {
	ctx, cancel := context.WithTimeout(context.Background(), 3*time.Second)
	defer cancel()
	raw, stop, e := extractorProxy(ctx)
	if e != nil {
		t.Fatalf("cannot start controlled loopback proxy: %v", e)
	}
	defer stop()
	u, e := url.Parse(raw)
	if e != nil {
		t.Fatal(e)
	}
	if u.User == nil {
		t.Fatal("unauthenticated proxy")
	}
	noauth := *u
	noauth.User = nil
	untrusted := &http.Client{Transport: &http.Transport{Proxy: http.ProxyURL(&noauth)}, Timeout: time.Second}
	rsp, e := untrusted.Get("http://127.0.0.1/secret")
	if e != nil {
		t.Fatal(e)
	}
	rsp.Body.Close()
	if rsp.StatusCode != 407 {
		t.Fatalf("missing auth status %d", rsp.StatusCode)
	}
	trusted := &http.Client{Transport: &http.Transport{Proxy: http.ProxyURL(u)}, Timeout: time.Second}
	for _, raw := range []string{"http://127.0.0.1/secret", "http://example.local/secret", "http://169.254.169.254/secret", "http://example.com:8080/secret"} {
		rsp, e = trusted.Get(raw)
		if e != nil {
			t.Fatal(e)
		}
		b, _ := io.ReadAll(rsp.Body)
		rsp.Body.Close()
		if rsp.StatusCode != 403 || !strings.Contains(string(b), "unavailable") {
			t.Errorf("proxy did not reject %s: %d %q", raw, rsp.StatusCode, b)
		}
	}
	// HTTPS CONNECT is rejected before dialing or forwarding any local traffic.
	if rsp, e := trusted.Get("https://127.0.0.1/private"); e == nil {
		rsp.Body.Close()
		t.Fatal("proxy established private CONNECT")
	}
	stop()
	if rsp, e := trusted.Get("http://127.0.0.1/secret"); e == nil {
		rsp.Body.Close()
		t.Fatal("proxy remained open after stop")
	}
}
