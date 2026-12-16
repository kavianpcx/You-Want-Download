//go:build !windows

package main

func (a *App) showDownloadFailureNotice(_, _ string) bool { return false }
func (a *App) showFailedDownloads()                       {}
