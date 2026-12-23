package media

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"net/url"
	"os"
	"path"
	"path/filepath"
	"strings"
	"sync"
	"time"
)

// Batch resolution holds only transient, backend-owned representation URLs.
// The batch deliberately admits immediate, guarded progressive jobs only.
const BatchLimit = 1000
const batchWorkers = 3
const batchTimeout = 45 * time.Minute
const batchItemTimeout = 45 * time.Second

type BatchItem struct {
	Direct   bool   `json:"direct,omitempty"`
	Artwork  bool   `json:"artwork,omitempty"`
	ID       string `json:"id"`
	Position int    `json:"position"`
	URL      string `json:"url"`
	Status   string `json:"status"`
	Result   Result `json:"result"`
	Message  string `json:"message"`
	JobID    string `json:"jobId,omitempty"`
}
type BatchSnapshot struct {
	Mixed           bool        `json:"mixed,omitempty"`
	Token           string      `json:"token"`
	State           string      `json:"state"`
	Limit           int         `json:"limit"`
	Items           []BatchItem `json:"items"`
	CollectionName  string      `json:"collectionName,omitempty"`
	CollectionCount int         `json:"collectionCount,omitempty"`
}
type BatchChoice struct {
	ID        string `json:"id"`
	FormatID  string `json:"formatId,omitempty"`
	Directory string `json:"directory,omitempty"`
}
type BatchRequest struct {
	PlanToken       string        `json:"planToken,omitempty"`
	Hold            bool          `json:"hold,omitempty"`
	QueueID         string        `json:"queueId,omitempty"`
	ExactHeight     int           `json:"exactHeight,omitempty"`
	Choices         []BatchChoice `json:"choices"`
	Preset          Preset        `json:"preset"`
	Directory       string        `json:"directory"`
	Priority        string        `json:"priority"`
	FolderMode      string        `json:"folderMode,omitempty"`
	FolderName      string        `json:"folderName,omitempty"`
	NumberItems     bool          `json:"numberItems,omitempty"`
	DuplicateAction string        `json:"duplicateAction,omitempty"`
}
type BatchPreview struct {
	PlanToken string `json:"planToken,omitempty"`
	FinalPath string `json:"finalPath,omitempty"`
	ID        string `json:"id"`
	FormatID  string `json:"formatId,omitempty"`
	FileName  string `json:"fileName,omitempty"`
	SizeBytes int64  `json:"sizeBytes,omitempty"`
	Eligible  bool   `json:"eligible"`
	Message   string `json:"message,omitempty"`
}
type BatchReceipt struct {
	FileName string `json:"fileName,omitempty"`
	ID       string `json:"id"`
	JobID    string `json:"jobId,omitempty"`
	Status   string `json:"status"`
	Message  string `json:"message,omitempty"`
}
type BatchAdmission struct {
	Hold            bool
	OperationID     string
	Format          Format
	Direct          bool
	QueueID         string
	GroupID         string
	GroupName       string
	GroupIndex      int
	GroupTotal      int
	Plan            Plan
	Identity        string
	Directory       string
	Priority        string
	DuplicateAction string
}
type Batch struct {
	mixed              bool
	mu                 sync.Mutex
	token, state       string
	items              []BatchItem
	cancel             context.CancelFunc
	done               chan struct{}
	submitDone         chan struct{}
	receipts           []BatchReceipt
	submittedSignature string
	submittedToken     string
	thumbnailCtx       context.Context
	thumbnailCancel    context.CancelFunc
	thumbnailSlots     chan struct{}
	collectionName     string
	collectionCount    int
	groupID            string
	groupTotal         int
}
type BatchResolveFunc func(context.Context, string) (Result, error)
type BatchAdmitFunc func(BatchAdmission) (string, error)

func NewBatch(links []string) (*Batch, error) { return newBatch(links, false) }

// NewMixedBatch adds explicitly recognizable ordinary file links to the same
// reviewed transaction. They never enter the media resolver or public-media
// transfer pipeline. Generic webpages remain unavailable rather than becoming
// accidental HTML downloads.
func NewMixedBatch(links []string) (*Batch, error) {
	if len(links) > 200 {
		return nil, errors.New("review up to 200 pasted links at a time")
	}
	return newBatch(links, true)
}
func newBatch(links []string, mixed bool) (*Batch, error) {
	if len(links) == 0 || len(links) > BatchLimit {
		return nil, fmt.Errorf("select between 1 and %d media items for review", BatchLimit)
	}
	var rnd [16]byte
	if _, e := rand.Read(rnd[:]); e != nil {
		return nil, e
	}
	b := &Batch{mixed: mixed, token: hex.EncodeToString(rnd[:]), groupID: hex.EncodeToString(rnd[:]), state: "pending", done: make(chan struct{}), items: make([]BatchItem, 0, len(links))}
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
		b.items = append(b.items, BatchItem{Direct: mixed && l.Kind == KindDirect, ID: fmt.Sprintf("item-%d", len(b.items)+1), URL: l.URL, Status: "waiting", Position: len(b.items) + 1})
	}
	b.thumbnailCtx, b.thumbnailCancel = context.WithCancel(context.Background())
	b.thumbnailSlots = make(chan struct{}, batchWorkers)
	return b, nil
}

// Retry creates a fresh review token without ever re-admitting previously accepted
// siblings. It retains original source positions and the confirmed group identity.
func (b *Batch) Retry() (*Batch, error) { return b.retry("") }

// RetryItem refreshes only the addressed stable review identity, leaving all
// other items (including unavailable and unchosen items) in their original order.
func (b *Batch) RetryItem(id string) (*Batch, error) {
	if id == "" {
		return nil, errors.New("choose an item to inspect again")
	}
	return b.retry(id)
}
func (b *Batch) retry(id string) (*Batch, error) {
	b.mu.Lock()
	defer b.mu.Unlock()
	if b.state != "submitted" && b.state != "review" {
		return nil, errors.New("finish the current review before retrying")
	}
	var rnd [16]byte
	if _, e := rand.Read(rnd[:]); e != nil {
		return nil, e
	}
	retry := &Batch{mixed: b.mixed, token: hex.EncodeToString(rnd[:]), groupID: b.groupID,
		state: "pending", done: make(chan struct{}), groupTotal: b.groupTotal,
		collectionName: b.collectionName, collectionCount: b.collectionCount}
	retry.thumbnailCtx, retry.thumbnailCancel = context.WithCancel(context.Background())
	retry.thumbnailSlots = make(chan struct{}, batchWorkers)
	failures := 0
	for _, it := range b.items {
		failed := it.Status == "failed" || it.Status == "duplicate" || it.Status == "unavailable" ||
			(it.Status == "ready" && !it.Direct && !it.Result.expiresAt.IsZero() && time.Now().After(it.Result.expiresAt))
		refresh := failed && (id == "" || it.ID == id)
		if refresh {
			failures++
			it.Status = "waiting"
			it.Message = ""
			it.Result = Result{}
			it.Artwork = false
			it.JobID = ""
		} else if b.state != "review" {
			continue // Never re-admit accepted siblings after submission.
		}
		retry.items = append(retry.items, it)
	}
	if failures == 0 {
		retry.thumbnailCancel()
		return nil, errors.New("no failed or conflicting items to review")
	}
	return retry, nil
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
					if b.items[index].Status != "waiting" {
						b.mu.Unlock()
						continue
					}
					raw := b.items[index].URL
					direct := b.items[index].Direct
					b.items[index].Status = "resolving"
					b.mu.Unlock()
					itemCtx, itemCancel := context.WithTimeout(ctx, batchItemTimeout)
					var result Result
					var err error
					if direct {
						result = Classify(raw)
					} else {
						result, err = resolve(itemCtx, raw)
					}
					itemCancel()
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
						// Do not retain large artwork for independently resolved items.
						item.Result.Thumbnail = ""
						item.Artwork = result.thumbnailSource != ""
						item.Status = "unavailable"
						item.Message = result.Message
						// Ordinary extensionless URLs can also be identified by the
						// resolver's successful public HEAD metadata check. Only
						// promote its exact original URL and explicit direct-file
						// result. Failed/HTML/protected/manifest responses never
						// enter the ordinary file transaction by implication.
						original := Classify(item.URL)
						identifiedDirect := b.mixed && original.Kind == KindWeb && original.Source == "web" && result.URL == item.URL && result.Kind == KindDirect && result.Status == StatusDirect
						if (item.Direct && result.Kind == KindDirect) || identifiedDirect {
							item.Direct = true
							item.Status = "ready"
							item.Message = "Direct file · size not checked"
						} else if batchResultAllowed(result) {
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
						if item.Status == "unavailable" && item.Message == "" {
							if item.Result.Kind == KindPlaylist || item.Result.Kind == KindAlbum || item.Result.Kind == KindCollection {
								item.Message = "Inspect this collection separately to choose individual items."
							} else {
								item.Message = "This item has no compatible direct format. Processing-required formats need individual media review."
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
	out := BatchSnapshot{Mixed: b.mixed, Token: b.token, State: b.state, Limit: BatchLimit, CollectionName: b.collectionName, CollectionCount: b.collectionCount, Items: append([]BatchItem(nil), b.items...)}
	for i := range out.Items {
		// Ensure Go callers cannot get a handle to the backend representation map.
		out.Items[i].Result.plans = nil
		out.Items[i].Result.thumbnailSource = ""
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
	if b.thumbnailCancel != nil {
		b.thumbnailCancel()
	}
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
func (b *Batch) prepareLocked(preset Preset, choices []BatchChoice, exact ...int) ([]BatchPreview, []BatchAdmission, error) {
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
			if it.Direct {
				if it.Status != "ready" || ch.FormatID != "" {
					p.Message = "This direct file is not available for review."
					return
				}
				u, e := url.Parse(it.URL)
				if e != nil {
					p.Message = "Invalid file URL"
					return
				}
				name := path.Base(u.Path)
				extension := path.Ext(name)
				if len(extension) > 1 && len(extension) <= 32 && name != extension {
					p.FileName = safeBaseName(strings.TrimSuffix(name, extension)) + "." + safeBaseName(strings.TrimPrefix(extension, "."))
				} else {
					p.FileName = safeBaseName(name)
				}
				p.Eligible = true
				adm = BatchAdmission{Direct: true, Plan: Plan{URL: it.URL, FileName: p.FileName}}
				return
			}
			if it.Status != "ready" || !batchResultAllowed(it.Result) {
				p.Message = "This item is not available for a guarded direct media download."
				return
			}
			formatID := ch.FormatID
			if formatID == "" {
				if preset.Mode != "" {
					candidate := it.Result
					if len(exact) > 0 && exact[0] > 0 && preset.Mode != "audio-only" {
						candidate.Formats = nil
						for _, format := range it.Result.Formats {
							if format.Height == exact[0] {
								candidate.Formats = append(candidate.Formats, format)
							}
						}
					}
					f, ok := SelectBatchFormat(candidate, preset)
					if !ok {
						if preset.Preference == "original" {
							p.Message = "The original representation is unavailable for this choice; select an individual format or another preference."
						} else {
							p.Message = "No available format matches the common preference; choose an individual format."
						}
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
			adm = BatchAdmission{Plan: plan, Format: format, Identity: identity, GroupID: b.groupID, GroupName: b.collectionName, GroupIndex: it.Position, GroupTotal: len(choices)}
			if b.mixed {
				adm.GroupID = ""
				adm.GroupName = ""
				adm.GroupIndex = 0
				adm.GroupTotal = 0
			}
			if !b.mixed && b.groupTotal > 0 {
				adm.GroupTotal = b.groupTotal
			}
			if !b.mixed && adm.GroupName == "" {
				adm.GroupName = "Media batch"
			}
		}()
		previews = append(previews, p)
		admissions = append(admissions, adm)
	}
	return previews, admissions, nil
}

// SelectBatchFormat uses only actually offered direct representations. A capped
// resolution is an upper bound, not a request to upscale or synthesize a format.
func SelectBatchFormat(r Result, p Preset) (Format, bool) {
	filtered := r
	filtered.Formats = nil
	for _, f := range r.Formats {
		if f.ProcessingRequired {
			continue
		}
		if _, e := r.Plan(f.ID); e != nil {
			continue
		}
		filtered.Formats = append(filtered.Formats, f)
	}
	if p.Preference == "original" {
		if r.Source == "wikimedia" {
			// Do not accept stale or missing original recommendation aliases.
			return SelectPresetFormat(filtered, p)
		}
		// The resolver's original recommendation may be a publisher-specific
		// representation, not the highest-resolution derivative. Respect its
		// identity even if a derivative survives the guarded direct filter.
		originalID := ""
		for _, rec := range r.Recommendations {
			if rec.Kind == "original" && rec.Mode == p.Mode {
				originalID = rec.FormatID
				break
			}
		}
		// Older fixtures/adapters may expose the explicit alias before
		// computing recommendations. Preserve that identity too.
		if originalID == "" {
			for _, f := range r.Formats {
				if f.ID == "original" && f.Mode == p.Mode {
					originalID = f.ID
					break
				}
			}
		}
		if originalID != "" {
			for _, f := range filtered.Formats {
				if f.ID == originalID {
					only := filtered
					only.Formats = []Format{f}
					return SelectPresetFormat(only, p)
				}
			}
			return Format{}, false
		}
	}
	return SelectPresetFormat(filtered, p)
}

// AttachCollection binds original source positions and title to the validated
// selection; omitted/unavailable items keep their original numbering gaps.
func (b *Batch) AttachCollection(collection Result) {
	b.mu.Lock()
	defer b.mu.Unlock()
	if b.state != "pending" {
		return
	}
	b.collectionName = collection.Title
	b.collectionCount = collection.CollectionCount
	if b.collectionCount < len(collection.Items) {
		b.collectionCount = len(collection.Items)
	}
	positions := map[string]int{}
	for i, item := range collection.Items {
		if _, ok := positions[item.URL]; !ok {
			positions[item.URL] = i + 1
		}
	}
	for i := range b.items {
		if pos := positions[b.items[i].URL]; pos > 0 {
			b.items[i].Position = pos
		}
	}
}

func (b *Batch) Preview(preset Preset, choices []BatchChoice) ([]BatchPreview, error) {
	b.mu.Lock()
	defer b.mu.Unlock()
	previews, _, e := b.prepareLocked(preset, choices)
	return previews, e
}
func (b *Batch) configureLocked(req BatchRequest, previews []BatchPreview, admissions []BatchAdmission) error {
	if req.Hold && req.QueueID != "" {
		return errors.New("choose only one timing mode")
	}
	if req.Priority != "" && req.Priority != "low" && req.Priority != "normal" && req.Priority != "high" {
		return errors.New("invalid download priority")
	}
	directory := req.Directory
	if directory == "" {
		directory = req.Preset.Directory
	}
	if directory != "" && !filepath.IsAbs(directory) {
		return errors.New("choose an absolute destination folder")
	}
	if req.FolderMode != "" && req.FolderMode != "base" && req.FolderMode != "category" && req.FolderMode != "collection" {
		return errors.New("unknown folder choice")
	}
	if req.FolderMode == "category" {
		if directory == "" {
			return errors.New("choose an existing category folder")
		}
		st, e := os.Stat(directory)
		if e != nil || !st.IsDir() {
			return errors.New("choose an existing category folder")
		}
	}
	if req.FolderMode == "collection" {
		if (b.collectionName == "" && strings.TrimSpace(req.FolderName) == "") || directory == "" {
			return errors.New("choose an absolute base folder and a subfolder name")
		}
		name := req.FolderName
		if strings.TrimSpace(name) == "" {
			name = b.collectionName
		}
		base := directory
		directory = filepath.Join(base, safeBaseName(name))
		if _, err := os.Lstat(directory); err == nil {
			realBase, baseErr := filepath.EvalSymlinks(base)
			realTarget, targetErr := filepath.EvalSymlinks(directory)
			if baseErr != nil || targetErr != nil {
				return errors.New("cannot safely resolve collection folder")
			}
			rel, relErr := filepath.Rel(realBase, realTarget)
			if relErr != nil || rel == ".." || strings.HasPrefix(rel, ".."+string(filepath.Separator)) || filepath.IsAbs(rel) {
				return errors.New("collection folder resolves outside the selected base folder")
			}
			st, e := os.Stat(realTarget)
			if e != nil || !st.IsDir() {
				return errors.New("collection folder is not a directory")
			}
		} else if !os.IsNotExist(err) {
			return errors.New("cannot inspect collection folder")
		}

	}
	if req.DuplicateAction != "" && req.DuplicateAction != "keep" {
		return errors.New("invalid duplicate action")
	}
	if req.NumberItems {
		width := len(fmt.Sprint(b.collectionCount))
		if width < 2 {
			width = 2
		}
		if b.collectionCount == 0 {
			widths := len(fmt.Sprint(len(b.items)))
			if widths > width {
				width = widths
			}
		}
		positions := map[string]int{}
		for _, it := range b.items {
			positions[it.ID] = it.Position
		}
		for i, p := range previews {
			if p.Eligible {
				admissions[i].Plan.FileName = fmt.Sprintf("%0*d - %s", width, positions[p.ID], admissions[i].Plan.FileName)
			}
		}
	}
	for i := range admissions {
		if req.QueueID != "" && !admissions[i].Direct && previews[i].Eligible {
			previews[i].Eligible = false
			previews[i].Message = "Resolved media URLs may expire; choose Start now, or select files only for the queue."
		}
		if req.Hold && !admissions[i].Direct && previews[i].Eligible {
			p, f := admissions[i].Plan, admissions[i].Format
			u, err := url.Parse(p.SourceURL)
			if !f.CanHold || p.Source != "wikimedia" || p.FormatID != "original" || p.PublisherSHA1 == "" || p.MediaID == "" || p.SizeBytes <= 0 || err != nil || u.Scheme != "https" || !strings.EqualFold(u.Hostname(), "commons.wikimedia.org") || u.User != nil || u.RawQuery != "" || u.Fragment != "" {
				previews[i].Eligible = false
				previews[i].Message = "This representation cannot be safely resolved again at start. Select a verified publisher original or choose Download now."
			}
		}
		admissions[i].Hold = req.Hold
		admissions[i].OperationID = fmt.Sprintf("batch-%x", sha256.Sum256([]byte(b.token+"\x00"+previews[i].ID)))
		admissions[i].QueueID = req.QueueID
		itemDirectory := directory
		if override := strings.TrimSpace(req.Choices[i].Directory); override != "" {
			if !filepath.IsAbs(override) {
				previews[i].Eligible = false
				previews[i].Message = "Choose an absolute destination folder for this item."
			} else {
				itemDirectory = filepath.Clean(override)
			}
		}
		admissions[i].Directory = itemDirectory
		admissions[i].Priority = req.Priority
		admissions[i].DuplicateAction = req.DuplicateAction
		if previews[i].Eligible {
			previews[i].FileName = admissions[i].Plan.FileName
			if itemDirectory != "" {
				previews[i].FinalPath = filepath.Join(itemDirectory, previews[i].FileName)
			}
		}
	}
	return nil
}

// requestSignature binds the token to all user-controlled choices. The resolved
// plan digest below also binds the exact representation URLs, without exposing
// those URLs outside the backend. A replay may only retrieve the original receipt.
func requestSignature(req BatchRequest) string {
	req.PlanToken = ""
	data, _ := json.Marshal(req)
	digest := sha256.Sum256(data)
	return hex.EncodeToString(digest[:])
}
func (b *Batch) planToken(req BatchRequest, admissions []BatchAdmission) string {
	data, _ := json.Marshal([]any{b.token, requestSignature(req), admissions})
	digest := sha256.Sum256(data)
	return hex.EncodeToString(digest[:])
}
func (b *Batch) PreviewRequest(req BatchRequest) ([]BatchPreview, error) {
	b.mu.Lock()
	defer b.mu.Unlock()
	previews, admissions, e := b.prepareLocked(req.Preset, req.Choices, req.ExactHeight)
	if e != nil {
		return nil, e
	}
	if e = b.configureLocked(req, previews, admissions); e != nil {
		return nil, e
	}
	token := b.planToken(req, admissions)
	for i := range previews {
		previews[i].PlanToken = token
	}
	return previews, nil
}

func (b *Batch) Confirm(req BatchRequest, admit BatchAdmitFunc) ([]BatchReceipt, error) {
	b.mu.Lock()
	if b.state == "submitted" {
		if b.submittedSignature != requestSignature(req) || b.submittedToken != req.PlanToken {
			b.mu.Unlock()
			return nil, errors.New("submission differs from the original confirmed review")
		}
		out := append([]BatchReceipt(nil), b.receipts...)
		b.mu.Unlock()
		return out, nil
	}
	previews, admissions, e := b.prepareLocked(req.Preset, req.Choices, req.ExactHeight)
	if e != nil {
		b.mu.Unlock()
		return nil, e
	}
	if e = b.configureLocked(req, previews, admissions); e != nil {
		b.mu.Unlock()
		return nil, e
	}
	if req.PlanToken != "" && req.PlanToken != b.planToken(req, admissions) {
		b.mu.Unlock()
		return nil, errors.New("review plan changed; check the current selection again")
	}
	for _, p := range previews {
		if !p.Eligible {
			b.mu.Unlock()
			return nil, errors.New("review the incompatible or expired selected items before submitting")
		}
	}
	if b.groupTotal == 0 {
		b.groupTotal = len(req.Choices)
	}
	if b.thumbnailCancel != nil {
		b.thumbnailCancel()
	}
	b.submittedSignature = requestSignature(req)
	b.submittedToken = req.PlanToken
	b.state = "submitting"
	b.submitDone = make(chan struct{})
	done := b.submitDone
	b.mu.Unlock()
	defer close(done)
	receipts := make([]BatchReceipt, 0, len(previews))
	for i, p := range previews {
		adm := admissions[i]
		// The download engine may reject a newly conflicting duplicate, policy,
		// file destination or expired URL. Expose one receipt per item, never retry
		// silently. An admitted job may subsequently fail during actual transfer.
		var id string
		var err error
		b.mu.Lock()
		for j := range b.items {
			if b.items[j].ID == p.ID {
				if !adm.Direct {
					_, err = b.items[j].Result.Plan(p.FormatID)
				}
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
				if strings.HasPrefix(rec.Message, "YWD_DUPLICATE:") {
					rec.Status = "duplicate"
					rec.Message = "An existing transfer or filename conflicts. No new download was created."
				}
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

// Thumbnail retrieves only the trusted, private resolver artwork reference for
// a reviewed item; the renderer never submits an artwork URL. Requests remain
// bounded and are cancelled when the review is discarded or confirmed.
func (b *Batch) Thumbnail(id string) string {
	client := defaultHTTPClient()
	defer client.CloseIdleConnections()
	return b.thumbnailWithClient(id, client)
}
func (b *Batch) thumbnailWithClient(id string, client *http.Client) string {
	b.mu.Lock()
	raw := ""
	if b.state == "review" || b.state == "resolving" {
		for _, item := range b.items {
			if item.ID == id && item.Artwork {
				raw = item.Result.thumbnailSource
				break
			}
		}
	}
	ctx, slots := b.thumbnailCtx, b.thumbnailSlots
	b.mu.Unlock()
	if raw == "" || ctx == nil || slots == nil {
		return ""
	}
	select {
	case slots <- struct{}{}:
		defer func() { <-slots }()
	case <-ctx.Done():
		return ""
	}
	request, cancel := context.WithTimeout(ctx, 4*time.Second)
	defer cancel()
	if request.Err() != nil {
		return ""
	}
	return imageData(request, client, raw)
}
