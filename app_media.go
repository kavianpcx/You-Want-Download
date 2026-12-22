package main

import (
	"context"
	"errors"
	"net/url"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/downloader"
	"github.com/kavianpcx/You-Want-Download/internal/media"
	wailsruntime "github.com/wailsapp/wails/v2/pkg/runtime"
)

// One app-owned draft, not a second downloader. Only resolver-created format
// IDs can become download jobs; renderer cannot substitute a stream URL.
type mediaDraft struct {
	mu         sync.Mutex
	sequence   uint64
	cancel     context.CancelFunc
	result     media.Result
	token      string
	deadline   time.Time
	extractor  string
	submitting bool
}

type MediaResolution struct {
	Token  string       `json:"token"`
	Result media.Result `json:"result"`
}

func (a *App) MediaCatalog() []media.Service { return media.Catalog() }
func (a *App) ClassifyLink(raw string) media.Result { return media.Classify(raw) }
func (a *App) ClassifyLinks(links []string) ([]media.Result, error) {
	if len(links) > 200 {
		return nil, errors.New("inspect up to 200 links at a time")
	}
	result := make([]media.Result, 0, len(links))
	for _, link := range links {
		result = append(result, media.Classify(link))
	}
	return result, nil
}
func (a *App) MediaExtractor() string {
	a.media.mu.Lock()
	defer a.media.mu.Unlock()
	return a.media.extractor
}
func (a *App) ChooseMediaExtractor() (string, error) {
	if a.ctx == nil {
		return "", errors.New("native file chooser unavailable")
	}
	name, err := wailsruntime.OpenFileDialog(a.ctx, wailsruntime.OpenDialogOptions{Title: "Choose your installed media extractor (yt-dlp)"})
	if err != nil || name == "" {
		return "", err
	}
	if !filepath.IsAbs(name) {
		return "", errors.New("choose an absolute executable path")
	}
	base := strings.ToLower(filepath.Base(name))
	if base != "yt-dlp" && base != "yt-dlp.exe" {
		return "", errors.New("select a trusted installed yt-dlp executable")
	}
	info, err := os.Stat(name)
	if err != nil || !info.Mode().IsRegular() {
		return "", errors.New("select an installed executable")
	}
	a.media.mu.Lock()
	defer a.media.mu.Unlock()
	a.media.extractor = name
	return name, nil
}
func (a *App) CancelMediaResolution() {
	a.media.mu.Lock()
	defer a.media.mu.Unlock()
	if a.media.cancel != nil {
		a.media.cancel()
	}
	a.media.sequence++
	a.media.token = ""
	a.media.deadline = time.Time{}
	a.media.result = media.Result{}
}
func (a *App) ResolveMedia(raw, token string) (MediaResolution, error) {
	return a.resolveMedia(raw, token, false)
}
func (a *App) ResolveMediaCollection(raw, token string) (MediaResolution, error) {
	return a.resolveMedia(raw, token, true)
}
func (a *App) resolveMedia(raw, token string, collection bool) (MediaResolution, error) {
	if len(token) < 1 || len(token) > 120 {
		return MediaResolution{}, errors.New("invalid request identifier")
	}
	if err := a.waitForEngine(); err != nil {
		return MediaResolution{}, err
	}
	a.media.mu.Lock()
	if a.media.submitting {
		a.media.mu.Unlock()
		return MediaResolution{}, errors.New("a media download is being added")
	}
	if a.media.cancel != nil {
		a.media.cancel()
	}
	a.media.sequence++
	seq := a.media.sequence
	ctx, cancel := context.WithTimeout(context.Background(), 45*time.Second)
	a.media.cancel = cancel
	a.media.token = ""
	a.media.result = media.Result{}
	extractor := a.media.extractor
	a.media.mu.Unlock()
	defer cancel()
	settings := a.engine.Snapshot().Settings
	local := media.Classify(raw)
	if local.Kind != media.KindDirect && local.Kind != media.KindInvalid && local.Source != "spotify" {
		routed := settings.ProxyURL != "" || settings.NetworkMode == "combine"
		for _, name := range []string{"HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"} {
			routed = routed || os.Getenv(name) != ""
		}
		if routed {
			return MediaResolution{Result: local}, errors.New("Automatic media inspection is unavailable with the current proxy or adapter routing. Existing network settings were not bypassed.")
		}
	}
	resolver := media.NewResolver(media.Options{ExtractorPath: extractor, DirectPlanSupported: true})
	var result media.Result
	var err error
	if collection {
		result, err = resolver.ResolveCollection(ctx, raw)
	} else {
		result, err = resolver.Resolve(ctx, raw)
	}
	if err != nil {
		return MediaResolution{}, err
	}
	a.media.mu.Lock()
	defer a.media.mu.Unlock()
	if seq != a.media.sequence || ctx.Err() != nil {
		return MediaResolution{}, context.Canceled
	}
	a.media.token = token
	a.media.result = result
	a.media.deadline = time.Now().Add(2 * time.Minute)
	return MediaResolution{Token: token, Result: result}, nil
}
func (a *App) AddResolvedMedia(token, formatID, directory string) (string, error) {
	a.media.mu.Lock()
	if token == "" || a.media.token != token || time.Now().After(a.media.deadline) || a.media.submitting {
		a.media.mu.Unlock()
		return "", errors.New("media selection expired or already submitted; inspect the link again")
	}
	plan, err := a.media.result.Plan(formatID)
	if err != nil {
		a.media.mu.Unlock()
		return "", err
	}
	a.media.submitting = true
	a.media.mu.Unlock()
	id, err := a.Add(downloader.AddRequest{URL: plan.URL, FileName: plan.FileName, Directory: directory, PublicMedia: true})
	a.media.mu.Lock()
	a.media.submitting = false
	if err == nil {
		a.media.token = ""
		a.media.result = media.Result{}
	}
	a.media.mu.Unlock()
	return id, err
}

// Only the validated, currently inspected original URL may open externally.
func (a *App) OpenMediaSource(token string) error {
	a.media.mu.Lock()
	defer a.media.mu.Unlock()
	if token == "" || a.media.token != token {
		return errors.New("media selection unavailable")
	}
	raw := a.media.result.URL
	u, err := url.Parse(raw)
	if err != nil || u.Hostname() == "" || u.User != nil || (u.Scheme != "https" && u.Scheme != "http") {
		return errors.New("invalid original source")
	}
	if a.ctx == nil {
		return errors.New("native browser unavailable")
	}
	wailsruntime.BrowserOpenURL(a.ctx, u.String())
	return nil
}
