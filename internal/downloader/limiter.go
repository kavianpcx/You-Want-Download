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
}

func (l *transferLimiter) wait(ctx context.Context, bytes int) error {
	if l == nil {
		return ctx.Err()
	}
	l.mu.Lock()
	now := time.Now()
	if l.next.Before(now) {
		l.next = now
	}
	l.next = l.next.Add(time.Duration(bytes) * time.Second / time.Duration(l.bytesPerSecond))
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
