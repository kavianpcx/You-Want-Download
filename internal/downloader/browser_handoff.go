package downloader

import (
	"context"
	"crypto/subtle"
	"errors"
	"net/http"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/browserhandoff"
)

const browserHandoffTTL = 5 * time.Minute
const browserHandoffLimit = 32
const browserHandoffRecoveryTTL = 24 * time.Hour

var browserHandoffID = regexp.MustCompile(`^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$`)
var errBrowserHandoff = errors.New("browser handoff could not be verified")

type browserTransferPin struct {
	URL    string
	ETag   string
	Digest string
	Size   int64
	Prefix browserOwnedPrefix `json:"prefix,omitempty"`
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
	StoppedAt   time.Time `json:"stoppedAt,omitempty"`
	Prefix      browserOwnedPrefix
}

type BrowserApproval struct {
	Token      string
	ApprovedAt time.Time
}

// BrowserCancellation is a trusted native-controller fact, not a browser
// inbox message schema. It requires explicit final desktop approval and
// observation of the exact extension-owned item after the actual cancel call.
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
			if now.Sub(existing.Created) < 24*time.Hour || existing.Prefix != (browserOwnedPrefix{}) {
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
			if !old.StoppedAt.IsZero() {
				return errBrowserHandoff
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
			if old.Prefix.Size != 0 && !old.Prefix.check(old.prefixJob(), old.Pin) {
				return errBrowserHandoff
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

// BrowserHandoffReadiness checks the exact durable approval before the
// trusted native controller may ask its browser to stop. It never schedules
// a transfer. CommittedJobID is the existing receipt after a lost response;
// it must never be treated as permission to act on a browser item again.
type BrowserHandoffReadiness struct {
	Ready          bool
	CommittedJobID string
	BrowserStopped bool
	ExpiresAt      time.Time
}

func (e *Engine) BrowserHandoffStatus(tx string, browser browserhandoff.BrowserIdentity, browserID int64, url string, approval BrowserApproval) (BrowserHandoffReadiness, error) {
	return e.browserHandoffStatus(time.Now().UTC(), tx, browser, browserID, url, approval)
}

func (e *Engine) browserHandoffStatus(now time.Time, tx string, browser browserhandoff.BrowserIdentity, browserID int64, url string, approval BrowserApproval) (BrowserHandoffReadiness, error) {
	if !browserHandoffID.MatchString(tx) || len(approval.Token) != 32 || approval.ApprovedAt.IsZero() {
		return BrowserHandoffReadiness{}, errBrowserHandoff
	}
	e.mu.Lock()
	defer e.mu.Unlock()
	for _, p := range e.browserPreparations {
		if p.Transaction != tx || p.Browser != browser || p.DownloadID != browserID || p.Pin.URL != url ||
			subtle.ConstantTimeCompare([]byte(p.Approval.Token), []byte(approval.Token)) != 1 ||
			!p.Approval.ApprovedAt.Equal(approval.ApprovedAt) {
			continue
		}
		if p.Stage == "committed" && p.JobID != "" {
			return BrowserHandoffReadiness{CommittedJobID: p.JobID}, nil
		}
		if !p.StoppedAt.IsZero() {
			if !now.Before(p.StoppedAt) && now.Before(p.Created.Add(browserHandoffRecoveryTTL)) {
				return BrowserHandoffReadiness{BrowserStopped: true}, nil
			}
			break
		}
		expiry := p.Created.Add(browserHandoffTTL)
		if p.Stage != "approved" || now.Before(approval.ApprovedAt) || !now.Before(expiry) ||
			!p.Pin.valid() || !browserHandoffNetworkAllowed(e.settings, p.Pin.URL) {
			break
		}
		info, err := os.Stat(p.Directory)
		if err != nil || !info.IsDir() {
			break
		}
		if _, err := e.targetForAddLocked(p.Directory, p.FileName, p.Pin.URL, ""); err != nil {
			break
		}
		if p.Prefix.Size != 0 && !p.Prefix.check(p.prefixJob(), p.Pin) {
			break
		}
		return BrowserHandoffReadiness{Ready: true, ExpiresAt: expiry}, nil
	}
	return BrowserHandoffReadiness{}, errBrowserHandoff
}

func (e *Engine) AbortBrowserHandoff(tx string) error {
	return e.queueChange(func() error {
		for i, old := range e.browserPreparations {
			if old.Transaction != tx || old.Stage == "committed" || !old.StoppedAt.IsZero() {
				continue
			}
			if old.Stage == "aborted" {
				return removeAbortedBrowserPrefix(old)
			}
			e.browserPreparations[i].Stage = "aborted"
			if err := e.saveLocked(); err != nil {
				e.browserPreparations[i] = old
				return err
			}
			return removeAbortedBrowserPrefix(old)
		}
		return errBrowserHandoff
	})
}

// RecordBrowserHandoffStop persists exact terminal evidence before a separate
// commit attempt. It does not create work or signal the scheduler. Only a
// trusted controller can use it; observing or pausing a browser is not enough.
func (e *Engine) RecordBrowserHandoffStop(proof BrowserCancellation) error {
	return e.recordBrowserHandoffStop(time.Now().UTC(), proof)
}

func (proof BrowserCancellation) validAt(now time.Time) bool {
	return proof.ByExtension && proof.CancelCallSucceeded && proof.InterruptedEvent &&
		proof.TerminalUserCancelled && proof.CannotResume && len(proof.ApprovalToken) == 32 &&
		!proof.ApprovedAt.IsZero() && !proof.CancelledAt.Before(proof.ApprovedAt) &&
		!proof.CancelledAt.After(now) && browserHandoffID.MatchString(proof.Transaction)
}

func (p browserPreparation) matchesStop(proof BrowserCancellation) bool {
	return p.Transaction == proof.Transaction && p.DownloadID == proof.DownloadID &&
		p.Browser == proof.Browser && p.Pin.URL == proof.URL &&
		subtle.ConstantTimeCompare([]byte(p.Approval.Token), []byte(proof.ApprovalToken)) == 1 &&
		p.Approval.ApprovedAt.Equal(proof.ApprovedAt) && !proof.ApprovedAt.Before(p.Created) &&
		proof.CancelledAt.Before(p.Created.Add(browserHandoffTTL)) &&
		(p.StoppedAt.IsZero() || p.StoppedAt.Equal(proof.CancelledAt))
}

func (e *Engine) recordBrowserHandoffStop(now time.Time, proof BrowserCancellation) error {
	if !proof.validAt(now) {
		return errBrowserHandoff
	}
	return e.queueChange(func() error {
		for i, old := range e.browserPreparations {
			if !old.matchesStop(proof) {
				continue
			}
			if !old.StoppedAt.IsZero() && (old.Stage == "approved" || old.Stage == "committed") {
				return nil
			}
			if old.Stage != "approved" || !now.Before(old.Created.Add(browserHandoffTTL)) {
				return errBrowserHandoff
			}
			e.browserPreparations[i].StoppedAt = proof.CancelledAt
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
	if !proof.validAt(now) {
		return "", errBrowserHandoff
	}
	var id string
	created := false
	err := e.queueChange(func() error {
		for i, old := range e.browserPreparations {
			if old.Transaction != proof.Transaction {
				continue
			}
			if !old.matchesStop(proof) {
				return errBrowserHandoff
			}
			if old.Stage == "committed" {
				id = old.JobID
				return nil
			}
			expiry := old.Created.Add(browserHandoffTTL)
			if !old.StoppedAt.IsZero() {
				expiry = old.Created.Add(browserHandoffRecoveryTTL)
			}
			if old.Stage != "approved" || !now.Before(expiry) || !old.Pin.valid() ||
				!browserHandoffNetworkAllowed(e.settings, old.Pin.URL) {
				return errBrowserHandoff
			}
			id = strings.ReplaceAll(proof.Transaction, "-", "")
			if _, err := e.findLocked(id); err == nil {
				return errBrowserHandoff
			}
			info, err := os.Stat(old.Directory)
			if err != nil || !info.IsDir() {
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
			if old.Prefix.Size != 0 {
				template := old.prefixJob()
				if !old.Prefix.check(template, pin) {
					return errBrowserHandoff
				}
				pin.Prefix = old.Prefix
				job.TempToken, job.Parts, job.Downloaded = template.TempToken, template.Parts, old.Prefix.Size
			} else {
				setNewTransferLayout(job)
			}
			oldJobs := e.jobs
			e.jobs = append([]*Job{job}, e.jobs...)
			e.browserPreparations[i].Stage, e.browserPreparations[i].JobID, e.browserPreparations[i].StoppedAt = "committed", id, proof.CancelledAt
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
	transport, err := browserhandoff.NewPinnedOriginTransport(pin.URL)
	if err != nil {
		return errBrowserHandoff
	}

	defer transport.CloseIdleConnections()
	if e.hasOwnedPrefixReceipt(j.ID) || pin.Prefix != (browserOwnedPrefix{}) {
		if !e.hasMatchingOwnedPrefixReceipt(j.ID, pin) {
			return errBrowserHandoff
		}
		return e.downloadOwnedBrowserPrefix(ctx, j, pin, transport)
	}
	client := &http.Client{Transport: browserPinnedRoundTrip{base: transport, pin: pin},
		CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	return e.downloadWithRoutes(ctx, j, settings, []downloadRoute{{client: client, label: "Pinned browser handoff"}})
}

// BrowserReplayPreparationTarget respects the active direct-route preference
// and chooses the normal desktop destination without scanning the job list.
func (e *Engine) BrowserReplayPreparationTarget(raw string) (string, string, bool) {
	e.mu.Lock()
	defer e.mu.Unlock()
	if e.closed || e.freezingForUpdate || !browserHandoffNetworkAllowed(e.settings, raw) {
		return "", "", false
	}
	name := cleanName(nameFromURL(raw))
	dir := e.settings.DownloadDirectory
	if e.settings.SeparatePrograms && e.settings.ProgramsDirectory != "" && isInstaller(name, raw) {
		dir = e.settings.ProgramsDirectory
	}
	return dir, name, filepath.IsAbs(dir)
}
