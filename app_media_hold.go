package main

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"github.com/kavianpcx/You-Want-Download/internal/downloader"
	"github.com/kavianpcx/You-Want-Download/internal/media"
	"net/url"
	"os"
	"strings"
	"time"
)

func heldMediaIntent(r media.Result, p media.Plan, formatID string) (downloader.DeferredMediaIntent, error) {
	u, err := url.Parse(p.SourceURL)
	if err != nil || u.Scheme != "https" || !strings.EqualFold(u.Hostname(), "commons.wikimedia.org") || u.User != nil || u.RawQuery != "" || u.Fragment != "" || p.Source != "wikimedia" || p.MediaID == "" || p.SizeBytes <= 0 || formatID != "original" || p.FormatID != "original" || p.PublisherSHA1 == "" {
		return downloader.DeferredMediaIntent{}, errors.New("Delayed download requires a stable, verified publisher source")
	}
	for _, f := range r.Formats {
		if f.ID != formatID || !f.Downloadable || f.ProcessingRequired || !f.CanHold {
			continue
		}
		key, _ := json.Marshal([]string{p.Source, p.MediaID, p.FormatID, f.Mode, f.Extension})
		id := sha256.Sum256(key)
		details, _ := json.Marshal([]any{f.Mode, f.Extension, f.Width, f.Height, f.FPS, f.VideoCodec, f.AudioCodec, f.AudioLanguage, f.AudioBitrateKbps, f.BitrateKbps, p.SizeBytes, p.PublisherSHA1, p.URL})
		hash := sha256.Sum256(details)
		return downloader.DeferredMediaIntent{PublisherSHA1: p.PublisherSHA1, PublisherURL: p.URL, SourceURL: p.SourceURL, Source: p.Source, MediaID: p.MediaID, FormatID: p.FormatID, Identity: hex.EncodeToString(id[:]), FormatFingerprint: hex.EncodeToString(hash[:])}, nil
	}
	return downloader.DeferredMediaIntent{}, errors.New("Delayed download is unavailable for this format")
}
func (a *App) HoldResolvedMedia(token, formatID, directory, template, priority string) (string, error) {
	a.media.mu.Lock()
	if token == "" || token != a.media.token || time.Now().After(a.media.deadline) || a.media.submitting {
		a.media.mu.Unlock()
		return "", errors.New("media selection expired or already submitted; inspect again")
	}
	plan, err := a.media.result.PlanWithName(formatID, template)
	if err != nil {
		a.media.mu.Unlock()
		return "", err
	}
	intent, err := heldMediaIntent(a.media.result, plan, formatID)
	if err != nil {
		a.media.mu.Unlock()
		return "", err
	}
	a.media.submitting = true
	a.media.mu.Unlock()
	id, err := a.Add(downloader.AddRequest{URL: intent.SourceURL, FileName: plan.FileName, Directory: directory, PublicMedia: true, ExpectedMediaBytes: plan.SizeBytes, MediaIdentity: intent.Identity, Priority: priority, Hold: true, DeferredMedia: &intent})
	a.media.mu.Lock()
	a.media.submitting = false
	if err == nil {
		a.media.token = ""
		a.media.result = media.Result{}
	}
	a.media.mu.Unlock()
	return id, err
}
func (a *App) startHeldMedia(j *downloader.Job) error {
	cfg := a.engine.Snapshot().Settings
	if cfg.ProxyURL != "" || cfg.NetworkMode != "system" {
		return errors.New("Needs review: current routing does not allow verified direct media")
	}
	for _, key := range []string{"HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"} {
		if os.Getenv(key) != "" {
			return errors.New("Needs review: configured proxy is not supported by this media resolver")
		}
	}
	intent := *j.DeferredMedia
	ctx, cancel := context.WithTimeout(context.Background(), 45*time.Second)
	defer cancel()
	r, err := media.NewResolver(media.Options{DirectPlanSupported: true}).Resolve(ctx, intent.SourceURL)
	if err != nil {
		return fmt.Errorf("Needs review: %w", err)
	}
	p, err := r.Plan(intent.FormatID)
	if err != nil {
		return errors.New("Needs review: selected representation no longer available; previous hold retained")
	}
	current, err := heldMediaIntent(r, p, intent.FormatID)
	if err != nil || current != intent || p.SizeBytes != j.ExpectedMediaBytes {
		return errors.New("Needs review: publisher representation changed; previous hold retained")
	}
	return a.engine.StartHeldResolvedMedia(j.ID, intent, p.URL, p.SizeBytes)
}
