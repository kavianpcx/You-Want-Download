package media

import (
	"bytes"
	"context"
	"encoding/base64"
	"errors"
	"image"
	_ "image/jpeg"
	_ "image/png"
	"io"
	"mime"
	"net"
	"net/http"
	"net/netip"
	"net/url"
	"strconv"
	"strings"
	"time"
)

var specialNetworks = []netip.Prefix{
	netip.MustParsePrefix("0.0.0.0/8"), netip.MustParsePrefix("100.64.0.0/10"), netip.MustParsePrefix("192.0.0.0/24"), netip.MustParsePrefix("192.0.2.0/24"), netip.MustParsePrefix("198.18.0.0/15"), netip.MustParsePrefix("198.51.100.0/24"), netip.MustParsePrefix("203.0.113.0/24"), netip.MustParsePrefix("240.0.0.0/4"), netip.MustParsePrefix("2001:db8::/32"), netip.MustParsePrefix("64:ff9b::/96"), netip.MustParsePrefix("64:ff9b:1::/48"), netip.MustParsePrefix("2002::/16"), netip.MustParsePrefix("2001::/32"),
}

func publicIP(a netip.Addr) bool {
	if a.Zone() != "" {
		return false
	}
	a = a.Unmap()
	if !a.IsGlobalUnicast() || a.IsPrivate() || a.IsLoopback() || a.IsLinkLocalUnicast() {
		return false
	}
	for _, p := range specialNetworks {
		if p.Contains(a) {
			return false
		}
	}
	return true
}
func publicURL(u *url.URL) bool {
	if u == nil || u.User != nil || (u.Scheme != "https" && u.Scheme != "http") || u.Hostname() == "" {
		return false
	}
	port := u.Port()
	if port != "" && (u.Scheme == "https" && port != "443" || u.Scheme == "http" && port != "80") {
		return false
	}
	h := strings.TrimSuffix(strings.ToLower(u.Hostname()), ".")
	if a, err := netip.ParseAddr(h); err == nil {
		return publicIP(a)
	}
	return strings.Contains(h, ".") && !belongs(h, "localhost") && !belongs(h, "local") && !belongs(h, "internal") && !belongs(h, "home.arpa")
}

var errPublicOnly = errors.New("media resolution uses only public HTTP(S) sources")

func publicDial(ctx context.Context, network, addr string) (net.Conn, error) {
	d := net.Dialer{Timeout: 4 * time.Second, KeepAlive: 15 * time.Second}
	return publicDialWith(ctx, network, addr, net.DefaultResolver.LookupNetIP, d.DialContext)
}

func publicDialWith(ctx context.Context, network, addr string, lookup func(context.Context, string, string) ([]netip.Addr, error), dial func(context.Context, string, string) (net.Conn, error)) (net.Conn, error) {
	h, p, err := net.SplitHostPort(addr)
	if err != nil || (p != "80" && p != "443") {
		return nil, errPublicOnly
	}
	ips, err := lookup(ctx, "ip", h)
	if err != nil {
		return nil, err
	}
	if len(ips) == 0 {
		return nil, errPublicOnly
	}
	// Fail on mixed public/private DNS results and dial the vetted literal IP,
	// never the original hostname. TLS still validates the original hostname.
	for _, ip := range ips {
		if !publicIP(ip) {
			return nil, errPublicOnly
		}
	}
	var last error
	for i, ip := range ips {
		if i >= 8 {
			break
		}
		if e := ctx.Err(); e != nil {
			return nil, e
		}
		c, e := dial(ctx, network, net.JoinHostPort(ip.String(), p))
		if e == nil {
			return c, nil
		}
		last = e
	}
	return nil, last
}
func publicTransport() *http.Transport {
	return &http.Transport{Proxy: nil, DialContext: publicDial, TLSHandshakeTimeout: 5 * time.Second, ResponseHeaderTimeout: 5 * time.Second, IdleConnTimeout: 5 * time.Second, DisableKeepAlives: true, MaxResponseHeaderBytes: 64 * 1024}
}
func defaultHTTPClient() *http.Client {
	return &http.Client{Transport: publicTransport(), Timeout: 8 * time.Second, CheckRedirect: func(req *http.Request, via []*http.Request) error {
		if len(via) > 4 || !publicURL(req.URL) || len(via) > 0 && via[len(via)-1].URL.Scheme == "https" && req.URL.Scheme != "https" {
			return errPublicOnly
		}
		req.Header.Del("Referer")
		return nil
	}}
}
func requestHead(ctx context.Context, c *http.Client, raw string) (http.Header, int, error) {
	req, err := http.NewRequestWithContext(ctx, http.MethodHead, raw, nil)
	if err != nil {
		return nil, 0, err
	}
	req.Header.Set("User-Agent", "YouWantDownload/0.4")
	req.Header.Set("Accept-Encoding", "identity")
	rsp, err := c.Do(req)
	if err != nil {
		return nil, 0, err
	}
	defer rsp.Body.Close()
	return rsp.Header, rsp.StatusCode, nil
}
func contentType(h http.Header) string {
	v, _, _ := mime.ParseMediaType(h.Get("Content-Type"))
	return strings.ToLower(v)
}
func contentLength(h http.Header) int64 {
	v, e := strconv.ParseInt(h.Get("Content-Length"), 10, 64)
	if e != nil || v < 0 {
		return 0
	}
	return v
}
func isManifest(t string) bool {
	return t == "application/vnd.apple.mpegurl" || t == "application/x-mpegurl" || t == "audio/mpegurl" || t == "audio/x-mpegurl" || t == "application/dash+xml"
}
func imageData(ctx context.Context, c *http.Client, raw string) string {
	// Only real image data from a metadata adapter is displayed. The renderer
	// never loads arbitrary remote URLs or SVG. Use a neutral placeholder if
	// transport, type, size or dimensions are unsupported.
	u, e := parseHTTP(raw)
	if e != nil || !publicURL(u) {
		return ""
	}
	req, e := http.NewRequestWithContext(ctx, http.MethodGet, raw, nil)
	if e != nil {
		return ""
	}
	// Wikimedia asks automated clients to identify themselves. A real
	// publisher thumbnail returned HTTP 403 to the default Go user agent
	// and HTTP 200 to our actual app identity. This is not a browser spoof
	// or a bypass: identify the application on official thumbnails only.
	// The existing public DNS, timeout, size, MIME and decode checks remain.
	if u.Scheme == "https" && (u.Host == "thumb.wikimedia.org" || u.Host == "upload.wikimedia.org") && strings.HasPrefix(u.Path, "/wikipedia/commons/thumb/") {
		req.Header.Set("User-Agent", "YouWantDownload/0.6.2 (https://github.com/kavianpcx/You-Want-Download)")
	}
	rsp, e := c.Do(req)
	if e != nil {
		return ""
	}
	defer rsp.Body.Close()
	if rsp.StatusCode != 200 {
		return ""
	}
	const maxImage = 1 << 20
	if rsp.ContentLength > maxImage {
		return ""
	}
	b, e := io.ReadAll(io.LimitReader(rsp.Body, maxImage+1))
	if e != nil || len(b) > maxImage {
		return ""
	}
	t := http.DetectContentType(b)
	if t != "image/png" && t != "image/jpeg" {
		return ""
	}
	cfg, _, e := image.DecodeConfig(bytes.NewReader(b))
	if e != nil || cfg.Width < 1 || cfg.Height < 1 || cfg.Width > 2048 || cfg.Height > 2048 {
		return ""
	}
	if _, _, e = image.Decode(bytes.NewReader(b)); e != nil {
		return ""
	}
	return "data:" + t + ";base64," + base64.StdEncoding.EncodeToString(b)
}

// ValidatePublicMediaURL checks URL syntax before a media-specific job is
// created. It is not a DNS check; every actual dial must also be vetted by
// NewPublicMediaClient. Ordinary explicitly entered file jobs do not use this
// restriction.
func ValidatePublicMediaURL(raw string) error {
	u, e := parseHTTP(raw)
	if e != nil || u.Scheme != "https" || !publicURL(u) {
		return errPublicOnly
	}
	return nil
}

// NewPublicMediaClient returns a no-proxy HTTPS-only client for durable
// media-specific download jobs. Its initial and redirected requests are checked,
// DNS is resolved and pinned on every new connection, and TLS authenticates the
// original hostname. Do not copy its transport into an unrestricted client.
// Timeouts for full body transfers are the caller's context responsibility.
func NewPublicMediaClient() *http.Client {
	t := publicTransport()
	t.DisableKeepAlives = false
	t.DisableCompression = true
	t.ForceAttemptHTTP2 = true
	t.MaxIdleConnsPerHost = 66
	t.IdleConnTimeout = 30 * time.Second
	t.ResponseHeaderTimeout = 25 * time.Second
	return &http.Client{Transport: playlistFixtureTransport(&mediaRoundTripper{t}), CheckRedirect: func(req *http.Request, via []*http.Request) error {
		if len(via) >= 8 || ValidatePublicMediaURL(req.URL.String()) != nil {
			return errPublicOnly
		}
		// Preserve ordinary Range headers but never leak a signed source URL,
		// user cookies, or credentials into redirect requests.
		req.Header.Del("Referer")
		req.Header.Del("Authorization")
		req.Header.Del("Cookie")
		req.Header.Del("Proxy-Authorization")
		return nil
	}}
}

type mediaRoundTripper struct{ t *http.Transport }

func (m *mediaRoundTripper) RoundTrip(req *http.Request) (*http.Response, error) {
	if ValidatePublicMediaURL(req.URL.String()) != nil || req.Method != http.MethodHead && req.Method != http.MethodGet {
		return nil, errPublicOnly
	}
	// Do not allow caller-supplied host overrides to change the TLS/HTTP identity.
	if req.Host != "" && req.Host != req.URL.Host {
		return nil, errPublicOnly
	}
	for _, h := range []string{"Authorization", "Cookie", "Proxy-Authorization"} {
		if req.Header.Get(h) != "" {
			return nil, errPublicOnly
		}
	}
	return m.t.RoundTrip(req)
}
func (m *mediaRoundTripper) CloseIdleConnections() { m.t.CloseIdleConnections() }
