package downloader

import (
	"errors"
	"time"
)

// TemporaryCleanupPreview enumerates complete downloads' verified leftovers.
// The token binds a one-shot confirmation to those specific receipt entries.
type TemporaryCleanupPreview struct {
	Token              string `json:"token"`
	RemovableFiles     int    `json:"removableFiles"`
	ReclaimableBytes   int64  `json:"reclaimableBytes"`
	ProtectedDownloads int    `json:"protectedDownloads"`
}
type TemporaryCleanupResult struct {
	RemovedFiles   int   `json:"removedFiles"`
	ReclaimedBytes int64 `json:"reclaimedBytes"`
	FailedFiles    int   `json:"failedFiles"`
}
type temporaryPreviewFile struct {
	receipt        *temporaryCleanup
	name, identity string
	bytes          int64
}
type temporaryPreviewState struct {
	token string
	until time.Time
	files []temporaryPreviewFile
}

func (e *Engine) PreviewTemporaryCleanup() (TemporaryCleanupPreview, error) {
	e.cleanupWorkMu.Lock()
	defer e.cleanupWorkMu.Unlock()
	e.mu.Lock()
	receipts := make([]*temporaryCleanup, 0, len(e.pendingCleanup))
	for _, r := range e.pendingCleanup {
		if r.durable && r.TempToken != "" {
			receipts = append(receipts, r)
		}
	}
	protected := 0
	for _, j := range e.jobs {
		if j.Status != "completed" && (j.Downloaded > 0 || j.PreviousParts > 0) {
			protected++
		}
	}
	e.mu.Unlock()
	state := &temporaryPreviewState{token: newID(), until: time.Now().Add(2 * time.Minute)}
	preview := TemporaryCleanupPreview{Token: state.token, ProtectedDownloads: protected}
	for _, r := range receipts {
		for _, name := range r.names() {
			identity, ok := r.Files[name]
			if !ok {
				continue
			}
			size, err := inspectReceiptFile(r, name, identity)
			if err != nil {
				continue
			}
			state.files = append(state.files, temporaryPreviewFile{r, name, identity, size})
			preview.RemovableFiles++
			preview.ReclaimableBytes += size
		}
	}
	e.cleanupPreview = state
	return preview, nil
}
func (e *Engine) ConfirmTemporaryCleanup(token string) (TemporaryCleanupResult, error) {
	e.cleanupWorkMu.Lock()
	defer e.cleanupWorkMu.Unlock()
	s := e.cleanupPreview
	if s == nil || token != s.token || time.Now().After(s.until) {
		return TemporaryCleanupResult{}, errors.New("cleanup preview expired; check temporary files again")
	}
	e.cleanupPreview = nil
	result := TemporaryCleanupResult{}
	for _, f := range s.files {
		e.mu.Lock()
		current := e.pendingCleanup[f.receipt.ID] == f.receipt
		e.mu.Unlock()
		if !current {
			continue
		}
		err := applyReceiptFile(f.receipt, f.name, f.identity)
		if emptyTemporaryStatus(err) {
			continue
		}
		if err != nil {
			result.FailedFiles++
			continue
		}
		result.RemovedFiles++
		result.ReclaimedBytes += f.bytes
	}
	// Wake the normal worker so empty receipts and owned directories can be
	// retired. Exhausted retries stay eligible for a later explicit check.
	e.kickTemporaryCleanup()
	return result, nil
}
