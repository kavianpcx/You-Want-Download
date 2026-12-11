package main

import (
	"errors"

	"github.com/kavianpcx/You-Want-Download/internal/downloader"
)

func (a *App) EditDownload(id string, edit downloader.DownloadEdit) (string, error) {
	if a.engine == nil {
		return "", errors.New("engine not ready")
	}
	return a.engine.EditDownload(id, edit)
}

func (a *App) ResumeOriginalLink(id, original, mirror string) error {
	if a.engine == nil {
		return errors.New("engine not ready")
	}
	a.updateMu.Lock()
	defer a.updateMu.Unlock()
	if a.updateReady {
		return errors.New("the app is restarting to install an update")
	}
	return a.engine.ResumeOriginalLink(id, original, mirror)
}
