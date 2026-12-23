//go:build windows

package main

import (
	"context"
	"embed"
	"errors"
	"io/fs"
	"os"
	"os/exec"
	"path/filepath"
	"sync"
	"sync/atomic"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/browserinbox"
	"github.com/kavianpcx/You-Want-Download/internal/downloader"
	"github.com/kavianpcx/You-Want-Download/internal/fileicons"
	"github.com/wailsapp/wails/v2"
	"github.com/wailsapp/wails/v2/pkg/logger"
	"github.com/wailsapp/wails/v2/pkg/options"
	"github.com/wailsapp/wails/v2/pkg/options/assetserver"
	winopts "github.com/wailsapp/wails/v2/pkg/options/windows"
	wailsruntime "github.com/wailsapp/wails/v2/pkg/runtime"
)

//go:embed native-review/*
var nativeReviewAssets embed.FS

type reviewAssetFS struct{ fs.FS }

func (r reviewAssetFS) Open(name string) (fs.File, error) {
	switch name {
	case "theme-tokens.css", "application-brand.css", "application-brand.png", "application-brand-classic.svg", "application-brand-cinema.svg", "application-brand-light.svg", "application-brand-pink.svg", "application-brand-matrix.svg", "application-brand-pure-black.svg", "pink-brand.svg", "pink-pointer.svg", "design-v2.css", "design-v2-system.css", "design-v2-scrollbars.css", "locale-copy.js", "design-v2-locales.js", "next-locales.js", "localization.js", "folder-organization.js", "file-icons.js":
		return assets.Open("frontend/dist/" + name)
	default:
		return r.FS.Open(name)
	}
}

var nativeReviewRunning atomic.Bool

var nativeReviewFallback struct {
	sync.Mutex
	links   []string
	capture browserinbox.CaptureReview
}

func takeBrowserReviewLinks() ([]string, error) {
	nativeReviewFallback.Lock()
	defer nativeReviewFallback.Unlock()
	links := nativeReviewFallback.links
	nativeReviewFallback.links = nil
	return links, nil
}
func (a *App) TakeBrowserReview() (browserinbox.CaptureReview, error) {
	nativeReviewFallback.Lock()
	defer nativeReviewFallback.Unlock()
	capture := nativeReviewFallback.capture
	nativeReviewFallback.capture = browserinbox.CaptureReview{}
	return capture, nil
}
func (a *App) startNativeReviewInbox(ctx context.Context) {
	go func() {
		ticker := time.NewTicker(250 * time.Millisecond)
		defer ticker.Stop()
		for {
			select {
			case <-ctx.Done():
				return
			case <-ticker.C:
			}
			if a.forceQuit.Load() {
				return
			}
			nativeReviewFallback.Lock()
			pending := len(nativeReviewFallback.links) > 0 || nativeReviewFallback.capture.ID != ""
			nativeReviewFallback.Unlock()
			if pending {
				continue
			}
			var capture browserinbox.CaptureReview
			var captureErr error
			if a.captureRecovered.Load() {
				capture, captureErr = browserinbox.TakeCaptureReview()
			}
			if captureErr == nil && capture.ID != "" {
				if capture.Mode == "automatic" {
					accepted, _ := a.ConfirmBrowserCapture(capture.ID, BrowserCaptureOptions{Automatic: true})
					if accepted.State == "desktop" || accepted.State == "cancelled" || accepted.State == "browser" {
						continue
					}
				}
				if !a.openNativeBrowserReviewRequest([]string{capture.URL}, &capture) && !a.forceQuit.Load() && ctx.Err() == nil {
					nativeReviewFallback.Lock()
					nativeReviewFallback.capture = capture
					nativeReviewFallback.Unlock()
					a.ShowBrowserReview()
				}
				continue
			}
			links, err := browserinbox.Take()
			if err != nil || len(links) == 0 {
				continue
			}
			if !a.openNativeBrowserReview(links) && !a.forceQuit.Load() && ctx.Err() == nil {
				nativeReviewFallback.Lock()
				nativeReviewFallback.links = links
				nativeReviewFallback.Unlock()
				a.ShowBrowserReview()
			}
		}
	}()
}

// Only browser inbox data is passed to the same executable over two inherited
// stdio pipes, never via a command line, shell, local port, or state file.
func (a *App) openNativeBrowserReview(links []string) bool {
	if browserLinksNeedMediaReview(links) {
		return false
	}
	return a.openNativeBrowserReviewRequest(links, nil)
}
func (a *App) openNativeBrowserReviewRequest(links []string, capture *browserinbox.CaptureReview) bool {
	if a.ctx == nil || a.engine == nil || !nativeReviewRunning.CompareAndSwap(false, true) {
		return false
	}
	defer nativeReviewRunning.Store(false)
	input, err := prepareNativeReview(links, a.engine.Snapshot())
	input.Theme = a.companionTheme()
	input.Design = a.InterfaceDesign()
	input.Language = a.companionLanguage()
	if capture != nil {
		input.CaptureID = capture.ID
		input.CaptureMode = capture.Mode
		input.CaptureLength = capture.Length
	}
	if err != nil {
		return false
	}
	exe, err := os.Executable()
	if err != nil {
		return false
	}
	lifetime, cancel := context.WithTimeout(a.ctx, 15*time.Minute)
	defer cancel()
	cmd := exec.CommandContext(lifetime, exe, nativeReviewArgument)
	in, err := cmd.StdinPipe()
	if err != nil {
		return false
	}
	defer in.Close()
	out, err := cmd.StdoutPipe()
	if err != nil {
		return false
	}
	defer out.Close()
	if err = cmd.Start(); err != nil {
		return false
	}
	defer func() {
		_ = in.Close()
		finished := make(chan struct{})
		go func() { _ = cmd.Wait(); close(finished) }()
		select {
		case <-finished:
		case <-time.After(4 * time.Second):
			_ = cmd.Process.Kill()
			<-finished
		}
	}()
	watchdog := time.AfterFunc(15*time.Second, cancel)
	defer watchdog.Stop()
	if writeReview(in, input) != nil {
		return false
	}
	scanner := reviewScanner(out)
	var first reviewChoice
	if readReview(scanner, &first) != nil || first.Action != "ready" || !watchdog.Stop() {
		return false
	}
	committed := false
	if capture != nil {
		defer func() {
			if !committed {
				_, _ = a.CancelBrowserCapture(capture.ID)
			}
		}()
	}
	// After the child presents its own window, closing or crashing must not
	// reopen the old dialog, and one committed choice can never be replayed.
	for attempts := 0; attempts < 20; attempts++ {
		var choice reviewChoice
		if readReview(scanner, &choice) != nil || choice.Action == "cancel" {
			return true
		}
		if choice.Action == "browser" && capture != nil {
			result, releaseErr := a.ReleaseBrowserCapture(capture.ID)
			if releaseErr == nil && (result.State == "browser" || result.State == "desktop") {
				committed = true
				_ = writeReview(in, reviewReply{})
				return true
			}
			if releaseErr == nil {
				releaseErr = errors.New("Browser fallback is not available for this transaction")
			}
			if writeReview(in, reviewReply{Error: releaseErr.Error()}) != nil {
				return true
			}
			continue
		}
		if choice.Directory != "" && (!filepath.IsAbs(choice.Directory) || len(filepath.VolumeName(choice.Directory)) != 2) {
			if writeReview(in, reviewReply{Error: "Choose a folder on a local drive."}) != nil {
				return true
			}
			continue
		}
		err = a.applyNativeReview(input, choice)
		if err == nil {
			committed = true
			_ = writeReview(in, reviewReply{})
			return true
		}
		if writeReview(in, reviewReply{Error: err.Error()}) != nil {
			return true
		}
	}
	return true
}

type NativeReviewWindow struct {
	ctx          context.Context
	input        reviewInput
	reply        <-chan reviewReply
	disconnected <-chan struct{}
	mu           sync.Mutex
	ready        bool
	completed    bool
}

func (n *NativeReviewWindow) Review() (reviewInput, error) {
	n.mu.Lock()
	defer n.mu.Unlock()
	if !n.ready {
		if err := writeReview(os.Stdout, reviewChoice{Action: "ready"}); err != nil {
			return reviewInput{}, err
		}
		n.ready = true
	}
	return n.input, nil
}

func (n *NativeReviewWindow) FileTypeIcon(extension string) string {
	return fileicons.DataURL(extension)
}
func (n *NativeReviewWindow) FileTypeIconAt(extension string, size int, refresh bool) string {
	return fileicons.DataURLAt(extension, size, refresh)
}
func (n *NativeReviewWindow) ChooseFolder() (string, error) {
	return wailsruntime.OpenDirectoryDialog(n.ctx, wailsruntime.OpenDialogOptions{Title: "Choose download folder", DefaultDirectory: n.input.Directory})
}
func (n *NativeReviewWindow) Confirm(choice reviewChoice) error {
	n.mu.Lock()
	defer n.mu.Unlock()
	if !n.ready || n.completed {
		return errors.New("This review is no longer available.")
	}
	if _, err := reviewSelected(n.input, choice); err != nil {
		return err
	}
	if writeReview(os.Stdout, choice) != nil {
		return errors.New("The download manager is no longer available.")
	}
	select {
	case ack, ok := <-n.reply:
		if !ok {
			return errors.New("The download manager closed.")
		}
		if ack.Error != "" {
			return errors.New(ack.Error)
		}
		n.completed = true
		return nil
	case <-n.disconnected:
		return errors.New("The download manager closed.")
	}
}
func (n *NativeReviewWindow) ReleaseCapture() error {
	n.mu.Lock()
	defer n.mu.Unlock()
	if n.input.CaptureID == "" || !n.ready || n.completed {
		return errors.New("Browser fallback is unavailable")
	}
	if writeReview(os.Stdout, reviewChoice{Action: "browser"}) != nil {
		return errors.New("The download manager is no longer available.")
	}
	select {
	case ack, ok := <-n.reply:
		if !ok {
			return errors.New("The download manager closed.")
		}
		if ack.Error != "" {
			return errors.New(ack.Error)
		}
		n.completed = true
		return nil
	case <-n.disconnected:
		return errors.New("The download manager closed.")
	}
}
func (n *NativeReviewWindow) Close() { wailsruntime.Quit(n.ctx) }

func tryNativeReviewMode() bool {
	if len(os.Args) != 2 || os.Args[1] != nativeReviewArgument {
		return false
	}
	source := reviewScanner(os.Stdin)
	var model reviewInput
	if readReview(source, &model) != nil || len(model.Links) != len(model.PreviewNames) {
		return true
	}
	if _, err := prepareNativeReview(model.Links, downloader.Snapshot{}); err != nil {
		return true
	}
	data, err := fs.Sub(nativeReviewAssets, "native-review")
	if err != nil {
		return true
	}
	// Isolate WebView2 data from the currently running main UI.
	cfg, err := os.UserConfigDir()
	if err != nil {
		return true
	}
	reply := make(chan reviewReply, 1)
	gone := make(chan struct{})
	go func() {
		defer close(gone)
		defer close(reply)
		for {
			var ack reviewReply
			if readReview(source, &ack) != nil {
				return
			}
			select {
			case reply <- ack:
			default:
				return
			}
		}
	}()
	model.Theme = (schedulerOpen{Theme: model.Theme}).normalized().Theme
	titleTheme := winopts.Dark
	if model.Theme == "light" {
		titleTheme = winopts.Light
	}
	child := &NativeReviewWindow{input: model, reply: reply, disconnected: gone}
	width, height, minWidth, minHeight := 810, 550, 500, 400
	if model.Design == "v2" {
		width, height, minWidth, minHeight = 920, 700, 580, 450
	}
	if model.CaptureID != "" && len(model.Links) == 1 {
		width, height, minWidth, minHeight = 660, 540, 500, 400
	}

	_ = wails.Run(&options.App{
		Title: "You Want Download - Review browser downloads", Width: width, Height: height, MinWidth: minWidth, MinHeight: minHeight,
		// Browser-initiated reviews must surface even when the main window is in the tray.
		// Temporarily raise only this window; don't permanently pin it above other apps.
		AlwaysOnTop:      true,
		Frameless:        true,
		BackgroundColour: &options.RGBA{R: 15, G: 19, B: 27, A: 255},
		LogLevel:         logger.ERROR,
		AssetServer:      &assetserver.Options{Assets: reviewAssetFS{data}},
		Windows:          &winopts.Options{Theme: titleTheme, WebviewUserDataPath: filepath.Join(cfg, "YouWantDownload", "ReviewWebView")},
		OnStartup: func(ctx context.Context) {
			child.ctx = ctx
			go func() {
				select {
				case <-gone:
					wailsruntime.Quit(ctx)
				case <-ctx.Done():
				}
			}()
		},
		OnDomReady: func(ctx context.Context) {
			if model.Design == "v2" {
				// Wails reports per-monitor logical pixels. Allow room for taskbar
				// and system borders before centering on smaller/high-DPI displays.
				if screens, err := wailsruntime.ScreenGetAll(ctx); err == nil {
					for _, screen := range screens {
						if screen.IsCurrent && screen.Size.Width > 0 && screen.Size.Height > 0 {
							fitWidth := min(width, max(1, screen.Size.Width-24))
							fitHeight := min(height, max(1, screen.Size.Height-56))
							wailsruntime.WindowSetMinSize(ctx, min(minWidth, fitWidth), min(minHeight, fitHeight))
							wailsruntime.WindowSetSize(ctx, fitWidth, fitHeight)
							wailsruntime.WindowCenter(ctx)
							break
						}
					}
				}
			}
			wailsruntime.WindowShow(ctx)
			go func() {
				timer := time.NewTimer(3 * time.Second)
				defer timer.Stop()
				select {
				case <-timer.C:
					if ctx.Err() == nil {
						wailsruntime.WindowSetAlwaysOnTop(ctx, false)
					}
				case <-ctx.Done():
				}
			}()
		},
		Bind: []interface{}{child},
	})
	return true
}
