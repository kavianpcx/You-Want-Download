package main

import (
	"errors"

	"github.com/kavianpcx/You-Want-Download/internal/browserinbox"
	"github.com/kavianpcx/You-Want-Download/internal/downloader"
)

type BrowserCaptureOptions struct {
	Hold            bool   `json:"hold,omitempty"`
	Directory       string `json:"directory,omitempty"`
	FileName        string `json:"fileName,omitempty"`
	SHA256          string `json:"sha256,omitempty"`
	QueueID         string `json:"queueId,omitempty"`
	Priority        string `json:"priority,omitempty"`
	SpeedLimitKiB   int    `json:"speedLimitKiB,omitempty"`
	DuplicateAction string `json:"duplicateAction,omitempty"`
	Automatic       bool   `json:"automatic,omitempty"`
}

// ConfirmBrowserCapture is the sole admission path for a capture. The URL,
// evidence, and mode come from the durable native-host record; a renderer may
// choose only ordinary download options. A repeated confirmation returns the
// same durable receipt even if the corresponding history row was removed.
func (a *App) ConfirmBrowserCapture(id string, options BrowserCaptureOptions) (browserinbox.CaptureResult, error) {
	if err := a.waitForEngine(); err != nil {
		return browserinbox.CaptureResult{}, err
	}
	a.updateMu.Lock()
	defer a.updateMu.Unlock()
	state, err := browserinbox.CaptureStatus(id)
	if err != nil {
		return state, err
	}
	if state.State == "desktop" || state.State == "cancelled" || state.State == "browser" {
		return state, nil
	}
	c, err := browserinbox.CaptureIdentity(id)
	if err != nil {
		return state, err
	}
	if existing, ok := a.engine.BrowserCaptureReceipt(c); ok {
		return browserinbox.FinishCaptureReview(id, browserinbox.CaptureResult{State: "desktop", JobID: existing})
	}
	if _, err = browserinbox.LookupCapture(id); err != nil {
		if state.State == "accepting" {
			return browserinbox.FinishCaptureReview(id, browserinbox.CaptureResult{State: "browser"})
		}
		return state, err
	}
	if a.updateReady || a.updateInProgress || a.forceQuit.Load() {
		return state, errors.New("The download manager is restarting. Try again after it opens.")
	}
	if options.Automatic {
		if c.Mode != "automatic" {
			return state, errors.New("This capture requires an explicit confirmation.")
		}
		if options.Hold || options.Directory != "" || options.FileName != "" || options.SHA256 != "" || options.QueueID != "" || options.SpeedLimitKiB != 0 ||
			options.DuplicateAction != "" || options.Priority != "" && options.Priority != "normal" {
			return state, errors.New("Automatic captures use the existing default download settings.")
		}
	}
	if a.ctx == nil {
		return state, errors.New("Browser capture review is unavailable.")
	}
	proof, err := a.engine.VerifyBrowserCapture(a.ctx, c)
	if err != nil {
		if options.Automatic {
			released, releaseErr := browserinbox.ReleaseCaptureToBrowser(id)
			if releaseErr == nil {
				return released, err
			}
			return state, errors.Join(err, releaseErr)
		}
		if current, currentErr := browserinbox.CaptureStatus(id); currentErr == nil {
			return current, err
		}
		return state, err
	}
	state, err = browserinbox.ReserveCaptureReview(id)
	if err != nil || state.State != "accepting" {
		return state, err
	}
	job, err := a.engine.AddBrowserCapture(c, proof, downloader.AddRequest{
		Hold: options.Hold, Directory: options.Directory, FileName: options.FileName, SHA256: options.SHA256, QueueID: options.QueueID,
		Priority: options.Priority, SpeedLimitKiB: options.SpeedLimitKiB, DuplicateAction: options.DuplicateAction,
	})
	if err != nil {
		// Manual review can resolve duplicate/naming errors with the same
		// reservation. Closing it is an explicit terminal cancellation.
		// Automatic mode never loops or silently overrides a duplicate.
		if options.Automatic {
			released, releaseErr := browserinbox.FinishCaptureReview(id, browserinbox.CaptureResult{State: "browser"})
			if releaseErr == nil {
				return released, err
			}
			return state, errors.Join(err, releaseErr)
		}
		return state, err
	}
	return browserinbox.FinishCaptureReview(id, browserinbox.CaptureResult{State: "desktop", JobID: job})
}

func (a *App) CancelBrowserCapture(id string) (browserinbox.CaptureResult, error) {
	return a.declineBrowserCapture(id, "cancelled")
}
func (a *App) ReleaseBrowserCapture(id string) (browserinbox.CaptureResult, error) {
	return a.declineBrowserCapture(id, "browser")
}
func (a *App) declineBrowserCapture(id, state string) (browserinbox.CaptureResult, error) {
	if err := a.waitForEngine(); err != nil {
		return browserinbox.CaptureResult{}, err
	}
	a.updateMu.Lock()
	defer a.updateMu.Unlock()
	var result browserinbox.CaptureResult
	var err error
	if state == "browser" {
		result, err = browserinbox.ReleaseCaptureToBrowser(id)
	} else {
		result, err = browserinbox.CancelCaptureReview(id)
	}
	if err != nil || result.State != "accepting" {
		return result, err
	}
	c, err := browserinbox.CaptureIdentity(id)
	if err != nil {
		return result, err
	}
	if existing, ok := a.engine.BrowserCaptureReceipt(c); ok {
		return browserinbox.FinishCaptureReview(id, browserinbox.CaptureResult{State: "desktop", JobID: existing})
	}
	return browserinbox.FinishCaptureReview(id, browserinbox.CaptureResult{State: state})
}

// Call once in the primary app after history recovery, before opening inbox
// reviews. Child review processes never read/modify engine admission state.
func (a *App) recoverBrowserCaptures() error {
	if err := a.waitForEngine(); err != nil {
		return err
	}
	a.updateMu.Lock()
	defer a.updateMu.Unlock()
	return browserinbox.RecoverCaptureReviews(a.engine.BrowserCaptureReceipt)
}
