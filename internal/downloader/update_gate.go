package downloader

import "time"

func (e *Engine) hasRunnableLocked() bool {
	if len(e.active) > 0 {
		return true
	}
	now := time.Now()
	for _, j := range e.jobs {
		if j.Status == "downloading" {
			return true
		}
		if j.Status != "queued" || j.QueueHeld {
			continue
		}
		if when, err := time.Parse(time.RFC3339, j.ScheduledAt); err == nil && when.After(now) {
			continue
		}
		if when, err := time.Parse(time.RFC3339Nano, j.QueueRetryAt); err == nil && when.After(now) {
			continue
		}
		return true
	}
	return false
}
func (e *Engine) HasRunnableDownloads() bool {
	e.mu.Lock()
	defer e.mu.Unlock()
	return e.hasRunnableLocked()
}
func (e *Engine) FreezeForUpdate() bool {
	e.mu.Lock()
	defer e.mu.Unlock()
	if e.closed || e.freezingForUpdate || e.hasRunnableLocked() {
		return false
	}
	e.freezingForUpdate = true
	return true
}
func (e *Engine) UnfreezeAfterUpdateFailure() {
	e.mu.Lock()
	e.freezingForUpdate = false
	e.mu.Unlock()
	e.kick()
}
