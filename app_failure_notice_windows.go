//go:build windows

package main

import wailsruntime "github.com/wailsapp/wails/v2/pkg/runtime"

// Called by the background batch aggregator, never on a transfer worker.
func (a *App) showDownloadFailureNotice(title, message string) bool {
	if !a.trayAvailable.Load() || a.ctx == nil || a.forceQuit.Load() || a.trayFailureNotice == nil {
		return false
	}
	if !a.windowInTray.Load() && !wailsruntime.WindowIsMinimised(a.ctx) {
		return false
	}
	return a.trayFailureNotice(title, message)
}

func (a *App) showFailedDownloads() {
	if a.ctx == nil || a.forceQuit.Load() {
		return
	}
	a.windowInTray.Store(false)
	if wailsruntime.WindowIsMinimised(a.ctx) {
		wailsruntime.WindowUnminimise(a.ctx)
	}
	wailsruntime.WindowShow(a.ctx)
	wailsruntime.EventsEmit(a.ctx, "downloads:show-failed")
}
