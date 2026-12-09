package main

import "github.com/kavianpcx/You-Want-Download/internal/startup"

type WindowsStartupInfo struct {
	Supported bool `json:"supported"`
	Enabled   bool `json:"enabled"`
}

func (a *App) WindowsStartupState() (WindowsStartupInfo, error) {
	info := WindowsStartupInfo{Supported: startup.Supported()}
	if !info.Supported {
		return info, nil
	}
	var err error
	info.Enabled, err = startup.Enabled()
	return info, err
}

func (a *App) SetWindowsStartup(enabled bool) (bool, error) {
	return startup.SetEnabled(enabled)
}
