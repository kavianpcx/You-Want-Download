package media

import (
	"context"
	"crypto/rand"
	"crypto/subtle"
	"encoding/base64"
	"encoding/hex"
	"io"
	"net"
	"net/http"
	"net/url"
	"strings"
	"time"
)

// extractorProxy provides a short-lived, local, public-only transport for a
// trusted explicitly selected extractor. HTTP(S) downloads remain in the main
// engine. This is not a general-purpose proxy or a sandbox for untrusted binaries.
func extractorProxy(ctx context.Context) (string, func(), error) {
	l, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		return "", nil, err
	}
	var secret [16]byte
	if _, err := rand.Read(secret[:]); err != nil {
		l.Close()
		return "", nil, err
	}
	token := hex.EncodeToString(secret[:])
	expected := "Basic " + base64.StdEncoding.EncodeToString([]byte("ywd:"+token))
	proxyCtx, cancel := context.WithCancel(ctx)
	t := publicTransport()
	handler := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if subtle.ConstantTimeCompare([]byte(r.Header.Get("Proxy-Authorization")), []byte(expected)) != 1 {
			w.Header().Set("Proxy-Authenticate", `Basic realm="YWD media"`)
			http.Error(w, "proxy authorization required", http.StatusProxyAuthRequired)
			return
		}
		if r.Method == http.MethodConnect {
			host, port, e := net.SplitHostPort(r.Host)
			if e != nil || port != "443" || !publicURL(&url.URL{Scheme: "https", Host: net.JoinHostPort(host, port)}) {
				http.Error(w, "destination unavailable", http.StatusForbidden)
				return
			}
			remote, e := publicDial(proxyCtx, "tcp", r.Host)
			if e != nil {
				http.Error(w, "destination unavailable", http.StatusBadGateway)
				return
			}
			defer remote.Close()
			hijack, ok := w.(http.Hijacker)
			if !ok {
				http.Error(w, "connection unavailable", http.StatusInternalServerError)
				return
			}
			client, rw, e := hijack.Hijack()
			if e != nil {
				return
			}
			defer client.Close()
			_ = client.SetDeadline(time.Now().Add(45 * time.Second))
			_ = remote.SetDeadline(time.Now().Add(45 * time.Second))
			closed := context.AfterFunc(proxyCtx, func() { client.Close(); remote.Close() })
			defer closed()
			if _, e = rw.WriteString("HTTP/1.1 200 Connection Established\r\n\r\n"); e != nil {
				return
			}
			if e = rw.Flush(); e != nil {
				return
			}
			// Buffered bytes after CONNECT are part of the tunnel.
			done := make(chan struct{})
			go func() { _, _ = io.Copy(remote, rw); remote.Close(); client.Close(); close(done) }()
			_, _ = io.Copy(client, remote)
			remote.Close()
			client.Close()
			<-done
			return
		}
		if r.Method != http.MethodGet && r.Method != http.MethodHead && r.Method != http.MethodPost {
			http.Error(w, "method unavailable", http.StatusMethodNotAllowed)
			return
		}
		if r.URL.Scheme != "http" || !publicURL(r.URL) {
			http.Error(w, "destination unavailable", http.StatusForbidden)
			return
		}
		out := r.Clone(proxyCtx)
		out.RequestURI = ""
		out.Host = out.URL.Host
		// Disallow supplied secrets and hop-by-hop request headers.
		for _, h := range []string{"Proxy-Authorization", "Proxy-Connection", "Cookie", "Authorization", "Connection", "Keep-Alive", "TE", "Trailer", "Transfer-Encoding", "Upgrade"} {
			out.Header.Del(h)
		}
		if r.ContentLength > 1<<20 {
			http.Error(w, "request too large", http.StatusRequestEntityTooLarge)
			return
		}
		out.Body = http.MaxBytesReader(w, out.Body, 1<<20)
		rsp, e := t.RoundTrip(out)
		if e != nil {
			http.Error(w, "destination unavailable", http.StatusBadGateway)
			return
		}
		defer rsp.Body.Close()
		for k, vs := range rsp.Header {
			if strings.EqualFold(k, "Set-Cookie") || strings.EqualFold(k, "Connection") {
				continue
			}
			for _, v := range vs {
				w.Header().Add(k, v)
			}
		}
		w.WriteHeader(rsp.StatusCode)
		_, _ = io.Copy(w, io.LimitReader(rsp.Body, 16<<20))
	})
	srv := &http.Server{Handler: handler, ReadHeaderTimeout: 4 * time.Second, ReadTimeout: 8 * time.Second, WriteTimeout: 45 * time.Second, MaxHeaderBytes: 64 << 10}
	go func() { _ = srv.Serve(l) }()
	stop := context.AfterFunc(proxyCtx, func() { srv.Close(); t.CloseIdleConnections() })
	return "http://ywd:" + token + "@" + l.Addr().String(), func() { cancel(); stop(); srv.Close(); t.CloseIdleConnections() }, nil
}
