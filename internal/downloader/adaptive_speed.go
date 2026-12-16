package downloader

import (
	"context"
	"sync"
)

const adaptiveMinPartSize int64 = 4 * 1024 * 1024

// MaxRangeParts bounds newly planned filesystem parts independently of socket
// concurrency. Previously saved layouts still resume without being repartitioned.
const MaxRangeParts = 64

func plannedRangeParts(size *int64, ranges bool, workers int, adaptive bool, routes int) int {
	if !ranges || size == nil {
		return 1
	}
	count := max(1, min(workers, int(min(*size/MinPartSize, MaxConnections))))
	if adaptive {
		count = max(count, int(min(*size/adaptiveMinPartSize, MaxRangeParts)))
	}
	if routes > 1 && count > 1 {
		// Compatible routes draw from one work queue, so faster adapters can
		// do more work. Cap the extra parts to bound requests and disk files.
		count = max(count, int(min(*size/(2*MinPartSize), int64(min(workers*8, MaxRangeParts)))))
	}
	return count
}

// adaptivePacer meters attempts, not workers. Retries don't occupy a slot
// during backoff, and lowering the limit never discards in-flight bytes.
type adaptivePacer struct {
	mu                        sync.Mutex
	changed                   chan struct{}
	active, limit, max, clean int
}

func newAdaptivePacer(maximum int) *adaptivePacer {
	return &adaptivePacer{changed: make(chan struct{}), limit: min(16, maximum), max: maximum}
}

func (p *adaptivePacer) acquire(ctx context.Context) error {
	if p == nil {
		return ctx.Err()
	}
	for {
		p.mu.Lock()
		if err := ctx.Err(); err != nil {
			p.mu.Unlock()
			return err
		}
		if p.active < p.limit {
			p.active++
			p.mu.Unlock()
			return nil
		}
		changed := p.changed
		p.mu.Unlock()
		select {
		case <-ctx.Done():
			return ctx.Err()
		case <-changed:
		}
	}
}

// Increase capacity after successfully validated response headers, not only
// after complete parts. Otherwise a 64-part transfer cannot reach 64 streams.
func (p *adaptivePacer) accepted() {
	if p == nil {
		return
	}
	p.mu.Lock()
	defer p.mu.Unlock()
	p.clean++
	if p.clean >= 4 && p.limit < p.max {
		p.limit = min(p.max, p.limit+8)
		p.clean = 0
		close(p.changed)
		p.changed = make(chan struct{})
	}
}

func (p *adaptivePacer) release(ok, _ bool) {
	if p == nil {
		return
	}
	p.mu.Lock()
	defer p.mu.Unlock()
	p.active--
	if !ok {
		p.limit = max(1, p.limit/2)
		p.clean = 0
	}
	close(p.changed)
	p.changed = make(chan struct{})
}
