// Package downloader implements resumable, segmented HTTP(S) downloads without a GUI dependency.
package downloader

import (
	"context"
	"crypto/rand"
	"crypto/sha1" // Commons publisher revision checksum, not a security signature.
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"time"
	"unicode/utf8"
)

const MinPartSize int64 = 512 * 1024
const MaxConnections = 64
const DefaultConnections = 8

var rangePattern = regexp.MustCompile(`(?i)^bytes (\d+)-(\d+)/(\d+|\*)$`)
var invalidName = regexp.MustCompile(`[<>:"/\\|?*\x00-\x1f]`)
var deviceName = regexp.MustCompile(`(?i)^(CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|COM[1-9¹²³]|LPT[1-9¹²³])(\..*)?$`)
var compoundDownloadSuffix = regexp.MustCompile(`(?i)(\.tar\.(gz|bz2|xz|zst)|\.part[0-9]+\.(rar|zip|7z)|\.(rar|zip|7z)\.[0-9]{3})$`)

type Settings struct {
	DefaultDownloadTiming string   `json:"defaultDownloadTiming,omitempty"`
	Concurrency           int      `json:"concurrency"`
	Segments              int      `json:"segments"`
	SegmentsAuto          bool     `json:"segmentsAuto,omitempty"`
	DownloadDirectory     string   `json:"downloadDirectory"`
	ProgramsDirectory     string   `json:"programsDirectory"`
	SeparatePrograms      bool     `json:"separatePrograms"`
	NetworkMode           string   `json:"networkMode"` // system or combine
	Interfaces            []string `json:"interfaces"`  // stable adapter names
	ProxyURL              string   `json:"proxyUrl"`
	Retries               int      `json:"retries"`
	AutoPaste             bool     `json:"autoPaste"`
	SpeedLimitKiB         int      `json:"speedLimitKiB"`
}
type Part struct {
	Start int64 `json:"start"`
	End   int64 `json:"end"`
}
type RouteUsage struct {
	Label string `json:"label"`
	Bytes int64  `json:"bytes"`
}

type Job struct {
	ExpectedPublisherSHA1 string               `json:"expectedPublisherSha1,omitempty"`
	DeferredMedia         *DeferredMediaIntent `json:"deferredMedia,omitempty"`
	ReviewOperationID     string               `json:"reviewOperationId,omitempty"`
	ReviewFingerprint     string               `json:"reviewFingerprint,omitempty"`
	ReviewOrder           int                  `json:"reviewOrder,omitempty"`
	MediaGroupID          string               `json:"mediaGroupId,omitempty"`
	MediaGroupName        string               `json:"mediaGroupName,omitempty"`
	MediaGroupIndex       int                  `json:"mediaGroupIndex,omitempty"`
	MediaGroupTotal       int                  `json:"mediaGroupTotal,omitempty"`

	ExpectedMediaBytes  int64                `json:"expectedMediaBytes,omitempty"`
	BrowserCapture      *BrowserCapturePin   `json:"browserCapture,omitempty"`
	MediaIdentity       string               `json:"mediaIdentity,omitempty"`
	SpeedLimitKiB       int                  `json:"speedLimitKiB,omitempty"`
	FirstRequested      bool                 `json:"firstRequested,omitempty"`
	CompletedAt         string               `json:"completedAt,omitempty"`
	FailedAt            string               `json:"failedAt,omitempty"`
	PublicMedia         bool                 `json:"publicMedia,omitempty"`
	Priority            string               `json:"priority,omitempty"`
	QueueID             string               `json:"queueId,omitempty"`
	QueuePosition       int                  `json:"queuePosition,omitempty"`
	QueueHeld           bool                 `json:"queueHeld,omitempty"`
	ID                  string               `json:"id"`
	URL                 string               `json:"url"`
	BrowserPin          *browserTransferPin  `json:"browserHandoffPin,omitempty"`
	MirrorURL           string               `json:"mirrorUrl,omitempty"`
	MirrorValidator     string               `json:"mirrorValidator,omitempty"`
	FileName            string               `json:"fileName"`
	Directory           string               `json:"directory"`
	Target              string               `json:"target"`
	Status              string               `json:"status"`
	CreatedAt           string               `json:"createdAt"`
	ScheduledAt         string               `json:"scheduledAt,omitempty"`
	Total               *int64               `json:"total"`
	Downloaded          int64                `json:"downloaded"`
	Speed               int64                `json:"speed"`
	TempToken           string               `json:"tempToken,omitempty"`
	CleanupPending      bool                 `json:"cleanupPending,omitempty"`
	TransferDiagnostics *TransferDiagnostics `json:"transferDiagnostics,omitempty"`
	transferMeter       *transferMeter
	Error               string `json:"error,omitempty"`
	manualRetry         bool
	preferPlain         bool
	SingleConnection    bool         `json:"singleConnection,omitempty"`
	PreviousParts       int          `json:"previousParts,omitempty"`
	DirectRefresh       bool         `json:"directRefresh,omitempty"`
	Validator           string       `json:"validator,omitempty"`
	Parts               []Part       `json:"parts,omitempty"`
	Routes              []RouteUsage `json:"routes,omitempty"`
	ActualSHA256        string       `json:"actualSha256,omitempty"`
	VerificationState   string       `json:"verificationState,omitempty"`
	SHA256              string       `json:"sha256,omitempty"`
	Verified            bool         `json:"verified,omitempty"`
	QueueRetryAt        string       `json:"queueRetryAt,omitempty"`
	QueueRetryCount     int          `json:"queueRetryCount,omitempty"`
}
type Snapshot struct {
	TrafficSchedule TrafficSchedule `json:"trafficSchedule,omitempty"`
	TrafficProfiles TrafficProfiles `json:"trafficProfiles,omitempty"`
	PriorityCursor  int             `json:"priorityCursor,omitempty"`
	FirstAdmission  bool            `json:"firstAdmission,omitempty"`
	TrafficMode     string          `json:"trafficMode,omitempty"`
	Queues          []DownloadQueue `json:"queues,omitempty"`
	Items           []*Job          `json:"items"`
	Settings        Settings        `json:"settings"`
}
type AddRequest struct {
	// Internal rule admission guard; never supplied by a public JSON request.
	RequireUnscheduledQueue bool                 `json:"-"`
	DeferredMedia           *DeferredMediaIntent `json:"deferredMedia,omitempty"`
	Hold                    bool                 `json:"hold,omitempty"`
	OperationID             string               `json:"operationId,omitempty"`
	MediaGroupID            string               `json:"mediaGroupId,omitempty"`
	MediaGroupName          string               `json:"mediaGroupName,omitempty"`
	MediaGroupIndex         int                  `json:"mediaGroupIndex,omitempty"`
	MediaGroupTotal         int                  `json:"mediaGroupTotal,omitempty"`

	ExpectedMediaBytes int64  `json:"expectedMediaBytes,omitempty"`
	MediaIdentity      string `json:"mediaIdentity,omitempty"`
	SpeedLimitKiB      int    `json:"speedLimitKiB,omitempty"`
	Priority           string `json:"priority,omitempty"`
	QueueID            string `json:"queueId,omitempty"`
	PublicMedia        bool   `json:"publicMedia,omitempty"`
	DuplicateAction    string `json:"duplicateAction,omitempty"`
	URL                string `json:"url"`
	FileName           string `json:"fileName"`
	Directory          string `json:"directory"`
	ScheduledAt        string `json:"scheduledAt"`
	SHA256             string `json:"sha256"`
}
type Engine struct {
	mu                       sync.Mutex
	saveMu                   sync.Mutex
	cleanupWorkMu            sync.Mutex
	cleanupPreview           *temporaryPreviewState
	jobs                     []*Job
	browserPreparations      []browserPreparation
	browserCaptureAdmissions []browserCaptureAdmission
	queues                   []DownloadQueue
	settings                 Settings
	trafficMode              string
	trafficProfiles          TrafficProfiles
	trafficSchedule          TrafficSchedule
	priorityCursor           int
	firstAdmission           bool
	stateFile                string
	downloadDir              string
	active                   map[string]context.CancelFunc
	pendingCleanup           map[string]*temporaryCleanup
	cleanupSignal            chan struct{}
	signal                   chan struct{}
	done                     chan struct{}
	wg                       sync.WaitGroup
	onChange                 func()
	onFinalFailure           func(FinalFailure)
	lastEvent                atomic.Int64
	routeCursor              atomic.Uint64
	closed                   bool
	freezingForUpdate        bool
}

func New(stateFile, downloadDir string) *Engine {
	return &Engine{stateFile: stateFile, downloadDir: downloadDir,
		settings:       Settings{Concurrency: 3, Segments: DefaultConnections, DownloadDirectory: downloadDir, NetworkMode: "system", Retries: 2, AutoPaste: true},
		pendingCleanup: make(map[string]*temporaryCleanup), cleanupSignal: make(chan struct{}, 1),
		active: map[string]context.CancelFunc{}, signal: make(chan struct{}, 1), done: make(chan struct{}),
	}
}
func (e *Engine) SetOnChange(fn func()) { e.mu.Lock(); e.onChange = fn; e.mu.Unlock() }
func (e *Engine) broadcast() {
	e.mu.Lock()
	fn := e.onChange
	e.mu.Unlock()
	if fn != nil {
		fn()
	}
}
func (e *Engine) progressEvent() {
	now := time.Now().UnixMilli()
	prev := e.lastEvent.Load()
	if now-prev > 250 && e.lastEvent.CompareAndSwap(prev, now) {
		e.broadcast()
	}
}
func (e *Engine) kick() {
	select {
	case e.signal <- struct{}{}:
	default:
	}
}
func (e *Engine) Init() error {
	if err := os.MkdirAll(e.downloadDir, 0755); err != nil {
		return err
	}
	raw, err := os.ReadFile(e.stateFile)
	if err == nil {
		var stored downloadState
		if err := json.Unmarshal(raw, &stored); err != nil {
			return fmt.Errorf("invalid saved downloads: %w", err)
		}
		e.mu.Lock()
		if stored.Settings.Concurrency >= 1 && stored.Settings.Concurrency <= 8 {
			e.settings.Concurrency = stored.Settings.Concurrency
		}
		if stored.Settings.Segments >= 1 && stored.Settings.Segments <= MaxConnections {
			e.settings.Segments = stored.Settings.Segments
			e.settings.SegmentsAuto = stored.Settings.SegmentsAuto
		}
		// Legacy snapshots can omit NetworkMode even when a download directory
		// exists. Ordinary transfers and the UI historically treated an empty
		// mode as System default. Retain the initialized system default only
		// if no explicit adapter selection implies an ambiguous saved route.
		// Explicit combine, unknown modes, adapters and proxies are preserved:
		// protected transfers must still reject unsupported routing, including
		// a missing mode with a nonempty adapter list. Routing preferences are
		// independent of whether the old snapshot has a download directory.
		if stored.Settings.NetworkMode != "" || len(stored.Settings.Interfaces) != 0 {
			e.settings.NetworkMode = stored.Settings.NetworkMode
		}
		e.settings.Interfaces = append([]string(nil), stored.Settings.Interfaces...)
		e.settings.ProxyURL = stored.Settings.ProxyURL
		// v0.2 settings contained only concurrency and segments.
		if stored.Settings.DownloadDirectory != "" {
			e.settings.DownloadDirectory = stored.Settings.DownloadDirectory
			e.settings.ProgramsDirectory = stored.Settings.ProgramsDirectory
			e.settings.SeparatePrograms = stored.Settings.SeparatePrograms
			e.settings.Retries = stored.Settings.Retries
			e.settings.AutoPaste = stored.Settings.AutoPaste
			if stored.Settings.DefaultDownloadTiming == "list" || stored.Settings.DefaultDownloadTiming == "now" {
				e.settings.DefaultDownloadTiming = stored.Settings.DefaultDownloadTiming
			}
			e.settings.SpeedLimitKiB = stored.Settings.SpeedLimitKiB
		}
		e.trafficProfiles = storedTrafficProfiles(stored.TrafficProfiles, e.settings, stored.TrafficMode)
		e.trafficMode = storedTrafficMode(stored.TrafficMode)
		schedule, scheduleErr := normalizeTrafficSchedule(stored.TrafficSchedule)
		if scheduleErr != nil {
			e.mu.Unlock()
			return fmt.Errorf("invalid saved traffic schedule: %w", scheduleErr)
		}
		e.trafficSchedule = schedule
		if stored.PriorityCursor >= 0 && stored.PriorityCursor < len(priorityCycle) {
			e.priorityCursor = stored.PriorityCursor
		}
		e.firstAdmission = stored.FirstAdmission
		e.queues = stored.Queues
		if len(stored.BrowserCaptureAdmissions) <= captureReceiptLimit {
			for _, r := range stored.BrowserCaptureAdmissions {
				if r.valid() {
					e.browserCaptureAdmissions = append(e.browserCaptureAdmissions, r)
				}
			}
		}
		if len(stored.BrowserPreparations) <= browserHandoffLimit {
			e.browserPreparations = stored.BrowserPreparations
		}
		for _, j := range stored.Items {
			if j == nil {
				continue
			}
			j.Priority = storedPriority(j.Priority)
			if !j.PublicMedia || !validMediaIdentity(j.MediaIdentity) {
				j.MediaIdentity = ""
			}
			if !validStoredMediaGroup(j, e.jobs) {
				j.MediaGroupID, j.MediaGroupName, j.MediaGroupIndex, j.MediaGroupTotal = "", "", 0, 0
			}
			if !validJobSpeedLimit(j.SpeedLimitKiB) {
				j.SpeedLimitKiB = 0
			}
			if j.Status == "downloading" {
				j.Status = "queued"
			}
			normalizeVerification(j)
			j.Speed = 0
			j.TransferDiagnostics = nil
			if j.Status != "completed" {
				// The JSON progress counter can predate an abrupt shutdown. The
				// existing partial files describe what is actually recoverable.
				j.Downloaded = 0
				j.Routes = nil
				if _, count, err := e.partialSizes(j, j.Parts); err == nil {
					j.Downloaded = count
				}
			}
			e.jobs = append(e.jobs, j)
		}
		cleanStaleMirrorCandidates(e.jobs)
		e.pendingCleanup = restoreTemporaryCleanup(stored.TemporaryCleanup, e.jobs)
		e.mu.Unlock()
	} else if !os.IsNotExist(err) {
		return err
	}
	hasPendingCleanup := len(e.pendingCleanup) != 0
	e.wg.Add(2)
	go e.loop()
	go e.temporaryCleanupLoop()
	if hasPendingCleanup {
		e.kickTemporaryCleanup()
	}
	e.kick()
	return nil
}
func (e *Engine) loop() {
	defer e.wg.Done()
	tick := time.NewTicker(350 * time.Millisecond)
	defer tick.Stop()
	for {
		select {
		case <-e.done:
			return
		case <-tick.C:
			e.pump()
		case <-e.signal:
			e.pump()
		}
	}
}
func (e *Engine) snapshotLocked(withTransferDiagnostics bool) Snapshot {
	s := Snapshot{TrafficSchedule: e.trafficSchedule.clone(), TrafficMode: storedTrafficMode(e.trafficMode), TrafficProfiles: storedTrafficProfiles(e.trafficProfiles, e.settings, e.trafficMode), PriorityCursor: e.priorityCursor, FirstAdmission: e.firstAdmission, Items: make([]*Job, 0, len(e.jobs)), Settings: e.settings, Queues: append([]DownloadQueue(nil), e.queues...)}
	for i := range s.Queues {
		if policy := s.Queues[i].WeeklySchedule; policy != nil {
			cp := *policy
			cp.Weekdays = append([]int(nil), policy.Weekdays...)
			s.Queues[i].WeeklySchedule = &cp
		}
	}
	s.Settings.Interfaces = append([]string(nil), e.settings.Interfaces...)
	for _, j := range e.jobs {
		cp := *j
		normalizeVerification(&cp)
		if j.BrowserCapture != nil {
			x := *j.BrowserCapture
			cp.BrowserCapture = &x
		}
		if j.BrowserPin != nil {
			x := *j.BrowserPin
			cp.BrowserPin = &x
		}
		cp.CleanupPending = e.pendingCleanup[j.ID] != nil
		cp.TransferDiagnostics = nil
		if withTransferDiagnostics && j.Status == "downloading" {
			cp.TransferDiagnostics = j.transferMeter.snapshot()
		}
		if j.Total != nil {
			x := *j.Total
			cp.Total = &x
		}
		cp.Parts = append([]Part(nil), j.Parts...)
		cp.Routes = append([]RouteUsage(nil), j.Routes...)
		s.Items = append(s.Items, &cp)
	}
	return s
}
func (e *Engine) Snapshot() Snapshot { e.mu.Lock(); defer e.mu.Unlock(); return e.snapshotLocked(true) }

// HasQueues reports whether the scheduler has queues without copying download history.
func (e *Engine) HasQueues() bool {
	e.mu.Lock()
	defer e.mu.Unlock()
	return len(e.queues) != 0
}
func (e *Engine) save() error {
	e.saveMu.Lock()
	defer e.saveMu.Unlock()
	e.mu.Lock()
	defer e.mu.Unlock()
	return e.saveLocked()
}

func (e *Engine) saveLocked() error {
	// Keep history compact: this index stores records, never download payloads.
	snapshot := downloadState{Snapshot: e.snapshotLocked(false), BrowserPreparations: e.browserPreparations, BrowserCaptureAdmissions: e.browserCaptureAdmissions}
	for _, r := range e.pendingCleanup {
		snapshot.TemporaryCleanup = append(snapshot.TemporaryCleanup, r)
	}
	raw, err := json.Marshal(snapshot)
	if err != nil {
		return err
	}
	if err = os.MkdirAll(filepath.Dir(e.stateFile), 0700); err != nil {
		return err
	}
	tmp := e.stateFile + ".tmp"
	file, err := os.OpenFile(tmp, os.O_WRONLY|os.O_CREATE|os.O_TRUNC, 0600)
	if err != nil {
		return err
	}
	defer os.Remove(tmp)
	_, writeErr := file.Write(raw)
	if writeErr == nil {
		writeErr = file.Sync()
	}
	closeErr := file.Close()
	if err := errors.Join(writeErr, closeErr); err != nil {
		return err
	}
	if err := replaceStateFile(tmp, e.stateFile); err != nil {
		return err
	}
	for _, r := range e.pendingCleanup {
		if !r.durable {
			r.durable = true
			e.kickTemporaryCleanup()
		}
	}
	return nil
}
func newID() string {
	b := make([]byte, 16)
	if _, err := rand.Read(b); err != nil {
		panic(err)
	}
	return hex.EncodeToString(b)
}
func cleanName(s string) string {
	s = invalidName.ReplaceAllString(strings.TrimSpace(strings.ToValidUTF8(s, "_")), "_")
	s = strings.TrimRight(s, ". ")
	if s == "" || s == "." || s == ".." {
		s = "download"
	}
	// Windows device stems stay reserved even when followed by an extension.
	stem := strings.TrimRight(strings.SplitN(s, ".", 2)[0], ". ")
	if deviceName.MatchString(stem) || deviceName.MatchString(s) {
		s = "_" + s
	}
	const maxNameBytes = 170 // leave room for collision suffixes and platform paths
	if len(s) > maxNameBytes {
		suffix := compoundDownloadSuffix.FindString(s)
		if suffix == "" {
			suffix = filepath.Ext(s)
		}
		if len(suffix) > 32 || suffix == s {
			suffix = ""
		}
		base := strings.TrimSuffix(s, suffix)
		limit := maxNameBytes - len(suffix)
		if len(base) > limit {
			base = base[:limit]
			for !utf8.ValidString(base) {
				base = base[:len(base)-1]
			}
		}
		base = strings.TrimRight(base, ". ")
		if base == "" {
			base = "download"
		}
		s = base + suffix
	}
	return s
}
func validateURL(raw string) (string, error) {
	u, err := url.Parse(strings.TrimSpace(raw))
	if err != nil {
		return "", err
	}
	if u.Scheme != "http" && u.Scheme != "https" {
		return "", errors.New("only HTTP and HTTPS links are supported")
	}
	if u.Host == "" || u.User != nil {
		return "", errors.New("invalid URL")
	}
	return u.String(), nil
}
func nameFromURL(raw string) string {
	u, _ := url.Parse(raw)
	s, err := url.PathUnescape(strings.TrimSuffix(u.Path, "/"))
	if err != nil {
		return "download"
	}
	return cleanName(filepath.Base(s))
}
func (e *Engine) uniqueTargetLocked(dir, name string) (string, error) {
	ext := filepath.Ext(name)
	base := strings.TrimSuffix(name, ext)
	for i := 0; i < 10000; i++ {
		candidate := filepath.Join(dir, name)
		if i > 0 {
			candidate = filepath.Join(dir, fmt.Sprintf("%s (%d)%s", base, i, ext))
		}
		found := false
		for _, j := range e.jobs {
			if strings.EqualFold(candidate, j.Target) {
				found = true
				break
			}
		}
		if found {
			continue
		}
		_, err := os.Lstat(candidate)
		if os.IsNotExist(err) {
			return candidate, nil
		}
		if err != nil {
			return "", err
		}
	}
	return "", errors.New("destination filename exhausted")
}
func (e *Engine) Add(arg AddRequest) (string, error) { return e.add(arg, nil) }
func (e *Engine) add(arg AddRequest, capture *BrowserCapturePin) (string, error) {
	if !validExpectedMediaBytes(arg.PublicMedia, arg.ExpectedMediaBytes) {
		return "", errExpectedMediaBytes
	}
	if arg.MediaIdentity != "" && (!arg.PublicMedia || !validMediaIdentity(arg.MediaIdentity)) {
		return "", errors.New("media identity requires a guarded resolved media request")
	}
	if !validMediaGroup(arg.PublicMedia, arg.MediaGroupID, arg.MediaGroupName, arg.MediaGroupIndex, arg.MediaGroupTotal) {
		return "", errors.New("invalid media group metadata")
	}
	if !validJobSpeedLimit(arg.SpeedLimitKiB) {
		return "", errJobSpeedLimit
	}
	if arg.Priority != "" && !validPriority(arg.Priority) {
		return "", errors.New("unknown download priority")
	}
	if arg.QueueID != "" && arg.ScheduledAt != "" {
		return "", errors.New("choose either a named queue or a standalone schedule")
	}
	if arg.Hold && (arg.QueueID != "" || arg.ScheduledAt != "") {
		return "", errors.New("choose only one timing mode")
	}
	if arg.DeferredMedia != nil && (!arg.Hold || !arg.PublicMedia || arg.DeferredMedia.SourceURL != arg.URL || arg.MediaIdentity != arg.DeferredMedia.Identity || arg.ExpectedMediaBytes <= 0 || !validPublisherIntent(*arg.DeferredMedia)) {
		return "", errors.New("invalid deferred media intent")
	}
	if arg.PublicMedia && ((arg.Hold && arg.DeferredMedia == nil) || arg.QueueID != "" || arg.ScheduledAt != "") {
		return "", errors.New("resolved media URLs may expire; deferred media jobs must be resolved again when ready to start")
	}
	digest := strings.ToLower(strings.TrimSpace(arg.SHA256))
	if digest != "" {
		if decoded, err := hex.DecodeString(digest); err != nil || len(decoded) != sha256.Size {
			return "", errors.New("SHA-256 must contain exactly 64 hexadecimal characters")
		}
	}
	link, err := validateURL(arg.URL)
	if err != nil {
		return "", err
	}
	e.mu.Lock()
	settings := e.settings
	e.mu.Unlock()
	if capture != nil {
		if err := validateCaptureRoute(link, settings); err != nil {
			return "", err
		}
	}
	if arg.PublicMedia {
		if err := validatePublicMediaTransfer(link, settings); err != nil {
			return "", err
		}
	}
	dir := arg.Directory
	if dir == "" {
		dir = settings.DownloadDirectory
		if settings.SeparatePrograms && isInstaller(arg.FileName, link) && settings.ProgramsDirectory != "" {
			dir = settings.ProgramsDirectory
		}
	}
	dir, err = filepath.Abs(dir)
	if err != nil {
		return "", err
	}
	if err = os.MkdirAll(dir, 0755); err != nil {
		return "", err
	}
	name := arg.FileName
	if strings.TrimSpace(name) == "" {
		name = nameFromURL(link)
	}
	name = cleanName(name)
	var scheduled string
	if arg.ScheduledAt != "" {
		t, err := time.Parse(time.RFC3339, arg.ScheduledAt)
		if err != nil {
			return "", errors.New("invalid schedule; ISO8601 timestamp required")
		}
		scheduled = t.UTC().Format(time.RFC3339)
	}
	id := newID()
	fingerprint, err := reviewFingerprint(arg.OperationID, arg)
	if err != nil {
		return "", err
	}
	err = e.queueChange(func() error {
		if found, err := e.reviewReceiptLocked(arg.OperationID, fingerprint, 1); err != nil {
			return err
		} else if len(found) > 0 {
			id = found[0]
			return nil
		}
		if capture != nil {
			previous, exists, err := e.captureReceiptLocked(capture.ID, capture.URL)
			if err != nil {
				return err
			}
			if exists {
				id = previous
				return nil
			}
			if err = validateCaptureRoute(capture.URL, e.settings); err != nil {
				return err
			}
		}
		if arg.MediaGroupID != "" && !mediaGroupCompatible(e.jobs, arg.MediaGroupID, arg.MediaGroupName, arg.MediaGroupIndex, arg.MediaGroupTotal) {
			return errors.New("media group position or metadata conflicts with an existing member")
		}
		position := 0
		queueRunning := false
		if arg.QueueID != "" {
			i := e.queueIndexLocked(arg.QueueID)
			if i < 0 {
				return errors.New("queue not found")
			}
			q := e.queues[i]
			if arg.RequireUnscheduledQueue && (q.ScheduledAt != "" || q.WeeklySchedule != nil || q.StopAt != "") {
				return errors.New("automatic rule cannot insert into a scheduled queue")
			}
			queueRunning = e.queueAdmissionRunningLocked(i, time.Now())
			position = e.queueLastPositionLocked(arg.QueueID) + 1
		}
		target, err := e.targetForMediaAddLocked(dir, name, link, arg.DuplicateAction, arg.MediaIdentity)
		if err != nil {
			return err
		}
		if arg.PublicMedia {
			if err := validatePublicMediaTransfer(link, e.settings); err != nil {
				return err
			}
		}
		j := &Job{ID: id, URL: link, PublicMedia: arg.PublicMedia, MediaGroupID: arg.MediaGroupID, MediaGroupName: arg.MediaGroupName, MediaGroupIndex: arg.MediaGroupIndex, MediaGroupTotal: arg.MediaGroupTotal, ExpectedMediaBytes: arg.ExpectedMediaBytes, MediaIdentity: arg.MediaIdentity, SpeedLimitKiB: arg.SpeedLimitKiB, Priority: storedPriority(arg.Priority), FileName: filepath.Base(target), Directory: dir, Target: target, Status: "queued", CreatedAt: time.Now().UTC().Format(time.RFC3339), ScheduledAt: scheduled, SHA256: digest}
		if arg.QueueID != "" {
			j.QueueID, j.QueuePosition = arg.QueueID, position
			if !queueRunning {
				j.QueueHeld, j.Status = true, "held"
			}
		} else if arg.Hold {
			j.QueueHeld, j.Status = true, "held"
		}
		j.ReviewOperationID, j.ReviewFingerprint = arg.OperationID, fingerprint
		if arg.DeferredMedia != nil {
			intent := *arg.DeferredMedia
			j.DeferredMedia = &intent
		}
		if arg.ExpectedMediaBytes > 0 {
			expected := arg.ExpectedMediaBytes
			j.Total = &expected
		}
		if capture != nil {
			pin := *capture
			j.BrowserCapture = &pin
			j.Total = &pin.Length
			j.Validator = pin.ETag
		}
		setNewTransferLayout(j)
		normalizeVerification(j)
		old := e.jobs
		oldReceipts := e.browserCaptureAdmissions
		if capture != nil {
			keep := make([]browserCaptureAdmission, 0, len(oldReceipts)+1)
			for _, r := range oldReceipts {
				if time.Since(r.At) <= captureReceiptTTL {
					keep = append(keep, r)
				}
			}
			if len(keep) >= captureReceiptLimit {
				return errors.New("browser admission receipt limit reached")
			}
			e.browserCaptureAdmissions = append(keep, browserCaptureAdmission{ID: capture.ID, JobID: id, Digest: captureDigest(capture.URL), At: time.Now().UTC()})
		}
		e.jobs = append([]*Job{j}, e.jobs...)
		if err := e.saveLocked(); err != nil {
			e.jobs = old
			e.browserCaptureAdmissions = oldReceipts
			return err
		}
		return nil
	})
	if err != nil {
		return "", err
	}
	e.broadcast()
	e.kick()
	return id, nil
}
func (e *Engine) findLocked(id string) (*Job, error) {
	for _, j := range e.jobs {
		if j.ID == id {
			return j, nil
		}
	}
	return nil, errors.New("download not found")
}
func (e *Engine) Pause(id string) error {
	e.mu.Lock()
	j, err := e.findLocked(id)
	if err == nil && j.QueueHeld {
		err = errors.New("start this download from Named queues")
	}
	if err == nil && j.Status != "completed" {
		j.Status = "paused"
		j.QueueRetryAt = ""
		j.Speed = 0
		if cancel := e.active[id]; cancel != nil {
			cancel()
		}
	}
	e.mu.Unlock()
	if err != nil {
		return err
	}
	if err = e.save(); err != nil {
		return err
	}
	e.broadcast()
	return nil
}
func (e *Engine) Resume(id string) error { return e.resume(id, false) }

// ResumePlain requests one ordinary GET for this attempt only.
func (e *Engine) ResumePlain(id string) error { return e.resume(id, true) }

func (e *Engine) resume(id string, plain bool) error {
	e.mu.Lock()
	j, err := e.findLocked(id)
	if err == nil && j.QueueHeld {
		err = errors.New("start this download from Named queues")
	}
	if plain && err == nil && (j.MirrorURL != "" || j.DirectRefresh || (j.Status != "error" && j.Status != "paused")) {
		err = errors.New("one-connection retry is available for failed or paused downloads using the original link")
	}
	if err == nil && (j.Status == "error" || j.Status == "paused" || j.Status == "queued") {
		j.preferPlain = plain
		j.manualRetry = j.Status == "error" || j.Status == "paused" || j.manualRetry
		j.Status = "queued"
		j.Error = ""
		// Generic Resume does not mean "override future schedule" or
		// discard an already requested server retry delay.
		now := time.Now()
		if at, parseErr := time.Parse(time.RFC3339, j.ScheduledAt); parseErr != nil || !at.After(now) {
			j.ScheduledAt = ""
		}
		if at, parseErr := time.Parse(time.RFC3339Nano, j.QueueRetryAt); parseErr != nil || !at.After(now) {
			j.QueueRetryAt, j.QueueRetryCount = "", 0
		}
	}
	e.mu.Unlock()
	if err != nil {
		return err
	}
	if err = e.save(); err != nil {
		return err
	}
	e.broadcast()
	e.kick()
	return nil
}
func (e *Engine) Remove(id string) error {
	e.mu.Lock()
	j, err := e.findLocked(id)
	if err == nil {
		if cancel := e.active[id]; cancel != nil {
			cancel()
		}
		for i, x := range e.jobs {
			if x == j {
				e.jobs = append(e.jobs[:i], e.jobs[i+1:]...)
				break
			}
		}
	}
	e.mu.Unlock()
	if err != nil {
		return err
	}
	if err = e.save(); err != nil {
		return err
	}
	e.broadcast()
	e.kick()
	return nil
}
func isInstaller(name, link string) bool {
	if strings.TrimSpace(name) == "" {
		name = nameFromURL(link)
	}
	switch strings.ToLower(filepath.Ext(name)) {
	case ".exe", ".msi", ".msix", ".msixbundle", ".appx", ".appxbundle":
		return true
	}
	return false
}

func (e *Engine) UpdateSettings(s Settings) error {
	if s.DefaultDownloadTiming != "" && s.DefaultDownloadTiming != "list" && s.DefaultDownloadTiming != "now" {
		return errors.New("invalid default download timing")
	}
	e.mu.Lock()
	if s.DefaultDownloadTiming == "" {
		s.DefaultDownloadTiming = e.settings.DefaultDownloadTiming
	}
	e.mu.Unlock()
	// Accept settings written by the original v0.2 API (two fields only).
	if s.DownloadDirectory == "" && s.NetworkMode == "" {
		e.mu.Lock()
		old := e.settings
		e.mu.Unlock()
		old.Concurrency, old.Segments = s.Concurrency, s.Segments
		s = old
	}
	if s.Concurrency < 1 || s.Concurrency > 8 || s.Segments < 1 || s.Segments > MaxConnections || s.Retries < 0 || s.Retries > 5 {
		return errors.New("simultaneous downloads 1–8, connections per file 1–64, retries 0–5")
	}
	if s.SpeedLimitKiB != 0 && (s.SpeedLimitKiB < 64 || s.SpeedLimitKiB > 1048576) {
		return errors.New("per-file speed limit must be 0 (unlimited) or 64–1048576 KiB/s")
	}
	if s.NetworkMode != "system" && s.NetworkMode != "combine" {
		return errors.New("unknown network mode")
	}
	if len(s.Interfaces) > MaxAdapters {
		return fmt.Errorf("select no more than %d network adapters", MaxAdapters)
	}
	if s.NetworkMode == "combine" && s.ProxyURL != "" {
		return errors.New("combine mode requires a direct connection; remove the proxy or select System default")
	}
	for i, name := range s.Interfaces {
		for _, previous := range s.Interfaces[:i] {
			if strings.EqualFold(previous, name) {
				return errors.New("select each network adapter only once")
			}
		}
	}
	if s.ProxyURL != "" {
		p, err := url.Parse(s.ProxyURL)
		if err != nil || p.Host == "" || p.User != nil || (p.Scheme != "http" && p.Scheme != "https" && p.Scheme != "socks5") {
			return errors.New("proxy must be an HTTP, HTTPS or SOCKS5 URL without credentials")
		}
	}
	if strings.TrimSpace(s.DownloadDirectory) == "" {
		return errors.New("choose a default download folder")
	}
	for _, d := range []string{s.DownloadDirectory, s.ProgramsDirectory} {
		if d != "" {
			path, err := filepath.Abs(d)
			if err != nil {
				return err
			}
			if err := os.MkdirAll(path, 0755); err != nil {
				return err
			}
		}
	}
	s.Interfaces = append([]string(nil), s.Interfaces...)
	e.mu.Lock()
	e.settings = s
	e.mu.Unlock()
	if err := e.save(); err != nil {
		return err
	}
	e.broadcast()
	e.kick()
	return nil
}
func (e *Engine) pump() {
	e.runDueQueues(time.Now())
	e.mu.Lock()
	if e.closed || e.freezingForUpdate {
		e.mu.Unlock()
		return
	}
	limit := trafficSettings(e.settings, e.trafficMode, e.trafficProfiles).Concurrency
	if len(e.active) >= limit {
		e.mu.Unlock()
		e.progressEvent()
		return
	}
	now := time.Now()
	queueLimits := make(map[string]int, len(e.queues))
	queueCutoffs := make(map[string]bool)
	activeByQueue := make(map[string]int)
	for _, q := range e.queues {
		if validQueueLimit(q.Concurrency) {
			queueLimits[q.ID] = q.Concurrency
		}
		// If persisting a due stop failed, the old deadline remains in
		// memory. Do not start new transfers while that stop is still due.
		if dueAt(q.StopAt, now) || (q.WeeklySchedule != nil && q.WeeklySchedule.LocalTime == "" && dueAt(q.WeeklySchedule.NextAt, now)) {
			queueCutoffs[q.ID] = true
		}
	}
	for _, j := range e.jobs {
		if _, active := e.active[j.ID]; active && j.QueueID != "" {
			activeByQueue[j.QueueID]++
		}
	}
	// Preserve historical FIFO admission and explicit queue order among
	// equally ranked jobs. High/low priority changes the order of eligible
	// waiting jobs only; held/scheduled/retrying work remains ineligible.
	ready := make([]*Job, 0)
	grouped := make(map[string][]*Job)
	for i := len(e.jobs) - 1; i >= 0; i-- {
		j := e.jobs[i]
		if j.Status != "queued" || j.QueueHeld || j.DeferredMedia != nil || queueCutoffs[j.QueueID] {
			continue
		}
		if _, active := e.active[j.ID]; active {
			continue
		}
		if at, err := time.Parse(time.RFC3339, j.ScheduledAt); err == nil && at.After(now) {
			continue
		}
		if at, err := time.Parse(time.RFC3339Nano, j.QueueRetryAt); err == nil && at.After(now) {
			continue
		}
		ready = append(ready, j)
		if j.QueueID != "" {
			grouped[j.QueueID] = append(grouped[j.QueueID], j)
		}
	}
	waiting := newFairWaiting(ready, grouped)
	for len(e.active) < limit {
		j := waiting.next(&e.priorityCursor, &e.firstAdmission, queueLimits, activeByQueue)
		if j == nil {
			break
		}
		j.FirstRequested = false
		ctx, cancel := context.WithCancel(context.Background())
		if j.QueueID != "" {
			activeByQueue[j.QueueID]++
		}
		e.active[j.ID] = cancel
		j.QueueRetryAt = ""
		j.Status = "downloading"
		j.Error = ""
		e.wg.Add(1)
		go e.execute(ctx, j)
	}
	active := len(e.active) != 0
	e.mu.Unlock()
	// Scheduler ticks still run while idle, but there is no progress to publish.
	// State mutations (including queue transitions and the final transfer result)
	// already broadcast explicitly; a heartbeat here clones and sends the full history.
	if active {
		e.progressEvent()
	}
}
func (e *Engine) execute(ctx context.Context, j *Job) {
	defer e.wg.Done()
	err := e.download(ctx, j)
	e.saveMu.Lock()
	e.mu.Lock()
	retrying := false
	delete(e.active, j.ID)
	j.manualRetry, j.preferPlain = false, false
	attached := false
	for _, x := range e.jobs {
		if x == j {
			attached = true
			break
		}
	}
	if attached {
		if j.Status == "downloading" {
			if err == nil {
				j.Status = "completed"
				markCompletedAt(j, time.Now())
				if j.Total != nil {
					j.Downloaded = *j.Total
				}
			} else if errors.Is(err, context.Canceled) {
				j.Status = "paused"
			} else {
				j.Status = "error"
				j.Error = err.Error()
				retrying = e.setQueueRetryLocked(j, err, time.Now())
			}
		}
		j.Speed = 0
		if j.Status == "error" && !retrying {
			markFailedAt(j, time.Now())
		}
		// Never persist an interrupted assembly as still verifying.
		if j.VerificationState == verificationVerifying && j.Status != "downloading" {
			unavailableVerification(j)
		}
	}
	if saveErr := e.saveLocked(); saveErr != nil && retrying {
		j.Status = "error"
		markFailedAt(j, time.Now())
		j.QueueRetryAt = ""
		j.QueueRetryCount--
		retrying = false
	}
	var notify func(FinalFailure)
	var failure FinalFailure
	if err != nil && attached && j.Status == "error" && !retrying && !errors.Is(err, context.Canceled) {
		notify = e.onFinalFailure
		failure = FinalFailure{ID: j.ID, Name: j.FileName, Reason: classifyFinalFailure(err)}
	}
	e.mu.Unlock()
	e.saveMu.Unlock()
	e.broadcast()
	if notify != nil {
		notify(failure)
	}
	e.kick()
}
func (e *Engine) clientRequest(ctx context.Context, client *http.Client, method, raw string, headers http.Header) (*http.Response, error) {
	req, err := http.NewRequestWithContext(ctx, method, raw, nil)
	if err != nil {
		return nil, err
	}
	req.Header.Set("User-Agent", "YouWantDownload/0.4")
	req.Header.Set("Accept-Encoding", "identity")
	for k, values := range headers {
		for _, v := range values {
			req.Header.Add(k, v)
		}
	}
	meter, _ := ctx.Value(transferMeterKey{}).(*transferMeter)
	if meter != nil {
		meter.begin()
	}
	res, err := client.Do(req)
	if meter != nil {
		if err != nil || res.Body == nil {
			meter.active.Add(-1)
		} else {
			retry, _ := ctx.Value(transferRetryKey{}).(bool)
			res.Body = &measuredTransferBody{ReadCloser: res.Body, meter: meter, retry: retry}
		}
	}
	var requestErr *url.Error
	if errors.As(err, &requestErr) {
		// Do not surface signed URLs and raw binary frames in the UI.
		if strings.Contains(requestErr.Err.Error(), "malformed HTTP response") {
			return nil, errors.New("the server returned an invalid HTTP response")
		}
		return res, requestErr.Err
	}
	return res, err
}
func parseContentRange(s string) (int64, int64, int64, bool) {
	m := rangePattern.FindStringSubmatch(strings.TrimSpace(s))
	if m == nil || m[3] == "*" {
		return 0, 0, 0, false
	}
	a, er1 := strconv.ParseInt(m[1], 10, 64)
	b, er2 := strconv.ParseInt(m[2], 10, 64)
	total, er3 := strconv.ParseInt(m[3], 10, 64)
	return a, b, total, er1 == nil && er2 == nil && er3 == nil && a <= b && b < total
}

// A matching length alone does not establish that persisted parts cover the
// source: an overlap can mask a gap of the same size. Do not repair or merge
// ambiguous partial ranges automatically.
func continuousRangePlan(parts []Part, size int64) bool {
	var next int64
	for _, part := range parts {
		if part.Start != next || part.End < part.Start || part.End >= size {
			return false
		}
		next = part.End + 1
	}
	return len(parts) != 0 && next == size
}

type routeProbe struct {
	index     int
	route     downloadRoute
	size      *int64
	ranges    bool
	validator string
	full      *plainRetry
	err       error
}

// Retain a valid full response if the server ignores Range. A second GET
// can lose the file when the URL is redeemable only once.
func (e *Engine) probe(ctx context.Context, route downloadRoute, raw string, timeout time.Duration, allowHTML bool) (p routeProbe) {
	p.route = route
	transfer, cancel := context.WithCancel(ctx)
	timer := time.AfterFunc(timeout, cancel)
	h := http.Header{"Range": []string{"bytes=0-0"}}
	res, err := e.clientRequest(transfer, route.client, http.MethodGet, raw, h)
	timer.Stop()
	if err != nil {
		cancel()
		p.err = err
		return
	}
	defer func() {
		if p.full == nil {
			cancel()
			res.Body.Close()
		}
	}()
	if transfer.Err() != nil {
		p.err = transfer.Err()
		return
	}
	if res.StatusCode == http.StatusRequestedRangeNotSatisfiable && strings.EqualFold(strings.TrimSpace(res.Header.Get("Content-Range")), "bytes */0") {
		p.size = new(int64)
		p.validator = strongValidator(res.Header)
		return
	}
	if res.StatusCode != http.StatusOK && res.StatusCode != http.StatusPartialContent {
		expected := 0
		switch res.StatusCode {
		case http.StatusBadRequest, http.StatusForbidden, http.StatusMethodNotAllowed, http.StatusRequestedRangeNotSatisfiable, http.StatusNotImplemented:
			expected = http.StatusPartialContent
		}
		p.err = transferHTTPError{status: res.StatusCode, expected: expected, retryAfter: res.Header.Get("Retry-After")}
		return
	}
	if enc := res.Header.Get("Content-Encoding"); enc != "" && !strings.EqualFold(enc, "identity") {
		p.err = errors.New("compressed HTTP response cannot be downloaded safely")
		return
	}
	p.validator = strongValidator(res.Header)
	if res.StatusCode == http.StatusPartialContent {
		start, end, total, valid := parseContentRange(res.Header.Get("Content-Range"))
		if !valid || start != 0 || end != 0 || (res.ContentLength >= 0 && res.ContentLength != 1) {
			p.err = errInvalidRange
			return
		}
		p.size, p.ranges = &total, true
		return
	}
	if res.Header.Get("Content-Range") != "" {
		p.err = errInvalidRange
		return
	}
	if !allowHTML && looksLikeWebPage(res.Header) {
		p.err = errDownloadPage
		return
	}
	if res.ContentLength >= 0 {
		n := res.ContentLength
		p.size = &n
	}
	p.full = &plainRetry{route: route, size: p.size, validator: p.validator, response: res, cancel: cancel}
	return
}
func (e *Engine) download(ctx context.Context, j *Job) error {
	if err := prepareTransferCache(j); err != nil {
		return err
	}
	e.mu.Lock()
	settings := trafficSettings(e.settings, e.trafficMode, e.trafficProfiles)
	settings.SpeedLimitKiB = stricterSpeed(settings.SpeedLimitKiB, j.SpeedLimitKiB)
	settings.Interfaces = append([]string(nil), e.settings.Interfaces...)
	schedule := e.trafficSchedule.clone()
	appliedSpeed := settings.SpeedLimitKiB
	if j.BrowserPin != nil && j.BrowserPin.Prefix != (browserOwnedPrefix{}) {
		appliedSpeed = 0
		schedule = TrafficSchedule{}
	}
	meter := &transferMeter{configuredMax: settings.Segments, appliedSpeedLimitKiB: appliedSpeed, schedule: schedule}
	j.transferMeter = meter
	ctx = context.WithValue(ctx, transferMeterKey{}, meter)
	mirror := j.MirrorURL != ""
	e.mu.Unlock()
	if j.BrowserCapture != nil {
		return e.downloadCapturedBrowserFile(ctx, j, settings)
	}
	if j.PublicMedia {
		return e.downloadPublicMedia(ctx, j, settings)
	}
	if j.BrowserPin != nil {
		return e.downloadPinnedBrowserHandoff(ctx, j, settings)
	}
	if mirror {
		err := e.downloadFromMirror(ctx, j, settings)
		if !errors.Is(err, errMirrorIntegrity) {
			return err
		}
		if ctx.Err() != nil {
			return ctx.Err()
		}
		if err := e.queueChange(func() error {
			current, err := e.findLocked(j.ID)
			if err != nil || current != j || j.Status != "downloading" || ctx.Err() != nil {
				return context.Canceled
			}
			link, tag := j.MirrorURL, j.MirrorValidator
			j.MirrorURL, j.MirrorValidator = "", ""
			if err := e.saveLocked(); err != nil {
				j.MirrorURL, j.MirrorValidator = link, tag
				return err
			}
			return nil
		}); err != nil {
			return err
		}
		e.broadcast()
		if err := e.downloadUsingOriginal(ctx, j, settings); err != nil {
			if ctx.Err() != nil {
				return ctx.Err()
			}
			reason := strings.ReplaceAll(err.Error(), j.URL, "the original link")
			return fmt.Errorf("%s; the original link could not resume: %s. Saved progress was kept", errMirrorIntegrity, reason)
		}
		return nil
	}
	return e.downloadUsingOriginal(ctx, j, settings)
}

func (e *Engine) downloadUsingOriginal(ctx context.Context, j *Job, settings Settings) error {
	run := func(links []NetworkLink) error {
		routes, clean, err := e.clientsForLinks(settings, links)
		if err != nil {
			return err
		}
		defer clean()
		return e.downloadWithRoutes(ctx, j, settings, routes)
	}
	if settings.NetworkMode != "combine" {
		return run(nil)
	}
	return retryChangedLinks(ctx, settings, AvailableLinks, run)
}

func strongValidator(h http.Header) string {
	tag := h.Get("ETag")
	if len(tag) >= 2 && tag[0] == '"' && tag[len(tag)-1] == '"' {
		return tag
	}
	if tag == "" {
		modified, modErr := http.ParseTime(h.Get("Last-Modified"))
		date, dateErr := http.ParseTime(h.Get("Date"))
		if modErr == nil && dateErr == nil && date.Sub(modified) >= time.Minute {
			return modified.UTC().Format(http.TimeFormat)
		}
	}
	return ""
}

func (e *Engine) downloadWithRoutes(ctx context.Context, j *Job, settings Settings, routes []downloadRoute) error {
	e.mu.Lock()
	force, previousSize, previousValidator := j.preferPlain, j.Total, j.Validator
	e.mu.Unlock()
	var fallback *plainRetry
	if force {
		for _, route := range routes {
			fallback = e.checkPlainRetry(ctx, route, j.URL, previousSize, previousValidator, isHTMLFile(j.FileName))
			if fallback != nil {
				break
			}
			if ctx.Err() != nil {
				return ctx.Err()
			}
		}
		if fallback == nil {
			return errors.New("the server did not return this file with one connection. If the link works only in your browser, open it there")
		}
	} else {
		err := e.downloadAttempt(ctx, j, settings, routes, nil)
		if !errors.As(err, &fallback) {
			return err
		}
	}
	defer fallback.response.Body.Close()
	defer fallback.cancel()
	if err := e.preparePlainRetry(ctx, j); err != nil {
		return err
	}
	return e.downloadAttempt(ctx, j, settings, []downloadRoute{fallback.route}, fallback)
}

func (e *Engine) downloadAttempt(ctx context.Context, j *Job, settings Settings, routes []downloadRoute, plain *plainRetry) error {
	if j.DirectRefresh {
		for i := range routes {
			routes[i].client = withoutRedirects(routes[i].client)
		}
	}
	probes := make(chan routeProbe, len(routes))
	timeout := 15 * time.Second
	if len(routes) > 1 {
		timeout = 5 * time.Second
	}
	e.mu.Lock()
	previousSize, previousValidator := j.Total, j.Validator
	one := plain != nil
	canSwitch := !one && !j.DirectRefresh && j.MirrorURL == ""
	queueDownload := j.QueueID != "" && !j.QueueHeld
	// A named queue must not wait for Play after a verified non-range
	// interruption. Its next scheduled attempt can check the same link.
	recoverOld := queueDownload || (j.manualRetry && (settings.Segments > 1 || j.SingleConnection))
	initialCanSwitch := canSwitch && (len(j.Parts) != 1 || j.Downloaded == 0 || recoverOld)
	e.mu.Unlock()
	allowHTML := isHTMLFile(j.FileName)
	for index, route := range routes {
		go func() {
			p := routeProbe{route: route}
			if one {
				p.size, p.validator = plain.size, plain.validator
			} else {
				p = e.probe(ctx, route, j.URL, timeout, allowHTML)
			}
			p.index = index
			probes <- p
		}()
	}
	var retained []*plainRetry
	var selected *plainRetry
	defer func() {
		for _, candidate := range retained {
			if candidate != selected {
				candidate.cancel()
				candidate.response.Body.Close()
			}
		}
	}()
	var firstProbeErr error
	var refusedRoute downloadRoute
	var fallback, primary routeProbe
	matches := make([]bool, len(routes))
	for range routes {
		result := <-probes
		if result.full != nil {
			retained = append(retained, result.full)
		}
		if result.err != nil {
			if refusedRoute.client == nil && batchRejected(result.err) {
				refusedRoute = result.route
			}
			if firstProbeErr == nil {
				firstProbeErr = result.err
			}
			continue
		}
		if fallback.route.client == nil || (fallback.full == nil && result.full != nil) {
			fallback = result
		}
		if !result.ranges || result.validator == "" || (previousValidator != "" && previousValidator != result.validator) ||
			(previousSize != nil && *previousSize != *result.size) {
			continue
		}
		if primary.route.client == nil {
			primary = result
		}
		if *primary.size == *result.size && primary.validator == result.validator {
			matches[result.index] = true
		}
	}
	if err := ctx.Err(); err != nil {
		return err
	}
	if fallback.route.client == nil {
		if initialCanSwitch && refusedRoute.client != nil {
			if retry := e.checkPlainRetry(ctx, refusedRoute, j.URL, previousSize, previousValidator, allowHTML); retry != nil {
				return retry
			}
		}
		if errors.Is(firstProbeErr, errDownloadPage) {
			return fmt.Errorf("%w. Open the link in your browser if the site requires sign-in", firstProbeErr)
		}
		var rejected transferHTTPError
		if errors.As(firstProbeErr, &rejected) {
			switch rejected.status {
			case http.StatusUnauthorized, http.StatusForbidden:
				return fmt.Errorf("download access refused: %w. If the link only works in a signed-in browser or expired, download in the browser or get a fresh direct link", firstProbeErr)
			case http.StatusGone:
				return fmt.Errorf("download link is no longer available: %w. Get a fresh direct link", firstProbeErr)
			default:
				return fmt.Errorf("download request failed: %w", firstProbeErr)
			}
		}
		return fmt.Errorf("could not connect to the download server through the selected routes: %w", firstProbeErr)
	}
	compatible := make([]downloadRoute, 0, len(routes))
	for i, route := range routes {
		if matches[i] {
			compatible = append(compatible, route)
		}
	}
	if len(compatible) == 0 {
		primary = fallback
		primary.ranges = false
		compatible = []downloadRoute{primary.route}
	}
	size, ranges, validator := primary.size, primary.ranges, primary.validator
	routes = compatible

	e.mu.Lock()
	_, savedBytes, err := e.partialSizes(j, j.Parts)
	if err != nil {
		e.mu.Unlock()
		return err
	}
	if one && ((previousSize != nil && size != nil && *previousSize != *size) ||
		(previousValidator != "" && validator != "" && previousValidator != validator)) {
		e.mu.Unlock()
		return errors.New("remote file changed; saved data was kept; get a fresh direct link")
	}
	if savedBytes > 0 {
		// Never append a newer representation, or silently delete a partial
		// download if the server stops supporting validated Range requests.
		if j.Total != nil && size != nil && *j.Total != *size ||
			j.Validator != "" && validator != "" && j.Validator != validator {
			e.mu.Unlock()
			return errors.New("remote file changed; downloaded bytes were kept; remove and add the download again only if you choose to start over")
		}
		if ranges && j.Total != nil && size != nil && j.Validator != "" && j.Validator == validator &&
			!continuousRangePlan(j.Parts, *size) {
			e.mu.Unlock()
			return errors.New("saved byte ranges do not cover the remote file exactly; partial data was kept")
		}
		if !ranges || j.Total == nil || size == nil || j.Validator == "" || j.Validator != validator {
			// A plain response to a range probe can mean this server changed its
			// policy. Keep the saved multipart layout until a full retry succeeds.
			canRestart := canSwitch && !ranges && (len(j.Parts) > 1 || recoverOld)
			e.mu.Unlock()
			if canRestart {
				if primary.full != nil {
					selected = primary.full
					if selected.size == nil {
						selected.size = previousSize
					}
					return selected
				}
				if retry := e.checkPlainRetry(ctx, primary.route, j.URL, previousSize, previousValidator, allowHTML); retry != nil {
					return retry
				}
			}
			return errors.New("server cannot safely resume; downloaded bytes were kept; remove and add the download again only if you choose to start over")
		}
	} else {
		// A snapshot can outlive an empty probe, so recompute its layout.
		if canSwitch && primary.full != nil {
			changed := (previousSize != nil && size != nil && *previousSize != *size) || (previousValidator != "" && validator != "" && previousValidator != validator)
			e.mu.Unlock()
			if changed {
				return errors.New("remote file changed; saved data was kept; get a fresh direct link")
			}
			selected = primary.full
			if selected.size == nil {
				selected.size = previousSize
			}
			return selected
		}
		j.Parts = nil
	}
	j.Total = size
	j.Validator = validator
	j.Routes = nil
	workers := settings.Segments
	if one {
		workers = 1
	}
	workers = max(1, min(workers, MaxConnections))
	// The larger ceiling is useful only on sizable files with a proven
	// byte-range response and stable identity. Keep rate-limited transfers
	// and smaller files from opening additional connections.
	automatic := settings.SegmentsAuto && workers > 1 && ranges && size != nil && settings.SpeedLimitKiB == 0
	adaptive := workers > 16 && ranges && size != nil && settings.SpeedLimitKiB == 0
	if workers > 16 {
		if adaptive {
			workers = min(workers, max(16, int(min(*size/adaptiveMinPartSize, MaxConnections))))
		} else {
			workers = 16
		}
	}
	adaptive = adaptive && workers > 16
	if len(j.Parts) == 0 {
		count := plannedRangeParts(size, ranges, workers, adaptive || automatic, len(routes))
		for i := 0; i < count; i++ {
			part := Part{Start: 0, End: -1}
			if size != nil && *size > 0 {
				width, extra := *size/int64(count), *size%int64(count)
				part.Start = width*int64(i) + min(int64(i), extra)
				part.End = width*int64(i+1) + min(int64(i+1), extra) - 1
			}
			j.Parts = append(j.Parts, part)
		}
	}
	parts := append([]Part(nil), j.Parts...)
	e.mu.Unlock()
	if err := e.save(); err != nil {
		return err
	}

	// Existing bytes on disk are authoritative; speed and progress counters are not.
	sizes, downloaded, err := e.partialSizes(j, parts)
	if err != nil {
		return err
	}
	e.mu.Lock()
	j.Downloaded = downloaded
	e.mu.Unlock()
	e.progressEvent()
	parentCtx := ctx
	ctx, cancel := context.WithCancel(ctx)
	defer cancel()
	pending := make([]int, 0, len(parts))
	for i, part := range parts {
		if !ranges || part.End < part.Start || sizes[i] != part.End-part.Start+1 {
			pending = append(pending, i)
		}
	}
	workers = min(workers, len(pending))
	// Distribute initial workers across compatible routes between downloads,
	// including when each file permits fewer connections than available routes.
	if workers > 0 && len(routes) > 1 {
		span := uint64(min(workers, len(routes)))
		offset := int((e.routeCursor.Add(span) - span) % uint64(len(routes)))
		if offset > 0 {
			routes = append(append(make([]downloadRoute, 0, len(routes)), routes[offset:]...), routes[:offset]...)
		}
	}
	jobs := make(chan int, len(pending)-workers)
	for _, i := range pending[workers:] {
		jobs <- i
	}
	close(jobs)
	limiter := newTransferLimiter(ctx, settings.SpeedLimitKiB)
	var pacing *adaptivePacer
	if adaptive && workers > 16 {
		pacing = newAdaptivePacer(workers)
	}
	if automatic && workers > 1 {
		pacing = newAutomaticPacer(workers)
	} else if pacing == nil && workers > 1 {
		pacing = newFixedPacer(workers)
	}
	// Sample Auto faster to probe ordinary-sized transfers in time, without
	// doubling UI events or using recovered bytes as current throughput.
	const progressInterval = 500 * time.Millisecond
	sampleInterval := progressInterval
	adaptiveSampling := pacing != nil && pacing.automatic
	if adaptiveSampling {
		sampleInterval = automaticSampleInterval
	}
	samplerDone, samplerStopped := make(chan struct{}), make(chan struct{})
	go func() {
		defer close(samplerStopped)
		ticker := time.NewTicker(sampleInterval)
		defer ticker.Stop()
		previous, latest := downloaded, time.Now()
		uiPrevious, uiLatest := previous, latest
		for {
			select {
			case <-samplerDone:
				return
			case now := <-ticker.C:
				e.mu.Lock()
				if j.Status != "downloading" {
					e.mu.Unlock()
					return
				}
				current := j.Downloaded
				emit := !adaptiveSampling || now.Sub(uiLatest) >= progressInterval-sampleInterval/2
				if emit {
					j.Speed = int64(float64(max(int64(0), current-uiPrevious)) / now.Sub(uiLatest).Seconds())
					uiPrevious, uiLatest = current, now
				}
				remaining := int64(0)
				if size != nil {
					remaining = *size - current
				}
				e.mu.Unlock()
				if adaptiveSampling {
					rate := float64(max(int64(0), current-previous)) / now.Sub(latest).Seconds()
					previous, latest = current, now
					pacing.observe(now, rate, remaining)
				}
				if emit {
					e.progressEvent()
				}
			}
		}
	}()
	defer func() { close(samplerDone); <-samplerStopped }()
	var transferErr error
	var retryGate rangeRetryGate
	var fail sync.Once
	var wg sync.WaitGroup
	for worker, first := range pending[:workers] {
		wg.Add(1)
		go func() {
			defer wg.Done()
			preferred := worker % len(routes)
			transfer := func(i int) bool {
				if ctx.Err() != nil {
					return false
				}
				var route int
				var err error
				if plain != nil {
					err = e.fetchOnce(ctx, routes[0], j, e.partPath(j, i), parts[i], 0, false, limiter, func() {}, plain)
				} else {
					route, err = e.fetchPart(ctx, j, i, parts[i], sizes[i], ranges, routes, preferred, settings.Retries, limiter, pacing, &retryGate)
				}
				if err != nil {
					fail.Do(func() {
						transferErr = err
						cancel()
					})
					return false
				}
				preferred = route
				return true
			}
			if !transfer(first) {
				return
			}
			for i := range jobs {
				if !transfer(i) {
					return
				}
			}
		}()
	}
	wg.Wait()
	if transferErr != nil {
		// A transient interruption does not establish that the server dropped
		// Range support. Keep the saved work for a bounded retry instead of
		// downloading the entire file over another connection.
		if canSwitch && ranges && (len(parts) > 1 || recoverOld) && batchRejected(transferErr) {
			if retry := e.checkPlainRetry(parentCtx, primary.route, j.URL, size, validator, allowHTML); retry != nil {
				return retry
			}
		}
		if queueDownload && !ranges {
			if _, ok := queueRetryWait(transferErr, 0, time.Now()); ok {
				return errors.Join(errQueueSingleStreamInterrupted, transferErr)
			}
		}
		return transferErr
	}

	if err := ctx.Err(); err != nil {
		return err
	}
	e.mu.Lock()
	status := j.Status
	e.mu.Unlock()
	if status != "downloading" {
		return context.Canceled
	}
	return e.assemble(ctx, j)
}
func (e *Engine) partialSizes(j *Job, parts []Part) ([]int64, int64, error) {
	sizes := make([]int64, len(parts))
	var downloaded int64
	for i, p := range parts {
		info, err := partialStat(j, e.partPath(j, i))
		if err != nil && !os.IsNotExist(err) {
			return nil, 0, err
		}
		if err == nil {
			if !info.Mode().IsRegular() {
				return nil, 0, errors.New("partial data is not a regular file")
			}
			sizes[i] = info.Size()
		}
		if p.End >= p.Start && sizes[i] > p.End-p.Start+1 {
			return nil, 0, errors.New("partial data exceeds its segment boundary")
		}
		downloaded += sizes[i]
	}
	return sizes, downloaded, nil
}

func (e *Engine) partPath(j *Job, i int) string {
	if j.SingleConnection {
		return filepath.Join(transferDir(j), fmt.Sprintf(".ywd-%s-single-%d.part", j.ID, i))
	}
	return originalPartPath(j, i)
}
func (e *Engine) fetchPart(ctx context.Context, j *Job, i int, p Part, existing int64, ranges bool, routes []downloadRoute, preferred, retries int, limiter *transferLimiter, pacing *adaptivePacer, shared ...*rangeRetryGate) (int, error) {
	var gate rangeRetryGate
	coordinator := &gate
	if len(shared) > 0 {
		coordinator = shared[0]
	}
	dest := e.partPath(j, i)
	attempts := max(retries+1, len(routes))
	var tried []bool
	if len(routes) > 1 {
		tried = make([]bool, len(routes))
	}
	for attempt := 0; attempt < attempts; attempt++ {
		if err := ctx.Err(); err != nil {
			return preferred, err
		}
		if !ranges && existing != 0 {
			return preferred, errors.New("server cannot safely resume; downloaded bytes were kept")
		}
		for {
			if err := coordinator.wait(ctx); err != nil {
				return preferred, err
			}
			if err := pacing.acquire(ctx); err != nil {
				return preferred, err
			}
			if coordinator.ready() {
				break
			}
			// A sibling received backoff after we began waiting for a slot.
			pacing.release(true, false)
		}
		route := 0
		if len(tried) > 0 {
			if attempt%len(routes) == 0 {
				clear(tried)
			}
			route = coordinator.chooseRoute((preferred+attempt)%len(routes), tried, time.Now())
			tried[route] = true
		}
		attemptCtx := ctx
		if attempt > 0 {
			attemptCtx = context.WithValue(ctx, transferRetryKey{}, true)
		}
		err := e.fetchOnce(attemptCtx, routes[route], j, dest, p, existing, ranges, limiter, func() {
			if attempt == 0 {
				pacing.accepted()
			}
		}, nil)
		backoff, rateLimited := rangeRetryAfter(err, time.Now())
		// Record the deadline before waking other requests blocked by pacing.
		if rateLimited {
			until := time.Now().Add(min(backoff, maxInTransferBackoff+time.Second))
			coordinator.deferUntil(until)
			pacing.holdGrowth(until.Add(2 * time.Second))
		}
		pacing.release(err == nil, attempt == 0)
		if err == nil {
			return route, nil
		}
		if ctx.Err() != nil {
			return preferred, ctx.Err()
		}
		if len(tried) > 0 {
			coordinator.noteDialFailure(route, err, time.Now())
		}
		// Deterministic mismatches must not trigger identical range requests.
		// The coordinator cancels sibling requests before any full-stream fallback.
		if stopRangeAttempts(err, len(routes)) || (rateLimited && backoff > maxInTransferBackoff) {
			return preferred, err
		}
		info, statErr := partialStat(j, dest)
		if statErr == nil {
			existing = info.Size()
		} else if !os.IsNotExist(statErr) {
			return preferred, errors.Join(err, statErr)
		}
		if !ranges && existing > 0 {
			return preferred, fmt.Errorf("server cannot safely resume; downloaded bytes were kept: %w", err)
		}
		if attempt+1 == attempts {
			return preferred, err
		}
		if attempt+1 >= len(routes) {
			select {
			case <-ctx.Done():
				return preferred, ctx.Err()
			case <-time.After(time.Duration(attempt+1) * 300 * time.Millisecond):
			}
		}
	}
	return preferred, errors.New("exhausted retries")
}
func (e *Engine) fetchOnce(ctx context.Context, route downloadRoute, j *Job, dest string, p Part, existing int64, ranges bool, limiter *transferLimiter, accepted func(), plain *plainRetry) (result error) {
	h := http.Header{}
	start := p.Start + existing
	useRange := ranges && p.End >= 0
	if useRange {
		h.Set("Range", fmt.Sprintf("bytes=%d-%d", start, p.End))
		if j.Validator != "" {
			h.Set("If-Range", j.Validator)
		}
	}
	if useRange && existing == p.End-p.Start+1 {
		return nil
	}
	requestCtx, cancel := context.WithCancel(ctx)
	defer cancel()
	stopBody := func() {
		cancel()
		if plain != nil {
			plain.cancel()
		}
	}
	stall := time.AfterFunc(30*time.Second, stopBody)
	defer stall.Stop()
	var res *http.Response
	if plain != nil {
		res = plain.response
	} else {
		var err error
		res, err = e.clientRequest(requestCtx, route.client, http.MethodGet, j.URL, h)
		if err != nil {
			return err
		}
	}
	defer res.Body.Close()
	expectedStatus := 200
	if useRange {
		expectedStatus = 206
	}
	if res.StatusCode != expectedStatus {
		if useRange && res.StatusCode == http.StatusOK && j.Validator != "" {
			if tag := strongValidator(res.Header); tag != "" && tag != j.Validator {
				return errRepresentationChanged
			}
		}
		return transferHTTPError{status: res.StatusCode, expected: expectedStatus, retryAfter: res.Header.Get("Retry-After")}
	}
	if enc := res.Header.Get("Content-Encoding"); enc != "" && !strings.EqualFold(enc, "identity") {
		return errors.New("unexpected compressed HTTP body")
	}
	if j.Validator != "" && strongValidator(res.Header) != j.Validator {
		return errRepresentationChanged
	}
	if j.Total != nil && res.ContentLength >= 0 && ((!useRange && res.ContentLength != *j.Total) ||
		(useRange && res.ContentLength != p.End-start+1)) {
		if useRange {
			return fmt.Errorf("%w: unexpected HTTP body length", errInvalidRange)
		}
		return errors.New("unexpected HTTP body length")
	}
	if useRange {
		a, b, total, ok := parseContentRange(res.Header.Get("Content-Range"))
		if !ok || a != start || b != p.End || (j.Total != nil && total != *j.Total) {
			return fmt.Errorf("%w: mismatched Content-Range; refusing corrupt file", errInvalidRange)
		}
	}
	if !useRange && res.Header.Get("Content-Range") != "" {
		return errInvalidRange
	}
	if !useRange && !isHTMLFile(j.FileName) && looksLikeWebPage(res.Header) {
		return errDownloadPage
	}
	accepted()
	flag := os.O_CREATE | os.O_WRONLY
	if existing > 0 {
		flag |= os.O_APPEND
	} else {
		flag |= os.O_TRUNC
	}
	file, err := partialOpen(j, dest, flag)
	if err != nil {
		return err
	}
	defer func() {
		// Sync before releasing the file even when a pause/close interrupted
		// the stream, so the recorded byte prefix survives a normal reboot.
		if err := errors.Join(file.Sync(), file.Close()); result == nil && err != nil {
			result = err
		}
	}()
	buffer := make([]byte, 64*1024)
	knownLength := p.End >= p.Start
	remaining := p.End - start + 1
	var committed int64
	var lastByte [1]byte
	heldLastByte := false
	write := func(data []byte) error {
		if len(data) == 0 {
			return nil
		}
		written, err := file.Write(data)
		if written > 0 {
			n := int64(written)
			committed += n
			e.mu.Lock()
			j.Downloaded += n
			e.recordRoute(j, route.label, n)
			e.mu.Unlock()
		}
		if err == nil && written != len(data) {
			return io.ErrShortWrite
		}
		return err
	}
	for {
		stall.Reset(30 * time.Second)
		n, readErr := res.Body.Read(buffer)
		stall.Stop()
		if n > 0 {
			if err := limiter.wait(ctx, n); err != nil {
				return err
			}
			if knownLength {
				if int64(n) > remaining {
					if err := file.Truncate(existing); err != nil {
						return err
					}
					e.mu.Lock()
					j.Downloaded -= committed
					e.recordRoute(j, route.label, -committed)
					e.mu.Unlock()
					return errors.New("HTTP response exceeds its byte boundary")
				}
				remaining -= int64(n)
				// A length-matching prefix alone is not proof of completed
				// HTTP framing. Withhold the final byte until a clean EOF
				// so retries (even after restart) cannot skip this check.
				if remaining == 0 {
					heldLastByte = true
					lastByte[0] = buffer[n-1]
					n--
				}
			}
			if err := write(buffer[:n]); err != nil {
				return err
			}
		}
		if readErr == io.EOF {
			break
		}
		if readErr != nil {
			if requestCtx.Err() != nil && ctx.Err() == nil {
				return errTransferStalled
			}
			return readErr
		}
		if err := ctx.Err(); err != nil {
			return err
		}
	}
	if heldLastByte {
		if err := write(lastByte[:]); err != nil {
			return err
		}
	}
	if knownLength {
		info, err := partialStat(j, dest)
		if err != nil {
			return err
		}
		if info.Size() != p.End-p.Start+1 {
			return fmt.Errorf("incomplete segment: expected %d got %d", p.End-p.Start+1, info.Size())
		}
	}
	return nil
}

// recordRoute is called with e.mu held.
func (e *Engine) recordRoute(j *Job, label string, n int64) {
	for i := range j.Routes {
		if j.Routes[i].Label == label {
			j.Routes[i].Bytes += n
			return
		}
	}
	j.Routes = append(j.Routes, RouteUsage{Label: label, Bytes: n})
}

func (e *Engine) assemble(ctx context.Context, j *Job) error {
	required := j.Total
	if required == nil {
		// At assembly the transfer is finished, even when the server could
		// not announce a size. Measure the parts without opening a new copy.
		_, size, err := e.partialSizes(j, j.Parts)
		if err != nil {
			return err
		}
		required = &size
	}
	if err := checkAssemblySpace(j.Directory, *required, assemblyAvailableBytes); err != nil {
		return err
	}
	out, err := os.CreateTemp(j.Directory, ".ywd-"+j.ID+"-assembling-*.tmp")
	if err != nil {
		return err
	}
	tmp := out.Name()
	defer os.Remove(tmp)
	defer out.Close()
	var total int64
	digest := sha256.New()
	// Digest generation piggybacks on the existing assembly stream; never
	// read the finished file a second time just to calculate its hash.
	writer := io.MultiWriter(out, digest)
	publisherDigest := sha1.New()
	if j.ExpectedPublisherSHA1 != "" {
		writer = io.MultiWriter(out, digest, publisherDigest)
	}
	if j.SHA256 != "" {
		e.mu.Lock()
		if j.Status == "downloading" && ctx.Err() == nil {
			j.VerificationState = verificationVerifying
			j.ActualSHA256 = ""
		}
		e.mu.Unlock()
		e.progressEvent()
	}
	for i := range j.Parts {
		if err := ctx.Err(); err != nil {
			return err
		}
		part, err := partialOpen(j, e.partPath(j, i), os.O_RDONLY)
		if err != nil {
			out.Close()
			os.Remove(tmp)
			return err
		}
		n, err := io.Copy(writer, part)
		part.Close()
		if err != nil {
			out.Close()
			os.Remove(tmp)
			return err
		}
		total += n
	}
	if err := out.Sync(); err != nil {
		out.Close()
		os.Remove(tmp)
		return err
	}
	if err := out.Close(); err != nil {
		os.Remove(tmp)
		return err
	}
	if j.Total != nil && total != *j.Total {
		os.Remove(tmp)
		return errors.New("final size verification failed; partial segments were retained")
	}
	if j.ExpectedPublisherSHA1 != "" && hex.EncodeToString(publisherDigest.Sum(nil)) != j.ExpectedPublisherSHA1 {
		return errors.New("Needs review: publisher content digest changed; file was not published. Add the source again after reviewing the current representation")
	}
	actual := hex.EncodeToString(digest.Sum(nil))
	if j.SHA256 != "" && actual != j.SHA256 {
		e.mu.Lock()
		if ctx.Err() != nil || j.Status != "downloading" {
			e.mu.Unlock()
			return context.Canceled
		}
		j.ActualSHA256 = actual
		j.VerificationState = verificationMismatch
		j.Verified = false
		e.mu.Unlock()
		os.Remove(tmp)
		return errors.New("SHA-256 mismatch; file was not published. Check the expected hash and add the download again")
	}
	e.mu.Lock()
	if ctx.Err() != nil || j.Status != "downloading" {
		e.mu.Unlock()
		return context.Canceled
	}
	target := j.Target
	err = publishFile(tmp, target)
	if errors.Is(err, os.ErrExist) {
		e.mu.Unlock()
		return errors.New("another file now has this name; existing file and downloaded parts were kept")
	}
	if err != nil {
		e.mu.Unlock()
		return err
	}
	j.Target = target
	j.FileName = filepath.Base(target)
	if j.Total == nil {
		j.Total = &total
	}
	j.Downloaded = total
	markVerifiedResult(j, actual)
	j.Status = "completed"
	markCompletedAt(j, time.Now())
	j.Speed = 0
	e.recordTemporaryCleanupLocked(j)
	e.mu.Unlock()
	return nil
}
func (e *Engine) Get(id string) (*Job, error) {
	e.mu.Lock()
	defer e.mu.Unlock()
	j, err := e.findLocked(id)
	if err != nil {
		return nil, err
	}
	cp := *j
	if j.BrowserCapture != nil {
		pin := *j.BrowserCapture
		cp.BrowserCapture = &pin
	}
	normalizeVerification(&cp)
	cp.CleanupPending = e.pendingCleanup[j.ID] != nil
	cp.TransferDiagnostics = j.transferMeter.snapshot()
	cp.Routes = append([]RouteUsage(nil), j.Routes...)
	return &cp, nil
}
func (e *Engine) Close() error {
	e.mu.Lock()
	if e.closed {
		e.mu.Unlock()
		return nil
	}
	e.closed = true
	close(e.done)
	for id, cancel := range e.active {
		cancel()
		if j, err := e.findLocked(id); err == nil && j.Status == "downloading" {
			j.Status = "queued"
			j.Speed = 0
		}
	}
	e.mu.Unlock()
	e.wg.Wait()
	return e.save()
}
