package main

import (
	"context"
	"errors"
	"sync"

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

// Review identities are ephemeral and scoped to the owning application; no
// request credentials or source URLs form the map key. Each check has a
// cancellable context and its own UI event identity to prevent stale progress.
type scopedLinkCheck struct {
	session  string
	revision int
	cancel   context.CancelFunc
}

var scopedLinkChecks sync.Map // map[*App]*scopedLinkCheck
func (a *App) CheckPastedLinksInReview(links []string, session string, revision int) ([]downloader.PastedLinkRow, error) {
	if len(session) < 16 || len(session) > 80 || revision < 1 {
		return nil, errors.New("invalid review identity")
	}
	parent := a.ctx
	if parent == nil {
		parent = context.Background()
	}
	ctx, cancel := context.WithCancel(parent)
	current := &scopedLinkCheck{session: session, revision: revision, cancel: cancel}
	if old, found := scopedLinkChecks.Swap(a, current); found {
		old.(*scopedLinkCheck).cancel()
	}
	defer func() { cancel(); scopedLinkChecks.CompareAndDelete(a, current) }()
	var progress func(downloader.PastedLinkProgress)
	if a.ctx != nil {
		progress = func(e downloader.PastedLinkProgress) {
			if ctx.Err() == nil {
				wailsruntime.EventsEmit(parent, "downloads:review-link-checked", struct {
					Session  string                   `json:"session"`
					Revision int                      `json:"revision"`
					Index    int                      `json:"index"`
					Row      downloader.PastedLinkRow `json:"row"`
				}{session, revision, e.Index, e.Row})
			}
		}
	}
	return downloader.CheckPastedLinks(ctx, links, progress)
}
func (a *App) CancelPastedLinkCheck(session string, revision int) {
	if val, ok := scopedLinkChecks.Load(a); ok {
		current := val.(*scopedLinkCheck)
		if current.session == session && current.revision == revision {
			current.cancel()
		}
	}
}

func (a *App) AddReviewedDownloads(arg downloader.ReviewedDownloadsRequest) ([]string, error) {
	if err := a.waitForEngine(); err != nil {
		return nil, err
	}
	return a.engine.AddReviewedDownloads(arg)
}
