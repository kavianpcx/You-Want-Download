package main

import "github.com/kavianpcx/You-Want-Download/internal/downloader"

func (a *App) PreviewTemporaryCleanup() (downloader.TemporaryCleanupPreview, error) {
	if err := a.waitForEngine(); err != nil {
		return downloader.TemporaryCleanupPreview{}, err
	}
	return a.engine.PreviewTemporaryCleanup()
}
func (a *App) ConfirmTemporaryCleanup(token string) (downloader.TemporaryCleanupResult, error) {
	if err := a.waitForEngine(); err != nil {
		return downloader.TemporaryCleanupResult{}, err
	}
	return a.engine.ConfirmTemporaryCleanup(token)
}
