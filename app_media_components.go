package main

import (
	"context"
	"errors"
	"os"
	"path/filepath"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/media"
	wailsruntime "github.com/wailsapp/wails/v2/pkg/runtime"
)

func (a *App) mediaRoot() (string, error) {
	if a.startupConfig == "" {
		return "", errors.New("application storage unavailable")
	}
	return filepath.Join(a.startupConfig, "YouWantDownload", "media-components"), nil
}
func (a *App) mediaNetworkAllowed() error {
	if err := a.waitForEngine(); err != nil {
		return err
	}
	cfg := a.engine.Snapshot().Settings
	if cfg.ProxyURL != "" || cfg.NetworkMode == "combine" {
		return errors.New("Media component network operations cannot bypass your configured proxy or adapter routing")
	}
	for _, key := range []string{"HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"} {
		if os.Getenv(key) != "" {
			return errors.New("Media component network operations cannot bypass the configured system proxy")
		}
	}
	return nil
}
func (a *App) MediaComponents() ([]media.DependencyInfo, error) {
	root, err := a.mediaRoot()
	if err != nil {
		return nil, err
	}
	items := media.DependencyCatalog()
	if pinned, e := media.PinnedExtractor(root); e == nil {
		for i := range items {
			if items[i].Kind == "yt-dlp" {
				items[i] = pinned
			}
		}
	}
	a.media.mu.Lock()
	path := a.media.extractor
	a.media.mu.Unlock()
	if path != "" {
		for i := range items {
			if items[i].Kind == "yt-dlp" && items[i].Path == "" {
				items[i].Path = path
				items[i].Status = "selected"
				items[i].Message = "Selected local executable; publisher signature not checked."
			}
		}
	}
	return items, nil
}
func (a *App) InspectExtractorDownload() (media.DependencyInfo, error) {
	if err := a.mediaNetworkAllowed(); err != nil {
		return media.DependencyInfo{}, err
	}
	return media.InspectPinnedExtractorDownload(context.Background())
}
func (a *App) CheckMediaComponentUpdate() (media.DependencyInfo, error) {
	if err := a.mediaNetworkAllowed(); err != nil {
		return media.DependencyInfo{}, err
	}
	return media.CheckExtractorUpdate(context.Background())
}
func (a *App) InstallMediaExtractor() (media.DependencyInfo, error) {
	root, err := a.mediaRoot()
	if err != nil {
		return media.DependencyInfo{}, err
	}
	if err = a.mediaNetworkAllowed(); err != nil {
		return media.DependencyInfo{}, err
	}
	a.media.mu.Lock()
	if a.media.resolving > 0 || a.media.submitting || a.media.installing {
		a.media.mu.Unlock()
		return media.DependencyInfo{}, errors.New("Wait for the current media operation to finish")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 3*time.Minute)
	a.media.installing = true
	a.media.depCancel = cancel
	a.media.mu.Unlock()
	defer func() {
		cancel()
		a.media.mu.Lock()
		a.media.installing = false
		a.media.depCancel = nil
		a.media.mu.Unlock()
	}()
	notify := func(p media.DependencyProgress) {
		if a.ctx != nil {
			wailsruntime.EventsEmit(a.ctx, "media:component-progress", p)
		}
	}
	info, err := media.InstallPinnedExtractor(ctx, root, notify)
	if err == nil {
		a.media.mu.Lock()
		a.media.extractor = ""
		a.media.mu.Unlock()
	}
	return info, err
}
func (a *App) CancelMediaComponentInstall() {
	a.media.mu.Lock()
	defer a.media.mu.Unlock()
	if a.media.depCancel != nil {
		a.media.depCancel()
	}
}
func (a *App) RemoveMediaExtractor() error {
	root, err := a.mediaRoot()
	if err != nil {
		return err
	}
	a.media.mu.Lock()
	defer a.media.mu.Unlock()
	if a.media.resolving > 0 || a.media.submitting || a.media.installing {
		return errors.New("Wait for the current media operation to finish")
	}
	return media.RemovePinnedExtractor(root)
}
