package downloader

import (
	"context"
	"sync"
	"time"
)

const adaptiveMinPartSize int64 = 4 * 1024 * 1024

// Auto needs a stable sample quickly enough to benefit ordinary file sizes,
// but the normal UI-update cadence remains unchanged.
const automaticSampleInterval = 250 * time.Millisecond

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
	automatic                 bool
	settled, beforeProbe      float64
	probeFrom, probeSamples   int
	probeRate                 float64
	nextProbe                 time.Time
	fullSince                 time.Time
	fixed, serverLimited      bool
	holdUntil                 time.Time
}

func newAdaptivePacer(maximum int) *adaptivePacer {
	return &adaptivePacer{changed: make(chan struct{}), limit: min(16, maximum), max: maximum}
}

// Numeric limits still start with their configured worker allocation. A
// measured server throttle can reduce this run's effective admission without
// changing the stored preference or moving partially downloaded ranges.
func newFixedPacer(maximum int) *adaptivePacer {
	p := newAdaptivePacer(maximum)
	p.fixed = true
	p.limit = maximum
	return p
}
func (p *adaptivePacer) holdGrowth(until time.Time) {
	if p == nil {
		return
	}
	p.mu.Lock()
	defer p.mu.Unlock()
	if until.After(p.holdUntil) {
		p.holdUntil = until
	}
	// The range loop calls this only after a real server backoff. A
	// numeric high-cap transfer has no throughput feedback for its +8
	// ramp, so repeating it after a timeout can reject the same part until
	// its retry budget runs out. Keep the learned reduction for this
	// transfer. Auto still uses its measured, smaller probes and cooldown.
	p.serverLimited = true
	p.clean = 0
}

// Opt-in Auto uses the user's numeric setting as a ceiling. It learns from
// committed bytes while fully utilized, not merely accepted HTTP headers.
func newAutomaticPacer(maximum int) *adaptivePacer {
	p := newAdaptivePacer(maximum)
	p.automatic = true
	p.limit = min(2, maximum)
	return p
}

func (p *adaptivePacer) observe(now time.Time, usefulRate float64, remaining int64) {
	if p == nil || !p.automatic {
		return
	}
	p.mu.Lock()
	defer p.mu.Unlock()
	// Avoid evaluating a partially filled window, a short tail, or a gap
	// between workers. A plateau at full utilization may justify a probe.
	if p.active < p.limit || remaining < int64(p.limit+2)*adaptiveMinPartSize ||
		p.fullSince.IsZero() || now.Sub(p.fullSince) < 3*automaticSampleInterval/4 ||
		now.Before(p.holdUntil) {
		return
	}
	if p.probeFrom != 0 {
		p.probeRate += usefulRate
		p.probeSamples++
		if p.probeSamples < 2 {
			return
		}
		measured := p.probeRate / float64(p.probeSamples)
		if measured < p.beforeProbe*1.12 {
			p.limit = p.probeFrom
			p.settled = p.beforeProbe
			p.nextProbe = now.Add(6 * time.Second)
		} else {
			p.settled = measured
			p.nextProbe = now.Add(time.Second)
		}
		p.probeFrom, p.probeSamples, p.probeRate = 0, 0, 0
		p.signalLocked()
		return
	}
	if usefulRate <= 0 {
		return
	}
	if p.settled == 0 {
		// The first sufficiently occupied interval is a baseline. Permit
		// one small probe immediately rather than spending another interval
		// at the starting cap; the probe must earn its extra slots with two
		// useful-throughput samples.
		p.settled = usefulRate
	} else {
		p.settled = p.settled*.75 + usefulRate*.25
	}
	if now.Before(p.nextProbe) || p.limit == p.max {
		return
	}
	p.probeFrom, p.beforeProbe = p.limit, p.settled
	p.limit = min(p.max, p.limit+2)
	p.fullSince = time.Time{}
	p.signalLocked()
}

func (p *adaptivePacer) signalLocked() {
	close(p.changed)
	p.changed = make(chan struct{})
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
			if p.automatic && p.active == p.limit && p.fullSince.IsZero() {
				p.fullSince = time.Now()
			}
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
	if p == nil || p.automatic || p.fixed {
		return
	}
	p.mu.Lock()
	defer p.mu.Unlock()
	if p.serverLimited {
		return
	}
	p.clean++
	if p.clean >= 4 && p.limit < p.max {
		p.limit = min(p.max, p.limit+8)
		p.clean = 0
		p.signalLocked()
	}
}

func (p *adaptivePacer) release(ok, _ bool) {
	if p == nil {
		return
	}
	p.mu.Lock()
	defer p.mu.Unlock()
	p.active--
	if !ok && (!p.fixed || time.Now().Before(p.holdUntil)) {
		p.limit = max(1, p.limit/2)
		p.clean = 0
		if p.automatic {
			p.probeFrom, p.probeSamples, p.probeRate, p.settled = 0, 0, 0, 0
			p.nextProbe = time.Now().Add(6 * time.Second)
		}
	}
	if p.automatic && (!ok || p.active == 0) {
		p.fullSince = time.Time{}
	}
	p.signalLocked()
}
