package downloader

import (
	"context"
	"errors"
	"net"
	"net/http"
	"strconv"
	"sync/atomic"
	"time"
)

const maxInTransferBackoff = 30 * time.Second

// One deadline covers the requests for this file, regardless of worker or
// network route. Already accepted responses continue committing useful bytes.
type rangeRetryGate struct {
	until atomic.Int64
	// A per-transfer cooldown is shared by the range workers. It is not
	// a system-wide claim that an adapter has lost internet access.
	dialCooldown [MaxAdapters]atomic.Int64
}

const routeDialCooldown = 5 * time.Second

func (g *rangeRetryGate) noteDialFailure(route int, err error, now time.Time) {
	var op *net.OpError
	var dns *net.DNSError
	// Do not treat HTTP status, server throttling, DNS failures, or
	// cancelled transfers as an unhealthy network route.
	if route < 0 || route >= len(g.dialCooldown) || !errors.As(err, &op) ||
		op.Op != "dial" || errors.As(err, &dns) || errors.Is(err, context.Canceled) {
		return
	}
	until := now.Add(routeDialCooldown).UnixNano()
	cooldown := &g.dialCooldown[route]
	for old := cooldown.Load(); until > old; old = cooldown.Load() {
		if cooldown.CompareAndSwap(old, until) {
			return
		}
	}
}

// Prefer not to redial a recently unreachable path while an untried route
// is available. If all paths are cooling down, retain the bounded original
// retry behavior. A cooldown does not remove a route from later transfers.
func (g *rangeRetryGate) chooseRoute(start int, tried []bool, now time.Time) int {
	first := -1
	for offset := 0; offset < len(tried); offset++ {
		route := (start + offset) % len(tried)
		if tried[route] {
			continue
		}
		if first < 0 {
			first = route
		}
		if route >= len(g.dialCooldown) || g.dialCooldown[route].Load() <= now.UnixNano() {
			return route
		}
	}
	return first
}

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
