package main

import "github.com/kavianpcx/You-Want-Download/internal/downloader"

func (a *App) TrafficState() (downloader.TrafficState, error) {
	if err := a.waitForEngine(); err != nil {
		return downloader.TrafficState{}, err
	}
	return a.engine.TrafficState(), nil
}

func (a *App) SetTrafficMode(mode string) error {
	if err := a.waitForEngine(); err != nil {
		return err
	}
	return a.engine.SetTrafficMode(mode)
}

func (a *App) SetDownloadPriority(ids []string, priority string) error {
	if err := a.waitForEngine(); err != nil {
		return err
	}
	return a.engine.SetDownloadPriority(ids, priority)
}

func (a *App) SetTrafficProfiles(profiles downloader.TrafficProfiles) error {
	if err := a.waitForEngine(); err != nil {
		return err
	}
	return a.engine.SetTrafficProfiles(profiles)
}

func (a *App) StartDownloadFirst(id string, confirmScheduledOverride bool) error {
	if err := a.waitForEngine(); err != nil {
		return err
	}
	j, err := a.engine.Get(id)
	if err != nil {
		return err
	}
	if j.DeferredMedia != nil {
		err = a.startHeldMedia(j)
		if err != nil {
			_ = a.engine.MarkHeldMediaReview(id, *j.DeferredMedia, err.Error())
		}
		return err
	}
	return a.engine.StartDownloadFirst(id, confirmScheduledOverride)
}

func (a *App) SetDownloadSpeedLimit(ids []string, speedLimitKiB int) error {
	if err := a.waitForEngine(); err != nil {
		return err
	}
	return a.engine.SetDownloadSpeedLimit(ids, speedLimitKiB)
}

func (a *App) SetTrafficSchedule(schedule downloader.TrafficSchedule) error {
	if err := a.waitForEngine(); err != nil {
		return err
	}
	return a.engine.SetTrafficSchedule(schedule)
}

func (a *App) SetDefaultDownloadTiming(value string) error {
	if err := a.waitForEngine(); err != nil {
		return err
	}
	return a.engine.SetDefaultDownloadTiming(value)
}
