package downloader

import (
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"strings"
)

const duplicateCode = "YWD_DUPLICATE"

// targetForAddLocked makes the duplicate decision and reserves its filename
// in the caller's critical section. URL comparison never rewrites a request.
func validMediaIdentity(value string) bool {
	decoded, err := hex.DecodeString(value)
	return err == nil && len(decoded) == sha256.Size && value == strings.ToLower(value)
}

func (e *Engine) targetForAddLocked(dir, name, link, decision string) (string, error) {
	return e.targetForMediaAddLocked(dir, name, link, decision, "")
}

// Resolved media's stable identity is opaque: it captures provider media ID,
// chosen output and format at the orchestrator. Short-lived signed URLs may
// differ for the same media. Ordinary URL duplicate handling stays unchanged.
func (e *Engine) targetForMediaAddLocked(dir, name, link, decision, mediaIdentity string) (string, error) {
	switch decision {
	case "", "keep", "rename":
	default:
		return "", errors.New("invalid duplicate download decision")
	}
	target := filepath.Join(dir, cleanName(name))
	if decision == "keep" {
		return e.uniqueTargetLocked(dir, name)
	}
	for _, job := range e.jobs {
		sameName := strings.EqualFold(filepath.Clean(job.Target), target)
		keyedMedia := mediaIdentity != "" && job.PublicMedia && validMediaIdentity(job.MediaIdentity)
		sameDestination := strings.EqualFold(filepath.Clean(job.Directory), filepath.Clean(dir))
		if decision != "rename" && keyedMedia && sameDestination && job.MediaIdentity == mediaIdentity {
			// The media dialog can inspect/open a completed matching file as
			// well as identify an existing incomplete transfer.
			return "", fmt.Errorf("%s:%s", duplicateCode, job.ID)
		}
		// Two keyed media plans compare their stable identity and destination,
		// not transient signed URLs. Legacy unkeyed records still use URL.
		sameURL := decision != "rename" && !keyedMedia && (job.URL == link || job.MirrorURL == link)
		if !sameName && !sameURL {
			continue
		}
		id := "-"
		if (job.Status == "paused" || job.Status == "error" || job.Status == "queued") && !job.QueueHeld && e.active[job.ID] == nil {
			id = job.ID
		}
		return "", fmt.Errorf("%s:%s", duplicateCode, id)
	}
	if _, err := os.Lstat(target); err == nil {
		return "", fmt.Errorf("%s:-", duplicateCode)
	} else if !os.IsNotExist(err) {
		return "", err
	}
	return target, nil
}
