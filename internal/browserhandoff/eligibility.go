// Package browserhandoff validates replay evidence for an explicitly opted-in
// browser-created download. It does not collect webRequest events, grant
// permissions, make network calls, cancel downloads, or commit a desktop job.
package browserhandoff

import (
	"crypto/sha256"
	"encoding/hex"
	"net"
	"net/http"
	"net/url"
	"regexp"
	"slices"
	"strconv"
	"strings"
	"time"
)

const maxEvidenceAge = 30 * time.Second

type BrowserIdentity struct {
	Instance string // extension-generated identity, not server-provided
	Profile  string
}

type DownloadFact struct {
	Browser   BrowserIdentity
	ID        int64
	Started   time.Time
	URL       string
	FinalURL  string
	State     string
	Danger    string
	Incognito bool
}

type RequestFact struct {
	Browser    BrowserIdentity
	DownloadID int64
	RequestID  string
	Time       time.Time
	URL        string
	Method     string
	Headers    http.Header
	// AllHeaders requires confirmation that privileged observation (including
	// extraHeaders) covered the exact request. An empty map alone is not proof.
	// ExactBinding means the privileged collector has independent evidence
	// that this is precisely the request for this download, not a URL+time
	// heuristic. Shared URLs or overlapping candidates are not conclusive.
	ExactBinding bool
	AllHeaders   bool
	BodyObserved bool
	Redirected   bool
	FromCache    bool
}

type ResponseFact struct {
	RequestID  string
	At         time.Time
	Status     int
	Headers    http.Header
	Redirected bool
	FromCache  bool
}

// TrustedArtifact must come from an independent, locally trusted artifact
// catalogue, never from the browser item or the origin's own response alone.
type TrustedArtifact struct {
	Origin string
	URL    string
	Size   int64
	SHA256 [sha256.Size]byte
}

// Consent is scoped to one browser/profile and exact permitted origin. It
// must come from an explicit application-controlled setting; callers must
// not deserialize external browser packet booleans as user consent.
type Consent struct {
	Granted bool
	Browser BrowserIdentity
	Origin  string
}

// ReplayFact comes from a credential-free conditional HEAD sent by the local
// desktop validator. The transport must disable redirects and cookie jars,
// use normal verified TLS, and restrict routing to the explicit approved
// artifact origin. This fact is not itself proof that a future GET will work.
type ReplayFact struct {
	URL                                                    string
	At                                                     time.Time
	VerifiedTLS, CredentialFree, NoRedirect, PublicRouting bool
	IfMatch                                                string
	Status                                                 int
	Headers                                                http.Header
}

type Candidate struct {
	URL, ETag string
	Size      int64
	SHA256    [sha256.Size]byte
	// Observe-only eligibility. The downloader must enforce the same If-Match
	// and approved origin/no-redirect policy on the actual GET and validate the
	// complete SHA-256 before publication. This cannot authorize cancellation.
	observed         time.Time
	browser          BrowserIdentity
	downloadID       int64
	sealedArtifact   TrustedArtifact
	sealedETag       string
	nativeVerified   bool
	evidenceDeadline time.Time
}

type Result string

const (
	MayPrepare     Result = "may-prepare"
	MayProbe       Result = "may-probe"
	NoConsent      Result = "no-consent"
	Unsupported    Result = "unsupported"
	Uncorrelated   Result = "uncorrelated"
	Stale          Result = "stale"
	Untrusted      Result = "untrusted-artifact"
	Representation Result = "representation-mismatch"
)

var hostLabel = regexp.MustCompile(`^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$`)

func strictPublicURL(raw string) (string, bool) {
	if len(raw) > 2048 || strings.ContainsAny(raw, "?#\\") ||
		strings.ContainsFunc(raw, func(r rune) bool { return r <= 32 || r >= 127 }) {
		return "", false
	}
	u, err := url.Parse(raw)
	if err != nil || u.Scheme != "https" || u.User != nil || u.Opaque != "" ||
		u.Path == "" || u.Path == "/" || u.Port() != "" || u.Host != strings.ToLower(u.Host) ||
		net.ParseIP(u.Host) != nil || !strings.Contains(u.Host, ".") ||
		u.RawPath != "" || strings.HasSuffix(u.Host, ".localhost") ||
		strings.HasSuffix(u.Host, ".local") || strings.HasSuffix(u.Host, ".internal") {
		return "", false
	}
	for _, label := range strings.Split(u.Host, ".") {
		if !hostLabel.MatchString(label) {
			return "", false
		}
	}
	// This is URL syntax, not a DNS/public-routing check. The trusted network
	// validator independently constrains routing and never probes URLs based
	// solely on this function.
	return "https://" + u.Host, u.String() == raw
}

func fresh(ref, now time.Time) bool {
	return !ref.IsZero() && !ref.After(now) && now.Sub(ref) <= maxEvidenceAge
}

func headerValues(headers http.Header, name string) []string {
	var values []string
	for k, v := range headers {
		if strings.EqualFold(k, name) {
			values = append(values, v...)
		}
	}
	return values
}

func forbiddenRequest(h http.Header) bool {
	for raw, v := range h {
		name := strings.ToLower(raw)
		if len(v) == 0 {
			return true
		}
		// Prefer a short positive list so custom service headers cannot be
		// interpreted as proof of a credential-free replay.
		if !slices.Contains([]string{"accept", "accept-encoding", "accept-language", "cache-control",
			"connection", "dnt", "host", "pragma", "priority", "sec-fetch-dest", "sec-fetch-mode",
			"sec-fetch-site", "sec-fetch-user", "sec-gpc", "sec-ch-ua", "sec-ch-ua-mobile",
			"sec-ch-ua-platform", "upgrade-insecure-requests", "user-agent"}, name) {
			return true
		}
	}
	return false
}

func strongETag(s string) bool {
	if len(s) < 3 || len(s) > 256 || s[0] != '"' || s[len(s)-1] != '"' {
		return false
	}
	return !strings.ContainsFunc(s[1:len(s)-1], func(r rune) bool { return r <= 32 || r >= 127 || r == '"' })
}

func representation(headers http.Header, size int64) (string, bool) {
	if size <= 0 {
		return "", false
	}
	for _, forbidden := range []string{"Vary", "Content-Range", "Set-Cookie", "Location", "Transfer-Encoding"} {
		if len(headerValues(headers, forbidden)) > 0 {
			return "", false
		}
	}
	enc := headerValues(headers, "Content-Encoding")
	etags := headerValues(headers, "ETag")
	lengths := headerValues(headers, "Content-Length")
	if len(enc) > 0 && (len(enc) != 1 || !strings.EqualFold(enc[0], "identity")) {
		return "", false
	}
	if len(etags) != 1 || len(lengths) != 1 || !strongETag(etags[0]) ||
		lengths[0] != strconv.FormatInt(size, 10) {
		return "", false
	}
	return etags[0], true
}

// AssessReplay is an observation-only last gate, after the caller has
// separately correlated one exact webRequest stream to one download. Chrome
// exposes no authoritative RequestID↔DownloadItem.ID mapping. Ambiguous
// matches must never be supplied to this function as exact correlation.
// ReplayPlan is a private sealed authority to check only HEAD metadata
// for one exact, independently trusted representation. It cannot be filled
// from a browser JSON URL. Go callers must provide locally authorized consent
// and actual independently correlated privileged browser observations.
type ReplayPlan struct {
	artifact   TrustedArtifact
	tag        string
	browser    BrowserIdentity
	downloadID int64
	responseAt time.Time
	deadline   time.Time
}

// PrepareReplayPlan stops before HTTP. Even success allows only a protected
// conditional HEAD, never cancellation or a desktop body transfer.
func PrepareReplayPlan(now time.Time, consent Consent, artifact TrustedArtifact, download DownloadFact,
	request RequestFact, response ResponseFact) (ReplayPlan, Result) {
	var zero ReplayPlan
	if !consent.Granted || consent.Browser.Instance == "" || consent.Browser.Profile == "" ||
		consent.Browser != download.Browser {
		return zero, NoConsent
	}
	origin, safe := strictPublicURL(download.URL)
	if !safe || consent.Origin != origin || download.Incognito || download.ID < 0 ||
		download.State != "in_progress" || download.Danger != "safe" ||
		download.URL != download.FinalURL || request.Redirected || response.Redirected ||
		request.FromCache || response.FromCache || request.Method != "GET" || !request.AllHeaders ||
		request.BodyObserved || forbiddenRequest(request.Headers) {
		return zero, Unsupported
	}
	if !request.ExactBinding || request.RequestID == "" || request.RequestID != response.RequestID ||
		request.Browser != download.Browser || request.DownloadID != download.ID ||
		request.URL != download.URL {
		return zero, Uncorrelated
	}
	if !fresh(download.Started, now) || !fresh(request.Time, now) || !fresh(response.At, now) ||
		response.At.Before(request.Time) {
		return zero, Stale
	}
	if artifact.Origin != origin || artifact.URL != download.URL || artifact.Size <= 0 ||
		artifact.SHA256 == ([sha256.Size]byte{}) {
		return zero, Untrusted
	}
	if response.Status != http.StatusOK {
		return zero, Representation
	}
	browserTag, ok := representation(response.Headers, artifact.Size)
	if !ok {
		return zero, Representation
	}
	deadline := download.Started.Add(maxEvidenceAge)
	for _, at := range []time.Time{request.Time, response.At} {
		if at.Add(maxEvidenceAge).Before(deadline) {
			deadline = at.Add(maxEvidenceAge)
		}
	}
	return ReplayPlan{artifact: artifact, tag: browserTag, browser: download.Browser, downloadID: download.ID,
		responseAt: response.At, deadline: deadline}, MayProbe
}

// AssessReplay describes an observation comparison only. External
// ReplayFact fields do not seal a Candidate for a desktop preparation.
func AssessReplay(now time.Time, consent Consent, artifact TrustedArtifact, download DownloadFact,
	request RequestFact, response ResponseFact, replay ReplayFact) (Candidate, Result) {
	plan, status := PrepareReplayPlan(now, consent, artifact, download, request, response)
	if status != MayProbe {
		return Candidate{}, status
	}
	return plan.assess(now, replay)
}

func (p ReplayPlan) assess(now time.Time, replay ReplayFact) (Candidate, Result) {
	if replay.URL != p.artifact.URL {
		return Candidate{}, Uncorrelated
	}
	if now.After(p.deadline) || !fresh(replay.At, now) || replay.At.Before(p.responseAt) {
		return Candidate{}, Stale
	}
	if replay.Status != http.StatusOK || !replay.VerifiedTLS || !replay.CredentialFree || !replay.NoRedirect || !replay.PublicRouting {
		return Candidate{}, Representation
	}
	tag, ok := representation(replay.Headers, p.artifact.Size)
	if !ok || tag != p.tag || replay.IfMatch != p.tag {
		return Candidate{}, Representation
	}
	return Candidate{URL: p.artifact.URL, ETag: p.tag, Size: p.artifact.Size, SHA256: p.artifact.SHA256,
		observed: now, evidenceDeadline: p.deadline, browser: p.browser, downloadID: p.downloadID, sealedArtifact: p.artifact, sealedETag: p.tag}, MayPrepare
}

func (c Candidate) Digest() string { return hex.EncodeToString(c.SHA256[:]) }

// PreparedFor binds the evidence to a specific browser download and time.
// A JSON-decoded Candidate cannot satisfy this check.
func (c Candidate) PreparedFor(now time.Time, browser BrowserIdentity, id int64) bool {
	return c.nativeVerified && fresh(c.observed, now) && now.Before(c.evidenceDeadline) && c.browser == browser && c.downloadID == id &&
		c.URL == c.sealedArtifact.URL && c.Size == c.sealedArtifact.Size &&
		c.SHA256 == c.sealedArtifact.SHA256 && c.ETag == c.sealedETag &&
		browser.Instance != "" && browser.Profile != "" && id >= 0
}
