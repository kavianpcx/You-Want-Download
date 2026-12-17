package main

import "github.com/kavianpcx/You-Want-Download/internal/fileicons"

// DownloadTypeIcon resolves a fixed, known extension, not a local file or URL.
func (a *App) DownloadTypeIcon(extension string) string {
	return fileicons.DataURL(extension)
}

// DownloadTypeIconAt exposes only fixed raster-size buckets, never a path.
func (a *App) DownloadTypeIconAt(extension string, size int, refresh bool) string {
	return fileicons.DataURLAt(extension, size, refresh)
}
