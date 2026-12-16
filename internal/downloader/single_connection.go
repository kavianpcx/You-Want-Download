package downloader

import (
	"context"
	"errors"
	"fmt"
	"net/http"
	"path/filepath"
	"strings"
	"time"
)

var errOfferSingleConnection = errors.New("server rejected multi-connection requests; a single connection is available")

func originalPartPath(j *Job, i int) string {
	return filepath.Join(j.Directory, fmt.Sprintf(".ywd-%s-%d.part", j.ID, i))
}

func batchRejected(err error) bool {
	var response transferHTTPError
	if !errors.As(err, &response) || response.expected != http.StatusPartialContent {
		return false
	}
	// Do not probe a host that explicitly asked us to wait.
	if response.retryAfter != "" {
		return false
	}
	switch response.status {
	case 200, 400, 403, 405, 416, 429, 501, 503:
		return true
	}
	return false
}

func (e *Engine) probePlain(ctx context.Context, client *http.Client, url string) (*int64, string, error) {
	res, err := e.clientRequest(ctx, client, http.MethodGet, url, nil)
	if err != nil {
		return nil, "", err
	}
	defer res.Body.Close()
	if res.StatusCode != http.StatusOK {
		return nil, "", transferHTTPError{status: res.StatusCode, retryAfter: res.Header.Get("Retry-After")}
	}
	if encoding := res.Header.Get("Content-Encoding"); encoding != "" && !strings.EqualFold(encoding, "identity") {
		return nil, "", errors.New("compressed HTTP response cannot be downloaded safely")
	}
	if looksLikeWebPage(res.Header) {
		return nil, "", errors.New("server returned a web page instead of the download")
	}
	tag := strongValidator(res.Header)
	if res.ContentLength < 0 {
		return nil, tag, nil
	}
	n := res.ContentLength
	return &n, tag, nil
}

func looksLikeWebPage(h http.Header) bool {
	return strings.HasPrefix(strings.ToLower(h.Get("Content-Type")), "text/html") && h.Get("Content-Disposition") == ""
}

func (e *Engine) canDownloadPlain(ctx context.Context, client *http.Client, url string, size *int64, validator string) bool {
	probe, cancel := context.WithTimeout(ctx, 8*time.Second)
	defer cancel()
	n, tag, err := e.probePlain(probe, client, url)
	return err == nil && ctx.Err() == nil && (n == nil || size == nil || *n == *size) && (tag == "" || validator == "" || tag == validator)
}

func (e *Engine) RetrySingleConnection(id string) error {
	err := e.queueChange(func() error {
		j, err := e.findLocked(id)
		if err != nil {
			return err
		}
		if _, active := e.active[id]; active || j.Status != "error" || j.QueueHeld || !j.SingleConnectionOffer || j.SingleConnection || j.MirrorURL != "" {
			return errors.New("a single-connection retry is no longer available")
		}
		old := *j
		j.SingleConnection, j.SingleConnectionOffer, j.Connections = true, false, 1
		j.PreviousParts = len(j.Parts)
		j.Parts, j.Downloaded, j.Speed = nil, 0, 0
		j.Status, j.Error, j.ScheduledAt = "queued", "", ""
		j.QueueRetryAt, j.QueueRetryCount = "", 0
		if err := e.saveLocked(); err != nil {
			*j = old
			return err
		}
		return nil
	})
	if err == nil {
		e.broadcast()
		e.kick()
	}
	return err
}
