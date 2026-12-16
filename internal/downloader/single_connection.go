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

type plainRetry struct {
	route     downloadRoute
	size      *int64
	validator string
}

func (*plainRetry) Error() string {
	return "server rejected range requests; retrying with one connection"
}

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

func (e *Engine) checkPlainRetry(ctx context.Context, route downloadRoute, url string, size *int64, validator string) *plainRetry {
	probe, cancel := context.WithTimeout(ctx, 8*time.Second)
	defer cancel()
	n, tag, err := e.probePlain(probe, route.client, url)
	if err != nil || ctx.Err() != nil || (n != nil && size != nil && *n != *size) || (tag != "" && validator != "" && tag != validator) {
		return nil
	}
	return &plainRetry{route: route, size: n, validator: tag}
}

func (e *Engine) preparePlainRetry(ctx context.Context, j *Job) error {
	return e.queueChange(func() error {
		current, err := e.findLocked(j.ID)
		if err != nil || current != j || j.Status != "downloading" || ctx.Err() != nil {
			return context.Canceled
		}
		if j.SingleConnection {
			// A previous full-stream attempt may contain bytes. Do not truncate them;
			// only validated ranged resume or an explicitly new job can replace them.
			_, saved, err := e.partialSizes(j, j.Parts)
			if err != nil {
				return err
			}
			if saved > 0 {
				return errors.New("server cannot safely resume; downloaded bytes were kept")
			}
		}
		old := *j
		if !j.SingleConnection {
			j.PreviousParts = len(j.Parts)
		}
		j.SingleConnection = true // storage namespace only; never used as a worker preference
		j.Parts, j.Downloaded, j.Speed = nil, 0, 0
		if err := e.saveLocked(); err != nil {
			*j = old
			return err
		}
		return nil
	})
}
