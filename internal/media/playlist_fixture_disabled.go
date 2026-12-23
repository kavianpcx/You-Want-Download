//go:build !ywd_playlist_qa

package media

import (
	"context"
	"net/http"
)

// Ordinary/public builds cannot activate or contain the deterministic QA provider.
func playlistFixtureResolve(context.Context, Result, bool) (Result, bool) { return Result{}, false }
func playlistFixtureTransport(base http.RoundTripper) http.RoundTripper   { return base }
