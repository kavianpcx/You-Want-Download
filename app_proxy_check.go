package main

import (
	"context"
	"errors"
	"net"
	"net/http"
	"net/url"
	"strings"
	"time"
)

// TestProxyConnection tests the entered proxy only. It never saves settings or
// falls back to the direct connection or to the environment's proxy.
func (a *App) TestProxyConnection(raw string) string {
	return testProxyConnection(raw, "https://github.com/kavianpcx/You-Want-Download", 8*time.Second)
}

func testProxyConnection(raw, endpoint string, timeout time.Duration) string {
	proxy, err := url.Parse(strings.TrimSpace(raw))
	if err != nil || proxy.Hostname() == "" || proxy.User != nil || proxy.RawQuery != "" ||
		proxy.ForceQuery || proxy.Fragment != "" || (proxy.Path != "" && proxy.Path != "/") ||
		(proxy.Scheme != "http" && proxy.Scheme != "https" && proxy.Scheme != "socks5") {
		return "invalid"
	}
	transport := &http.Transport{Proxy: http.ProxyURL(proxy), DisableKeepAlives: true}
	defer transport.CloseIdleConnections()
	client := &http.Client{Transport: transport, Timeout: timeout,
		CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	req, err := http.NewRequest(http.MethodHead, endpoint, nil)
	if err != nil {
		return "failed"
	}
	req.Header.Set("User-Agent", "You Want Download")
	response, err := client.Do(req)
	if err != nil {
		var networkError net.Error
		if errors.Is(err, context.DeadlineExceeded) || (errors.As(err, &networkError) && networkError.Timeout()) {
			return "timeout"
		}
		return "failed"
	}
	defer response.Body.Close()
	if response.StatusCode >= 200 && response.StatusCode < 300 {
		return "success"
	}
	return "failed"
}
