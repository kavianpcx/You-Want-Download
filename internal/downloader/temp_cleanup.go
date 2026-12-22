package downloader

import (
	"encoding/hex"
	"errors"
	"io/fs"
	"path/filepath"
	"time"
)

// temporaryCleanup is a bounded, persisted receipt from successful publication.
// It is not inferred from directory contents, visible downloads or file names.
type temporaryCleanup struct {
	ID            string            `json:"id"`
	Directory     string            `json:"directory"`
	PublishedFile string            `json:"publishedFile"`
	Parts         int               `json:"parts"`
	PreviousParts int               `json:"previousParts,omitempty"`
	Single        bool              `json:"single,omitempty"`
	TempToken     string            `json:"tempToken,omitempty"`
	Files         map[string]string `json:"files,omitempty"`
	durable       bool
}

type downloadState struct {
	BrowserCaptureAdmissions []browserCaptureAdmission `json:"browserCaptureAdmissions,omitempty"`
	Snapshot
	BrowserPreparations []browserPreparation `json:"browserPreparations,omitempty"`
	TemporaryCleanup    []*temporaryCleanup  `json:"temporaryCleanup,omitempty"`
}

func (r *temporaryCleanup) valid() bool {
	id, err := hex.DecodeString(r.ID)
	return err == nil && len(id) == 16 && filepath.IsAbs(r.Directory) &&
		filepath.IsLocal(r.PublishedFile) && filepath.Base(r.PublishedFile) == r.PublishedFile &&
		(r.TempToken == "" || validCacheToken(r.TempToken)) && r.Parts > 0 && r.Parts <= MaxConnections && r.PreviousParts >= 0 && r.PreviousParts <= MaxConnections
}

func (r *temporaryCleanup) names() []string {
	j := Job{ID: r.ID, SingleConnection: r.Single, Directory: r.Directory, TempToken: r.TempToken}
	names := make([]string, 0, r.Parts+r.PreviousParts+1)
	e := Engine{}
	for i := 0; i < r.Parts; i++ {
		names = append(names, filepath.Base(e.partPath(&j, i)))
	}
	for i := 0; i < r.PreviousParts; i++ {
		names = append(names, filepath.Base(originalPartPath(&j, i)))
	}
	if r.Single {
		names = append(names, filepath.Base(backupPlainPath(&j)))
	}
	return names
}

// Called with e.mu held only after publication of a verified-size file.
func (e *Engine) recordTemporaryCleanupLocked(j *Job) {
	dir, err := filepath.Abs(j.Directory)
	if err != nil {
		return
	}
	receipt := &temporaryCleanup{ID: j.ID, Directory: dir, PublishedFile: filepath.Base(j.Target),
		Parts: len(j.Parts), PreviousParts: j.PreviousParts, Single: j.SingleConnection, TempToken: j.TempToken}
	if receipt.valid() {
		if receipt.TempToken != "" {
			receipt.Files = captureTemporaryFiles(receipt)
		}
		e.pendingCleanup[j.ID] = receipt
	}
}

func (e *Engine) kickTemporaryCleanup() {
	select {
	case e.cleanupSignal <- struct{}{}:
	default:
	}
}

// A single worker handles new completion receipts and a small number of
// follow-up attempts. No periodic history/directory scan runs when idle.
func (e *Engine) temporaryCleanupLoop() {
	defer e.wg.Done()
	type retryState struct {
		attempts int
		after    time.Time
	}
	attempted := make(map[string]retryState)
	delays := [...]time.Duration{250 * time.Millisecond, time.Second, 4 * time.Second}
	const maxAttempts = 4
	var timer *time.Timer
	defer func() {
		if timer != nil {
			timer.Stop()
		}
	}()
	for {
		var wake <-chan time.Time
		if timer != nil {
			wake = timer.C
		}
		select {
		case <-e.done:
			return
		case <-e.cleanupSignal:
		case <-wake:
		}
		if timer != nil {
			timer.Stop()
			timer = nil
		}
		e.mu.Lock()
		tasks := make([]*temporaryCleanup, 0, len(e.pendingCleanup))
		for id, r := range e.pendingCleanup {
			if r.durable {
				tasks = append(tasks, r)
			} else {
				delete(attempted, id)
			}
		}
		e.mu.Unlock()
		var next time.Time
		finished := make([]*temporaryCleanup, 0, len(tasks))
		for _, r := range tasks {
			select {
			case <-e.done:
				return
			default:
			}
			retry := attempted[r.ID]
			if retry.attempts >= maxAttempts {
				continue
			}
			if !time.Now().Before(retry.after) {
				e.cleanupWorkMu.Lock()
				err := cleanTemporaryReceipt(r)
				e.cleanupWorkMu.Unlock()
				if err == nil {
					finished = append(finished, r)
					continue
				}
				retry.attempts++
				if retry.attempts < maxAttempts {
					retry.after = time.Now().Add(delays[retry.attempts-1])
				}
				attempted[r.ID] = retry
			}
			if retry.attempts < maxAttempts && (next.IsZero() || retry.after.Before(next)) {
				next = retry.after
			}
		}
		if len(finished) > 0 {
			e.mu.Lock()
			for _, r := range finished {
				if e.pendingCleanup[r.ID] == r {
					delete(e.pendingCleanup, r.ID)
					delete(attempted, r.ID)
				}
			}
			e.mu.Unlock()
			// A stale receipt after a persistence failure is safe: a later
			// restart checks only those exact already-absent paths again.
			if e.save() == nil {
				e.broadcast()
			}
		}
		if !next.IsZero() {
			timer = time.NewTimer(time.Until(next))
		}
	}
}

// Reject impossible/ambiguous records defensively. A resumed or duplicate ID
// never becomes cleanup-eligible merely because a stale receipt exists.
func restoreTemporaryCleanup(stored []*temporaryCleanup, jobs []*Job) map[string]*temporaryCleanup {
	activeID := make(map[string]bool)
	for _, j := range jobs {
		if j != nil && j.Status != "completed" {
			activeID[j.ID] = true
		}
	}
	out := make(map[string]*temporaryCleanup, len(stored))
	for _, r := range stored {
		if r != nil && r.valid() && !activeID[r.ID] {
			r.durable = true
			out[r.ID] = r
		}
	}
	return out
}

var errUnsafeTemporaryPath = errors.New("temporary path is not a verified regular file in the recorded destination")

func emptyTemporaryStatus(err error) bool { return errors.Is(err, fs.ErrNotExist) }
