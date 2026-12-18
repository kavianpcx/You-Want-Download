package downloader

import (
	"context"
	"errors"
	"net"
	"net/http"
	"net/netip"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/browserhandoff"
)

const browserHandoffTTL = 5 * time.Minute
const browserHandoffLimit = 32

var browserHandoffID = regexp.MustCompile(`^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$`)
var errBrowserHandoff = errors.New("browser handoff could not be verified")

type browserTransferPin struct {
	URL    string
	ETag   string
	Digest string
	Size   int64
}

func (p browserTransferPin) valid() bool {
	link, err := validateURL(p.URL)
	return err == nil && link == p.URL && strings.HasPrefix(link, "https://") &&
		!strings.ContainsAny(link, "?#\\") && p.Size > 0 &&
		trustedMirrorDigest(p.Digest) && p.Digest != strings.Repeat("0", 64) && validRefreshETag(p.ETag) && len(p.ETag) <= 256
}

type browserPreparation struct {
	Transaction string
	Browser     browserhandoff.BrowserIdentity
	DownloadID  int64
	Created     time.Time
	Pin         browserTransferPin
	Directory   string
	FileName    string
	Stage       string
	JobID       string
	Approval    BrowserApproval
}

// BrowserCancellation is a native trusted-controller fact, not a Browser
// inbox message schema. A future caller must obtain the desktop user's
// explicit final approval of this transaction and observe the exact same
// extension-owned browser item after the actual cancel call.
type BrowserApproval struct {
	Token      string
	ApprovedAt time.Time
}

type BrowserCancellation struct {
	Transaction                                                                             string
	Browser                                                                                 browserhandoff.BrowserIdentity
	DownloadID                                                                              int64
	URL                                                                                     string
	ApprovedAt, CancelledAt                                                                 time.Time
	ByExtension, CancelCallSucceeded, InterruptedEvent, TerminalUserCancelled, CannotResume bool
	ApprovalToken                                                                           string
}

// PrepareBrowserHandoff durably reserves the exact replayable artifact and
// preferred local target. It makes no GET, creates no job and never signals
// the scheduler. No JSON or public bridge method may call this entry point.
func (e *Engine) PrepareBrowserHandoff(tx string, browser browserhandoff.BrowserIdentity, browserID int64, source browserhandoff.Candidate, directory, name string) error {
	now := time.Now().UTC()
	if !source.PreparedFor(now, browser, browserID) {
		return errBrowserHandoff
	}
	return e.prepareBrowserHandoff(now, browserPreparation{
		Transaction: tx, Browser: browser, DownloadID: browserID,
		Pin:       browserTransferPin{URL: source.URL, ETag: source.ETag, Digest: source.Digest(), Size: source.Size},
		Directory: directory, FileName: name,
	})
}

func (e *Engine) prepareBrowserHandoff(now time.Time, requested browserPreparation) error {
	if !browserHandoffID.MatchString(requested.Transaction) || !requested.Pin.valid() ||
		requested.Browser.Instance == "" || requested.Browser.Profile == "" || requested.DownloadID < 0 ||
		!filepath.IsAbs(requested.Directory) || requested.FileName == "" || cleanName(requested.FileName) != requested.FileName {
		return errBrowserHandoff
	}
	requested.Directory = filepath.Clean(requested.Directory)
	info, err := os.Stat(requested.Directory)
	if err != nil || !info.IsDir() {
		return errBrowserHandoff
	}
	return e.queueChange(func() error {
		if !browserHandoffNetworkAllowed(e.settings, requested.Pin.URL) {
			return errBrowserHandoff
		}
		var keep []browserPreparation
		for _, existing := range e.browserPreparations {
			if existing.Transaction == requested.Transaction {
				if existing.Pin != requested.Pin || existing.Browser != requested.Browser ||
					existing.DownloadID != requested.DownloadID || existing.Directory != requested.Directory ||
					existing.FileName != requested.FileName || existing.Stage == "aborted" ||
					(existing.Stage != "committed" && !now.Before(existing.Created.Add(browserHandoffTTL))) {
					return errBrowserHandoff
				}
				return nil
			}
			if now.Sub(existing.Created) < 24*time.Hour {
				keep = append(keep, existing)
			}
		}
		if len(keep) >= browserHandoffLimit {
			return errBrowserHandoff
		}
		if _, err := e.targetForAddLocked(requested.Directory, requested.FileName, requested.Pin.URL, ""); err != nil {
			return err
		}
		old := e.browserPreparations
		requested.Created, requested.Stage = now, "prepared"
		e.browserPreparations = append(keep, requested)
		if err := e.saveLocked(); err != nil {
			e.browserPreparations = old
			return err
		}
		return nil
	})
}

// ApproveBrowserHandoff is for a trusted desktop-controller confirmation
// handler only. Neither an extension message nor prepared state grants it.
func (e *Engine) ApproveBrowserHandoff(tx string, browser browserhandoff.BrowserIdentity, browserID int64) (BrowserApproval, error) {
	return e.approveBrowserHandoff(time.Now().UTC(), tx, browser, browserID)
}

func (e *Engine) approveBrowserHandoff(now time.Time, tx string, browser browserhandoff.BrowserIdentity, browserID int64) (BrowserApproval, error) {
	var approval BrowserApproval
	err := e.queueChange(func() error {
		for i, old := range e.browserPreparations {
			if old.Transaction != tx || old.Browser != browser || old.DownloadID != browserID ||
				now.Before(old.Created) || !now.Before(old.Created.Add(browserHandoffTTL)) {
				continue
			}
			if old.Stage == "approved" {
				approval = old.Approval
				return nil
			}
			if old.Stage != "prepared" || !browserHandoffNetworkAllowed(e.settings, old.Pin.URL) {
				return errBrowserHandoff
			}
			if _, err := e.targetForAddLocked(old.Directory, old.FileName, old.Pin.URL, ""); err != nil {
				return err
			}
			approval = BrowserApproval{Token: newID(), ApprovedAt: now}
			e.browserPreparations[i].Stage, e.browserPreparations[i].Approval = "approved", approval
			if err := e.saveLocked(); err != nil {
				e.browserPreparations[i] = old
				approval = BrowserApproval{}
				return err
			}
			return nil
		}
		return errBrowserHandoff
	})
	return approval, err
}

func (e *Engine) AbortBrowserHandoff(tx string) error {
	return e.queueChange(func() error {
		for i, old := range e.browserPreparations {
			if old.Transaction != tx || old.Stage == "committed" {
				continue
			}
			if old.Stage == "aborted" {
				return nil
			}
			e.browserPreparations[i].Stage = "aborted"
			if err := e.saveLocked(); err != nil {
				e.browserPreparations[i] = old
				return err
			}
			return nil
		}
		return errBrowserHandoff
	})
}

// CommitBrowserHandoff atomically stores the pinned desktop job and receipt
// before releasing the scheduler. Returns the same ID on acknowledged replay.
func (e *Engine) CommitBrowserHandoff(proof BrowserCancellation) (string, error) {
	return e.commitBrowserHandoff(time.Now().UTC(), proof)
}

func (e *Engine) commitBrowserHandoff(now time.Time, proof BrowserCancellation) (string, error) {
	if !proof.ByExtension || !proof.CancelCallSucceeded || !proof.InterruptedEvent || !proof.TerminalUserCancelled || !proof.CannotResume ||
		len(proof.ApprovalToken) != 32 || proof.ApprovedAt.IsZero() || proof.CancelledAt.Before(proof.ApprovedAt) || proof.CancelledAt.After(now) ||
		!browserHandoffID.MatchString(proof.Transaction) {
		return "", errBrowserHandoff
	}
	var id string
	created := false
	err := e.queueChange(func() error {
		for i, old := range e.browserPreparations {
			if old.Transaction != proof.Transaction {
				continue
			}
			if old.DownloadID != proof.DownloadID || old.Browser != proof.Browser || old.Pin.URL != proof.URL ||
				old.Approval.Token != proof.ApprovalToken || !old.Approval.ApprovedAt.Equal(proof.ApprovedAt) ||
				proof.ApprovedAt.Before(old.Created) || !proof.CancelledAt.Before(old.Created.Add(browserHandoffTTL)) {
				return errBrowserHandoff
			}
			if old.Stage == "committed" {
				id = old.JobID
				return nil
			}
			if old.Stage != "approved" || !now.Before(old.Created.Add(browserHandoffTTL)) || !old.Pin.valid() ||
				!browserHandoffNetworkAllowed(e.settings, old.Pin.URL) {
				return errBrowserHandoff
			}
			id = strings.ReplaceAll(proof.Transaction, "-", "")
			if _, err := e.findLocked(id); err == nil {
				return errBrowserHandoff
			}
			target, err := e.targetForAddLocked(old.Directory, old.FileName, old.Pin.URL, "")
			if err != nil {
				return err
			}
			pin := old.Pin
			size := pin.Size
			job := &Job{ID: id, URL: pin.URL, FileName: filepath.Base(target), Directory: old.Directory, Target: target,
				Status: "queued", CreatedAt: now.Format(time.RFC3339), SHA256: pin.Digest, Total: &size,
				Validator: pin.ETag, BrowserPin: &pin}
			setNewTransferLayout(job)
			oldJobs := e.jobs
			e.jobs = append([]*Job{job}, e.jobs...)
			e.browserPreparations[i].Stage, e.browserPreparations[i].JobID = "committed", id
			if err := e.saveLocked(); err != nil {
				e.browserPreparations[i] = old
				e.jobs = oldJobs
				return err
			}
			created = true
			return nil
		}
		return errBrowserHandoff
	})
	if err != nil {
		return "", err
	}
	if created {
		e.broadcast()
		e.kick()
	}
	return id, nil
}

var blockedPublicNetworks = []netip.Prefix{
	netip.MustParsePrefix("0.0.0.0/8"), netip.MustParsePrefix("100.64.0.0/10"),
	netip.MustParsePrefix("192.0.0.0/24"), netip.MustParsePrefix("192.0.2.0/24"),
	netip.MustParsePrefix("198.18.0.0/15"), netip.MustParsePrefix("198.51.100.0/24"),
	netip.MustParsePrefix("203.0.113.0/24"), netip.MustParsePrefix("240.0.0.0/4"),
}

func dialPublicBrowserOrigin(ctx context.Context, network, address string) (net.Conn, error) {
	host, port, err := net.SplitHostPort(address)
	if err != nil || port != "443" {
		return nil, errBrowserHandoff
	}
	addrs, err := net.DefaultResolver.LookupNetIP(ctx, "ip4", host)
	if err != nil || len(addrs) == 0 {
		return nil, errBrowserHandoff
	}
	// The initial implementation is IPv4 only. Reject the entire lookup on
	// any non-public result rather than trying an ambiguous mixed answer.
	for _, addr := range addrs {
		if !addr.Is4() || !addr.IsGlobalUnicast() || addr.IsPrivate() {
			return nil, errBrowserHandoff
		}
		for _, prefix := range blockedPublicNetworks {
			if prefix.Contains(addr) {
				return nil, errBrowserHandoff
			}
		}
	}
	dialer := net.Dialer{Timeout: 10 * time.Second, KeepAlive: 30 * time.Second}
	for _, addr := range addrs {
		conn, err := dialer.DialContext(ctx, network, net.JoinHostPort(addr.String(), port))
		if err == nil {
			return conn, nil
		}
	}
	return nil, errBrowserHandoff
}

type browserPinnedRoundTrip struct {
	base http.RoundTripper
	pin  browserTransferPin
}

func (t browserPinnedRoundTrip) RoundTrip(req *http.Request) (*http.Response, error) {
	if !t.pin.valid() || req.URL.String() != t.pin.URL || req.Method != http.MethodGet ||
		req.Body != nil || req.Header.Get("Authorization") != "" || req.Header.Get("Cookie") != "" ||
		req.Header.Get("Referer") != "" || req.Header.Get("Proxy-Authorization") != "" {
		return nil, errBrowserHandoff
	}
	copy := req.Clone(req.Context())
	copy.Header.Set("If-Match", t.pin.ETag)
	copy.Header.Set("Accept-Encoding", "identity")
	res, err := t.base.RoundTrip(copy)
	if err != nil {
		return nil, err
	}
	etag := res.Header.Values("ETag")
	valid := len(etag) == 1 && etag[0] == t.pin.ETag && res.Header.Get("Set-Cookie") == "" &&
		res.Header.Get("Vary") == "" && !res.Uncompressed &&
		(res.Header.Get("Content-Encoding") == "" || res.Header.Get("Content-Encoding") == "identity")
	switch res.StatusCode {
	case http.StatusOK:
		valid = valid && res.ContentLength == t.pin.Size && res.Header.Get("Content-Range") == ""
	case http.StatusPartialContent:
		start, end, size, ok := parseContentRange(res.Header.Get("Content-Range"))
		valid = valid && ok && size == t.pin.Size && res.ContentLength == end-start+1
	default:
		valid = false
	}
	if !valid {
		res.Body.Close()
		return nil, errBrowserHandoff
	}
	return res, nil
}

func browserHandoffNetworkAllowed(settings Settings, raw string) bool {
	// This limited path cannot fall back to ordinary multi-route/proxy
	// behavior. Respect the user's configured route by leaving it unsupported.
	if settings.ProxyURL != "" || settings.NetworkMode != "system" {
		return false
	}
	for _, name := range []string{"HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"} {
		if os.Getenv(name) != "" {
			return false
		}
	}
	return raw != ""
}

func (e *Engine) downloadPinnedBrowserHandoff(ctx context.Context, j *Job, settings Settings) error {
	pin := *j.BrowserPin
	if !pin.valid() || j.URL != pin.URL || j.SHA256 != pin.Digest || j.MirrorURL != "" ||
		!browserHandoffNetworkAllowed(settings, pin.URL) {
		return errBrowserHandoff
	}
	transport := &http.Transport{
		DialContext: dialPublicBrowserOrigin, DisableCompression: true, ForceAttemptHTTP2: true,
		TLSHandshakeTimeout: 15 * time.Second, ResponseHeaderTimeout: 30 * time.Second,
		IdleConnTimeout: 30 * time.Second, MaxIdleConnsPerHost: 4,
	}
	defer transport.CloseIdleConnections()
	client := &http.Client{Transport: browserPinnedRoundTrip{base: transport, pin: pin},
		CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	return e.downloadWithRoutes(ctx, j, settings, []downloadRoute{{client: client, label: "Pinned browser handoff"}})
}
