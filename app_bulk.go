package main

import (
	"context"
	"errors"

	"github.com/kavianpcx/You-Want-Download/internal/downloader"
	wailsruntime "github.com/wailsapp/wails/v2/pkg/runtime"
)

func (a *App) ReviewPastedLinks(input string) ([]downloader.PastedLinkRow, error) {
	return downloader.ReviewPastedLinks(input)
}

func (a *App) CheckPastedLinks(links []string) ([]downloader.PastedLinkRow, error) {
	ctx := a.ctx
	if ctx == nil {
		ctx = context.Background()
	}
	var progress func(downloader.PastedLinkProgress)
	if a.ctx != nil {
		progress = func(event downloader.PastedLinkProgress) {
			if ctx.Err() == nil {
				wailsruntime.EventsEmit(ctx, "downloads:pasted-link-checked", event)
			}
		}
	}
	return downloader.CheckPastedLinks(ctx, links, progress)
}

func (a *App) AddReviewedDownloads(arg downloader.ReviewedDownloadsRequest) ([]string, error) {
	if a.engine == nil {
		return nil, errors.New("engine not ready")
	}
	return a.engine.AddReviewedDownloads(arg)
}
