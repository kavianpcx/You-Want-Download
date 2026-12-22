package downloader

import (
	"context"
	"errors"
	"net/http"
	"os"
	"strings"

	"github.com/kavianpcx/You-Want-Download/internal/media"
)

var (
	errMediaRouting = errors.New("resolved media requires the verified direct system route; custom proxies and combined adapters are not supported for resolved media")
	errMediaRelink  = errors.New("resolved media links cannot be replaced or mirrored; resolve the media again to add a new download")
)

// PublicMedia jobs carry this boundary for their entire lifetime, including
// retries and resumes. Do not silently override an existing network preference.
func validatePublicMediaTransfer(raw string, settings Settings) error {
	if settings.NetworkMode != "system" || settings.ProxyURL != "" {
		return errMediaRouting
	}
	for _, name := range []string{"HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"} {
		if os.Getenv(name) != "" {
			return errMediaRouting
		}
	}
	return media.ValidatePublicMediaURL(raw)
}

// All probes, range fetches and fallback requests for a resolver-derived job
// use the same guarded media transport. This rechecks routing after restart
// and keeps ordinary user-entered file links on their existing route.
func (e *Engine) downloadPublicMedia(ctx context.Context, job *Job, settings Settings) error {
	if !validExpectedMediaBytes(job.PublicMedia, job.ExpectedMediaBytes) {
		return errExpectedMediaBytes
	}
	if job.BrowserCapture != nil {
		return errMediaRelink
	}
	if job.BrowserPin != nil || job.MirrorURL != "" || job.DirectRefresh {
		return errMediaRelink
	}
	if err := validatePublicMediaTransfer(job.URL, settings); err != nil {
		return err
	}
	client := media.NewPublicMediaClient()
	if job.ExpectedMediaBytes > 0 {
		client.Transport = &mediaBoundedTransport{base: client.Transport, expected: job.ExpectedMediaBytes}
	}
	defer client.CloseIdleConnections()
	return e.downloadWithRoutes(ctx, job, settings, []downloadRoute{{client: client, label: "Verified public media route"}})
}

var errExpectedMediaBytes = errors.New("guarded media input must have a known admitted size of at most 8 GiB")

const maxExpectedMediaBytes int64 = 8 << 30

func validExpectedMediaBytes(public bool, n int64) bool {
	return n == 0 || public && n > 0 && n <= maxExpectedMediaBytes
}

// Optional exact-size admission for durable processing inputs. Reject an
// oversized or unknown successful response before exposing its body to the
// existing transfer engine; ordinary public-media direct downloads without
// a processing plan retain the original behavior.
type mediaBoundedTransport struct {
	base     http.RoundTripper
	expected int64
}

func (t *mediaBoundedTransport) CloseIdleConnections() {
	if tr, ok := t.base.(interface{ CloseIdleConnections() }); ok {
		tr.CloseIdleConnections()
	}
}
func (t *mediaBoundedTransport) RoundTrip(req *http.Request) (*http.Response, error) {
	if t.expected <= 0 || t.expected > maxExpectedMediaBytes {
		return nil, errExpectedMediaBytes
	}
	res, err := t.base.RoundTrip(req)
	if err != nil {
		return nil, err
	}
	if res.StatusCode != http.StatusOK && res.StatusCode != http.StatusPartialContent {
		return res, nil
	}
	invalid := false
	if enc := res.Header.Get("Content-Encoding"); enc != "" && !strings.EqualFold(enc, "identity") {
		invalid = true
	}
	if res.StatusCode == http.StatusOK {
		invalid = invalid || res.ContentLength != t.expected || res.Header.Get("Content-Range") != ""
	} else {
		a, b, total, ok := parseContentRange(res.Header.Get("Content-Range"))
		invalid = invalid || len(res.Header.Values("Content-Range")) != 1 || !ok || total != t.expected || res.ContentLength != b-a+1
	}
	if invalid {
		if res.Body != nil {
			_ = res.Body.Close()
		}
		return nil, errExpectedMediaBytes
	}
	return res, nil
}
