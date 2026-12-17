package downloader

import (
	"context"
	"errors"
	"net/http"
	"strconv"
	"sync/atomic"
	"time"
)

const maxInTransferBackoff = 30 * time.Second

// One deadline covers the requests for this file, regardless of worker or
// network route. Already accepted responses continue committing useful bytes.
type rangeRetryGate struct{ until atomic.Int64 }

func (g *rangeRetryGate) ready() bool { return g.until.Load() <= time.Now().UnixNano() }

func (g *rangeRetryGate) deferUntil(until time.Time) {
	for old := g.until.Load(); until.UnixNano() > old; old = g.until.Load() {
		if g.until.CompareAndSwap(old, until.UnixNano()) {
			return
		}
	}
}

func (g *rangeRetryGate) wait(ctx context.Context) error {
	for {
		if err := ctx.Err(); err != nil {
			return err
		}
		delay := time.Until(time.Unix(0, g.until.Load()))
		if delay <= 0 {
			return nil
		}
		timer := time.NewTimer(delay)
		select {
		case <-timer.C:
		case <-ctx.Done():
			timer.Stop()
			return ctx.Err()
		}
	}
}

func rangeRetryAfter(err error, now time.Time) (time.Duration, bool) {
	var response transferHTTPError
	if !errors.As(err, &response) || (response.status != http.StatusTooManyRequests && response.status != http.StatusServiceUnavailable) {
		return 0, false
	}
	if response.retryAfter == "" && response.status == http.StatusServiceUnavailable {
		// Route-local 503 without a server deadline retains ordinary failover.
		return 0, false
	}
	if seconds, parse := strconv.ParseUint(response.retryAfter, 10, 64); parse == nil {
		if seconds > uint64(maxInTransferBackoff/time.Second) {
			return maxInTransferBackoff + time.Second, true
		}
		return time.Duration(seconds) * time.Second, true
	}
	if until, parse := http.ParseTime(response.retryAfter); parse == nil {
		return max(0, until.Sub(now)), true
	}
	return 2 * time.Second, true
}

func stopRangeAttempts(err error, routes int) bool {
	if errors.Is(err, errRepresentationChanged) {
		return true
	}
	var response transferHTTPError
	// A full response to a partial request should be abandoned before the
	// other workers can each start another full response.
	if errors.As(err, &response) && response.expected == http.StatusPartialContent && response.status == http.StatusOK {
		return true
	}
	return routes == 1 && batchRejected(err)
}
