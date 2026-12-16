package main

import (

	"github.com/kavianpcx/You-Want-Download/internal/downloader"
)

func (a *App) ReviewBatch(links []string) ([]downloader.BatchReviewRow, error) {
	return downloader.ReviewBatch(links)
}
func (a *App) SaveBatch(arg downloader.BatchRequest) (string, error) {
	if err := a.waitForEngine(); err != nil {
		return "", err
	}
	return a.engine.SaveBatch(arg)
}
func (a *App) StartQueue(id string) (int, error) {
	if err := a.waitForEngine(); err != nil {
		return 0, err
	}
	return a.engine.StartQueue(id)
}
func (a *App) ScheduleQueue(id, at string) error {
	if err := a.waitForEngine(); err != nil {
		return err
	}
	return a.engine.ScheduleQueue(id, at)
}

func (a *App) ScheduleQueueWindow(id, startISO, endISO string) error {
	if err := a.waitForEngine(); err != nil {
		return err
	}
	return a.engine.ScheduleQueueWindow(id, startISO, endISO)
}

func (a *App) CreateQueue(name string, concurrency int) (string, error) {
	if err := a.waitForEngine(); err != nil {
		return "", err
	}
	return a.engine.CreateQueue(name, concurrency)
}

func (a *App) AssignQueue(arg downloader.QueueAssignment) (string, error) {
	if err := a.waitForEngine(); err != nil {
		return "", err
	}
	return a.engine.AssignQueue(arg)
}
func (a *App) SetQueueConcurrency(id string, n int) error {
	if err := a.waitForEngine(); err != nil {
		return err
	}
	return a.engine.SetQueueConcurrency(id, n)
}

func (a *App) MoveQueueJob(queueID, jobID string, delta int) error {
	if err := a.waitForEngine(); err != nil {
		return err
	}
	return a.engine.MoveQueueJob(queueID, jobID, delta)
}

func (a *App) StopQueue(id string) (int, error) {
	if err := a.waitForEngine(); err != nil {
		return 0, err
	}
	return a.engine.StopQueue(id)
}

func (a *App) RemoveFromQueue(ids []string) error {
	if err := a.waitForEngine(); err != nil {
		return err
	}
	return a.engine.RemoveFromQueue(ids)
}

func (a *App) ScheduleQueueWeekly(id string, input downloader.WeeklyQueueRequest) error {
	if err := a.waitForEngine(); err != nil {
		return err
	}
	return a.engine.ScheduleQueueWeekly(id, input)
}

func (a *App) SetQueueRetryLimit(id string, limit int) error {
	if err := a.waitForEngine(); err != nil {
		return err
	}
	return a.engine.SetQueueRetryLimit(id, limit)
}
