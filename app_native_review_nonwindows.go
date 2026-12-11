//go:build !windows

package main

import (
	"context"
	"github.com/kavianpcx/You-Want-Download/internal/browserinbox"
)

func tryNativeReviewMode() bool                         { return false }
func (a *App) startNativeReviewInbox(_ context.Context) {}
func takeBrowserReviewLinks() ([]string, error)         { return browserinbox.Take() }
