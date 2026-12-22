package main

import (
	"errors"
	"path/filepath"

	"github.com/kavianpcx/You-Want-Download/internal/media"
)

func (a *App) mediaPresets() (*media.PresetStore, error) {
	if a.startupConfig == "" {
		return nil, errors.New("application storage unavailable")
	}
	return media.OpenPresets(filepath.Join(a.startupConfig, "YouWantDownload", "media-presets.json"))
}
func (a *App) ListMediaPresets() (media.PresetSnapshot, error) {
	a.presetMu.Lock()
	defer a.presetMu.Unlock()
	store, err := a.mediaPresets()
	if err != nil {
		return media.PresetSnapshot{}, err
	}
	return store.Reload()
}
func (a *App) SaveMediaPreset(p media.Preset) (media.Preset, error) {
	a.presetMu.Lock()
	defer a.presetMu.Unlock()
	store, err := a.mediaPresets()
	if err != nil {
		return media.Preset{}, err
	}
	return store.Save(p)
}
func (a *App) DeleteMediaPreset(id string) error {
	a.presetMu.Lock()
	defer a.presetMu.Unlock()
	store, err := a.mediaPresets()
	if err != nil {
		return err
	}
	return store.Remove(id)
}
func (a *App) SetDefaultMediaPreset(id string) error {
	a.presetMu.Lock()
	defer a.presetMu.Unlock()
	store, err := a.mediaPresets()
	if err != nil {
		return err
	}
	return store.SetDefault(id)
}

func (a *App) MatchMediaPreset(token string, preset media.Preset) (string, error) {
	a.media.mu.Lock()
	defer a.media.mu.Unlock()
	if token == "" || token != a.media.token {
		return "", errors.New("inspect the media link again")
	}
	format, ok := media.SelectPresetFormat(a.media.result, preset)
	if !ok {
		return "", errors.New("this preset has no matching available source format")
	}
	return format.ID, nil
}
