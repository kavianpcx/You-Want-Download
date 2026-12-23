package main

import (
	"context"
	"testing"
)

func TestPastedCheckCancellationRequiresExactReviewIdentity(t *testing.T) {
	a := &App{}
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	defer scopedLinkChecks.Delete(a)
	scopedLinkChecks.Store(a, &scopedLinkCheck{session: "current-review-session", revision: 7, cancel: cancel})
	a.CancelPastedLinkCheck("old-review-session", 7)
	a.CancelPastedLinkCheck("current-review-session", 6)
	if ctx.Err() != nil {
		t.Fatal("obsolete cancellation canceled the current review")
	}
	a.CancelPastedLinkCheck("current-review-session", 7)
	if ctx.Err() == nil {
		t.Fatal("current cancellation was ignored")
	}
	if _, err := a.CheckPastedLinksInReview([]string{"https://example.test/fixture"}, "short", 7); err == nil {
		t.Fatal("invalid review identity accepted")
	}
	if _, err := a.CheckPastedLinksInReview([]string{"https://example.test/fixture"}, "current-review-session", 0); err == nil {
		t.Fatal("invalid review revision accepted")
	}
}
