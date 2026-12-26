package main

import (
	"context"
	"errors"
	"github.com/kavianpcx/You-Want-Download/internal/downloader"
	"github.com/kavianpcx/You-Want-Download/internal/updater"
	wailsruntime "github.com/wailsapp/wails/v2/pkg/runtime"
	"io"
	"net/url"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"sync"
	"sync/atomic"
	"time"
)

var Version = "0.6.4"

const ReleasesURL = "https://github.com/kavianpcx/You-Want-Download/releases"

type App struct {
	ctx               context.Context
	engine            *downloader.Engine
	startupReady      chan struct{}
	startupConfig     string
	startupErr        error
	history           bootstrapHistory
	startupThemeMu    sync.Mutex
	startupThemePath  string
	startupThemeSaved string
	updateCheck       updater.CheckGate
	updateMu          sync.Mutex
	updateReady       bool
	updateInProgress  bool
	updateOffered     string
	trayAvailable     atomic.Bool
	signInEnabled     atomic.Bool
	forceQuit         atomic.Bool
	stopTray          func()
	trayUpdateNotice  func()
	trayFailureNotice func(string, string) bool
	windowInTray      atomic.Bool
	reviewTheme       atomic.Pointer[string]
	reviewLanguage    atomic.Pointer[string]
	failureNotices    downloadFailureNotices
	noticeLanguage    atomic.Pointer[string]
	interfaceDesign   interfaceDesignState
	media             mediaDraft
	mini              miniModeState
	presetMu          sync.Mutex
	captureRecovered  atomic.Bool
	mediaJobs         mediaJobState
	mediaBatch        mediaBatchState
}
type AppState struct {
	downloader.Snapshot
	Version                      string `json:"version"`
	Portable                     bool   `json:"portable"`
	InstalledUpdateNotifications bool   `json:"installedUpdateNotifications"`
}
type UpdateInfo = updater.Info

func NewApp() *App { return &App{} }
func (a *App) prepareStartup() {
	config, err := os.UserConfigDir()
	if err != nil {
		config, _ = os.UserHomeDir()
	}
	a.startupReady = make(chan struct{})
	a.startupConfig = config
	home, _ := os.UserHomeDir()
	a.engine = downloader.New(filepath.Join(config, "YouWantDownload", "downloads.json"), filepath.Join(home, "Downloads"))
}

func (a *App) Startup(ctx context.Context) {
	a.ctx = ctx
	if a.startupReady == nil {
		a.prepareStartup()
	}
	if a.interfaceDesign.launchedV2 {
		a.beginBootstrapHistory()
	}
	config := a.startupConfig
	root := filepath.Join(config, "YouWantDownload")
	statePath := filepath.Join(root, "downloads.json")
	// Best-effort, one-way history migration from the previous Electron edition.
	if _, err := os.Stat(statePath); os.IsNotExist(err) {
		for _, name := range []string{"you-want-download", "You Want Download"} {
			old := filepath.Join(config, name, "downloads.json")
			if file, err := os.Open(old); err == nil {
				_ = os.MkdirAll(root, 0700)
				if dest, err := os.OpenFile(statePath, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600); err == nil {
					_, _ = io.Copy(dest, file)
					_ = dest.Close()
				}
				_ = file.Close()
				break
			}
		}
	}
	a.engine.SetOnFinalFailure(a.scheduleDownloadFailure)
	a.engine.SetOnChange(a.publishDownloads)
	a.startupErr = a.engine.Init()
	close(a.startupReady)
	if a.startupErr == nil {
		if a.recoverBrowserCaptures() == nil {
			a.captureRecovered.Store(true)
		}
		a.startMediaJobs()
	}
	// History failures are reported through State/OpenHistory. Do not block
	// the native window or replace the history file on failed initialization.
}
func (a *App) WindowMinimise() {
	wailsruntime.WindowMinimise(a.ctx)
}
func (a *App) WindowToggleMaximise() {
	wailsruntime.WindowToggleMaximise(a.ctx)
}
func (a *App) WindowIsMaximised() bool {
	return wailsruntime.WindowIsMaximised(a.ctx)
}
func (a *App) WindowClose() {
	if !a.hideForWindowClose(a.ctx) {
		a.quitApp()
	}
}

func (a *App) quitApp() {
	a.forceQuit.Store(true)
	wailsruntime.Quit(a.ctx)
}

// Close-to-tray is enabled only with the explicit Windows sign-in opt-in
// and only after the actual system icon was registered successfully.
func (a *App) hideForWindowClose(ctx context.Context) bool {
	a.updateMu.Lock()
	updateReady := a.updateReady
	a.updateMu.Unlock()
	if !shouldHideForWindowClose(a.trayAvailable.Load(), a.signInEnabled.Load(), a.forceQuit.Load(), updateReady) {
		return false
	}
	a.windowInTray.Store(true)
	wailsruntime.WindowHide(ctx)
	return true
}
func shouldHideForWindowClose(tray, enabled, exiting, updating bool) bool {
	return tray && enabled && !exiting && !updating
}
func (a *App) Shutdown(_ context.Context) {
	a.CancelMediaResolution()
	a.CancelMediaComponentInstall()
	a.cancelMediaBatchOnShutdown()
	a.stopMediaJobs()
	a.stopBootstrapHistory()
	a.failureNotices.stop()
	if a.stopTray != nil {
		a.stopTray()
	}
	if a.waitForEngine() == nil {
		_ = a.engine.Close()
	}
}

func (a *App) waitForEngine() error {
	if a.startupReady != nil {
		<-a.startupReady
		if a.startupErr != nil {
			return a.startupErr
		}
	}
	if a.engine == nil {
		return errors.New("engine not ready")
	}
	return nil
}

func (a *App) State() (AppState, error) {
	if err := a.waitForEngine(); err != nil {
		return AppState{}, err
	}
	return appStateForSnapshot(a.engine.Snapshot()), nil
}

func appStateForSnapshot(s downloader.Snapshot) AppState {
	return AppState{Snapshot: s, Version: Version, Portable: true, InstalledUpdateNotifications: updater.InstalledUpdateNotifications()}
}
func (a *App) Add(arg downloader.AddRequest) (string, error) {
	if err := a.waitForEngine(); err != nil {
		return "", err
	}
	a.updateMu.Lock()
	defer a.updateMu.Unlock()
	if a.updateReady {
		return "", errors.New("the app is restarting to install an update")
	}
	return a.engine.Add(arg)
}
func (a *App) Pause(id string) error {
	if err := a.waitForEngine(); err != nil {
		return err
	}
	return a.engine.Pause(id)
}
func (a *App) Resume(id string) error {
	if err := a.waitForEngine(); err != nil {
		return err
	}
	a.updateMu.Lock()
	defer a.updateMu.Unlock()
	if a.updateReady {
		return errors.New("the app is restarting to install an update")
	}
	return a.engine.Resume(id)
}
func (a *App) ResumePlain(id string) error {
	if err := a.waitForEngine(); err != nil {
		return err
	}
	a.updateMu.Lock()
	defer a.updateMu.Unlock()
	if a.updateReady {
		return errors.New("the app is restarting to install an update")
	}
	return a.engine.ResumePlain(id)
}

func (a *App) OpenDownloadInBrowser(id string) error {
	if err := a.waitForEngine(); err != nil {
		return err
	}
	job, err := a.engine.Get(id)
	if err != nil {
		return err
	}
	u, err := url.Parse(job.URL)
	if err != nil || u.Hostname() == "" || u.User != nil || (u.Scheme != "http" && u.Scheme != "https") {
		return errors.New("only ordinary HTTP(S) download links can be opened in the browser")
	}
	wailsruntime.BrowserOpenURL(a.ctx, job.URL)
	return nil
}
func (a *App) Remove(id string) error {
	if err := a.waitForEngine(); err != nil {
		return err
	}
	job, err := a.engine.Get(id)
	if err != nil {
		return err
	}
	if job.PublicMedia {
		owned, err := a.protectedMediaSourceIDs()
		if err != nil {
			return err
		}
		if owned[id] {
			return errors.New("this source transfer belongs to a media processing job; use its parent job instead")
		}
	}
	return a.engine.Remove(id)
}
func (a *App) UpdateSettings(s downloader.Settings) error {
	if err := a.waitForEngine(); err != nil {
		return err
	}
	return a.engine.UpdateSettings(s)
}
func (a *App) ChooseDirectory() (string, error) {
	return wailsruntime.OpenDirectoryDialog(a.ctx, wailsruntime.OpenDialogOptions{Title: "Choose download folder"})
}
func (a *App) Clipboard() (string, error)                  { return wailsruntime.ClipboardGetText(a.ctx) }
func (a *App) NetworkInterfaces() []downloader.NetworkLink { return downloader.AvailableLinks() }
func (a *App) OpenDownloadDirectory() error {
	if err := a.waitForEngine(); err != nil {
		return err
	}
	dir := a.engine.Snapshot().Settings.DownloadDirectory
	if dir == "" {
		return errors.New("set a download folder in Settings")
	}
	if runtime.GOOS == "windows" {
		return exec.Command("explorer.exe", dir).Start()
	}
	if runtime.GOOS == "darwin" {
		return exec.Command("open", dir).Start()
	}
	return exec.Command("xdg-open", dir).Start()
}
func (a *App) PauseAll() error {
	if err := a.waitForEngine(); err != nil {
		return err
	}
	items := a.engine.Snapshot().Items
	var owned map[string]bool
	// Resolve parent ownership only when an eligible public-media source is
	// present. Ordinary transfers do not depend on the optional media store.
	for _, j := range items {
		if j.PublicMedia && !j.QueueHeld && (j.Status == "downloading" || j.Status == "queued") {
			var err error
			owned, err = a.protectedMediaSourceIDs()
			if err != nil {
				return err
			}
			break
		}
	}
	for _, j := range items {
		if owned[j.ID] {
			continue
		}
		if !j.QueueHeld && (j.Status == "downloading" || j.Status == "queued") {
			if err := a.engine.Pause(j.ID); err != nil {
				return err
			}
		}
	}
	return nil
}
func (a *App) ResumeAll() error {
	if err := a.waitForEngine(); err != nil {
		return err
	}
	items := a.engine.Snapshot().Items
	var owned map[string]bool
	// Resolve parent ownership only when an eligible public-media source is
	// present. Ordinary transfers do not depend on the optional media store.
	for _, j := range items {
		if j.PublicMedia && !j.QueueHeld && j.Status == "paused" {
			var err error
			owned, err = a.protectedMediaSourceIDs()
			if err != nil {
				return err
			}
			break
		}
	}
	// Do not hold the update lock while reading the media manager. Its retry
	// operation can hold the manager lock and call App.Resume.
	a.updateMu.Lock()
	defer a.updateMu.Unlock()
	if a.updateReady {
		return errors.New("the app is restarting to install an update")
	}
	for _, j := range items {
		if owned[j.ID] {
			continue
		}
		// A persisted queue-held item is never part of a global resume,
		// even if a legacy record also carries the paused status.
		if !j.QueueHeld && j.Status == "paused" {
			if err := a.engine.Resume(j.ID); err != nil {
				return err
			}
		}
	}
	return nil
}
func (a *App) ClearCompleted() error {
	if err := a.waitForEngine(); err != nil {
		return err
	}
	items := a.engine.Snapshot().Items
	var owned map[string]bool
	for _, j := range items {
		if j.Status == "completed" && j.PublicMedia {
			var err error
			owned, err = a.protectedMediaSourceIDs()
			if err != nil {
				return err
			}
			break
		}
	}
	for _, j := range items {
		if j.Status == "completed" && !owned[j.ID] {
			if err := a.engine.Remove(j.ID); err != nil {
				return err
			}
		}
	}
	return nil
}

func (a *App) ShowFile(id string) error {
	if err := a.waitForEngine(); err != nil {
		return err
	}
	j, err := a.engine.Get(id)
	if err != nil {
		return err
	}
	if j.Status != "completed" {
		return errors.New("file is not completed")
	}
	switch runtime.GOOS {
	case "windows":
		return exec.Command("explorer.exe", "/select,", j.Target).Start()
	case "darwin":
		return exec.Command("open", "-R", j.Target).Start()
	default:
		return exec.Command("xdg-open", filepath.Dir(j.Target)).Start()
	}
}
func (a *App) OpenReleases() { wailsruntime.BrowserOpenURL(a.ctx, ReleasesURL) }
func (a *App) OpenRepository() {
	wailsruntime.BrowserOpenURL(a.ctx, "https://github.com/kavianpcx/You-Want-Download")
}
func (a *App) CheckUpdate() UpdateInfo {
	return a.updateCheck.Do(func() UpdateInfo {
		result := updater.Check(context.Background(), Version)
		a.updateMu.Lock()
		defer a.updateMu.Unlock()
		a.updateOffered = ""
		if result.CanInstall {
			a.updateOffered = result.Version
		}
		return result
	})
}

// NotifyBackgroundUpdate mirrors the already prepared in-app prompt while the
// window is in the tray or minimized. It never restores focus or installs.
func (a *App) NotifyBackgroundUpdate() {
	if !a.trayAvailable.Load() || a.ctx == nil || a.forceQuit.Load() {
		return
	}
	if a.windowInTray.Load() || wailsruntime.WindowIsMinimised(a.ctx) {
		a.trayUpdateNotice()
	}
}

func (a *App) hasActiveDownloads() bool {
	return a.engine != nil && a.engine.HasRunnableDownloads()
}

var errUpdateActiveDownloads = errors.New("Pause or finish active downloads before installing the update.")

func (a *App) InstallUpdate() UpdateInfo {
	result := UpdateInfo{URL: ReleasesURL, Status: "error"}
	if err := a.waitForEngine(); err != nil {
		result.Message = err.Error()
		return result
	}
	a.updateMu.Lock()
	if a.updateInProgress {
		a.updateMu.Unlock()
		result.Status = "working"
		result.Message = "An update is already being prepared."
		return result
	}
	if a.updateReady {
		a.updateMu.Unlock()
		result.Status = "ready"
		return result
	}
	expected := a.updateOffered
	if expected == "" || a.engine == nil {
		a.updateMu.Unlock()
		result.Message = "Check for an eligible update first."
		return result
	}
	if a.hasActiveDownloads() {
		a.updateMu.Unlock()
		result.Status = "blocked"
		result.Message = errUpdateActiveDownloads.Error()
		return result
	}
	a.updateInProgress = true
	a.updateMu.Unlock()
	ctx, cancel := context.WithTimeout(context.Background(), 4*time.Minute)
	defer cancel()
	v, err := updater.Prepare(ctx, Version, expected, func() error {
		a.updateMu.Lock()
		defer a.updateMu.Unlock()
		if !a.engine.FreezeForUpdate() {
			return errUpdateActiveDownloads
		}
		// Short final gate: block explicit Add and Resume only once the verified
		// package has downloaded and no active job needs to be interrupted.
		a.updateReady = true
		return nil
	}, func(progress updater.Progress) {
		if a.ctx != nil {
			wailsruntime.EventsEmit(a.ctx, "update:progress", progress)
		}
	})
	a.updateMu.Lock()
	defer a.updateMu.Unlock()
	a.updateInProgress = false
	if err != nil {
		if a.updateReady {
			a.engine.UnfreezeAfterUpdateFailure()
		}
		a.updateReady = false
		if errors.Is(err, errUpdateActiveDownloads) {
			result.Status = "blocked"
		}
		result.Message = err.Error()
		return result
	}
	result.Status = "ready"
	result.Version = v
	result.Message = "The verified update is ready. Restarting to install."
	return result
}
