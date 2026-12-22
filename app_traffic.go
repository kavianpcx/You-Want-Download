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
