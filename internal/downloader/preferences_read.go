package downloader

// ConfiguredConnections is the current global preference, not the socket or
// planned-range count of an individual transfer. Read one scalar without
// cloning the full history for the isolated Download Properties companion.
func (e *Engine) ConfiguredConnections() int {
	e.mu.Lock()
	defer e.mu.Unlock()
	return e.settings.Segments
}

// QueueNameForProperties projects one stored name without copying jobs or queues.
func (e *Engine) QueueNameForProperties(id string) string {
	if id == "" {
		return ""
	}
	e.mu.Lock()
	defer e.mu.Unlock()
	if i := e.queueIndexLocked(id); i >= 0 {
		return e.queues[i].Name
	}
	return ""
}
