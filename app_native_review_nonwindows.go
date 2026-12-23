//go:build !windows

package main

import (
	"context"
	"github.com/kavianpcx/You-Want-Download/internal/browserinbox"
)

func tryNativeReviewMode() bool                         { return false }
func (a *App) startNativeReviewInbox(_ context.Context) {}
func takeBrowserReviewLinks() ([]string, error)         { return browserinbox.Take() }

func (a *App) TakeBrowserReview() (browserinbox.CaptureReview, error) {
	if !a.captureRecovered.Load() {
		return browserinbox.CaptureReview{}, nil
	}
	return browserinbox.TakeCaptureReview()
}
