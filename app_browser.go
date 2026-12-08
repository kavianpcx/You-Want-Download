package main

import (
	"github.com/kavianpcx/You-Want-Download/internal/browserinbox"
	wailsruntime "github.com/wailsapp/wails/v2/pkg/runtime"
)

// TakeBrowserLinks consumes a single optional browser handoff for review only.
func (a *App) TakeBrowserLinks() ([]string, error) {
	return browserinbox.Take()
}

func (a *App) OpenBrowserExtensionGuide() {
	wailsruntime.BrowserOpenURL(a.ctx, "https://github.com/kavianpcx/You-Want-Download/blob/main/docs/browser-extension.md")
}
