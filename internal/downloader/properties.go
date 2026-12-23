package downloader

import (
	"encoding/hex"
	"errors"
	"os"
	"path/filepath"
	"strings"
)

type DownloadEdit struct {
	URL         string `json:"url"`
	Directory   string `json:"directory"`
	FileName    string `json:"fileName"`
	Restart     bool   `json:"restart"`
	KeepPartial bool   `json:"keepPartial"`
}

// EditDownload does not start transfers. A replacement source or destination
// directory gets a fresh part-file identity unless a refreshed URL was verified.
func (e *Engine) EditDownload(id string, arg DownloadEdit) (string, error) {
	if len(arg.URL) > 8192 {
		return "", errors.New("download URL is too long")
	}
	link, err := validateURL(arg.URL)
	if err != nil {
		return "", errors.New("enter a valid HTTP(S) download URL without credentials")
	}
	dir := strings.TrimSpace(arg.Directory)
	if !filepath.IsAbs(dir) {
		return "", errors.New("choose an absolute download folder")
	}
	dir = filepath.Clean(dir)
	name := strings.TrimSpace(arg.FileName)
	if name == "" || cleanName(name) != name {
		return "", errors.New("enter a valid file name without folder separators or reserved characters")
	}
	var proof *refreshProof
	if arg.KeepPartial {
		if arg.Restart {
			return "", errors.New("choose either keep progress or restart, not both")
		}
		proof, err = e.verifyRefreshedURL(id, link, dir, name)
		if err != nil {
			return "", err
		}
	}
	newIDValue := id
	err = e.queueChange(func() error {
		j, err := e.findLocked(id)
		if err != nil {
			return err
		}
		if j.BrowserPin != nil {
			return errBrowserHandoff
		}
		if j.BrowserCapture != nil && link != j.URL {
			return errCaptureRelink
		}
		if j.PublicMedia && link != j.URL {
			return errMediaRelink
		}
		switch j.Status {
		case "held", "paused", "error":
		default:
			return errors.New("pause the download before editing; completed downloads cannot be edited")
		}
		if _, active := e.active[id]; active {
			return errors.New("the download is still pausing; try saving again in a moment")
		}
		old := *j
		if proof != nil && !proof.matches(j) {
			return errors.New("the download changed while checking the new link; try again")
		}
		replaceParts := proof == nil && (link != j.URL || dir != j.Directory)
		if replaceParts {
			_, bytes, err := e.partialSizes(j, j.Parts)
			if err != nil {
				return err
			}
			if max(bytes, j.Downloaded) > 0 && !arg.Restart {
				return errors.New("changing the link or folder would discard partial data; confirm the restart to continue")
			}
		}
		target := j.Target
		if dir != j.Directory || name != j.FileName {
			if err := os.MkdirAll(dir, 0755); err != nil {
				return err
			}
			target, err = e.uniqueTargetLocked(dir, name)
			if err != nil {
				return err
			}
		}
		j.Directory, j.Target, j.FileName = dir, target, filepath.Base(target)
		if proof != nil && proof.mirrorTag != "" {
			j.MirrorURL, j.MirrorValidator = link, proof.mirrorTag
		} else if proof != nil || link != j.URL || dir != old.Directory {
			j.URL = link
			j.MirrorURL, j.MirrorValidator = "", ""
		}
		j.Error = ""
		if proof != nil {
			j.Downloaded = proof.downloaded
			if proof.mirrorTag == "" && !proof.clearMirror {
				j.DirectRefresh = true
			}
			j.QueueRetryAt, j.QueueRetryCount = "", 0
			j.Routes, j.Speed = nil, 0
		}
		if j.Status == "error" {
			j.Status = "paused"
		}
		if replaceParts {
			j.ID = newID()
			j.TempToken = ""
			setNewTransferLayout(j)
			j.DirectRefresh = false
			j.PreviousParts = 0
			j.SingleConnection = false
			j.QueueRetryAt, j.QueueRetryCount = "", 0
			j.Parts, j.Routes, j.Total = nil, nil, nil
			j.Downloaded, j.Speed, j.Validator, j.Verified = 0, 0, "", false
			j.ActualSHA256, j.VerificationState, j.CompletedAt, j.FailedAt = "", "", "", ""
			normalizeVerification(j)
		}
		if err := e.saveLocked(); err != nil {
			*j = old
			return err
		}
		newIDValue = j.ID
		// Commit before deleting old data, and only remove this download's
		// generated temporary names, never the user's completed target.
		if replaceParts && len(old.ID) == 32 {
			if _, err := hex.DecodeString(old.ID); err == nil {
				for i := range old.Parts {
					_ = removeCacheOrLegacy(&old, e.partPath(&old, i))
				}
				if old.SingleConnection {
					_ = removeCacheOrLegacy(&old, backupPlainPath(&old))
				}
				for i := 0; i < old.PreviousParts; i++ {
					_ = removeCacheOrLegacy(&old, originalPartPath(&old, i))
				}
			}
		}
		return nil
	})
	if err != nil {
		return "", err
	}
	e.broadcast()
	return newIDValue, nil
}

// ResumeOriginalLink is the explicit one-shot fallback for a rejected URL
// replacement. Never release queued items or pick up a file changed in parallel.
func (e *Engine) ResumeOriginalLink(id, original, mirror string) error {
	if err := e.queueChange(func() error {
		j, err := e.findLocked(id)
		if err != nil {
			return err
		}
		if j.QueueHeld || j.URL != original || j.MirrorURL != mirror ||
			(j.Status != "paused" && j.Status != "error") || e.active[id] != nil {
			return errors.New("the download changed; open Properties again")
		}
		_, saved, err := e.partialSizes(j, j.Parts)
		if err != nil {
			return err
		}
		if saved == 0 {
			return errors.New("there are no saved bytes to resume")
		}
		old := *j
		j.MirrorURL, j.MirrorValidator = "", ""
		j.Status, j.Error, j.ScheduledAt = "queued", "", ""
		j.QueueRetryAt, j.QueueRetryCount = "", 0
		if err := e.saveLocked(); err != nil {
			*j = old
			return err
		}
		return nil
	}); err != nil {
		return err
	}
	e.broadcast()
	e.kick()
	return nil
}
