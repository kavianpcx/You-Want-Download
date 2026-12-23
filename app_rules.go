package main

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/collections"
	"github.com/kavianpcx/You-Want-Download/internal/downloader"
)

func (a *App) ListSmartRules() ([]collections.SmartRule, error) {
	s, err := a.collectionStore()
	if err != nil {
		return nil, err
	}
	return s.ListSmartRules()
}
func (a *App) SaveSmartRule(rule collections.SmartRule) (string, error) {
	s, err := a.collectionStore()
	if err != nil {
		return "", err
	}
	if rule.Action.PresetID != "" {
		if len(rule.Match.MediaTypes) == 0 {
			return "", errors.New("media preset rules must specify applicable media types")
		}
		saved, e := a.ListMediaPresets()
		if e != nil {
			return "", e
		}
		found := false
		for _, p := range saved.Presets {
			if p.ID == rule.Action.PresetID {
				found = true
				break
			}
		}
		if !found {
			return "", errors.New("choose an existing media preset")
		}
	}
	if rule.Action.QueueID != "" {
		found := false
		for _, q := range a.engine.Snapshot().Queues {
			if q.ID == rule.Action.QueueID {
				found = true
				break
			}
		}
		if !found {
			return "", errors.New("choose an existing queue")
		}
	}
	return s.SaveSmartRule(rule)
}

// InspectSmartRuleDestination checks the existing directory or nearest parent
// without writing anything. Future downloads still validate the destination.
func (a *App) InspectSmartRuleDestination(path string) (collections.DestinationReadiness, error) {
	return collections.InspectDestination(path)
}

func (a *App) DeleteSmartRule(id string) error {
	s, err := a.collectionStore()
	if err != nil {
		return err
	}
	return s.DeleteSmartRule(id)
}
func (a *App) MoveSmartRule(id string, position int) error {
	s, err := a.collectionStore()
	if err != nil {
		return err
	}
	return s.MoveSmartRule(id, position)
}

// PreviewSmartRules never starts a download. It is the same evaluation used
// immediately before the confirmed AddSmartDownload operation. A fingerprint
// binds the exact context and decision to prevent changes since preview.
func (a *App) PreviewSmartRules(context collections.RuleContext) (collections.RuleDecision, error) {
	s, err := a.collectionStore()
	if err != nil {
		return collections.RuleDecision{}, err
	}
	queues := a.engine.Snapshot().Queues
	ids := make([]string, 0, len(queues))
	for _, q := range queues {
		ids = append(ids, q.ID)
	}
	presetIDs := []string{}
	if context.MediaType == "video" || context.MediaType == "audio" || context.MediaType == "playlist" || context.MediaType == "album" {
		if saved, e := a.ListMediaPresets(); e == nil {
			for _, p := range saved.Presets {
				presetIDs = append(presetIDs, p.ID)
			}
		}
	}
	decision, err := s.PreviewSmartRules(context, ids, presetIDs)
	if err != nil {
		return collections.RuleDecision{}, err
	}
	if decision.AppliedFields["queueId"] == "unavailable" {
		decision.BlockingReason = "A matching rule refers to a missing queue. Review or disable that rule before adding."
	}
	if decision.AppliedFields["presetId"] == "unavailable" {
		decision.BlockingReason = "A matching rule refers to an unavailable preset. Review or disable that rule before adding."
	}
	if decision.QueueID != "" && !context.ExplicitQueue {
		for _, q := range queues {
			if q.ID == decision.QueueID && (q.ScheduledAt != "" || q.StopAt != "" || q.WeeklySchedule != nil) {
				decision.BlockingReason = "This queue has an existing schedule. Rule insertion is unavailable without changing that schedule."
				break
			}
		}
	}
	raw, err := json.Marshal(struct {
		Context  collections.RuleContext
		Decision collections.RuleDecision
	}{context, decision})
	if err != nil {
		return collections.RuleDecision{}, err
	}
	hash := sha256.Sum256(raw)
	decision.Fingerprint = hex.EncodeToString(hash[:])
	return decision, nil
}

type SmartDownloadRequest struct {
	Download           downloader.AddRequest   `json:"download"`
	Context            collections.RuleContext `json:"context"`
	PreviewFingerprint string                  `json:"previewFingerprint"`
}
type SmartDownloadResult struct {
	ID       string                   `json:"id"`
	Decision collections.RuleDecision `json:"decision"`
	Warnings []string                 `json:"warnings"`
}

// This intentionally handles one directly requested download. Batch and
// token-validated media must continue through their own atomic entry points.
// A user-confirmed preview is required; ordinary Add remains backwards
// compatible. The download's explicit choices always win over rule defaults.
func (a *App) AddSmartDownload(request SmartDownloadRequest) (SmartDownloadResult, error) {
	arg := request.Download
	c := request.Context
	if arg.PublicMedia {
		return SmartDownloadResult{}, errors.New("use the media-specific confirmed operation for media plans")
	}
	if c.URL != arg.URL || c.FileName != arg.FileName || c.ExplicitDestination != arg.Directory {
		return SmartDownloadResult{}, errors.New("download details changed; preview the rule result again")
	}
	if arg.QueueID != "" && (!c.ExplicitQueue || c.QueueID != arg.QueueID) || arg.Priority != "" && (!c.ExplicitPriority || c.Priority != arg.Priority) {
		return SmartDownloadResult{}, errors.New("queue or priority changed; preview the rule result again")
	}
	if c.ExplicitQueue && c.QueueID != arg.QueueID || c.ExplicitPriority && c.Priority != arg.Priority {
		return SmartDownloadResult{}, errors.New("explicit action changed; preview the rule result again")
	}
	decision, err := a.PreviewSmartRules(c)
	if err != nil {
		return SmartDownloadResult{}, err
	}
	if request.PreviewFingerprint == "" || request.PreviewFingerprint != decision.Fingerprint {
		return SmartDownloadResult{}, errors.New("smart-rule preview changed; preview again before adding")
	}
	if decision.BlockingReason != "" {
		return SmartDownloadResult{}, errors.New(decision.BlockingReason)
	}
	if decision.PresetID != "" {
		return SmartDownloadResult{}, errors.New("media preset rules require the Media workspace; ordinary download was not started")
	}
	arg.Directory = decision.Destination
	arg.QueueID = decision.QueueID
	arg.RequireUnscheduledQueue = decision.QueueID != "" && !c.ExplicitQueue
	arg.Priority = decision.Priority
	id, err := a.Add(arg)
	if err != nil {
		return SmartDownloadResult{}, err
	}
	result := SmartDownloadResult{ID: id, Decision: decision, Warnings: append([]string{}, decision.Warnings...)}
	if len(decision.CollectionIDs)+len(decision.TagNames) > 0 || decision.Category != "" {
		// The actual job has already committed. Sidecar failure cannot turn this
		// into a failed Add: such a response could prompt a duplicate retry.
		s, err := a.collectionStore()
		if err == nil {
			_, err = a.engine.Get(id)
			if err == nil {
				err = s.ApplyRuleMetadata(id, decision, []collections.Job{{ID: id}})
			}
		}
		if err != nil {
			result.Warnings = append(result.Warnings, fmt.Sprintf("Download added, but organization metadata could not be saved: %v", err))
		}
	}
	return result, nil
}

func (a *App) ListVirtualCollections() ([]collections.VirtualView, error) {
	if err := a.waitForEngine(); err != nil {
		return nil, err
	}
	return collections.VirtualCollections(a.collectionSnapshot(), time.Now()), nil
}
func (a *App) ListDownloadTags() ([]collections.NamedView, error) {
	s, err := a.collectionStore()
	if err != nil {
		return nil, err
	}
	return s.ListDownloadTags(a.collectionSnapshot())
}
func (a *App) ListDownloadCategories() ([]collections.NamedView, error) {
	s, err := a.collectionStore()
	if err != nil {
		return nil, err
	}
	return s.ListDownloadCategories(a.collectionSnapshot())
}
func (a *App) SetDownloadTags(jobIDs, tags []string, include bool) error {
	s, err := a.collectionStore()
	if err != nil {
		return err
	}
	return s.SetDownloadTags(jobIDs, tags, include, a.collectionSnapshot())
}
func (a *App) SetDownloadCategory(jobIDs []string, category string) error {
	s, err := a.collectionStore()
	if err != nil {
		return err
	}
	return s.SetDownloadCategory(jobIDs, category, a.collectionSnapshot())
}
