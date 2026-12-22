package downloader

import (
	"context"
	"crypto/sha256"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/browserhandoff"
)

type browserOwnedPrefix struct {
	Size   int64
	Digest [sha256.Size]byte
	Token  string
}

func (p browserOwnedPrefix) valid(pin browserTransferPin) bool {
	return transferCacheSupported && p.Size > 0 && p.Size < pin.Size && p.Size <= 256<<20 &&
		p.Digest != ([sha256.Size]byte{}) && validCacheToken(p.Token)
}

func (p browserOwnedPrefix) check(job *Job, pin browserTransferPin) bool {
	if !p.valid(pin) || job.TempToken != p.Token {
		return false
	}
	engine := Engine{}
	f, err := partialOpen(job, engine.partPath(job, 0), os.O_RDONLY)
	if err != nil {
		return false
	}
	defer f.Close()
	return p.verify(context.Background(), f, io.Discard) == nil
}

func (p browserOwnedPrefix) verify(ctx context.Context, src io.Reader, dst io.Writer) error {
	hash := sha256.New()
	wrapped := browserContinuationReader{ctx, src}
	if _, err := io.CopyN(io.MultiWriter(dst, hash), wrapped, p.Size); err != nil {
		return err
	}
	if n, err := io.CopyN(io.Discard, wrapped, 1); n != 0 || err != io.EOF || [32]byte(hash.Sum(nil)) != p.Digest {
		return errBrowserHandoff
	}
	return ctx.Err()
}

func (p browserPreparation) prefixJob() *Job {
	return &Job{ID: strings.ReplaceAll(p.Transaction, "-", ""), Directory: p.Directory, TempToken: p.Prefix.Token,
		Parts: []Part{{Start: 0, End: p.Prefix.Size - 1}}}
}

// StageBrowserHandoffPrefix is desktop-controller only. The native held-copy
// capability exposes an immutable, scoped read stream, never a renderer path.
// No browser ownership changes or scheduler work are allowed during staging.
func (e *Engine) StageBrowserHandoffPrefix(ctx context.Context, tx string, browser browserhandoff.BrowserIdentity, browserID int64, source browserhandoff.Candidate, held browserhandoff.VerifiedHeldPrefix) error {
	now := time.Now().UTC()
	return held.ReadVerifiedStage(now, browser, browserID, source, func(file *os.File) error {
		return e.stageBrowserOwnedPrefix(ctx, now, tx, browser, browserID, browserTransferPin{URL: source.URL, ETag: source.ETag, Digest: source.Digest(), Size: source.Size},
			browserOwnedPrefix{Size: held.Size, Digest: held.SHA256}, file)
	})
}

func (e *Engine) stageBrowserOwnedPrefix(ctx context.Context, now time.Time, tx string, browser browserhandoff.BrowserIdentity, browserID int64, pin browserTransferPin, prefix browserOwnedPrefix, input io.Reader) error {
	return e.queueChange(func() error {
		for i, old := range e.browserPreparations {
			if old.Transaction != tx {
				continue
			}
			if old.Stage != "prepared" || now.Before(old.Created) || !now.Before(old.Created.Add(browserHandoffTTL)) ||
				old.Browser != browser || old.DownloadID != browserID || old.Pin != pin || !pin.valid() {
				return errBrowserHandoff
			}
			// Persist the cache claim before creating bytes so restart can reclaim
			// the exact private slot, including crashes before the final sync.
			if old.Prefix == (browserOwnedPrefix{}) {
				prefix.Token = newID()
				if !prefix.valid(pin) {
					return errBrowserHandoff
				}
				e.browserPreparations[i].Prefix = prefix
				if err := e.saveLocked(); err != nil {
					e.browserPreparations[i] = old
					return err
				}
				old = e.browserPreparations[i]
			} else if old.Prefix.Size != prefix.Size || old.Prefix.Digest != prefix.Digest {
				return errBrowserHandoff
			}
			job := old.prefixJob()
			if old.Prefix.check(job, pin) {
				return nil
			}
			if err := prepareTransferCache(job); err != nil {
				return err
			}
			path := e.partPath(job, 0)
			f, err := createBrowserOwnedPart(job, filepath.Base(path))
			if err != nil {
				return err
			}
			if err := old.Prefix.verify(ctx, input, f); err != nil {
				_ = discardBrowserOwnedPart(job, filepath.Base(path), f)
				_ = f.Close()
				return err
			}
			if err := f.Sync(); err != nil {
				_ = discardBrowserOwnedPart(job, filepath.Base(path), f)
				_ = f.Close()
				return err
			}
			if err := f.Close(); err != nil {
				return err
			}
			return nil
		}
		return errBrowserHandoff
	})
}

func (e *Engine) downloadOwnedBrowserPrefix(ctx context.Context, j *Job, pin browserTransferPin, transport http.RoundTripper) error {
	if !pin.Prefix.valid(pin) || j.TempToken != pin.Prefix.Token || j.BrowserPin == nil || *j.BrowserPin != pin ||
		filepath.Dir(j.Target) != j.Directory || filepath.Base(j.Target) != j.FileName ||
		j.Total == nil || *j.Total != pin.Size || len(j.Parts) != 1 || j.Parts[0] != (Part{Start: 0, End: pin.Prefix.Size - 1}) {
		return errBrowserHandoff
	}
	// Do not replay a possibly already published artifact after restart.
	// An existing destination is an unresolved collision, never permission to fetch.
	if _, err := os.Lstat(j.Target); !os.IsNotExist(err) {
		return errBrowserHandoff
	}
	f, err := partialOpen(j, e.partPath(j, 0), os.O_RDONLY)
	if err != nil {
		return err
	}
	defer f.Close()
	// The input is rehashed into the continuation's private file *before*
	// any remote request. No fallback path is available on errors.
	tmp, err := continueBrowserPrefix(ctx, transport, pin, f, pin.Prefix.Size, pin.Prefix.Digest, j.Directory)
	if err != nil {
		return err
	}
	defer os.Remove(tmp)
	e.mu.Lock()
	defer e.mu.Unlock()
	if ctx.Err() != nil || j.Status != "downloading" {
		return context.Canceled
	}
	if err := publishFile(tmp, j.Target); err != nil {
		return err
	}
	j.FileName = filepath.Base(j.Target)
	j.Downloaded, j.Speed, j.Status = pin.Size, 0, "completed"
	markVerifiedResult(j, pin.Digest)
	markCompletedAt(j, time.Now())
	e.recordTemporaryCleanupLocked(j)
	return nil
}

func (e *Engine) hasOwnedPrefixReceipt(id string) bool {
	e.mu.Lock()
	defer e.mu.Unlock()
	for _, p := range e.browserPreparations {
		if p.JobID == id && p.Stage == "committed" && p.Prefix != (browserOwnedPrefix{}) {
			return true
		}
	}
	return false
}

func (e *Engine) hasMatchingOwnedPrefixReceipt(id string, pin browserTransferPin) bool {
	e.mu.Lock()
	defer e.mu.Unlock()
	for _, p := range e.browserPreparations {
		if p.JobID == id && p.Stage == "committed" && p.Prefix != (browserOwnedPrefix{}) {
			expected := p.Pin
			expected.Prefix = p.Prefix
			return pin == expected
		}
	}
	return false
}
