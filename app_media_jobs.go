package main

import (
	"context"
	"errors"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strconv"
	"strings"
	"sync"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/downloader"
	"github.com/kavianpcx/You-Want-Download/internal/media"
	"github.com/kavianpcx/You-Want-Download/internal/mediajobs"
	wailsruntime "github.com/wailsapp/wails/v2/pkg/runtime"
)

type mediaJobState struct {
	mu              sync.Mutex
	manager         *mediajobs.Manager
	ffmpeg, ffprobe media.TrustedProcessingTool
	stopped         bool
}
type MediaJob = mediajobs.Job
type MediaProcessOptions struct {
	EmbedArtwork     bool   `json:"embedArtwork,omitempty"`
	IncludeMetadata  *bool  `json:"includeMetadata,omitempty"`
	FormatID         string `json:"formatId"`
	AudioFormatID    string `json:"audioFormatId,omitempty"`
	Mode             string `json:"mode"`
	OutputFormat     string `json:"outputFormat"`
	Directory        string `json:"directory"`
	NamingTemplate   string `json:"namingTemplate"`
	Priority         string `json:"priority"`
	AudioBitrateKbps int    `json:"audioBitrateKbps,omitempty"`
}
type mediaTransferAdapter struct{ app *App }

func (a mediaTransferAdapter) AddMedia(r mediajobs.TransferRequest) (string, error) {
	return a.app.Add(downloader.AddRequest{URL: r.URL, Directory: r.Directory, FileName: r.Name, PublicMedia: true, MediaIdentity: r.Identity, Priority: r.Priority, ExpectedMediaBytes: r.ExpectedBytes})
}
func transferFor(j *downloader.Job) mediajobs.Transfer {
	return mediajobs.Transfer{ID: j.ID, Target: j.Target, Directory: j.Directory, Identity: j.MediaIdentity, State: j.Status, PublicMedia: j.PublicMedia, ExpectedBytes: j.ExpectedMediaBytes, DownloadedBytes: j.Downloaded}
}
func (a mediaTransferAdapter) GetMedia(id string) (mediajobs.Transfer, error) {
	j, e := a.app.engine.Get(id)
	if e != nil {
		return mediajobs.Transfer{}, e
	}
	return transferFor(j), nil
}
func (a mediaTransferAdapter) FindMedia(identity, dir string) (mediajobs.Transfer, error) {
	var found *downloader.Job
	for _, j := range a.app.engine.Snapshot().Items {
		if j.PublicMedia && j.MediaIdentity == identity && (filepath.Clean(j.Directory) == filepath.Clean(dir) || runtime.GOOS == "windows" && strings.EqualFold(filepath.Clean(j.Directory), filepath.Clean(dir))) {
			if found != nil {
				return mediajobs.Transfer{}, errors.New("ambiguous protected child transfer")
			}
			found = j
		}
	}
	if found == nil {
		return mediajobs.Transfer{}, errors.New("protected child transfer not found")
	}
	return transferFor(found), nil
}
func (a mediaTransferAdapter) PauseMedia(id string) error  { return a.app.Pause(id) }
func (a mediaTransferAdapter) ResumeMedia(id string) error { return a.app.Resume(id) }
func (a *App) mediaJobsRoot() (string, error) {
	if a.startupConfig == "" {
		return "", errors.New("application storage unavailable")
	}
	return filepath.Join(a.startupConfig, "YouWantDownload", "media-jobs"), nil
}
func (a *App) getMediaJobs(create bool) (*mediajobs.Manager, error) {
	if e := a.waitForEngine(); e != nil {
		return nil, e
	}
	root, e := a.mediaJobsRoot()
	if e != nil {
		return nil, e
	}
	a.mediaJobs.mu.Lock()
	defer a.mediaJobs.mu.Unlock()
	if a.mediaJobs.stopped {
		return nil, errors.New("media jobs are closing")
	}
	if a.mediaJobs.manager != nil {
		return a.mediaJobs.manager, nil
	}
	if !create {
		if _, e = os.Lstat(filepath.Join(root, "jobs.json")); os.IsNotExist(e) {
			return nil, nil
		} else if e != nil {
			return nil, e
		}
	}
	mgr, e := mediajobs.Open(root, mediaTransferAdapter{app: a})
	if e != nil {
		return nil, e
	}
	a.mediaJobs.manager = mgr
	return mgr, nil
}

// Start recovery only when prior media work exists; no idle background poll
// or extra persistent files for ordinary download-manager users.
func (a *App) startMediaJobs() {
	if root, e := a.mediaJobsRoot(); e == nil {
		if tools, e := mediajobs.LoadToolSelection(root); e == nil {
			a.mediaJobs.mu.Lock()
			a.mediaJobs.ffmpeg = tools.FFmpeg
			a.mediaJobs.ffprobe = tools.FFprobe
			a.mediaJobs.mu.Unlock()
		}
	}
	_, _ = a.getMediaJobs(false)
}
func (a *App) stopMediaJobs() {
	a.mediaJobs.mu.Lock()
	a.mediaJobs.stopped = true
	mgr := a.mediaJobs.manager
	a.mediaJobs.manager = nil
	a.mediaJobs.mu.Unlock()
	if mgr != nil {
		mgr.Close()
	}
}
func (a *App) ChooseMediaProcessingTool(kind string) (media.DependencyInfo, error) {
	if a.ctx == nil {
		return media.DependencyInfo{}, errors.New("native file chooser unavailable")
	}
	if kind != "ffmpeg" && kind != "ffprobe" {
		return media.DependencyInfo{}, errors.New("choose FFmpeg or ffprobe")
	}
	path, e := wailsruntime.OpenFileDialog(a.ctx, wailsruntime.OpenDialogOptions{Title: "Choose trusted installed " + kind + " executable"})
	if e != nil || path == "" {
		return media.DependencyInfo{}, e
	}
	tool, e := media.TrustProcessingTool(context.Background(), kind, path)
	if e != nil {
		return media.DependencyInfo{}, e
	}
	root, e := a.mediaJobsRoot()
	if e != nil {
		return media.DependencyInfo{}, e
	}
	a.mediaJobs.mu.Lock()
	defer a.mediaJobs.mu.Unlock()
	selection, e := mediajobs.SaveToolSelection(root, tool)
	if e != nil {
		return media.DependencyInfo{}, e
	}
	a.mediaJobs.ffmpeg = selection.FFmpeg
	a.mediaJobs.ffprobe = selection.FFprobe
	return processingToolInfo(tool), nil
}
func processingToolInfo(t media.TrustedProcessingTool) media.DependencyInfo {
	for _, d := range media.DependencyCatalog() {
		if d.Kind == t.Kind {
			d.Path = t.Path
			d.Version = t.Version
			d.SHA256 = t.SHA256
			d.Status = "version-checked"
			d.Message = "Explicitly selected local executable, version and local SHA-256 verified. Publisher signature not asserted."
			return d
		}
	}
	return media.DependencyInfo{}
}
func (a *App) MediaProcessingTools() []media.DependencyInfo {
	a.mediaJobs.mu.Lock()
	defer a.mediaJobs.mu.Unlock()
	out := []media.DependencyInfo{}
	for _, d := range media.DependencyCatalog() {
		switch d.Kind {
		case "ffmpeg":
			if a.mediaJobs.ffmpeg.Path != "" {
				d = processingToolInfo(a.mediaJobs.ffmpeg)
			}
			out = append(out, d)
		case "ffprobe":
			if a.mediaJobs.ffprobe.Path != "" {
				d = processingToolInfo(a.mediaJobs.ffprobe)
			}
			out = append(out, d)
		}
	}
	return out
}
func (a *App) MediaProcessingChoices(token, formatID string) ([]media.ProcessingChoice, error) {
	a.media.mu.Lock()
	if token == "" || a.media.token != token || time.Now().After(a.media.deadline) {
		a.media.mu.Unlock()
		return nil, errors.New("inspect the media link again")
	}
	r := a.media.result
	a.media.mu.Unlock()
	a.mediaJobs.mu.Lock()
	ffmpeg, ffprobe := a.mediaJobs.ffmpeg, a.mediaJobs.ffprobe
	a.mediaJobs.mu.Unlock()
	if ffmpeg.Path == "" || ffprobe.Path == "" {
		return []media.ProcessingChoice{}, nil
	}
	return r.ProcessingChoices(formatID, ffmpeg), nil
}
func (a *App) PreviewMediaProcessingFilename(token string, options MediaProcessOptions) (string, error) {
	a.media.mu.Lock()
	defer a.media.mu.Unlock()
	if token == "" || a.media.token != token || time.Now().After(a.media.deadline) {
		return "", errors.New("inspect the media link again")
	}
	return a.media.result.ProcessingFilename(options.FormatID, options.AudioFormatID, options.Mode, options.OutputFormat, options.NamingTemplate)
}
func (a *App) StartMediaProcessing(token string, options MediaProcessOptions) (MediaJob, error) {
	if e := a.mediaNetworkAllowed(); e != nil {
		return MediaJob{}, e
	}
	a.media.mu.Lock()
	if token == "" || a.media.token != token || time.Now().After(a.media.deadline) || a.media.submitting || a.media.installing {
		a.media.mu.Unlock()
		return MediaJob{}, errors.New("media selection expired or already submitted; inspect the link again")
	}
	r := a.media.result
	p, q, name, e := r.ProcessingPlan(options.FormatID, options.AudioFormatID, options.Mode, options.OutputFormat, options.NamingTemplate)
	if e != nil {
		a.media.mu.Unlock()
		return MediaJob{}, e
	}
	a.media.submitting = true
	a.media.mu.Unlock()
	success := false
	defer func() {
		a.media.mu.Lock()
		a.media.submitting = false
		if success {
			a.media.token = ""
			a.media.result = media.Result{}
		}
		a.media.mu.Unlock()
	}()
	a.mediaJobs.mu.Lock()
	ffmpeg, ffprobe := a.mediaJobs.ffmpeg, a.mediaJobs.ffprobe
	a.mediaJobs.mu.Unlock()
	if ffmpeg.Path == "" || ffprobe.Path == "" {
		return MediaJob{}, errors.New("choose trusted local FFmpeg and ffprobe executables before media processing")
	}
	dir := options.Directory
	if dir == "" {
		dir = a.engine.Snapshot().Settings.DownloadDirectory
	}
	if !filepath.IsAbs(dir) {
		return MediaJob{}, errors.New("choose an absolute media output folder")
	}
	mgr, e := a.getMediaJobs(true)
	if e != nil {
		return MediaJob{}, e
	}
	meta := map[string]string{}
	if options.IncludeMetadata == nil || *options.IncludeMetadata {
		meta = map[string]string{"title": r.Title, "artist": r.Creator, "album": r.Album, "date": r.Date}
		if r.TrackNumber > 0 {
			meta["track"] = strconv.Itoa(r.TrackNumber)
		}
	}
	artwork := ""
	if options.EmbedArtwork {
		if !media.SupportsArtwork(options.Mode, options.OutputFormat) || r.Thumbnail == "" {
			return MediaJob{}, errors.New("no available artwork for the selected output")
		}
		// Only the existing trusted bounded resolver thumbnail, never a
		// new fetch or renderer-provided artwork path.
		artwork = r.Thumbnail
	}
	job, e := mgr.Start(mediajobs.StartRequest{ArtworkDataURL: artwork, Title: r.Title, Primary: p, Audio: q, Mode: options.Mode, OutputFormat: options.OutputFormat, Destination: filepath.Join(dir, name), Priority: options.Priority, FFmpeg: ffmpeg, FFprobe: ffprobe, Metadata: meta, AudioBitrateKbps: options.AudioBitrateKbps})
	if e == nil {
		success = true
	}
	return job, e
}
func (a *App) ListMediaJobs() ([]MediaJob, error) {
	mgr, e := a.getMediaJobs(false)
	if e != nil {
		return nil, e
	}
	if mgr == nil {
		return []MediaJob{}, nil
	}
	return mgr.List(), nil
}

// A parent owns its durable source IDs even when a source becomes unavailable.
// Never remove a retained source record through the ordinary history actions.
func (a *App) protectedMediaSourceIDs() (map[string]bool, error) {
	jobs, err := a.ListMediaJobs()
	if err != nil {
		return nil, err
	}
	owned := make(map[string]bool)
	for _, j := range jobs {
		for _, c := range j.Children {
			if c.ID != "" {
				owned[c.ID] = true
			}
		}
	}
	return owned, nil
}
func (a *App) CancelMediaJob(id string) error {
	mgr, e := a.getMediaJobs(false)
	if e != nil {
		return e
	}
	if mgr == nil {
		return errors.New("media job not found")
	}
	return mgr.Cancel(id)
}
func (a *App) RetryMediaJob(id string) error {
	mgr, e := a.getMediaJobs(false)
	if e != nil {
		return e
	}
	if mgr == nil {
		return errors.New("media job not found")
	}
	return mgr.Retry(id)
}
func (a *App) OpenMediaJobOutput(id string) error {
	mgr, e := a.getMediaJobs(false)
	if e != nil {
		return e
	}
	if mgr == nil {
		return errors.New("media job not found")
	}
	path, e := mgr.Output(id)
	if e != nil {
		return e
	}
	return openPlatformCompletedFile(path)
}
func (a *App) OpenMediaJobSources(id string) error {
	mgr, e := a.getMediaJobs(false)
	if e != nil {
		return e
	}
	if mgr == nil {
		return errors.New("media job not found")
	}
	path, e := mgr.SourceDirectory(id)
	if e != nil {
		return e
	}
	if runtime.GOOS == "windows" {
		return exec.Command("explorer.exe", path).Start()
	}
	if runtime.GOOS == "darwin" {
		return exec.Command("open", path).Start()
	}
	return exec.Command("xdg-open", path).Start()
}
