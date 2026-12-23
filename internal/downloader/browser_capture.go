package downloader

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"mime"
	"net/http"
	"os"
	"strings"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/browserinbox"
	"github.com/kavianpcx/You-Want-Download/internal/media"
)

const captureReceiptLimit = 2048
const captureReceiptTTL = 7 * 24 * time.Hour

var errCaptureSource = errors.New("captured file could not be independently verified; use the browser if it requires credentials, a redirect or another network route")
var errCaptureRelink = errors.New("captured file's verified source cannot be replaced or mirrored; add a separate download")

type BrowserCapturePin struct {
	ID         string `json:"id"`
	URL        string `json:"url"`
	Length     int64  `json:"length"`
	ETag       string `json:"etag,omitempty"`
	MIME       string `json:"mime,omitempty"`
	Attachment bool   `json:"attachment,omitempty"`
}

func (p BrowserCapturePin) valid() bool {
	return browserinbox.ValidCaptureID(p.ID) && browserinbox.ValidCaptureURL(p.URL) && p.Length > 0 && p.Length <= 9007199254740991 &&
		(p.ETag == "" || browserinbox.StrongCaptureETag(p.ETag)) && (p.MIME == "" || browserinbox.ValidCaptureMIME(p.MIME)) &&
		!browserinbox.CaptureUnsafeMIME(p.MIME) && (p.Attachment || browserinbox.CaptureBinaryMIME(p.MIME))
}

type BrowserCaptureProof struct {
	pin        BrowserCapturePin
	approvedAt time.Time
}
type browserCaptureAdmission struct {
	ID     string    `json:"id"`
	JobID  string    `json:"jobId"`
	Digest string    `json:"digest"`
	At     time.Time `json:"at"`
}

func captureDigest(raw string) string {
	d := sha256.Sum256([]byte(raw))
	return hex.EncodeToString(d[:])
}
func (r browserCaptureAdmission) valid() bool {
	job, err := hex.DecodeString(r.JobID)
	digest, derr := hex.DecodeString(r.Digest)
	return browserinbox.ValidCaptureID(r.ID) && err == nil && len(job) == 16 && derr == nil && len(digest) == 32 && !r.At.IsZero() && time.Until(r.At) <= time.Minute
}
func (e *Engine) captureReceiptLocked(id, raw string) (string, bool, error) {
	for _, r := range e.browserCaptureAdmissions {
		if r.ID == id {
			if r.Digest != captureDigest(raw) {
				return "", false, errCaptureSource
			}
			return r.JobID, true, nil
		}
	}
	return "", false, nil
}
func (e *Engine) BrowserCaptureReceipt(c browserinbox.CaptureReview) (string, bool) {
	e.mu.Lock()
	defer e.mu.Unlock()
	id, ok, err := e.captureReceiptLocked(c.ID, c.URL)
	return id, ok && err == nil
}
func validateCaptureRoute(raw string, s Settings) error {
	if !browserinbox.ValidCaptureURL(raw) || s.NetworkMode != "system" || s.ProxyURL != "" {
		return errCaptureSource
	}
	for _, name := range []string{"HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"} {
		if os.Getenv(name) != "" {
			return errCaptureSource
		}
	}
	return nil
}
func captureResponseMetadata(res *http.Response) (string, bool, error) {
	if res == nil || len(res.Header.Values("Set-Cookie")) != 0 || len(res.Header.Values("Vary")) != 0 ||
		res.Header.Get("WWW-Authenticate") != "" || res.Header.Get("Proxy-Authenticate") != "" ||
		strings.Contains(strings.ToLower(res.Header.Get("Cache-Control")), "private") ||
		strings.Contains(strings.ToLower(res.Header.Get("Cache-Control")), "no-store") {
		return "", false, errCaptureSource
	}
	for _, field := range []string{"ETag", "Content-Type", "Content-Disposition", "Content-Encoding", "Content-Range"} {
		if len(res.Header.Values(field)) > 1 {
			return "", false, errCaptureSource
		}
	}
	typ := ""
	if raw := res.Header.Get("Content-Type"); raw != "" {
		var err error
		typ, _, err = mime.ParseMediaType(raw)
		if err != nil {
			return "", false, errCaptureSource
		}
	}
	attachment := false
	if raw := res.Header.Get("Content-Disposition"); raw != "" {
		disposition, _, err := mime.ParseMediaType(raw)
		if err != nil {
			return "", false, errCaptureSource
		}
		attachment = strings.EqualFold(disposition, "attachment")
	}
	if browserinbox.CaptureUnsafeMIME(typ) || !attachment && !browserinbox.CaptureBinaryMIME(typ) {
		return "", false, errCaptureSource
	}
	if encoding := res.Header.Get("Content-Encoding"); encoding != "" && !strings.EqualFold(encoding, "identity") {
		return "", false, errCaptureSource
	}
	return typ, attachment, nil
}
func (e *Engine) VerifyBrowserCapture(ctx context.Context, c browserinbox.CaptureReview) (BrowserCaptureProof, error) {
	e.mu.Lock()
	s := e.settings
	e.mu.Unlock()
	if err := validateCaptureRoute(c.URL, s); err != nil {
		return BrowserCaptureProof{}, err
	}
	client, err := media.PublicBrowserFileClient(c.URL)
	if err != nil {
		return BrowserCaptureProof{}, errCaptureSource
	}
	defer client.CloseIdleConnections()
	child, cancel := context.WithTimeout(ctx, 8*time.Second)
	defer cancel()
	req, err := http.NewRequestWithContext(child, http.MethodHead, c.URL, nil)
	if err != nil {
		return BrowserCaptureProof{}, errCaptureSource
	}
	req.Header.Set("Accept-Encoding", "identity")
	req.Header.Set("User-Agent", "YouWantDownload/0.6")
	res, err := client.Do(req)
	if err != nil {
		return BrowserCaptureProof{}, errCaptureSource
	}
	defer res.Body.Close()
	return assessCaptureHEAD(c, res, time.Now().UTC())
}
func assessCaptureHEAD(c browserinbox.CaptureReview, res *http.Response, now time.Time) (BrowserCaptureProof, error) {
	if res == nil || res.StatusCode != http.StatusOK || res.ContentLength != c.Length || c.Length <= 0 {
		return BrowserCaptureProof{}, errCaptureSource
	}
	typ, attachment, err := captureResponseMetadata(res)
	if err != nil || c.MIME != "" && c.MIME != typ || c.Attachment && !attachment {
		return BrowserCaptureProof{}, errCaptureSource
	}
	etag := res.Header.Get("ETag")
	if !browserinbox.StrongCaptureETag(etag) {
		etag = ""
	}
	if c.ETag != "" && c.ETag != etag {
		return BrowserCaptureProof{}, errCaptureSource
	}
	pin := BrowserCapturePin{ID: c.ID, URL: c.URL, Length: c.Length, ETag: etag, MIME: typ, Attachment: attachment}
	if !pin.valid() {
		return BrowserCaptureProof{}, errCaptureSource
	}
	return BrowserCaptureProof{pin: pin, approvedAt: now}, nil
}
func (e *Engine) AddBrowserCapture(c browserinbox.CaptureReview, proof BrowserCaptureProof, arg AddRequest) (string, error) {
	if existing, ok := e.BrowserCaptureReceipt(c); ok {
		return existing, nil
	}
	if !proof.pin.valid() || proof.pin.ID != c.ID || proof.pin.URL != c.URL || proof.pin.Length != c.Length ||
		time.Since(proof.approvedAt) > 30*time.Second || time.Until(proof.approvedAt) > time.Second ||
		arg.URL != "" && arg.URL != c.URL || arg.PublicMedia || arg.MediaIdentity != "" || arg.ScheduledAt != "" {
		return "", errCaptureSource
	}
	arg.URL = c.URL
	return e.add(arg, &proof.pin)
}
func (e *Engine) downloadCapturedBrowserFile(ctx context.Context, j *Job, s Settings) error {
	p := j.BrowserCapture
	if p == nil || !p.valid() || p.URL != j.URL || j.BrowserPin != nil || j.PublicMedia || j.MirrorURL != "" || j.DirectRefresh {
		return errCaptureSource
	}
	if err := validateCaptureRoute(p.URL, s); err != nil {
		return err
	}
	client, err := media.PublicBrowserFileClient(p.URL)
	if err != nil {
		return errCaptureSource
	}
	client.Transport = &capturePinnedTransport{base: client.Transport, pin: *p}
	defer client.CloseIdleConnections()
	return e.downloadWithRoutes(ctx, j, s, []downloadRoute{{client: client, label: "Anonymous captured file"}})
}

type capturePinnedTransport struct {
	base http.RoundTripper
	pin  BrowserCapturePin
}

func (t *capturePinnedTransport) CloseIdleConnections() {
	if tr, ok := t.base.(interface{ CloseIdleConnections() }); ok {
		tr.CloseIdleConnections()
	}
}
func (t *capturePinnedTransport) RoundTrip(req *http.Request) (*http.Response, error) {
	if req.URL.String() != t.pin.URL {
		return nil, errCaptureSource
	}
	request := req.Clone(req.Context())
	if t.pin.ETag != "" {
		request.Header.Set("If-Match", t.pin.ETag)
	}
	res, err := t.base.RoundTrip(request)
	if err != nil {
		return nil, err
	}
	if res.StatusCode != http.StatusOK && res.StatusCode != http.StatusPartialContent {
		return res, nil
	}
	typ, attachment, err := captureResponseMetadata(res)
	invalid := err != nil || typ != t.pin.MIME || t.pin.Attachment && !attachment || t.pin.ETag != "" && res.Header.Get("ETag") != t.pin.ETag
	if res.StatusCode == http.StatusOK {
		invalid = invalid || res.ContentLength != t.pin.Length
	} else {
		_, _, total, ok := parseContentRange(res.Header.Get("Content-Range"))
		invalid = invalid || !ok || total != t.pin.Length
	}
	if invalid {
		res.Body.Close()
		return nil, errCaptureSource
	}
	return res, nil
}
