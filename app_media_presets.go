package main

import (
	"errors"
	"path/filepath"

	"github.com/kavianpcx/You-Want-Download/internal/collections"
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

// Media rule preview is derived from the exact retained source result,
// never from an arbitrary renderer-supplied media type/identity.
func (a *App) PreviewMediaRules(token string) (collections.RuleDecision, error) {
	a.media.mu.Lock()
	if token == "" || token != a.media.token {
		a.media.mu.Unlock()
		return collections.RuleDecision{}, errors.New("inspect the media link again")
	}
	r := a.media.result
	a.media.mu.Unlock()
	return a.PreviewSmartRules(collections.RuleContext{URL: r.URL, FileName: r.Title, MediaType: r.Kind, Source: r.Source, Status: "new", Metadata: r.Title + " " + r.Creator + " " + r.Album})
}
