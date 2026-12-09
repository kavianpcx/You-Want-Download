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
