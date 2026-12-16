package downloader

import (
	"context"
	"errors"
	"fmt"
	"net"
	"net/http"
	"net/url"
	"slices"
	"strings"
	"time"
)

const MaxAdapters = 32

type downloadRoute struct {
	client *http.Client
	label  string
}

// NetworkLink is an active IPv4 adapter, including eligible VPN adapters.
type NetworkLink struct {
	ID      string `json:"id"`
	Label   string `json:"label"`
	Address string `json:"address"`
	Index   int    `json:"index"`
	ip      net.IP
}

func AvailableLinks() []NetworkLink {
	all, err := net.Interfaces()
	if err != nil {
		return []NetworkLink{}
	}
	result := []NetworkLink{}
	for _, iface := range all {
		if iface.Flags&net.FlagUp == 0 || iface.Flags&net.FlagLoopback != 0 {
			continue
		}
		addrs, err := iface.Addrs()
		if err != nil {
			continue
		}
		for _, a := range addrs {
			ip, _, err := net.ParseCIDR(a.String())
			if err != nil || ip.To4() == nil || !ip.IsGlobalUnicast() || ip.IsLinkLocalUnicast() {
				continue
			}
			ip = ip.To4()
			result = append(result, NetworkLink{ID: iface.Name, Label: fmt.Sprintf("%s · %s", iface.Name, ip.String()), Address: ip.String(), Index: iface.Index, ip: ip})
			break
		}
	}
	return result
}

// Route identities include the currently assigned address and interface index.
type routeIdentity struct {
	id, address string
	index       int
}

func linkIdentities(links []NetworkLink) []routeIdentity {
	result := make([]routeIdentity, len(links))
	for i, link := range links {
		result[i] = routeIdentity{strings.ToLower(link.ID), link.Address, link.Index}
	}
	return result
}

func selectedLinks(settings Settings, all []NetworkLink) []NetworkLink {
	if settings.NetworkMode != "combine" {
		return nil
	}
	links := all
	if len(settings.Interfaces) > 0 {
		links = make([]NetworkLink, 0, len(settings.Interfaces))
		for _, name := range settings.Interfaces {
			for _, candidate := range all {
				if strings.EqualFold(candidate.ID, name) {
					links = append(links, candidate)
					break
				}
			}
		}
	}
	return links[:min(len(links), MaxAdapters)]
}

// A brief, bounded refresh covers handoffs without repeatedly retrying server
// responses or forcing unrestricted routes when a manual adapter filter is set.
func retryChangedLinks(ctx context.Context, settings Settings, discover func() []NetworkLink, run func([]NetworkLink) error) error {
	before := selectedLinks(settings, discover())
	err := run(before)
	if err == nil || ctx.Err() != nil || settings.ProxyURL != "" || !routeMayHaveChanged(err) {
		return err
	}
	tick := time.NewTicker(250 * time.Millisecond)
	defer tick.Stop()
	wait := time.NewTimer(3 * time.Second)
	defer wait.Stop()
	beforeIDs := linkIdentities(before)
	for {
		current := selectedLinks(settings, discover())
		if len(current) > 0 && !slices.Equal(beforeIDs, linkIdentities(current)) {
			if ctx.Err() != nil {
				return ctx.Err()
			}
			// The engine re-probes the server and validates existing bytes before resuming.
			return run(current)
		}
		select {
		case <-ctx.Done():
			return ctx.Err()
		case <-wait.C:
			return err
		case <-tick.C:
		}
	}
}

var errNoActiveAdapters = errors.New("no eligible IPv4 network adapter is active; reconnect or check Settings → Connection")

func routeMayHaveChanged(err error) bool {
	var network *net.OpError
	var response transferHTTPError
	if errors.As(err, &response) {
		return false
	}
	_, temporarilyFailed := queueRetryWait(err, 0, time.Now())
	return errors.Is(err, errNoActiveAdapters) || errors.As(err, &network) || temporarilyFailed
}

func (e *Engine) clientsFor(settings Settings) ([]downloadRoute, func(), error) {
	var links []NetworkLink
	if settings.NetworkMode == "combine" {
		links = selectedLinks(settings, AvailableLinks())
	}
	return e.clientsForLinks(settings, links)
}

// Clone per route before installing its dialer. A cloned Go transport may
// inherit an ALPN list that advertises h2; the HTTP/2 handler must be configured
// to match that list. Let net/http build both together, with HTTP/1.1 fallback.
func newDownloadTransport(base *http.Transport) *http.Transport {
	t := base.Clone()
	t.TLSNextProto = nil
	if t.TLSClientConfig != nil {
		t.TLSClientConfig.NextProtos = nil
	}
	t.Protocols = new(http.Protocols)
	t.Protocols.SetHTTP1(true)
	t.Protocols.SetHTTP2(true)
	t.ForceAttemptHTTP2 = true
	return t
}

func (e *Engine) clientsForLinks(settings Settings, links []NetworkLink) ([]downloadRoute, func(), error) {
	var proxy func(*http.Request) (*url.URL, error)
	if settings.NetworkMode == "combine" && settings.ProxyURL != "" {
		return nil, nil, errors.New("combine mode requires a direct connection; remove the proxy or select System default")
	}
	if settings.ProxyURL != "" {
		u, err := url.Parse(settings.ProxyURL)
		if err != nil {
			return nil, nil, err
		}
		proxy = http.ProxyURL(u)
	} else if settings.NetworkMode != "combine" {
		proxy = http.ProxyFromEnvironment
	}
	makeClient := func(link *NetworkLink) (*http.Client, *http.Transport) {
		dialer := &net.Dialer{Timeout: 15 * time.Second, KeepAlive: 30 * time.Second}
		if link != nil {
			dialer.LocalAddr = &net.TCPAddr{IP: link.ip}
			dialer.Control = bindInterfaceControl(link.Index)
		}
		transport := newDownloadTransport(http.DefaultTransport.(*http.Transport))
		transport.Proxy = proxy
		transport.DialContext = dialer.DialContext
		if link != nil {
			transport.DialContext = func(ctx context.Context, _, addr string) (net.Conn, error) {
				return dialer.DialContext(ctx, "tcp4", addr)
			}
		}
		transport.MaxIdleConnsPerHost = MaxConnections + 2
		transport.ResponseHeaderTimeout = 25 * time.Second
		transport.DisableCompression = true
		client := &http.Client{Transport: transport, CheckRedirect: func(r *http.Request, via []*http.Request) error {
			if len(via) >= 8 || (r.URL.Scheme != "http" && r.URL.Scheme != "https") {
				return errors.New("unsafe redirect")
			}
			return nil
		}}
		return client, transport
	}
	if settings.NetworkMode == "combine" && len(links) == 0 {
		return nil, nil, errNoActiveAdapters
	}
	clients := []downloadRoute{}
	transports := []*http.Transport{}
	if len(links) == 0 {
		client, tr := makeClient(nil)
		clients = append(clients, downloadRoute{client: client, label: "System default"})
		transports = append(transports, tr)
	} else {
		for i := range links {
			client, tr := makeClient(&links[i])
			clients = append(clients, downloadRoute{client: client, label: links[i].Label})
			transports = append(transports, tr)
		}
	}
	clean := func() {
		for _, tr := range transports {
			tr.CloseIdleConnections()
		}
	}
	return clients, clean, nil
}
