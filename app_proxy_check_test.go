package main

import (
	"net/http"
	"net/http/httptest"
	"sync/atomic"
	"testing"
	"time"
)

func TestExplicitProxyCheckDoesNotSaveOrFollowRedirects(t *testing.T) {
	var requests atomic.Int32
	proxy := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		requests.Add(1)
		if r.Method != http.MethodHead || r.Header.Get("Authorization") != "" || r.Header.Get("Cookie") != "" {
			t.Error("unexpected request metadata")
		}
		switch r.URL.Path {
		case "/ok":
			w.WriteHeader(http.StatusNoContent)
		case "/redirect":
			http.Redirect(w, r, "http://local.invalid/ok", http.StatusFound)
		case "/timeout":
			<-r.Context().Done()
		default:
			w.WriteHeader(http.StatusBadGateway)
		}
	}))
	defer proxy.Close()
	for _, test := range []struct {
		proxy, path, want string
		timeout           time.Duration
	}{
		{proxy.URL, "/ok", "success", time.Second},
		{proxy.URL, "/redirect", "failed", time.Second},
		{proxy.URL, "/error", "failed", time.Second},
		{proxy.URL, "/timeout", "timeout", 100 * time.Millisecond},
		{"http://user:secret@127.0.0.1:99", "/ok", "invalid", time.Second},
		{"file:///invalid", "/ok", "invalid", time.Second},
		{proxy.URL + "?token=private", "/ok", "invalid", time.Second},
	} {
		if got := testProxyConnection(test.proxy, "http://local.invalid"+test.path, test.timeout); got != test.want {
			t.Errorf("%s: got %s; want %s", test.path, got, test.want)
		}
	}
	if got := requests.Load(); got != 4 {
		t.Fatalf("expected four proxy-only requests, got %d", got)
	}
}
