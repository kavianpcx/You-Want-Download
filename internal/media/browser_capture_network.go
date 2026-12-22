package media

import (
	"errors"
	"net/http"
	"net/url"
	"time"
)

// PublicBrowserFileClient is an anonymous, public-only connection policy for
// pre-navigation browser file captures. Unlike media-only plans it permits
// explicitly selected plain HTTP links. It never follows redirects or
// changes the exact URL; publicTransport resolves and pins all dialed IPs.
func PublicBrowserFileClient(raw string) (*http.Client, error) {
	u, err := url.Parse(raw)
	if err != nil || !publicURL(u) || u.RawQuery != "" || u.Fragment != "" || u.ForceQuery || u.Port() != "" {
		return nil, errPublicOnly
	}
	t := publicTransport()
	t.DisableKeepAlives = false
	t.DisableCompression = true
	t.ForceAttemptHTTP2 = true
	t.MaxIdleConnsPerHost = 66
	t.IdleConnTimeout = 30 * time.Second
	t.ResponseHeaderTimeout = 25 * time.Second
	return &http.Client{Transport: &exactBrowserFileTransport{url: raw, t: t}, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}, nil
}

type exactBrowserFileTransport struct {
	url string
	t   *http.Transport
}

func (t *exactBrowserFileTransport) RoundTrip(req *http.Request) (*http.Response, error) {
	if req.URL == nil || req.URL.String() != t.url || req.Method != http.MethodHead && req.Method != http.MethodGet || req.Host != "" && req.Host != req.URL.Host {
		return nil, errors.New("captured file identity changed")
	}
	for _, h := range []string{"Authorization", "Cookie", "Proxy-Authorization", "Referer"} {
		if req.Header.Get(h) != "" {
			return nil, errors.New("captured file requests must be anonymous")
		}
	}
	return t.t.RoundTrip(req)
}
func (t *exactBrowserFileTransport) CloseIdleConnections() { t.t.CloseIdleConnections() }
