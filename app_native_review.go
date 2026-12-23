package main

import (
	"bufio"
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/url"
	"path"
	"strings"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/browserinbox"
	"github.com/kavianpcx/You-Want-Download/internal/downloader"
	"github.com/kavianpcx/You-Want-Download/internal/media"
)

const nativeReviewArgument = "--ywd-private-browser-review"

// The private pipe also carries decoded preview names, not only raw URLs.
const reviewFrameMax = 2 << 20

type reviewQueue struct {
	ID        string `json:"id"`
	Name      string `json:"name"`
	NextStart string `json:"nextStart,omitempty"`
	NextStop  string `json:"nextStop,omitempty"`
	MayStart  bool   `json:"mayStart,omitempty"`
}
type reviewInput struct {
	DefaultTiming string        `json:"defaultTiming,omitempty"`
	CaptureID     string        `json:"captureId,omitempty"`
	CaptureMode   string        `json:"captureMode,omitempty"`
	CaptureLength int64         `json:"captureLength,omitempty"`
	Design        string        `json:"design,omitempty"`
	Language      string        `json:"language,omitempty"`
	Theme         string        `json:"theme,omitempty"`
	Links         []string      `json:"links"`
	PreviewNames  []string      `json:"previewNames"`
	Directory     string        `json:"directory"`
	Queues        []reviewQueue `json:"queues"`
}
type reviewChoice struct {
	OperationID     string `json:"operationId,omitempty"`
	Priority        string `json:"priority,omitempty"`
	FileName        string `json:"fileName,omitempty"`
	SHA256          string `json:"sha256,omitempty"`
	SpeedLimitKiB   int    `json:"speedLimitKiB,omitempty"`
	DuplicateAction string `json:"duplicateAction,omitempty"`
	Action          string `json:"action"`
	Picked          []int  `json:"picked,omitempty"`
	Directory       string `json:"directory,omitempty"`
	QueueID         string `json:"queueId,omitempty"`
	QueueName       string `json:"queueName,omitempty"`
}
type reviewReply struct {
	Error string `json:"error,omitempty"`
}

// The renderer sends only its saved theme. Browser payloads cannot choose it.
func (a *App) SetCompanionTheme(theme string) {
	theme = (schedulerOpen{Theme: theme}).normalized().Theme
	a.reviewTheme.Store(&theme)
	a.persistStartupTheme(theme)
}

func (a *App) companionTheme() string {
	if theme := a.reviewTheme.Load(); theme != nil {
		return *theme
	}
	return "classic"
}

func reviewScanner(r io.Reader) *bufio.Scanner {
	s := bufio.NewScanner(r)
	s.Buffer(make([]byte, 4096), reviewFrameMax)
	return s
}
func readReview(s *bufio.Scanner, value any) error {
	if !s.Scan() {
		if err := s.Err(); err != nil {
			return err
		}
		return io.EOF
	}
	d := json.NewDecoder(bytes.NewReader(s.Bytes()))
	d.DisallowUnknownFields()
	if err := d.Decode(value); err != nil {
		return err
	}
	if d.Decode(new(any)) != io.EOF {
		return errors.New("invalid review packet")
	}
	return nil
}
func writeReview(w io.Writer, value any) error {
	var b bytes.Buffer
	encoder := json.NewEncoder(&b)
	encoder.SetEscapeHTML(false) // This is private JSON over a pipe, never HTML.
	if err := encoder.Encode(value); err != nil {
		return err
	}
	if b.Len() >= reviewFrameMax {
		return errors.New("review packet too large")
	}
	_, err := w.Write(b.Bytes())
	return err
}

// A manual browser discovery batch containing known media routes to the main
// desktop review where the existing resolver and mixed transaction live. Actual
// browser-owned captured files keep their separate acknowledged handoff.
func browserLinksNeedMediaReview(links []string) bool {
	for _, raw := range links {
		info := media.Classify(raw)
		switch info.Kind {
		case media.KindVideo, media.KindAudio, media.KindPlaylist, media.KindAlbum, media.KindCollection, media.KindLive, media.KindRestricted:
			return true
		case media.KindWeb:
			if info.Source == "wikimedia" {
				return true
			}
		}
	}
	return false
}

func prepareNativeReview(links []string, state downloader.Snapshot) (reviewInput, error) {
	safe, err := browserinbox.Validate(links)
	if err != nil {
		return reviewInput{}, err
	}
	model := reviewInput{DefaultTiming: state.Settings.DefaultDownloadTiming, Links: safe, Directory: state.Settings.DownloadDirectory, Queues: []reviewQueue{}, PreviewNames: make([]string, 0, len(safe))}
	for _, urlValue := range safe {
		u, _ := url.Parse(urlValue)
		name := path.Base(u.Path)
		if name == "." || name == "/" {
			name = u.Hostname()
		}
		model.PreviewNames = append(model.PreviewNames, strings.Map(func(r rune) rune {
			if r == 0x061c || r == 0x200e || r == 0x200f || r >= 0x202a && r <= 0x202e || r >= 0x2066 && r <= 0x2069 {
				return -1
			}
			return r
		}, name))
	}
	if len(safe) == 1 && state.Settings.SeparatePrograms && state.Settings.ProgramsDirectory != "" {
		parsed, _ := url.Parse(safe[0])
		switch strings.ToLower(path.Ext(parsed.Path)) {
		case ".exe", ".msi", ".msix", ".appx", ".deb", ".rpm", ".dmg", ".pkg", ".appimage", ".apk":
			model.Directory = state.Settings.ProgramsDirectory
		}
	}
	now := time.Now()
	due := func(raw string) bool {
		at, err := time.Parse(time.RFC3339Nano, raw)
		return err == nil && !now.Before(at)
	}
	for _, q := range state.Queues {
		if len(model.Queues) >= 200 {
			break
		}
		entry := reviewQueue{ID: q.ID, Name: q.Name, NextStart: q.ScheduledAt, NextStop: q.StopAt}
		if w := q.WeeklySchedule; w != nil {
			if w.LocalTime == "" {
				if entry.NextStop == "" {
					entry.NextStop = w.NextAt
				}
			} else if entry.NextStart == "" {
				entry.NextStart = w.NextAt
			}
		}
		if q.ScheduledAt == "" && !due(q.StopAt) && !(q.WeeklySchedule != nil && q.WeeklySchedule.LocalTime == "" && due(q.WeeklySchedule.NextAt)) {
			for _, job := range state.Items {
				if job.QueueID == q.ID && !job.QueueHeld && (job.Status == "downloading" || job.Status == "queued") {
					entry.MayStart = true
					break
				}
			}
		}
		model.Queues = append(model.Queues, entry)
	}
	return model, nil
}
func reviewSelected(input reviewInput, choice reviewChoice) ([]string, error) {
	if choice.Priority != "" && choice.Priority != "normal" && choice.Priority != "high" && choice.Priority != "low" {
		return nil, errors.New("invalid download priority")
	}
	if choice.Action != "start" && choice.Action != "queue" && choice.Action != "list" {
		return nil, errors.New("invalid review action")
	}
	if len(choice.Picked) == 0 || len(choice.Picked) > len(input.Links) {
		return nil, errors.New("select at least one download")
	}
	if len(choice.Directory) > 4096 || strings.ContainsAny(choice.Directory, "\x00\r\n") {
		return nil, errors.New("invalid download folder")
	}
	if choice.Action != "queue" && (choice.QueueID != "" || choice.QueueName != "") {
		return nil, errors.New("unexpected queue")
	}
	if choice.Action == "queue" {
		found := false
		for _, q := range input.Queues {
			if q.ID == choice.QueueID && choice.QueueID != "" {
				found = true
				break
			}
		}
		if !found || choice.QueueName != "" {
			return nil, errors.New("choose one of the displayed queues; create queues in Queues")
		}
	}
	selected := make([]string, 0, len(choice.Picked))
	seen := make(map[int]bool)
	for _, idx := range choice.Picked {
		if idx < 0 || idx >= len(input.Links) || seen[idx] {
			return nil, fmt.Errorf("invalid download selection")
		}
		seen[idx] = true
		selected = append(selected, input.Links[idx])
	}
	return selected, nil
}
func (a *App) applyNativeReview(input reviewInput, choice reviewChoice) error {
	links, err := reviewSelected(input, choice)
	if err != nil {
		return err
	}
	if input.CaptureID != "" {
		if len(links) != 1 {
			return errors.New("captured download must have exactly one selected source")
		}
		result, err := a.ConfirmBrowserCapture(input.CaptureID, BrowserCaptureOptions{Hold: choice.Action == "list", Directory: choice.Directory, FileName: choice.FileName, SHA256: choice.SHA256, QueueID: choice.QueueID, Priority: choice.Priority, SpeedLimitKiB: choice.SpeedLimitKiB, DuplicateAction: choice.DuplicateAction})
		if err != nil {
			return err
		}
		if result.State != "desktop" {
			return errors.New("browser download was not accepted")
		}
		return nil
	}
	a.updateMu.Lock()
	defer a.updateMu.Unlock()
	if a.updateReady || a.updateInProgress || a.forceQuit.Load() {
		return errors.New("The download manager is restarting. Try again after it opens.")
	}
	if choice.Action == "queue" {
		_, err = a.AddReviewedDownloads(downloader.ReviewedDownloadsRequest{URLs: links, Directory: choice.Directory, QueueID: choice.QueueID, OperationID: choice.OperationID, DuplicateAction: choice.DuplicateAction})
	} else {
		_, err = a.AddReviewedDownloads(downloader.ReviewedDownloadsRequest{Hold: choice.Action == "list", OperationID: choice.OperationID, URLs: links, Directory: choice.Directory, DuplicateAction: choice.DuplicateAction})
	}
	return err
}

// SetCompanionLanguage mirrors the user’s active interface language to future
// native browser-review windows; the main window retains preference ownership.
func (a *App) SetCompanionLanguage(language string) {
	switch language {
	case "en", "fa", "es", "tr", "ar", "fr", "de", "ja", "ko", "zh-Hans":
		a.reviewLanguage.Store(&language)
	default:
		a.reviewLanguage.Store(nil)
	}
}

func (a *App) companionLanguage() string {
	if language := a.reviewLanguage.Load(); language != nil {
		return *language
	}
	return "en"
}
