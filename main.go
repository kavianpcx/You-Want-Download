package main

import (
	"context"
	"embed"
	"log"
	"os"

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
	defer application.stopQueueScheduler()
	windowState := options.Normal
	if quiet {
		windowState = options.Minimised
	}
	err := wails.Run(&options.App{
		Title: "You Want Download", Width: 1010, Height: 660, MinWidth: 790, MinHeight: 500, Frameless: true, DisableResize: false,
		BackgroundColour: &options.RGBA{R: 15, G: 19, B: 27, A: 1},
		AssetServer:      &assetserver.Options{Assets: assets},
		Windows:          &windows.Options{WebviewIsTransparent: false, DisableWindowIcon: false},
		WindowStartState: windowState,
		OnStartup: func(ctx context.Context) {
			application.Startup(ctx)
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
