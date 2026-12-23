package downloader

import (
	"crypto/sha256"
	"encoding/json"
	"errors"
	"fmt"
	"regexp"
)

var reviewID = regexp.MustCompile("^[a-zA-Z0-9_-]{16,80}$")

func reviewFingerprint(id string, request any) (string, error) {
	if id == "" {
		return "", nil
	}
	if !reviewID.MatchString(id) {
		return "", errors.New("invalid review operation ID")
	}
	data, err := json.Marshal(request)
	if err != nil {
		return "", err
	}
	return fmt.Sprintf("%x", sha256.Sum256(data)), nil
}

// A retry is only accepted for precisely the original request, never a changed
// selection. Existing persisted records supply the receipt across restarts.
func (e *Engine) reviewReceiptLocked(id, fingerprint string, count int) ([]string, error) {
	if id == "" {
		return nil, nil
	}
	found := make([]string, count)
	n := 0
	for _, job := range e.jobs {
		if job.ReviewOperationID != id {
			continue
		}
		if job.ReviewFingerprint != fingerprint || job.ReviewOrder < 0 || job.ReviewOrder >= count || found[job.ReviewOrder] != "" {
			return nil, errors.New("review operation already belongs to a different request")
		}
		found[job.ReviewOrder] = job.ID
		n++
	}
	if n == 0 {
		return nil, nil
	}
	if n != count {
		return nil, errors.New("review operation has incomplete history; review existing downloads before trying again")
	}
	return found, nil
}

func (e *Engine) SetDefaultDownloadTiming(value string) error {
	if value != "now" && value != "list" {
		return errors.New("choose Download now or Add to list")
	}
	err := e.queueChange(func() error {
		old := e.settings.DefaultDownloadTiming
		e.settings.DefaultDownloadTiming = value
		if err := e.saveLocked(); err != nil {
			e.settings.DefaultDownloadTiming = old
			return err
		}
		return nil
	})
	if err == nil {
		e.broadcast()
	}
	return err
}
