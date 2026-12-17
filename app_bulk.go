package main

import (
	"context"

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
	if err := a.waitForEngine(); err != nil {
		return nil, err
	}
	return a.engine.AddReviewedDownloads(arg)
}
