package downloader

import (
	"context"
	"errors"
	"os"

	"github.com/kavianpcx/You-Want-Download/internal/media"
)

var (
	errMediaRouting = errors.New("resolved media requires the verified direct system route; custom proxies and combined adapters are not supported for resolved media")
	errMediaRelink  = errors.New("resolved media links cannot be replaced or mirrored; resolve the media again to add a new download")
)

// PublicMedia jobs carry this boundary for their entire lifetime, including
// retries and resumes. Do not silently override an existing network preference.
func validatePublicMediaTransfer(raw string, settings Settings) error {
	if settings.NetworkMode != "system" || settings.ProxyURL != "" {
		return errMediaRouting
	}
	for _, name := range []string{"HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"} {
		if os.Getenv(name) != "" {
			return errMediaRouting
		}
	}
	return media.ValidatePublicMediaURL(raw)
}

// All probes, range fetches and fallback requests for a resolver-derived job
// use the same guarded media transport. This rechecks routing after restart
// and keeps ordinary user-entered file links on their existing route.
func (e *Engine) downloadPublicMedia(ctx context.Context, job *Job, settings Settings) error {
	if job.BrowserPin != nil || job.MirrorURL != "" || job.DirectRefresh {
		return errMediaRelink
	}
	if err := validatePublicMediaTransfer(job.URL, settings); err != nil {
		return err
	}
	client := media.NewPublicMediaClient()
	defer client.CloseIdleConnections()
	return e.downloadWithRoutes(ctx, job, settings, []downloadRoute{{client: client, label: "Verified public media route"}})
}
