package downloader

import (
	"encoding/hex"
	"errors"
	"net/url"
	"strings"
)

// Only the stable publisher reference and exact selected representation intent
// survive while a media transfer is held. Never save a temporary signed URL.
type DeferredMediaIntent struct {
	PublisherSHA1     string `json:"publisherSha1"`
	PublisherURL      string `json:"publisherURL"`
	SourceURL         string `json:"sourceURL"`
	Source            string `json:"source"`
	MediaID           string `json:"mediaId"`
	FormatID          string `json:"formatId"`
	Identity          string `json:"identity"`
	FormatFingerprint string `json:"formatFingerprint"`
}

func (e *Engine) StartHeldResolvedMedia(id string, intent DeferredMediaIntent, direct string, size int64) error {
	err := e.queueChange(func() error {
		j, err := e.findLocked(id)
		if err != nil {
			return err
		}
		if j.DeferredMedia == nil || *j.DeferredMedia != intent || j.QueueID != "" || !j.QueueHeld || j.Status != "held" || j.Downloaded != 0 || e.active[id] != nil || j.ExpectedMediaBytes != size {
			return errors.New("Needs review: media selection changed; original hold preserved")
		}
		if err := validatePublicMediaTransfer(direct, e.settings); err != nil {
			return err
		}
		u, err := url.Parse(direct)
		if err != nil || !strings.EqualFold(u.Hostname(), "upload.wikimedia.org") || direct != intent.PublisherURL || !validPublisherIntent(intent) {
			return errors.New("Needs review: publisher representation changed")
		}
		old := *j
		j.URL = direct
		j.ExpectedPublisherSHA1 = intent.PublisherSHA1
		j.Status = "queued"
		j.QueueHeld = false
		j.DeferredMedia = nil
		j.Error = ""
		j.FirstRequested = true
		if err = e.saveLocked(); err != nil {
			*j = old
			return err
		}
		return nil
	})
	if err == nil {
		e.broadcast()
		e.kick()
	}
	return err
}

// A failed reinspection remains a held intent, not a queued transfer or a
// fabricated completed item. Persist the reason for the next library visit.
func (e *Engine) MarkHeldMediaReview(id string, intent DeferredMediaIntent, message string) error {
	err := e.queueChange(func() error {
		j, err := e.findLocked(id)
		if err != nil {
			return err
		}
		if j.DeferredMedia == nil || *j.DeferredMedia != intent || !j.QueueHeld || j.Status != "held" {
			return errors.New("media selection changed")
		}
		old := j.Error
		j.Error = message
		if err = e.saveLocked(); err != nil {
			j.Error = old
			return err
		}
		return nil
	})
	if err == nil {
		e.broadcast()
	}
	return err
}

func validPublisherIntent(intent DeferredMediaIntent) bool {
	if intent.Source != "wikimedia" || intent.FormatID != "original" || len(intent.PublisherSHA1) != 40 || strings.ToLower(intent.PublisherSHA1) != intent.PublisherSHA1 || strings.Trim(intent.PublisherSHA1, "0") == "" {
		return false
	}
	if _, err := hex.DecodeString(intent.PublisherSHA1); err != nil {
		return false
	}
	u, err := url.Parse(intent.PublisherURL)
	return err == nil && u.Scheme == "https" && u.Host == "upload.wikimedia.org" && u.User == nil && u.RawQuery == "" && u.Fragment == "" && strings.HasPrefix(u.Path, "/wikipedia/commons/") && !strings.HasPrefix(u.Path, "/wikipedia/commons/transcoded/")
}
