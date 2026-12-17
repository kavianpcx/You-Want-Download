package main

import (
	"log"
	"os"
	"path/filepath"
	"strings"

	"github.com/wailsapp/wails/v2/pkg/options"
)

// Last committed theme from the main renderer. The native window is created
// before localStorage is reachable; this small hint is not a second settings
// source, is never written for preview themes, and is safe to lose.
func (a *App) loadStartupTheme() options.RGBA {
	theme := "classic"
	if a.startupConfig != "" {
		a.startupThemePath = filepath.Join(a.startupConfig, "YouWantDownload", "startup-theme")
		if b, err := os.ReadFile(a.startupThemePath); err == nil {
			theme = (schedulerOpen{Theme: strings.TrimSpace(string(b))}).normalized().Theme
			a.startupThemeSaved = theme
		}
	}
	a.reviewTheme.Store(&theme)
	return startupBackground(theme, a.interfaceDesign.launchedV2)
}

func (a *App) persistStartupTheme(theme string) {
	a.startupThemeMu.Lock()
	defer a.startupThemeMu.Unlock()
	if a.startupThemePath == "" || a.startupThemeSaved == theme {
		return
	}
	if err := saveInterfaceDesign(a.startupThemePath, theme); err != nil {
		log.Printf("Could not save native startup theme: %v", err)
		return
	}
	a.startupThemeSaved = theme
}

func startupBackground(theme string, v2 bool) options.RGBA {
	rgb := uint32(0x0f131b)
	if v2 {
		switch theme {
		case "cinema":
			rgb = 0x100f12
		case "light":
			rgb = 0xf6f7f9
		case "cute":
			rgb = 0x121016
		case "matrix":
			rgb = 0x0d110f
		case "black":
			rgb = 0
		default:
			rgb = 0x0b101b // matches the V2 Classic canvas token
		}
	} else {
		switch theme {
		case "cinema", "matrix", "black":
			rgb = 0
		case "light":
			rgb = 0xf4f7fc
		case "cute":
			rgb = 0x2b1425
		}
	}
	return options.RGBA{R: uint8(rgb >> 16), G: uint8(rgb >> 8), B: uint8(rgb), A: 255}
}
