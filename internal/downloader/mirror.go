package downloader

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"time"
)

var errMirrorIntegrity = errors.New("alternate server file does not match the trusted SHA-256")

func trustedMirrorDigest(s string) bool {
	b, err := hex.DecodeString(s)
	return err == nil && len(b) == sha256.Size && strings.ToLower(s) == s
}

// A crash can leave a private candidate behind. Only remove our tracked
// mirror jobs' stale candidate names, never an original part or final file.
// Recent candidates are left alone in case another session is still using one.
func cleanStaleMirrorCandidates(jobs []*Job) {
	dirs := map[string]map[string]bool{}
	for _, j := range jobs {
		if j == nil || j.MirrorURL == "" || len(j.ID) != 32 || !filepath.IsAbs(j.Directory) {
			continue
		}
		if _, err := hex.DecodeString(j.ID); err != nil {
			continue
		}
		if dirs[j.Directory] == nil {
			dirs[j.Directory] = map[string]bool{}
		}
		dirs[j.Directory][j.ID] = true
	}
	stale := time.Now().Add(-24 * time.Hour)
	for dir, ids := range dirs {
		entries, err := os.ReadDir(dir)
		if err != nil {
			continue
		}
		for _, entry := range entries {
			name := entry.Name()
			if !strings.HasPrefix(name, ".ywd-") || !strings.HasSuffix(name, ".tmp") || len(name) <= 5+32+len("-mirror-")+4 || !ids[name[5:37]] {
				continue
			}
			serial, ok := strings.CutPrefix(name[37:len(name)-4], "-mirror-")
			if !ok || serial == "" || strings.IndexFunc(serial, func(r rune) bool { return r < '0' || r > '9' }) >= 0 {
				continue
			}
			info, err := entry.Info()
			if err == nil && info.Mode().IsRegular() && info.ModTime().Before(stale) {
				_ = os.Remove(filepath.Join(dir, name))
			}
		}
	}
}

// A mirror is a separate attempt, not a new identity for the original part
// files. Only a complete, verified candidate can replace those saved bytes.
func (e *Engine) downloadFromMirror(ctx context.Context, j *Job, s Settings) error {
	e.mu.Lock()
	total := j.Total
	if total == nil || *total < 1 || !trustedMirrorDigest(j.SHA256) || !validRefreshETag(j.MirrorValidator) {
		e.mu.Unlock()
		return errors.New("the alternate server cannot be safely used; saved progress was kept")
	}
	sizes, saved, err := e.partialSizes(j, j.Parts)
	e.mu.Unlock()
	if err != nil {
		return err
	}
	if saved == 0 {
		return errors.New("no partial bytes are saved; add the alternate link as a separate download")
	}
	var next int64
	for _, p := range j.Parts {
		if p.Start != next || p.End < p.Start || p.End >= *total {
			return errors.New("saved byte ranges do not match the original file")
		}
		next = p.End + 1
	}
	if next != *total {
		return errors.New("saved byte ranges do not cover the expected file size")
	}
	// A private, uniquely named candidate isolates failures and cancellation.
	out, err := os.CreateTemp(j.Directory, ".ywd-"+j.ID+"-mirror-*.tmp")
	if err != nil {
		return err
	}
	tmp := out.Name()
	defer os.Remove(tmp)
	defer out.Close()
	routes, clean, err := e.clientsFor(s)
	if err != nil {
		return err
	}
	defer clean()
	var limiter *transferLimiter
	if s.SpeedLimitKiB > 0 {
		limiter = &transferLimiter{bytesPerSecond: int64(s.SpeedLimitKiB) * 1024}
	}
	hash := sha256.New()
	writer := io.MultiWriter(out, hash)
	for i, p := range j.Parts {
		if err := ctx.Err(); err != nil {
			return err
		}
		if sizes[i] > 0 {
			f, err := partialOpen(j, e.partPath(j, i), os.O_RDONLY)
			if err != nil {
				return err
			}
			_, err = io.CopyN(writer, f, sizes[i])
			f.Close()
			if err != nil {
				return err
			}
		}
		start := p.Start + sizes[i]
		if start <= p.End {
			// Headers must be validated before any data is appended. Once a body has
			// begun streaming, a failure aborts this candidate rather than reusing it.
			var res *http.Response
			var cancel context.CancelFunc
			for _, route := range routes {
				res, cancel = mirrorRange(ctx, route.client, j.MirrorURL, j.MirrorValidator, *total, start, p.End)
				if res != nil {
					break
				}
				if ctx.Err() != nil {
					return ctx.Err()
				}
			}
			if res == nil {
				return errors.New("the alternate server refused the requested bytes; saved progress was kept")
			}
			err = copyMirrorBody(ctx, writer, res.Body, p.End-start+1, limiter, cancel)
			cancel()
			res.Body.Close()
			if err != nil {
				return err
			}
		}
	}
	if hex.EncodeToString(hash.Sum(nil)) != j.SHA256 {
		return errMirrorIntegrity
	}
	if err = out.Sync(); err != nil {
		return err
	}
	if err = out.Close(); err != nil {
		return err
	}
	e.saveMu.Lock()
	defer e.saveMu.Unlock()
	e.mu.Lock()
	if ctx.Err() != nil || j.Status != "downloading" {
		e.mu.Unlock()
		return context.Canceled
	}
	target := j.Target
	for {
		err = publishFile(tmp, target)
		if !errors.Is(err, os.ErrExist) {
			break
		}
		target, err = e.uniqueTargetLocked(j.Directory, j.FileName)
		if err != nil {
			break
		}
	}
	if err != nil {
		e.mu.Unlock()
		return err
	}
	old := *j
	j.Target, j.FileName = target, filepath.Base(target)
	j.URL, j.Validator = j.MirrorURL, j.MirrorValidator
	j.MirrorURL, j.MirrorValidator = "", ""
	j.Downloaded, j.Speed = *total, 0
	markVerifiedResult(j, hex.EncodeToString(hash.Sum(nil)))
	j.Status = "completed"
	markCompletedAt(j, time.Now())
	e.recordTemporaryCleanupLocked(j)
	if err = e.saveLocked(); err != nil {
		delete(e.pendingCleanup, j.ID)
		*j = old
		e.mu.Unlock()
		return errors.New("the verified file was saved, but download state could not be updated; original saved bytes were kept")
	}
	e.mu.Unlock()
	e.kickTemporaryCleanup()
	return nil
}

func mirrorRange(ctx context.Context, client *http.Client, link, validator string, total, start, end int64) (*http.Response, context.CancelFunc) {
	child, cancel := context.WithCancel(ctx)
	h := http.Header{}
	h.Set("Range", fmt.Sprintf("bytes=%d-%d", start, end))
	h.Set("If-Range", validator)
	// Transports already enforce connection and response-header timeouts.
	req, err := http.NewRequestWithContext(child, http.MethodGet, link, nil)
	if err != nil {
		cancel()
		return nil, nil
	}
	req.Header = h
	req.Header.Set("Accept-Encoding", "identity")
	response, err := withoutRedirects(client).Do(req)
	if err == nil {
		a, b, n, ok := parseContentRange(response.Header.Get("Content-Range"))
		encoding := response.Header.Get("Content-Encoding")
		if response.StatusCode == http.StatusPartialContent && response.Header.Get("ETag") == validator &&
			(encoding == "" || strings.EqualFold(encoding, "identity")) && ok && a == start && b == end && n == total &&
			(response.ContentLength < 0 || response.ContentLength == end-start+1) {
			return response, cancel
		}
		response.Body.Close()
	}
	cancel()
	return nil, nil
}

func copyMirrorBody(ctx context.Context, dst io.Writer, body io.Reader, n int64, limiter *transferLimiter, cancel context.CancelFunc) error {
	stall := time.AfterFunc(30*time.Second, cancel)
	defer stall.Stop()
	buf := make([]byte, 64*1024)
	for n > 0 {
		if err := ctx.Err(); err != nil {
			return err
		}
		stall.Reset(30 * time.Second)
		size, err := body.Read(buf[:min(int64(len(buf)), n)])
		stall.Stop()
		if size > 0 {
			if err2 := limiter.wait(ctx, size); err2 != nil {
				return err2
			}
			written, err2 := dst.Write(buf[:size])
			if err2 != nil {
				return err2
			}
			if written != size {
				return io.ErrShortWrite
			}
			n -= int64(size)
		}
		if n == 0 && err == io.EOF {
			return nil
		}
		if err != nil {
			return errors.New("alternate server transfer ended early; saved progress was kept")
		}
	}
	stall.Reset(30 * time.Second)
	m, err := body.Read(buf[:1])
	if m != 0 || err != io.EOF {
		return errors.New("alternate server did not respect its byte range; saved progress was kept")
	}
	return nil
}
