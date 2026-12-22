package media

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"path/filepath"
	"strings"
	"sync"
	"time"
)

// Batch resolution holds only transient, backend-owned representation URLs.
// The batch deliberately admits immediate, guarded progressive jobs only.
const BatchLimit = 20
const batchWorkers = 3
const batchTimeout = 90 * time.Second

type BatchItem struct {
	ID      string `json:"id"`
	URL     string `json:"url"`
	Status  string `json:"status"`
	Result  Result `json:"result"`
	Message string `json:"message"`
	JobID   string `json:"jobId,omitempty"`
}
type BatchSnapshot struct {
	Token string      `json:"token"`
	State string      `json:"state"`
	Limit int         `json:"limit"`
	Items []BatchItem `json:"items"`
}
type BatchChoice struct {
	ID       string `json:"id"`
	FormatID string `json:"formatId,omitempty"`
}
type BatchRequest struct {
	Choices   []BatchChoice `json:"choices"`
	Preset    Preset        `json:"preset"`
	Directory string        `json:"directory"`
	Priority  string        `json:"priority"`
}
type BatchPreview struct {
	ID        string `json:"id"`
	FormatID  string `json:"formatId,omitempty"`
	FileName  string `json:"fileName,omitempty"`
	SizeBytes int64  `json:"sizeBytes,omitempty"`
	Eligible  bool   `json:"eligible"`
	Message   string `json:"message,omitempty"`
}
type BatchReceipt struct {
	ID      string `json:"id"`
	JobID   string `json:"jobId,omitempty"`
	Status  string `json:"status"`
	Message string `json:"message,omitempty"`
}
type BatchAdmission struct {
	Plan      Plan
	Identity  string
	Directory string
	Priority  string
}
type Batch struct {
	mu           sync.Mutex
	token, state string
	items        []BatchItem
	cancel       context.CancelFunc
	done         chan struct{}
	submitDone   chan struct{}
	receipts     []BatchReceipt
}
type BatchResolveFunc func(context.Context, string) (Result, error)
type BatchAdmitFunc func(BatchAdmission) (string, error)

func NewBatch(links []string) (*Batch, error) {
	if len(links) == 0 || len(links) > BatchLimit {
		return nil, fmt.Errorf("select between 1 and %d media items for review", BatchLimit)
	}
	var rnd [16]byte
	if _, e := rand.Read(rnd[:]); e != nil {
		return nil, e
	}
	b := &Batch{token: hex.EncodeToString(rnd[:]), state: "pending", done: make(chan struct{}), items: make([]BatchItem, 0, len(links))}
	seen := map[string]bool{}
	for _, raw := range links {
		l := Classify(raw)
		if l.Kind == KindInvalid {
			return nil, errors.New("the batch contains an invalid link")
		}
		// Do not collapse duplicate media with different provider URLs here; exact
		// resolved identity is checked before submission.
		if seen[l.URL] {
			return nil, errors.New("the batch contains the same link more than once")
		}
		seen[l.URL] = true
		b.items = append(b.items, BatchItem{ID: fmt.Sprintf("item-%d", len(b.items)+1), URL: l.URL, Status: "waiting"})
	}
	return b, nil
}
func (b *Batch) Start(parent context.Context, resolve BatchResolveFunc, finished func()) {
	b.mu.Lock()
	if b.state != "pending" {
		b.mu.Unlock()
		if finished != nil {
			finished()
		}
		return
	}
	ctx, cancel := context.WithTimeout(parent, batchTimeout)
	b.cancel = cancel
	b.state = "resolving"
	b.mu.Unlock()
	go func() {
		defer func() {
			cancel()
			if finished != nil {
				finished()
			}
			close(b.done)
		}()
		jobs := make(chan int)
		var wg sync.WaitGroup
		for i := 0; i < batchWorkers; i++ {
			wg.Add(1)
			go func() {
				defer wg.Done()
				for index := range jobs {
					if ctx.Err() != nil {
						return
					}
					b.mu.Lock()
					raw := b.items[index].URL
					b.items[index].Status = "resolving"
					b.mu.Unlock()
					result, err := resolve(ctx, raw)
					b.mu.Lock()
					item := &b.items[index]
					if b.state == "cancelling" {
						item.Status = "cancelled"
						item.Message = "Inspection cancelled."
					} else if err != nil {
						item.Status = "unavailable"
						item.Message = "Media inspection did not complete. Inspect again."
					} else {
						item.Result = result
						// Do not retain large artwork for 20 independently resolved items.
						item.Result.Thumbnail = ""
						item.Status = "unavailable"
						item.Message = result.Message
						if batchResultAllowed(result) {
							for _, f := range result.Formats {
								if f.Downloadable {
									if _, e := result.Plan(f.ID); e == nil {
										item.Status = "ready"
										item.Message = ""
										break
									}
								}
							}
						}
					}
					b.mu.Unlock()
				}
			}()
		}
		for i := range b.items {
			select {
			case jobs <- i:
			case <-ctx.Done():
				break
			}
			if ctx.Err() != nil {
				break
			}
		}
		close(jobs)
		wg.Wait()
		b.mu.Lock()
		if b.state == "cancelling" {
			b.state = "cancelled"
			for i := range b.items {
				b.items[i].Result = Result{}
				b.items[i].Status = "cancelled"
				b.items[i].Message = "Inspection cancelled."
			}
		} else {
			b.state = "review"
			for i := range b.items {
				if b.items[i].Status == "waiting" || b.items[i].Status == "resolving" {
					b.items[i].Status = "unavailable"
					b.items[i].Message = "Inspection time limit reached. Inspect again."
				}
			}
		}
		b.cancel = nil
		b.mu.Unlock()
	}()
}
func batchResultAllowed(r Result) bool {
	return (r.Status == StatusVerified || r.Status == StatusPartial) && (r.Kind == KindAudio || r.Kind == KindVideo) && r.MediaID != "" && r.Source != "" && r.Source != "spotify"
}
func (b *Batch) Snapshot() BatchSnapshot {
	b.mu.Lock()
	defer b.mu.Unlock()
	return b.snapshotLocked()
}
func (b *Batch) snapshotLocked() BatchSnapshot {
	out := BatchSnapshot{Token: b.token, State: b.state, Limit: BatchLimit, Items: append([]BatchItem(nil), b.items...)}
	for i := range out.Items {
		// Ensure Go callers cannot get a handle to the backend representation map.
		out.Items[i].Result.plans = nil
		out.Items[i].Result.expiresAt = time.Time{}
		out.Items[i].Result.Formats = append([]Format(nil), out.Items[i].Result.Formats...)
		out.Items[i].Result.Items = append([]Item(nil), out.Items[i].Result.Items...)
		out.Items[i].Result.Recommendations = append([]Recommendation(nil), out.Items[i].Result.Recommendations...)
		out.Items[i].Result.SubtitleLanguages = append([]SubtitleLanguage(nil), out.Items[i].Result.SubtitleLanguages...)
		out.Items[i].Result.Chapters = append([]Chapter(nil), out.Items[i].Result.Chapters...)
	}
	return out
}
func (b *Batch) Cancel() error {
	b.mu.Lock()
	defer b.mu.Unlock()
	switch b.state {
	case "resolving":
		b.state = "cancelling"
		b.cancel()
	case "cancelling", "cancelled": // Idempotent.
	case "review":
		b.state = "cancelled"
		for i := range b.items {
			b.items[i].Result = Result{}
			b.items[i].Status = "cancelled"
			b.items[i].Message = "Review cancelled."
		}
	case "submitting":
		return errors.New("batch admission is already in progress; wait for its individual receipts")
	case "submitted":
		return errors.New("batch already submitted; manage accepted jobs in Downloads")
	default:
		return errors.New("batch has not started")
	}
	return nil
}
func (b *Batch) Wait() {
	<-b.done
	b.mu.Lock()
	d := b.submitDone
	b.mu.Unlock()
	if d != nil {
		<-d
	}
}
func (b *Batch) prepareLocked(preset Preset, choices []BatchChoice) ([]BatchPreview, []BatchAdmission, error) {
	if b.state != "review" {
		return nil, nil, errors.New("wait for current media inspection or start a new review")
	}
	if len(choices) == 0 || len(choices) > len(b.items) {
		return nil, nil, errors.New("choose at least one inspected item")
	}
	if preset.Mode != "" {
		if preset.Name == "" {
			preset.Name = "Batch preference"
		}
		if preset.Preference == "" {
			preset.Preference = "recommended"
		}
		if preset.OutputFormat == "" {
			preset.OutputFormat = "original"
		}
		if e := validatePreset(preset); e != nil {
			return nil, nil, e
		}
	} else if preset.OutputFormat != "" || preset.Preference != "" || preset.MaxHeight != 0 {
		return nil, nil, errors.New("choose a media mode for the common quality preference")
	}
	index := map[string]BatchItem{}
	for _, it := range b.items {
		index[it.ID] = it
	}
	seen := map[string]bool{}
	identities := map[string]bool{}
	previews := make([]BatchPreview, 0, len(choices))
	admissions := make([]BatchAdmission, 0, len(choices))
	for _, ch := range choices {
		it, ok := index[ch.ID]
		if !ok || seen[ch.ID] {
			return nil, nil, errors.New("invalid or duplicate batch selection")
		}
		seen[ch.ID] = true
		p := BatchPreview{ID: ch.ID}
		var adm BatchAdmission
		func() {
			if it.Status != "ready" || !batchResultAllowed(it.Result) {
				p.Message = "This item is not available for a guarded direct media download."
				return
			}
			formatID := ch.FormatID
			if formatID == "" {
				if preset.Mode != "" {
					f, ok := SelectPresetFormat(it.Result, preset)
					if !ok {
						p.Message = "No available format matches the common preference; choose an individual format."
						return
					}
					formatID = f.ID
				} else {
					formatID = it.Result.RecommendedFormatID
				}
			}
			p.FormatID = formatID
			plan, e := it.Result.PlanWithName(formatID, preset.NamingTemplate)
			if e != nil {
				p.Message = e.Error()
				return
			}
			var format Format
			for _, f := range it.Result.Formats {
				if f.ID == formatID {
					format = f
					break
				}
			}
			if !format.Downloadable || format.ProcessingRequired || plan.Source == "" || plan.MediaID == "" || plan.FormatID == "" {
				p.Message = "A guarded direct representation is not available."
				return
			}
			key, _ := json.Marshal([]string{plan.Source, plan.MediaID, plan.FormatID, format.Mode, format.Extension})
			digest := sha256.Sum256(key)
			identity := hex.EncodeToString(digest[:])
			if identities[identity] {
				p.Message = "Another selected item resolves to the same media representation; deselect one."
				return
			}
			identities[identity] = true
			p.FileName = plan.FileName
			p.SizeBytes = plan.SizeBytes
			p.Eligible = true
			adm = BatchAdmission{Plan: plan, Identity: identity}
		}()
		previews = append(previews, p)
		admissions = append(admissions, adm)
	}
	return previews, admissions, nil
}
func (b *Batch) Preview(preset Preset, choices []BatchChoice) ([]BatchPreview, error) {
	b.mu.Lock()
	defer b.mu.Unlock()
	previews, _, e := b.prepareLocked(preset, choices)
	return previews, e
}
func (b *Batch) Confirm(req BatchRequest, admit BatchAdmitFunc) ([]BatchReceipt, error) {
	b.mu.Lock()
	if b.state == "submitted" {
		out := append([]BatchReceipt(nil), b.receipts...)
		b.mu.Unlock()
		return out, nil
	}
	previews, admissions, e := b.prepareLocked(req.Preset, req.Choices)
	if e != nil {
		b.mu.Unlock()
		return nil, e
	}
	if req.Priority != "" && req.Priority != "low" && req.Priority != "normal" && req.Priority != "high" {
		b.mu.Unlock()
		return nil, errors.New("invalid download priority")
	}
	directory := req.Directory
	if directory == "" {
		directory = req.Preset.Directory
	}
	if directory != "" && !filepath.IsAbs(directory) {
		b.mu.Unlock()
		return nil, errors.New("choose an absolute destination folder")
	}
	for _, p := range previews {
		if !p.Eligible {
			b.mu.Unlock()
			return nil, errors.New("review the incompatible or expired selected items before submitting")
		}
	}
	b.state = "submitting"
	b.submitDone = make(chan struct{})
	done := b.submitDone
	b.mu.Unlock()
	defer close(done)
	receipts := make([]BatchReceipt, 0, len(previews))
	for i, p := range previews {
		adm := admissions[i]
		adm.Directory = directory
		adm.Priority = req.Priority
		// The download engine may reject a newly conflicting duplicate, policy,
		// file destination or expired URL. Expose one receipt per item, never retry
		// silently. An admitted job may subsequently fail during actual transfer.
		var id string
		var err error
		b.mu.Lock()
		for j := range b.items {
			if b.items[j].ID == p.ID {
				_, err = b.items[j].Result.Plan(p.FormatID)
				break
			}
		}
		b.mu.Unlock()
		if err == nil {
			id, err = admit(adm)
		}
		rec := BatchReceipt{ID: p.ID, JobID: id, Status: "accepted"}
		if err != nil || id == "" {
			rec.Status = "failed"
			rec.Message = "Download was not accepted."
			if err != nil {
				rec.Message = err.Error()
			}
			rec.JobID = ""
		}
		receipts = append(receipts, rec)
		b.mu.Lock()
		for j := range b.items {
			if b.items[j].ID == rec.ID {
				b.items[j].Status = rec.Status
				b.items[j].Message = rec.Message
				b.items[j].JobID = rec.JobID
			}
		}
		b.mu.Unlock()
	}
	b.mu.Lock()
	b.state = "submitted"
	b.receipts = append([]BatchReceipt(nil), receipts...)
	// Drop all transient representation URLs on submission, even failed items;
	// a failed item requires a fresh inspection rather than blind duplicate retry.
	for i := range b.items {
		b.items[i].Result.plans = nil
		b.items[i].Result.expiresAt = time.Time{}
		if b.items[i].Status == "ready" {
			b.items[i].Status = "not-selected"
		}
	}
	b.mu.Unlock()
	return receipts, nil
}

// Collection selection is a server-side membership check. A selected item is
// separately re-resolved; enumeration availability cannot authorize a download.
func ValidateBatchCollection(collection Result, links []string) error {
	if collection.Kind != KindPlaylist && collection.Kind != KindAlbum && collection.Kind != KindCollection {
		return errors.New("inspect a collection first")
	}
	allowed := map[string]bool{}
	for _, item := range collection.Items {
		switch strings.ToLower(item.Availability) {
		case "private", "premium_only", "subscriber_only", "needs_auth", "unavailable":
			continue
		}
		allowed[item.URL] = true
	}
	for _, raw := range links {
		l := Classify(raw)
		if !allowed[l.URL] {
			return errors.New("selected media item is not available in the inspected collection")
		}
	}
	return nil
}
