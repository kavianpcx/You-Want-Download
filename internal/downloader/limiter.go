package downloader

import (
	"context"
	"sync"
	"time"
)

// transferLimiter shares one per-file bandwidth budget across all workers.
type transferLimiter struct {
	mu             sync.Mutex
	next           time.Time
	bytesPerSecond int64
	schedule       TrafficSchedule
}

func newTransferLimiter(ctx context.Context, speedKiB int) *transferLimiter {
	var schedule TrafficSchedule
	if meter, ok := ctx.Value(transferMeterKey{}).(*transferMeter); ok {
		schedule = meter.schedule
	}
	if speedKiB <= 0 && !schedule.Enabled {
		return nil
	}
	return &transferLimiter{bytesPerSecond: int64(speedKiB) * 1024, schedule: schedule}
}

func (l *transferLimiter) rateAt(now time.Time) int64 {
	rate := l.bytesPerSecond
	scheduled := int64(l.schedule.speedAt(now)) * 1024
	if scheduled > 0 && (rate == 0 || scheduled < rate) {
		return scheduled
	}
	return rate
}

func (l *transferLimiter) wait(ctx context.Context, bytes int) error {
	return l.waitAt(ctx, bytes, time.Now())
}

func (l *transferLimiter) waitAt(ctx context.Context, bytes int, now time.Time) error {
	if l == nil {
		return ctx.Err()
	}
	l.mu.Lock()
	rate := l.rateAt(now)
	if rate <= 0 {
		l.mu.Unlock()
		return ctx.Err()
	}
	if l.next.Before(now) {
		l.next = now
	}
	l.next = l.next.Add(time.Duration(bytes) * time.Second / time.Duration(rate))
	delay := l.next.Sub(now)
	l.mu.Unlock()

	timer := time.NewTimer(delay)
	defer timer.Stop()
	select {
	case <-ctx.Done():
		return ctx.Err()
	case <-timer.C:
		return nil
	}
}
