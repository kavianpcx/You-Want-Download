package downloader

import (
	"context"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"strconv"
	"syscall"
	"time"
)

const maxQueueRetries = 10

var errTransferStalled = errors.New("network route stalled while reading the file")
var errQueueSingleStreamInterrupted = errors.New("single-connection download was interrupted")

type transferHTTPError struct {
	status, expected int
	retryAfter       string
}

func (e transferHTTPError) Error() string {
	if e.expected != 0 {
		return fmt.Sprintf("unexpected HTTP %d (expected %d)", e.status, e.expected)
	}
	return fmt.Sprintf("server returned HTTP %d", e.status)
}

func queueRetryWait(err error, used int, now time.Time) (time.Duration, bool) {
	delay := (2 * time.Second) << min(max(used, 0), 5)
	var response transferHTTPError
	if errors.As(err, &response) {
		switch response.status {
		case 408, 429, 500, 502, 503, 504:
		default:
			return 0, false
		}
		if secs, err := strconv.ParseInt(response.retryAfter, 10, 64); err == nil && secs > 0 {
			if secs > 86400 {
				return 0, false
			}
			delay = max(delay, time.Duration(secs)*time.Second)
		} else if stamp, err := http.ParseTime(response.retryAfter); err == nil {
			if stamp.Sub(now) > 24*time.Hour {
				return 0, false
			}
			delay = max(delay, stamp.Sub(now))
		}
		return delay, true
	}
	var timeout net.Error
	return delay, errors.Is(err, errTransferStalled) || errors.Is(err, context.DeadlineExceeded) ||
		errors.Is(err, io.ErrUnexpectedEOF) || errors.Is(err, io.EOF) ||
		errors.Is(err, syscall.ECONNRESET) || errors.Is(err, syscall.ECONNABORTED) ||
		(errors.As(err, &timeout) && timeout.Timeout())
}

func (e *Engine) setQueueRetryLocked(j *Job, err error, now time.Time) bool {
	index := e.queueIndexLocked(j.QueueID)
	if e.closed || j.QueueID == "" || j.QueueHeld || index < 0 {
		return false
	}
	limit := e.queues[index].RetryLimit
	// Stream recovery is independent of the optional additional queue
	// retries. It frees the slot during backoff so other files keep moving.
	if errors.Is(err, errQueueSingleStreamInterrupted) {
		limit = max(limit, 1)
	}
	if limit <= 0 || limit > maxQueueRetries || j.QueueRetryCount >= limit {
		return false
	}
	delay, ok := queueRetryWait(err, j.QueueRetryCount, now)
	if !ok {
		return false
	}
	j.QueueRetryCount++
	j.QueueRetryAt = now.Add(delay).UTC().Format(time.RFC3339Nano)
	j.Status = "queued"
	return true
}

// SetQueueRetryLimit configures optional retries on top of the first built-in
// single-stream recovery. Active transfers are not modified.
func (e *Engine) SetQueueRetryLimit(id string, limit int) error {
	if limit < 0 || limit > maxQueueRetries {
		return errors.New("choose 0–10 automatic retries per file")
	}
	err := e.queueChange(func() error {
		index := e.queueIndexLocked(id)
		if index < 0 {
			return errors.New("queue not found")
		}
		oldLimit := e.queues[index].RetryLimit
		e.queues[index].RetryLimit = limit
		type previous struct {
			job                  *Job
			at, status, failedAt string
		}
		var changed []previous
		for _, j := range e.jobs {
			if j.QueueID != id || j.QueueRetryAt == "" || (limit > 0 && j.QueueRetryCount <= limit) {
				continue
			}
			changed = append(changed, previous{j, j.QueueRetryAt, j.Status, j.FailedAt})
			j.QueueRetryAt = ""
			if j.Status == "queued" {
				j.Status = "error"
				markFailedAt(j, time.Now())
			}
		}
		if err := e.saveLocked(); err != nil {
			e.queues[index].RetryLimit = oldLimit
			for _, p := range changed {
				p.job.QueueRetryAt, p.job.Status, p.job.FailedAt = p.at, p.status, p.failedAt
			}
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
