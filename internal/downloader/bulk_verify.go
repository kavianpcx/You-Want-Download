package downloader

import (
	"context"
	"errors"
	"fmt"
	"net"
	"net/http"
	"net/netip"
	"net/url"
	"strings"
	"sync"
	"time"
)

const maxCheckLinks = 30

var checkingPasted = make(chan struct{}, 1)
var errUnsafeCheck = errors.New("Availability is only checked on public HTTP(S) hosts and standard ports.")

type resolveCheck func(context.Context, string) ([]netip.Addr, error)
type checkHead func(context.Context, *url.URL, netip.Addr, string) (int, string, error)
type PastedLinkProgress struct {
	Index int           `json:"index"`
	Row   PastedLinkRow `json:"row"`
}

func CheckPastedLinks(ctx context.Context, links []string, progress func(PastedLinkProgress)) ([]PastedLinkRow, error) {
	select {
	case checkingPasted <- struct{}{}:
		defer func() { <-checkingPasted }()
	default:
		return nil, errors.New("another availability check is already running")
	}
	return checkPastedLinks(ctx, links, func(ctx context.Context, host string) ([]netip.Addr, error) {
		return net.DefaultResolver.LookupNetIP(ctx, "ip", host+".")
	}, pinnedHead, progress)
}

func checkPastedLinks(ctx context.Context, links []string, resolve resolveCheck, head checkHead, progress func(PastedLinkProgress)) ([]PastedLinkRow, error) {
	if len(links) == 0 || len(links) > maxCheckLinks {
		return nil, fmt.Errorf("check 1–%d links at a time", maxCheckLinks)
	}
	ctx, cancel := context.WithTimeout(ctx, 18*time.Second)
	defer cancel()
	rows := reviewPastedRows(links)
	var wg sync.WaitGroup
	work := make(chan int)
	for i := 0; i < 4; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for idx := range work {
				rowCtx, cancelRow := context.WithTimeout(ctx, 5*time.Second)
				checkRow(rowCtx, &rows[idx], resolve, head)
				cancelRow()
				if progress != nil {
					progress(PastedLinkProgress{Index: idx, Row: rows[idx]})
				}
			}
		}()
	}
	for i := range rows {
		if rows[i].Status == "valid" {
			work <- i
		}
	}
	close(work)
	wg.Wait()
	return rows, nil
}

func checkRow(ctx context.Context, row *PastedLinkRow, resolve resolveCheck, head checkHead) {
	endpoint, err := url.Parse(row.URL)
	if err != nil {
		row.Status, row.Reason = "unknown", "The link could not be checked."
		return
	}
	for hop := 0; hop <= 3; hop++ {
		if ctx.Err() != nil {
			row.Status, row.Reason = "unknown", "The availability check timed out."
			return
		}
		ip, port, err := checkoutAddress(ctx, endpoint, resolve)
		if err != nil {
			row.Status = "unknown"
			if errors.Is(err, errUnsafeCheck) {
				row.Reason = errUnsafeCheck.Error()
			} else {
				row.Reason = "Could not resolve the public host."
			}
			return
		}
		code, location, err := head(ctx, endpoint, ip, port)
		if err != nil {
			row.Status, row.Reason = "unknown", "No usable HEAD response; the download was not tested."
			return
		}
		switch {
		case code >= 200 && code < 300:
			row.Status, row.Reason = "available", fmt.Sprintf("HEAD returned HTTP %d; the download was not tested.", code)
			return
		case code == http.StatusNotFound || code == http.StatusGone:
			row.Status, row.Reason = "unavailable", fmt.Sprintf("HEAD returned HTTP %d; the download was not tested.", code)
			return
		case isCheckRedirect(code) && location != "" && hop < 3:
			next, err := endpoint.Parse(location)
			if err != nil || next.User != nil || (endpoint.Scheme == "https" && next.Scheme == "http") {
				row.Status, row.Reason = "unknown", "The redirect could not be safely checked."
				return
			}
			endpoint = next
		default:
			row.Status, row.Reason = "unknown", fmt.Sprintf("HEAD returned HTTP %d; availability is not confirmed.", code)
			return
		}
	}
}

func isCheckRedirect(status int) bool {
	switch status {
	case 301, 302, 303, 307, 308:
		return true
	}
	return false
}

func checkoutAddress(ctx context.Context, u *url.URL, resolve resolveCheck) (netip.Addr, string, error) {
	var untrusted netip.Addr
	if u.User != nil || u.Opaque != "" || u.Hostname() == "" || len(u.String()) > 8192 {
		return untrusted, "", errUnsafeCheck
	}
	standard := ""
	switch u.Scheme {
	case "http":
		standard = "80"
	case "https":
		standard = "443"
	default:
		return untrusted, "", errUnsafeCheck
	}
	if u.Port() != "" && u.Port() != standard {
		return untrusted, "", errUnsafeCheck
	}
	host := strings.TrimSuffix(strings.ToLower(u.Hostname()), ".")
	if addr, err := netip.ParseAddr(host); err == nil {
		if !publicCheckIP(addr) {
			return untrusted, "", errUnsafeCheck
		}
		return addr.Unmap(), standard, nil
	}
	if !publicHostname(host) {
		return untrusted, "", errUnsafeCheck
	}
	addrs, err := resolve(ctx, host)
	if err != nil || len(addrs) == 0 {
		return untrusted, "", errors.New("host resolution failed")
	}
	var chosen netip.Addr
	for _, addr := range addrs {
		if !publicCheckIP(addr) {
			return untrusted, "", errUnsafeCheck
		}
		addr = addr.Unmap()
		if !chosen.IsValid() || (!chosen.Is4() && addr.Is4()) {
			chosen = addr
		}
	}
	return chosen, standard, nil
}

func publicHostname(host string) bool {
	if len(host) > 253 || !strings.Contains(host, ".") {
		return false
	}
	for _, suffix := range []string{"localhost", "local", "internal", "intranet", "lan", "home.arpa", "invalid", "test", "example", "onion"} {
		if host == suffix || strings.HasSuffix(host, "."+suffix) {
			return false
		}
	}
	for _, part := range strings.Split(host, ".") {
		if len(part) < 1 || len(part) > 63 || part[0] == '-' || part[len(part)-1] == '-' {
			return false
		}
		for _, ch := range part {
			if !((ch >= 'a' && ch <= 'z') || (ch >= '0' && ch <= '9') || ch == '-') {
				return false
			}
		}
	}
	// Numeric alternate forms must be valid IP literals; don't send them to DNS.
	return strings.IndexFunc(host, func(r rune) bool { return r >= 'a' && r <= 'z' }) >= 0
}

var blockedCheckIPs = []netip.Prefix{
	netip.MustParsePrefix("0.0.0.0/8"), netip.MustParsePrefix("10.0.0.0/8"),
	netip.MustParsePrefix("100.64.0.0/10"), netip.MustParsePrefix("127.0.0.0/8"),
	netip.MustParsePrefix("169.254.0.0/16"), netip.MustParsePrefix("172.16.0.0/12"),
	netip.MustParsePrefix("192.0.0.0/24"), netip.MustParsePrefix("192.0.2.0/24"),
	netip.MustParsePrefix("192.88.99.0/24"), netip.MustParsePrefix("192.168.0.0/16"),
	netip.MustParsePrefix("198.18.0.0/15"), netip.MustParsePrefix("198.51.100.0/24"),
	netip.MustParsePrefix("203.0.113.0/24"), netip.MustParsePrefix("224.0.0.0/4"),
	netip.MustParsePrefix("240.0.0.0/4"),
	netip.MustParsePrefix("2001::/23"), netip.MustParsePrefix("2001:db8::/32"),
	netip.MustParsePrefix("2002::/16"), netip.MustParsePrefix("3fff::/20"),
}
var globalV6Check = netip.MustParsePrefix("2000::/3")

func publicCheckIP(addr netip.Addr) bool {
	if !addr.IsValid() || addr.Zone() != "" {
		return false
	}
	addr = addr.Unmap()
	if !addr.IsGlobalUnicast() || (!addr.Is4() && !globalV6Check.Contains(addr)) {
		return false
	}
	for _, p := range blockedCheckIPs {
		if p.Contains(addr) {
			return false
		}
	}
	return true
}

func pinnedHead(ctx context.Context, u *url.URL, ip netip.Addr, port string) (int, string, error) {
	dial := &net.Dialer{Timeout: 3 * time.Second}
	return pinnedHeadWithDial(ctx, u, ip, port, dial.DialContext)
}

func pinnedHeadWithDial(ctx context.Context, u *url.URL, ip netip.Addr, port string, dial func(context.Context, string, string) (net.Conn, error)) (int, string, error) {
	// New private transport for every hop. It ignores proxy environment,
	// performs no secondary DNS and reuses no authenticated connection.
	expected := net.JoinHostPort(u.Hostname(), port)
	transport := &http.Transport{
		DialContext: func(ctx context.Context, network, address string) (net.Conn, error) {
			if !strings.EqualFold(address, expected) || !publicCheckIP(ip) {
				return nil, errUnsafeCheck
			}
			return dial(ctx, "tcp", net.JoinHostPort(ip.String(), port))
		},
		DisableKeepAlives: true, DisableCompression: true, MaxResponseHeaderBytes: 32768,
		TLSHandshakeTimeout: 3 * time.Second, ResponseHeaderTimeout: 4 * time.Second,
	}
	defer transport.CloseIdleConnections()
	req, err := http.NewRequestWithContext(ctx, http.MethodHead, u.String(), nil)
	if err != nil {
		return 0, "", err
	}
	req.Header.Set("User-Agent", "You Want Download Link Check")
	res, err := transport.RoundTrip(req)
	if err != nil {
		return 0, "", err
	}
	// A broken server may return a payload to HEAD. Never read or save it.
	_ = res.Body.Close()
	return res.StatusCode, res.Header.Get("Location"), nil
}
