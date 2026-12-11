package main

import (
	"errors"
	"os"
	"path/filepath"

	"github.com/kavianpcx/You-Want-Download/internal/startup"
)

type WindowsStartupInfo struct {
	Supported bool `json:"supported"`
	Enabled   bool `json:"enabled"`
	Offer     bool `json:"offer"`
	Tray      bool `json:"tray"`
}

func (a *App) WindowsStartupState() (WindowsStartupInfo, error) {
	info := WindowsStartupInfo{Supported: startup.Supported()}
	if !info.Supported {
		return info, nil
	}
	var err error
	info.Enabled, err = startup.Enabled()
	info.Tray = a.trayAvailable.Load()
	if err == nil && info.Tray && !info.Enabled {
		if path, pathErr := startupChoiceFile(); pathErr == nil {
			_, statErr := os.Stat(path)
			info.Offer = errors.Is(statErr, os.ErrNotExist)
		}
	}
	return info, err
}

func (a *App) SetWindowsStartup(enabled bool) (bool, error) {
	current, err := startup.SetEnabled(enabled)
	if err == nil {
		a.signInEnabled.Store(current)
		_ = a.DismissWindowsStartupOffer()
	}
	return current, err
}

func startupChoiceFile() (string, error) {
	config, err := os.UserConfigDir()
	if err != nil {
		return "", err
	}
	return filepath.Join(config, "YouWantDownload", "startup-choice-v1"), nil
}

// DismissWindowsStartupOffer only records the offer state; it never creates
// or removes a Windows startup entry.
func (a *App) DismissWindowsStartupOffer() error {
	if !startup.Supported() {
		return nil
	}
	path, err := startupChoiceFile()
	if err != nil {
		return err
	}
	if err := os.MkdirAll(filepath.Dir(path), 0700); err != nil {
		return err
	}
	return os.WriteFile(path, []byte("seen\n"), 0600)
}
