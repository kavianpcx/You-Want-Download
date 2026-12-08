package main

import (
	"errors"

	"github.com/kavianpcx/You-Want-Download/internal/downloader"
)

func (a *App) ReviewBatch(links []string) ([]downloader.BatchReviewRow, error) {
	return downloader.ReviewBatch(links)
}
func (a *App) SaveBatch(arg downloader.BatchRequest) (string, error) {
	if a.engine == nil {
		return "", errors.New("engine not ready")
	}
	return a.engine.SaveBatch(arg)
}
func (a *App) StartQueue(id string) (int, error) {
	if a.engine == nil {
		return 0, errors.New("engine not ready")
	}
	return a.engine.StartQueue(id)
}
func (a *App) ScheduleQueue(id, at string) error {
	if a.engine == nil {
		return errors.New("engine not ready")
	}
	return a.engine.ScheduleQueue(id, at)
}
