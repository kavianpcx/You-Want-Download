package main

import "github.com/kavianpcx/You-Want-Download/internal/fileicons"

// DownloadTypeIcon resolves a fixed, known extension, not a local file or URL.
func (a *App) DownloadTypeIcon(extension string) string {
	return fileicons.DataURL(extension)
}
