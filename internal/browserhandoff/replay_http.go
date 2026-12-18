package browserhandoff

import (
	"context"
	"crypto/tls"
	"errors"
	"net"
	"net/http"
	"net/netip"
	"net/url"
	"os"
	"strings"
	"time"
)

const replayTimeout = 8 * time.Second

var errProtectedReplay = errors.New("anonymous protected replay could not be verified")

var blockedPublicNetworks = []netip.Prefix{
	netip.MustParsePrefix("0.0.0.0/8"), netip.MustParsePrefix("100.64.0.0/10"),
	netip.MustParsePrefix("192.0.0.0/24"), netip.MustParsePrefix("192.0.2.0/24"),
	netip.MustParsePrefix("198.18.0.0/15"), netip.MustParsePrefix("198.51.100.0/24"),
	netip.MustParsePrefix("203.0.113.0/24"), netip.MustParsePrefix("240.0.0.0/4"),
}

func directReplayEnvironment() bool {
	for _, name := range []string{"HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"} {
		if os.Getenv(name) != "" {
			return false
		}
	}
	return true
}

func publicIPv4Only(addrs []netip.Addr) bool {
	if len(addrs) == 0 {
		return false
	}
	for _, addr := range addrs {
		if !addr.Is4() || !addr.IsGlobalUnicast() || addr.IsPrivate() {
			return false
		}
		for _, blocked := range blockedPublicNetworks {
			if blocked.Contains(addr) {
				return false
			}
		}
	}
	return true
}

// NewPinnedOriginTransport provides the direct, public-only connection
// boundary shared by preflight and the durable pinned downloader. It is
// NOT a URL eligibility API: callers must already hold an independent pin.
// The enclosing client must separately prohibit response redirects.
func NewPinnedOriginTransport(pinnedURL string) (*http.Transport, error) {
	if _, ok := strictPublicURL(pinnedURL); !ok || !directReplayEnvironment() {
		return nil, errProtectedReplay
	}
	pinned, err := url.Parse(pinnedURL)
	if err != nil {
		return nil, errProtectedReplay
	}
	hostname := pinned.Hostname()
	dialer := net.Dialer{Timeout: 8 * time.Second, KeepAlive: 30 * time.Second}
	return &http.Transport{
		// No environment proxy, credentials, or TLS exceptions.
		TLSClientConfig:    &tls.Config{MinVersion: tls.VersionTLS12},
		DisableCompression: true, ForceAttemptHTTP2: true,
		TLSHandshakeTimeout: 8 * time.Second, ResponseHeaderTimeout: 30 * time.Second,
		IdleConnTimeout: 30 * time.Second, MaxIdleConnsPerHost: 4, MaxResponseHeaderBytes: 32768,
		DialContext: func(ctx context.Context, _ string, address string) (net.Conn, error) {
			host, port, err := net.SplitHostPort(address)
			if err != nil || port != "443" || !strings.EqualFold(host, hostname) {
				return nil, errProtectedReplay
			}
			// Reject split/private results entirely. Dial the validated IP
			// address directly; no second lookup can change its destination.
			addrs, err := net.DefaultResolver.LookupNetIP(ctx, "ip4", hostname+".")
			if err != nil || !publicIPv4Only(addrs) {
				return nil, errProtectedReplay
			}
			for _, addr := range addrs {
				conn, err := dialer.DialContext(ctx, "tcp4", net.JoinHostPort(addr.String(), port))
				if err == nil {
					return conn, nil
				}
			}
			return nil, errProtectedReplay
		},
	}, nil
}

func (p ReplayPlan) alive(now time.Time) bool {
	origin, ok := strictPublicURL(p.artifact.URL)
	return ok && origin == p.artifact.Origin && p.artifact.Size > 0 && strongETag(p.tag) &&
		p.browser.Instance != "" && p.browser.Profile != "" && p.downloadID >= 0 && fresh(p.responseAt, now) && now.Before(p.deadline)
}

// VerifyProtectedReplay performs one credential-free conditional HEAD
// against the independently sealed public artifact. The native controller
// must independently grant this direct routing choice; extension JSON is
// not an authority. No GET, response-body read, redirect, or fallback occurs.
// Success permits preparation, not cancellation or an unverified desktop GET.
func VerifyProtectedReplay(ctx context.Context, plan ReplayPlan, directRouteApproved bool) (Candidate, error) {
	if !directRouteApproved || !plan.alive(time.Now().UTC()) {
		return Candidate{}, errProtectedReplay
	}
	client, err := NewPinnedOriginTransport(plan.artifact.URL)
	if err != nil {
		return Candidate{}, err
	}
	client.DisableKeepAlives = true
	client.ResponseHeaderTimeout = replayTimeout
	defer client.CloseIdleConnections()
	return verifyProtectedReplay(ctx, plan, client, time.Now)
}

func verifyProtectedReplay(ctx context.Context, plan ReplayPlan, transport http.RoundTripper, clock func() time.Time) (Candidate, error) {
	start := clock().UTC()
	if !plan.alive(start) || transport == nil {
		return Candidate{}, errProtectedReplay
	}
	requestCtx, cancel := context.WithTimeout(ctx, replayTimeout)
	defer cancel()
	req, err := http.NewRequestWithContext(requestCtx, http.MethodHead, plan.artifact.URL, nil)
	if err != nil {
		return Candidate{}, errProtectedReplay
	}
	req.Header.Set("If-Match", plan.tag)
	req.Header.Set("Accept-Encoding", "identity")
	req.Header.Set("User-Agent", "YouWantDownload protected metadata check")
	// RoundTrip observes the first response only; it has no redirect
	// handling or credential-adding cookie jar.
	res, err := transport.RoundTrip(req)
	if err != nil || res == nil {
		return Candidate{}, errProtectedReplay
	}
	if res.Body != nil {
		defer res.Body.Close()
	}
	now := clock().UTC()
	if requestCtx.Err() != nil || !plan.alive(now) || res.Uncompressed || len(res.TransferEncoding) > 0 ||
		res.ContentLength != plan.artifact.Size || res.TLS == nil || len(res.TLS.VerifiedChains) == 0 {
		return Candidate{}, errProtectedReplay
	}
	candidate, status := plan.assess(now, ReplayFact{
		URL: plan.artifact.URL, At: now, VerifiedTLS: true, CredentialFree: true, NoRedirect: true, PublicRouting: true,
		IfMatch: plan.tag, Status: res.StatusCode, Headers: res.Header,
	})
	if status != MayPrepare {
		return Candidate{}, errProtectedReplay
	}
	candidate.nativeVerified = true
	return candidate, nil
}
