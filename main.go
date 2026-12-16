package main

import (
	"context"
	"embed"
	"log"
	"os"
	"slices"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/startup"
	"github.com/kavianpcx/You-Want-Download/internal/tray"
	"github.com/kavianpcx/You-Want-Download/internal/updater"
	"github.com/wailsapp/wails/v2"
	"github.com/wailsapp/wails/v2/pkg/options"
	"github.com/wailsapp/wails/v2/pkg/options/assetserver"
	"github.com/wailsapp/wails/v2/pkg/options/windows"
)

//go:embed all:frontend/dist
var assets embed.FS

func main() {
	if tryNativeReviewMode() || tryQueueSchedulerMode() {
		return
	}
	if updater.RunHelper(Version) {
		return
	}
	quiet := startup.SignInLaunch(os.Args[1:])
	listen, cleanup, primary, lockErr := startup.PrimaryWindow(quiet)
	if lockErr != nil {
		log.Fatal(lockErr)
	}
	if !primary {
		return
	}
	defer cleanup()

	application := NewApp()
	application.interfaceDesign.path = interfaceDesignPath()
	application.interfaceDesign.current = readInterfaceDesign(application.interfaceDesign.path)
	if slices.Contains(os.Args[1:], "--interface-original-once") {
		application.interfaceDesign.current = originalDesign
	}
	application.interfaceDesign.launchedV2 = application.interfaceDesign.current == designV2
	application.prepareStartup()
	background := application.loadStartupTheme()
	minWidth, minHeight := 790, 500
	if application.interfaceDesign.launchedV2 {
		minWidth, minHeight = 800, 560
	}
	defer func() {
		application.interfaceDesign.mu.Lock()
		cmd := application.interfaceDesign.restart
		application.interfaceDesign.mu.Unlock()
		if cmd != nil {
			application.stopQueueScheduler()
			cleanup() // release the primary-instance guard before launching its replacement
			if err := cmd.Start(); err != nil {
				log.Printf("Could not restart: %v", err)
			}
		}
	}()
	defer application.stopQueueScheduler()
	windowState := options.Normal
	if quiet {
		windowState = options.Minimised
	}
	err := wails.Run(&options.App{
		Title: "You Want Download", Width: 1010, Height: 660, MinWidth: minWidth, MinHeight: minHeight, Frameless: true, DisableResize: false,
		BackgroundColour: &background,
		AssetServer:      &assetserver.Options{Assets: assets},
		Windows:          &windows.Options{WebviewIsTransparent: false, DisableWindowIcon: false},
		WindowStartState: windowState,
		OnStartup: func(ctx context.Context) {
			if application.interfaceDesign.launchedV2 {
				time.AfterFunc(15*time.Second, application.fallbackInterfaceDesign)
			}
			application.Startup(ctx)
			if application.forceQuit.Load() {
				return
			}
			go refreshPreparedBrowserExtension()
			enabled, _ := startup.Enabled()
			application.signInEnabled.Store(enabled)
			stopTray, updateNotice, failureNotice, available := tray.Start(application.ShowBrowserReview, application.quitApp, application.showFailedDownloads)
			application.trayFailureNotice = failureNotice
			application.trayUpdateNotice = updateNotice
			application.stopTray = stopTray
			application.trayAvailable.Store(available)
			listen(application.ShowBrowserReview)
			application.startNativeReviewInbox(ctx)
		},
		OnBeforeClose: application.hideForWindowClose,
		OnShutdown:    application.Shutdown, Bind: []interface{}{application},
	})
	if err != nil {
		log.Fatal(err)
	}
}
