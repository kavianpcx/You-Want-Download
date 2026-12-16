package downloader

import (
	"context"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"syscall"
	"time"
)

type plainRetry struct {
	route     downloadRoute
	size      *int64
	validator string
	response  *http.Response
	cancel    context.CancelFunc
}

func (*plainRetry) Error() string {
	return "server rejected range requests; retrying with one connection"
}

func originalPartPath(j *Job, i int) string {
	return filepath.Join(j.Directory, fmt.Sprintf(".ywd-%s-%d.part", j.ID, i))
}

func batchRejected(err error) bool {
	if errors.Is(err, errInvalidRange) {
		return true
	}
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

var errInvalidRange = errors.New("invalid or mismatched HTTP byte range")
var errDownloadPage = errors.New("server returned a web page instead of the download")

func isHTMLFile(name string) bool {
	switch strings.ToLower(filepath.Ext(name)) {
	case ".html", ".htm", ".xhtml":
		return true
	}
	return false
}

func parallelTransportFailed(err error) bool {
	var network net.Error
	return batchRejected(err) || errors.Is(err, io.ErrUnexpectedEOF) || errors.Is(err, io.EOF) ||
		errors.Is(err, syscall.ECONNRESET) || errors.Is(err, syscall.ECONNABORTED) ||
		errors.Is(err, errTransferStalled) || (errors.As(err, &network) && network.Timeout())
}

func looksLikeWebPage(h http.Header) bool {
	return strings.HasPrefix(strings.ToLower(h.Get("Content-Type")), "text/html") && h.Get("Content-Disposition") == ""
}

func (e *Engine) checkPlainRetry(ctx context.Context, route downloadRoute, url string, size *int64, validator string, allowHTML bool) *plainRetry {
	transfer, cancel := context.WithCancel(ctx)
	timer := time.AfterFunc(8*time.Second, cancel)
	// The successful ordinary GET is the download. Don't throw it away and
	// request the same link again: some signed URLs expire after the first GET.
	res, err := e.clientRequest(transfer, route.client, http.MethodGet, url, nil)
	timer.Stop()
	if err != nil {
		cancel()
		return nil
	}
	reject := func() *plainRetry { cancel(); res.Body.Close(); return nil }
	if transfer.Err() != nil || res.StatusCode != http.StatusOK || (!allowHTML && looksLikeWebPage(res.Header)) ||
		res.Header.Get("Content-Range") != "" {
		return reject()
	}
	if encoding := res.Header.Get("Content-Encoding"); encoding != "" && !strings.EqualFold(encoding, "identity") {
		return reject()
	}
	tag := strongValidator(res.Header)
	if tag != "" && validator != "" && tag != validator {
		return reject()
	}
	var length *int64
	if res.ContentLength >= 0 {
		if size != nil && *size != res.ContentLength {
			return reject()
		}
		n := res.ContentLength
		length = &n
	} else if size != nil {
		// Still verify the byte length against the previous representation.
		length = size
	}
	return &plainRetry{route: route, size: length, validator: tag, response: res, cancel: cancel}
}

func backupPlainPath(j *Job) string {
	return filepath.Join(j.Directory, fmt.Sprintf(".ywd-%s-single-saved.part", j.ID))
}

func (e *Engine) preparePlainRetry(ctx context.Context, j *Job) error {
	return e.queueChange(func() error {
		current, err := e.findLocked(j.ID)
		if err != nil || current != j || j.Status != "downloading" || ctx.Err() != nil {
			return context.Canceled
		}
		var staged bool
		var live, backup string
		if j.SingleConnection {
			_, saved, err := e.partialSizes(j, j.Parts)
			if err != nil {
				return err
			}
			if saved > 0 {
				// Keep one backup of the longest unresumable full-stream prefix.
				// Never truncate the active prefix unless a longer copy exists.
				if len(j.Parts) != 1 {
					return errors.New("server cannot safely restart multiple saved segments")
				}
				live, backup = e.partPath(j, 0), backupPlainPath(j)
				info, err := os.Stat(backup)
				if err != nil && !os.IsNotExist(err) {
					return err
				}
				if err == nil && !info.Mode().IsRegular() {
					return errors.New("saved retry data is not a regular file")
				}
				if info != nil && info.Size() >= saved {
					if err := os.Remove(live); err != nil {
						return err
					}
				} else {
					if err := os.Rename(live, backup); err != nil {
						return err
					}
					staged = true
				}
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
			if staged {
				return errors.Join(err, os.Rename(backup, live))
			}
			return err
		}
		return nil
	})
}
