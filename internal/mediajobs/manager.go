package mediajobs

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"github.com/kavianpcx/You-Want-Download/internal/media"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"time"
)

// TransferSystem adapts the already-existing durable protected downloader. It
// must enforce ExpectedBytes at the actual HTTP representation, not just HEAD.
// Signed stream URLs are passed only into that engine and never stored here.
type TransferRequest struct {
	URL, Directory, Name, Identity, Priority string
	ExpectedBytes                            int64
}
type Transfer struct {
	ID, Target, Directory, Identity, State string
	PublicMedia                            bool
	ExpectedBytes, DownloadedBytes         int64
}
type TransferSystem interface {
	AddMedia(TransferRequest) (string, error)
	GetMedia(string) (Transfer, error)
	FindMedia(identity, directory string) (Transfer, error)
	PauseMedia(string) error
	ResumeMedia(string) error
}
type StartRequest struct {
	ArtworkDataURL                            string // trusted resolver result, never a remote URL
	Title                                     string
	Primary                                   media.Plan
	Audio                                     *media.Plan
	Mode, OutputFormat, Destination, Priority string
	FFmpeg, FFprobe                           media.TrustedProcessingTool
	AudioBitrateKbps                          int
	Metadata                                  map[string]string
}
type Processor func(context.Context, media.ProcessingRequest, func(media.ProcessingProgress)) (media.ProcessingResult, error)
type Manager struct {
	mu           sync.Mutex
	root, path   string
	transfers    TransferSystem
	processor    Processor
	jobs         []Job
	progress     map[string]media.ProcessingProgress
	active       string
	cancelActive context.CancelFunc
	closed       bool
	closeOnce    sync.Once
	closeContext context.Context
	cancelClose  context.CancelFunc
	wake         chan struct{}
	wg           sync.WaitGroup
	release      func()
}

func Open(root string, transfers TransferSystem) (*Manager, error) {
	return open(root, transfers, media.ProcessLocal)
}
func open(root string, transfers TransferSystem, processor Processor) (*Manager, error) {
	if transfers == nil || processor == nil {
		return nil, errors.New("media orchestration unavailable")
	}
	if !filepath.IsAbs(root) {
		return nil, errors.New("media job directory must be absolute")
	}
	root = filepath.Clean(root)
	release, e := acquire(root)
	if e != nil {
		return nil, e
	}
	path := filepath.Join(root, "jobs.json")
	jobs, e := load(root, path)
	if e != nil {
		release()
		return nil, e
	}
	ctx, cancel := context.WithCancel(context.Background())
	m := &Manager{root: root, path: path, jobs: jobs, transfers: transfers, processor: processor, progress: map[string]media.ProcessingProgress{}, closeContext: ctx, cancelClose: cancel, wake: make(chan struct{}, 1), release: release}
	// Recovery is a state transition, not proof by filename. A commit intent
	// is completed only when the exact verified SHA/size is present on disk.
	changed := false
	for i := range m.jobs {
		j := &m.jobs[i]
		switch j.State {
		case "processing":
			j.State = "interrupted"
			j.Error = "Media processing was interrupted; retry from retained completed sources."
			changed = true
		case "committing":
			j.State = "interrupted"
			j.Error = "Verifying a previous media output commit."
			changed = true
		case "preparing":
			j.Error = "Recovering source transfers after interrupted preparation."
		case "cancelling":
			j.Error = "Completing cancellation of retained source transfers."
		}
		if j.State == "interrupted" {
			j.UpdatedAt = nowString()
		}
	}
	// Keep commit receipt on interrupted job; loop validates it asynchronously to
	// avoid blocking startup with an 8 GiB hash. Do not retry until reconciled.
	if changed {
		if e = persist(root, path, m.jobs); e != nil {
			cancel()
			release()
			return nil, e
		}
	}
	m.wg.Add(1)
	go m.loop()
	return m, nil
}
func (m *Manager) signal() {
	select {
	case m.wake <- struct{}{}:
	default:
	}
}
func (m *Manager) Close() {
	m.closeOnce.Do(func() {
		m.mu.Lock()
		m.closed = true
		m.cancelClose()
		if m.cancelActive != nil {
			m.cancelActive()
		}
		m.mu.Unlock()
		m.wg.Wait()
		m.release()
	})
}
func digestKey(v any) string {
	b, _ := json.Marshal(v)
	sum := sha256.Sum256(b)
	return hex.EncodeToString(sum[:])
}
func newID() (string, error) {
	var b [16]byte
	if _, e := rand.Read(b[:]); e != nil {
		return "", e
	}
	return hex.EncodeToString(b[:]), nil
}
func boundedText(s string, n int) string {
	v := []rune(strings.TrimSpace(s))
	if len(v) > n {
		v = v[:n]
	}
	return string(v)
}
func destinationKey(path string) string {
	p := filepath.Clean(path)
	if isWindows() {
		return strings.ToLower(p)
	}
	return p
}
func jobIdentity(req StartRequest) string {
	primary := req.Primary.MediaID
	if primary == "" {
		primary = digestKey(req.Primary.SourceURL)
	}
	audio := ""
	if req.Audio != nil {
		audio = req.Audio.FormatID
	}
	return digestKey([]string{req.Primary.Source, primary, req.Primary.FormatID, audio, req.Mode, req.OutputFormat, destinationKey(req.Destination)})
}
func sourceName(role string, p media.Plan) (string, error) {
	ext := strings.ToLower(filepath.Ext(p.FileName))
	name := role + ext
	if !safeChildName(name) {
		return "", errors.New("media source file extension is unavailable")
	}
	return name, nil
}
func (m *Manager) Start(req StartRequest) (Job, error) {
	var artwork []byte
	if req.ArtworkDataURL != "" {
		if !media.SupportsArtwork(req.Mode, req.OutputFormat) {
			return Job{}, errors.New("embedded artwork is supported only for MP3 or M4A audio output")
		}
		var err error
		artwork, err = media.NormalizeArtworkDataURL(req.ArtworkDataURL)
		if err != nil {
			return Job{}, err
		}
	}
	if req.Mode == "merge" && req.Audio == nil || req.Mode != "merge" && req.Audio != nil {
		return Job{}, errors.New("invalid media source combination")
	}
	if !filepath.IsAbs(req.Destination) {
		return Job{}, errors.New("choose an absolute media output destination")
	}
	req.Destination = filepath.Clean(req.Destination)
	if _, e := os.Lstat(req.Destination); !os.IsNotExist(e) {
		return Job{}, errors.New("output already exists or is inaccessible; choose a different name")
	}
	if e := media.SafeJobDirectory(filepath.Dir(req.Destination), false); e != nil {
		return Job{}, e
	}
	if req.Primary.SizeBytes < 1 || req.Primary.SizeBytes > media.MaxProcessingSourceBytes || media.ValidatePublicMediaURL(req.Primary.URL) != nil {
		return Job{}, errors.New("media source requires verified public HTTPS URL and bounded exact size")
	}
	total := req.Primary.SizeBytes
	if req.Audio != nil {
		if req.Audio.SizeBytes < 1 || req.Audio.SizeBytes > media.MaxProcessingSourceBytes || media.ValidatePublicMediaURL(req.Audio.URL) != nil || req.Audio.Source != req.Primary.Source || req.Audio.MediaID != req.Primary.MediaID || req.Audio.SourceURL != req.Primary.SourceURL {
			return Job{}, errors.New("audio source is not an independently verified matching representation")
		}
		total += req.Audio.SizeBytes
	}
	if total > media.MaxProcessingSourceBytes {
		return Job{}, errors.New("combined media source size exceeds processing limit")
	}
	ctx, cancel := context.WithTimeout(m.closeContext, 15*time.Second)
	defer cancel()
	if e := req.FFmpeg.Check(ctx); e != nil {
		return Job{}, e
	}
	if e := req.FFprobe.Check(ctx); e != nil {
		return Job{}, e
	}
	if req.Mode == "audio-only" && !req.FFmpeg.SupportsAudio(req.OutputFormat) || req.Mode != "audio-only" && !req.FFmpeg.SupportsVideo(req.OutputFormat) {
		return Job{}, errors.New("selected FFmpeg build does not provide the required encoder or output container")
	}
	if free, e := media.AvailableJobBytes(m.root); e != nil || free < uint64(total)*2+(64<<20) {
		return Job{}, errors.New("not enough verified free space for protected media source staging")
	}
	if free, e := media.AvailableJobBytes(filepath.Dir(req.Destination)); e != nil || free < uint64(total)+(64<<20) {
		return Job{}, errors.New("not enough verified free space for media output")
	}
	id, e := newID()
	if e != nil {
		return Job{}, e
	}
	j := Job{ID: id, Identity: jobIdentity(req), Title: boundedText(req.Title, 400), Source: boundedText(req.Primary.Source, 120), MediaID: boundedText(req.Primary.MediaID, 200), Mode: req.Mode, OutputFormat: req.OutputFormat, Destination: req.Destination, SourceDirectory: filepath.Join(m.root, "work", id), State: "preparing", CreatedAt: nowString(), UpdatedAt: nowString(), FFmpeg: req.FFmpeg, FFprobe: req.FFprobe, AudioBitrateKbps: req.AudioBitrateKbps, Metadata: map[string]string{}}
	if len(artwork) > 0 {
		j.ArtworkSHA256 = artworkDigest(artwork)
		j.ArtworkBytes = int64(len(artwork))
	}
	for _, k := range []string{"title", "artist", "album", "track", "date"} {
		if v := boundedText(req.Metadata[k], 256); v != "" {
			j.Metadata[k] = v
		}
	}
	plans := []media.Plan{req.Primary}
	roles := []string{"source"}
	if req.Audio != nil {
		plans = append(plans, *req.Audio)
		roles = []string{"video", "audio"}
	}
	for i, p := range plans {
		name, e := sourceName(roles[i], p)
		if e != nil {
			return Job{}, e
		}
		j.Children = append(j.Children, Child{Identity: digestKey([]string{id, roles[i], p.FormatID}), FormatID: p.FormatID, Name: name, Role: roles[i], ExpectedBytes: p.SizeBytes})
	}
	if e = validateJob(m.root, j); e != nil {
		return Job{}, e
	}
	m.mu.Lock()
	defer m.mu.Unlock()
	if m.closed {
		return Job{}, errors.New("media job service is closing")
	}
	if len(m.jobs) >= maxRecords {
		return Job{}, errors.New("media job limit reached; retained sources are not deleted automatically")
	}
	for _, old := range m.jobs {
		if old.Identity == j.Identity || samePath(old.Destination, j.Destination) {
			return Job{}, errors.New("matching media job or destination already exists; retry it or choose a new output name")
		}
	}
	// Reserve the entire known source footprint of live jobs, in addition to
	// current free space. Retained completed source files already occupy disk.
	var pending int64
	for _, old := range m.jobs {
		if old.State == "preparing" || old.State == "waiting" || old.State == "downloading" {
			for _, c := range old.Children {
				pending += c.ExpectedBytes
			}
		}
	}
	if pending+total > 16<<30 {
		return Job{}, errors.New("active media staging budget reached; wait for another job")
	}
	if e = media.SafeJobDirectory(j.SourceDirectory, true); e != nil {
		return Job{}, e
	}
	if e = writeArtwork(j, artwork); e != nil {
		_ = os.Remove(j.SourceDirectory)
		return Job{}, e
	}
	m.jobs = append([]Job{j}, m.jobs...)
	if e = m.saveLocked(); e != nil {
		m.jobs = m.jobs[1:]
		if len(artwork) > 0 {
			_ = os.Remove(artworkPath(j))
		}
		_ = os.Remove(j.SourceDirectory)
		return Job{}, e
	}
	record := &m.jobs[0]
	// Intent is durable before each Add. If an app crash occurs between Add and
	// saving its returned ID, the unique protected identity and exact target are
	// sufficient to recover that child, without replaying a signed URL.
	for i, p := range plans {
		c := &record.Children[i]
		childID, e := m.transfers.AddMedia(TransferRequest{URL: p.URL, Directory: record.SourceDirectory, Name: c.Name, Identity: c.Identity, Priority: req.Priority, ExpectedBytes: c.ExpectedBytes})
		if e != nil {
			record.State = "failed"
			record.Error = "Could not start all protected source transfers. Any created source is retained."
			record.UpdatedAt = nowString()
			_ = m.saveLocked()
			for _, created := range record.Children {
				if created.ID != "" {
					_ = m.transfers.PauseMedia(created.ID)
				}
			}
			m.signal()
			return m.viewLocked(*record), nil
		}
		c.ID = childID
		if e = m.saveLocked(); e != nil {
			record.State = "interrupted"
			record.Error = "Source transfer started but its receipt could not be saved; restart to reconcile."
			m.signal()
			return m.viewLocked(*record), nil
		}
	}
	record.State = "waiting"
	record.UpdatedAt = nowString()
	if e = m.saveLocked(); e != nil {
		record.State = "interrupted"
		record.Error = "Source transfer receipt needs reconciliation."
	}
	m.signal()
	return m.viewLocked(*record), nil
}
func cloneJob(j Job) Job {
	b, _ := json.Marshal(j)
	var out Job
	_ = json.Unmarshal(b, &out)
	return out
}
func (m *Manager) saveLocked() error { return persist(m.root, m.path, m.jobs) }
func (m *Manager) indexLocked(id string) int {
	for i, j := range m.jobs {
		if j.ID == id {
			return i
		}
	}
	return -1
}
func (m *Manager) updateLocked(j *Job, state, msg string) {
	if j.State != state || j.Error != msg {
		j.State = state
		j.Error = msg
		j.UpdatedAt = nowString()
		_ = m.saveLocked()
	}
}
func childMatches(j Job, c Child, t Transfer) bool {
	return t.PublicMedia && t.Identity == c.Identity && t.ExpectedBytes == c.ExpectedBytes && samePath(t.Directory, j.SourceDirectory) && samePath(t.Target, filepath.Join(j.SourceDirectory, c.Name))
}
func (m *Manager) getChild(j Job, c Child) (Transfer, error) {
	if c.ID == "" {
		return Transfer{}, errors.New("source transfer ID unavailable")
	}
	t, e := m.transfers.GetMedia(c.ID)
	if e != nil || !childMatches(j, c, t) {
		return Transfer{}, errors.New("protected source transfer missing or changed; original files retained")
	}
	return t, nil
}
func (m *Manager) reconcileChildrenLocked(j *Job) bool {
	changed := false
	for i := range j.Children {
		c := &j.Children[i]
		if c.ID == "" {
			t, e := m.transfers.FindMedia(c.Identity, j.SourceDirectory)
			if e == nil && childMatches(*j, *c, t) {
				c.ID = t.ID
				changed = true
			}
		}
	}
	if changed {
		_ = m.saveLocked()
	}
	for _, c := range j.Children {
		if c.ID == "" {
			return false
		}
	}
	return true
}
func (m *Manager) List() []Job {
	m.mu.Lock()
	defer m.mu.Unlock()
	out := make([]Job, 0, len(m.jobs))
	for _, j := range m.jobs {
		v := m.viewLocked(j)
		out = append(out, v)
	}
	return out
}
func (m *Manager) viewLocked(j Job) Job {
	v := cloneJob(j)
	allFound := true
	for i, c := range v.Children {
		v.TotalBytes += c.ExpectedBytes
		if t, e := m.getChild(v, c); e == nil {
			v.Children[i].State = t.State
			v.Children[i].DownloadedBytes = min(c.ExpectedBytes, max(0, t.DownloadedBytes))
			v.DownloadedBytes += v.Children[i].DownloadedBytes
		} else {
			allFound = false
		}
	}
	if p, ok := m.progress[v.ID]; ok {
		v.Progress = &p
	}
	if v.Receipt != nil {
		v.OutputBytes = v.Receipt.SizeBytes
	}
	v.CanRetry = allFound && v.Receipt == nil && (v.State == "failed" || v.State == "interrupted" || v.State == "cancelled" || v.State == "paused")
	v.CanCancel = v.Receipt == nil && (v.State == "preparing" || v.State == "waiting" || v.State == "downloading" || v.State == "processing" || v.State == "paused")
	v.FFmpeg = media.TrustedProcessingTool{Kind: "ffmpeg", Version: v.FFmpeg.Version}
	v.FFprobe = media.TrustedProcessingTool{Kind: "ffprobe", Version: v.FFprobe.Version}
	return v
}
func (m *Manager) Cancel(id string) error {
	m.mu.Lock()
	defer m.mu.Unlock()
	i := m.indexLocked(id)
	if i < 0 {
		return errors.New("media job not found")
	}
	j := &m.jobs[i]
	if j.State == "completed" || j.State == "committing" || j.Receipt != nil {
		return errors.New("verified media output is being or has been committed; cannot cancel")
	}
	if j.State == "cancelled" {
		return nil
	}
	old := j.State
	j.State = "cancelling"
	j.Error = "Stopping media work; source files are retained."
	j.UpdatedAt = nowString()
	if e := m.saveLocked(); e != nil {
		j.State = old
		return e
	}
	if m.active == id && m.cancelActive != nil {
		m.cancelActive()
	}
	m.signal()
	return nil
}
func (m *Manager) Retry(id string) error {
	m.mu.Lock()
	defer m.mu.Unlock()
	if m.closed {
		return errors.New("media job service is closing")
	}
	i := m.indexLocked(id)
	if i < 0 {
		return errors.New("media job not found")
	}
	j := &m.jobs[i]
	switch j.State {
	case "failed", "interrupted", "cancelled", "paused":
	default:
		return errors.New("media job is not ready to retry")
	}
	if j.Receipt != nil {
		return errors.New("previous output commit requires reconciliation before retry")
	}
	if _, e := os.Lstat(j.Destination); !os.IsNotExist(e) {
		return errors.New("media output already exists or is inaccessible; no file will be replaced")
	}
	if !m.reconcileChildrenLocked(j) {
		return errors.New("one or more source transfers were not created; re-identify the media rather than guessing an expired source link")
	}
	for _, c := range j.Children {
		t, e := m.getChild(*j, c)
		if e != nil {
			return e
		}
		if t.State != "completed" && t.State != "paused" && t.State != "error" && t.State != "queued" && t.State != "downloading" {
			return errors.New("source transfer is not available for retry")
		}
	}
	old := j.State
	j.State = "waiting"
	j.Error = ""
	j.UpdatedAt = nowString()
	if e := m.saveLocked(); e != nil {
		j.State = old
		return e
	}
	for _, c := range j.Children {
		t, _ := m.getChild(*j, c)
		if t.State == "paused" || t.State == "error" {
			if e := m.transfers.ResumeMedia(c.ID); e != nil {
				for _, sibling := range j.Children {
					if existing, getErr := m.getChild(*j, sibling); getErr == nil && (existing.State == "queued" || existing.State == "downloading") {
						_ = m.transfers.PauseMedia(sibling.ID)
					}
				}
				m.updateLocked(j, "failed", "Could not retry the protected source. The original source link may have expired; retained data was not discarded.")
				return e
			}
		}
	}
	m.signal()
	return nil
}
func (m *Manager) Output(id string) (string, error) {
	m.mu.Lock()
	defer m.mu.Unlock()
	i := m.indexLocked(id)
	if i < 0 {
		return "", errors.New("media job not found")
	}
	j := m.jobs[i]
	if j.State != "completed" || j.Receipt == nil {
		return "", errors.New("verified media output not available")
	}
	st, e := os.Lstat(j.Destination)
	if e != nil || !st.Mode().IsRegular() || st.Size() != j.Receipt.SizeBytes {
		return "", errors.New("completed output moved or changed")
	}
	return j.Destination, nil
}
func (m *Manager) SourceDirectory(id string) (string, error) {
	m.mu.Lock()
	defer m.mu.Unlock()
	i := m.indexLocked(id)
	if i < 0 {
		return "", errors.New("media job not found")
	}
	p := m.jobs[i].SourceDirectory
	if e := media.SafeJobDirectory(p, false); e != nil {
		return "", e
	}
	return p, nil
}

func (m *Manager) loop() {
	defer m.wg.Done()
	for {
		active := m.tick()
		if active {
			timer := time.NewTimer(500 * time.Millisecond)
			select {
			case <-m.closeContext.Done():
				timer.Stop()
				return
			case <-m.wake:
				timer.Stop()
			case <-timer.C:
			}
		} else {
			select {
			case <-m.closeContext.Done():
				return
			case <-m.wake:
			}
		}
	}
}
func (m *Manager) tick() bool {
	m.mu.Lock()
	defer m.mu.Unlock()
	if m.closed {
		return false
	}
	poll := false
	for i := range m.jobs {
		j := &m.jobs[i]
		switch j.State {
		case "interrupted":
			if j.Receipt != nil && m.active == "" {
				m.startRecoveryLocked(*j)
				poll = true
			}
		case "cancelling":
			poll = true
			if m.active == j.ID {
				continue
			}
			running := false
			_ = m.reconcileChildrenLocked(j)
			for _, c := range j.Children {
				if t, e := m.getChild(*j, c); e == nil && (t.State == "queued" || t.State == "downloading") {
					_ = m.transfers.PauseMedia(c.ID)
					running = true
				}
			}
			if !running {
				m.updateLocked(j, "cancelled", "Media job cancelled. Completed and partial source data retained.")
			}
		case "preparing", "waiting", "downloading":
			poll = true
			if !m.reconcileChildrenLocked(j) {
				m.updateLocked(j, "failed", "Source preparation was interrupted before all protected transfers were created. Re-identify the source if needed; existing source files were retained.")
				continue
			}
			complete := true
			running := false
			queued := false
			paused := false
			failed := false
			for _, c := range j.Children {
				t, e := m.getChild(*j, c)
				if e != nil {
					failed = true
					complete = false
					continue
				}
				switch t.State {
				case "completed":
					if t.DownloadedBytes != c.ExpectedBytes {
						failed = true
						complete = false
					}
				case "queued":
					complete = false
					queued = true
				case "downloading":
					complete = false
					running = true
				case "paused":
					complete = false
					paused = true
				case "error":
					complete = false
					failed = true
				default:
					complete = false
					failed = true
				}
			}
			if failed {
				m.updateLocked(j, "failed", "A protected source transfer failed, disappeared, or changed. Source data was retained; retry uses only the existing original link.")
				for _, c := range j.Children {
					if t, e := m.getChild(*j, c); e == nil && (t.State == "queued" || t.State == "downloading") {
						_ = m.transfers.PauseMedia(c.ID)
					}
				}
				continue
			}
			if complete {
				if m.active == "" {
					m.startProcessorLocked(j)
				}
				continue
			}
			if paused && !running && !queued {
				m.updateLocked(j, "paused", "Source transfer paused. Retry resumes the same protected link.")
			} else if running {
				m.updateLocked(j, "downloading", "")
			} else if queued {
				m.updateLocked(j, "waiting", "")
			}
		}
	}
	return poll || m.active != ""
}
func (m *Manager) startRecoveryLocked(j Job) {
	m.active = j.ID
	m.wg.Add(1)
	go func() {
		defer m.wg.Done()
		hash, e := media.HashJobFile(m.closeContext, j.Destination, j.Receipt.SizeBytes)
		m.mu.Lock()
		defer m.mu.Unlock()
		m.active = ""
		if i := m.indexLocked(j.ID); i >= 0 && !m.closed {
			current := &m.jobs[i]
			if e == nil && hash == j.Receipt.SHA256 {
				current.Receipt.State = "completed"
				m.updateLocked(current, "completed", "")
			} else {
				if _, e := os.Lstat(j.Destination); os.IsNotExist(e) {
					current.Receipt = nil
					m.updateLocked(current, "interrupted", "Verified output was not published. Retry from retained source files.")
				} else {
					m.updateLocked(current, "failed", "Previous output commit could not be verified. Existing destination was not overwritten.")
				}
			}
		}
		m.signal()
	}()
}
func (m *Manager) startProcessorLocked(j *Job) {
	j.State = "processing"
	j.Error = ""
	j.UpdatedAt = nowString()
	if e := m.saveLocked(); e != nil {
		j.State = "failed"
		j.Error = "Could not save processing intent; source files retained. " + boundedText(e.Error(), 400)
		j.UpdatedAt = nowString()
		// If the atomic journal could not be committed, do not launch
		// processing. Record the failure durably if the transient lock has
		// cleared; otherwise keep the old recoverable on-disk snapshot and
		// expose the actual filesystem failure in the current UI.
		_ = m.saveLocked()
		return
	}
	copy := cloneJob(*j)
	ctx, cancel := context.WithCancel(m.closeContext)
	m.active = j.ID
	m.cancelActive = cancel
	m.wg.Add(1)
	go m.process(ctx, copy)
}
func (m *Manager) process(ctx context.Context, j Job) {
	defer m.wg.Done()
	defer func() {
		m.mu.Lock()
		m.active = ""
		m.cancelActive = nil
		delete(m.progress, j.ID)
		m.mu.Unlock()
		m.signal()
	}()
	finishError := func(e error) {
		m.mu.Lock()
		defer m.mu.Unlock()
		i := m.indexLocked(j.ID)
		if i < 0 {
			return
		}
		cur := &m.jobs[i]
		if m.closed {
			if cur.Receipt == nil {
				m.updateLocked(cur, "interrupted", "Application exited during media processing; retained sources can be retried.")
			}
			return
		}
		if cur.State == "cancelling" || errors.Is(e, context.Canceled) {
			m.updateLocked(cur, "cancelled", "Media processing cancelled. Source files retained.")
			return
		}
		if cur.Receipt != nil {
			if _, e := os.Lstat(cur.Destination); os.IsNotExist(e) {
				cur.Receipt = nil
			}
		}
		m.updateLocked(cur, "failed", boundedText(e.Error(), 500))
	}
	if e := j.FFmpeg.Check(ctx); e != nil {
		finishError(e)
		return
	}
	if e := j.FFprobe.Check(ctx); e != nil {
		finishError(e)
		return
	}
	paths := []string{}
	for k, c := range j.Children {
		t, e := m.getChild(j, c)
		if e != nil || t.State != "completed" || t.DownloadedBytes != c.ExpectedBytes {
			finishError(errors.New("protected source transfer is not complete or changed"))
			return
		}
		hash, e := media.HashJobFile(ctx, t.Target, c.ExpectedBytes)
		if e != nil || c.SHA256 != "" && hash != c.SHA256 {
			finishError(errors.New("retained source no longer matches verified local source"))
			return
		}
		j.Children[k].SHA256 = hash
		paths = append(paths, t.Target)
	}
	m.mu.Lock()
	i := m.indexLocked(j.ID)
	if i < 0 || m.jobs[i].State != "processing" || ctx.Err() != nil {
		m.mu.Unlock()
		finishError(context.Canceled)
		return
	}
	m.jobs[i].Children = j.Children
	if e := m.saveLocked(); e != nil {
		m.mu.Unlock()
		finishError(errors.New("could not persist verified source identities"))
		return
	}
	m.mu.Unlock()
	cover, e := readArtwork(j)
	if e != nil {
		finishError(e)
		return
	}
	req := media.ProcessingRequest{CoverJPEG: cover, FFmpegPath: j.FFmpeg.Path, FFprobePath: j.FFprobe.Path, InputPath: paths[0], Destination: j.Destination, Mode: j.Mode, OutputFormat: j.OutputFormat, AudioBitrateKbps: j.AudioBitrateKbps, Metadata: j.Metadata, MaxBytes: 16 << 30, ExpectedInputSHA256: j.Children[0].SHA256}
	if len(paths) == 2 {
		req.AudioPath = paths[1]
		req.ExpectedAudioSHA256 = j.Children[1].SHA256
	}
	req.BeforeCommit = func(receipt media.ProcessingResult) error {
		m.mu.Lock()
		defer m.mu.Unlock()
		i := m.indexLocked(j.ID)
		if i < 0 || m.jobs[i].State != "processing" || ctx.Err() != nil {
			return context.Canceled
		}
		cur := &m.jobs[i]
		cur.Receipt = &receipt
		cur.State = "committing"
		cur.UpdatedAt = nowString()
		if e := m.saveLocked(); e != nil {
			cur.Receipt = nil
			cur.State = "processing"
			return errors.New("could not persist verified output intent; output was not published")
		}
		return nil
	}
	out, e := m.processor(ctx, req, func(p media.ProcessingProgress) { m.mu.Lock(); m.progress[j.ID] = p; m.mu.Unlock() })
	if e != nil {
		finishError(e)
		return
	}
	st, se := os.Lstat(out.Path)
	if se != nil || !st.Mode().IsRegular() || st.Size() != out.SizeBytes || !samePath(out.Path, j.Destination) {
		finishError(errors.New("verified media output was not present at its committed path"))
		return
	}
	m.mu.Lock()
	defer m.mu.Unlock()
	i = m.indexLocked(j.ID)
	if i < 0 {
		return
	}
	cur := &m.jobs[i]
	if cur.Receipt == nil || cur.State != "committing" || cur.Receipt.SHA256 != out.SHA256 || cur.Receipt.SizeBytes != out.SizeBytes || !samePath(cur.Receipt.Path, out.Path) {
		m.updateLocked(cur, "failed", "Media output exists without a matching durable verification receipt; not reported complete.")
		return
	}
	cur.Receipt = &out
	cur.State = "completed"
	cur.Error = ""
	cur.UpdatedAt = nowString()
	if e = m.saveLocked(); e != nil {
		cur.State = "committing"
		cur.Error = "Verified output exists; restart to reconcile its commit receipt."
	}
}
