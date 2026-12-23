package media

import (
	"context"
	"io"
	"net/http"
	"os"
	"strings"
	"testing"
)

func TestSpotifyPublicOEmbedOnly(t *testing.T) {
	const canonical = "https://open.spotify.com/episode/7makk4oTQel546B0PZlDM5"
	calls := 0
	r := NewResolver(Options{HTTPClient: &http.Client{Transport: roundTripFunc(func(req *http.Request) (*http.Response, error) {
		calls++
		if req.URL.Hostname() != "open.spotify.com" || req.URL.Path != "/oembed" || req.URL.Query().Get("url") != canonical || req.Header.Get("Authorization") != "" || req.Header.Get("Cookie") != "" {
			t.Fatal(req.URL, req.Header)
		}
		rsp := response(req, 200, "application/json", "")
		rsp.Body = io.NopCloser(strings.NewReader(`{"provider_name":"Spotify","title":"Public title","html":"<script>bad</script>","thumbnail_url":"http://127.0.0.1/private","formats":[{"downloadable":true,"url":"https://evil.example/stream"}]}`))
		return rsp, nil
	})}})
	r.run = func(context.Context, string, bool) ([]byte, error) {
		t.Fatal("Spotify invoked extractor")
		return nil, nil
	}
	got, err := r.Resolve(context.Background(), canonical+"?si=secret&other=tracking#private")
	if err != nil || calls != 1 || got.Status != StatusMetadata || got.Title != "Public title" || got.Thumbnail != "" || len(got.Items) != 0 || len(got.Formats) != 0 {
		t.Fatal(got, err, calls)
	}
	got, err = r.ResolveCollection(context.Background(), canonical)
	if err != nil || calls != 2 || len(got.Items) != 0 || got.CanResolveCollection {
		t.Fatal(got, err, calls)
	}
	// Only recognized canonical paths may perform public metadata requests.
	for _, raw := range []string{"https://spotify.link/secret", "https://open.spotify.com/track/x", "http://open.spotify.com/episode/7makk4oTQel546B0PZlDM5", "https://open.spotify.com:777/episode/7makk4oTQel546B0PZlDM5"} {
		got, err = r.Resolve(context.Background(), raw)
		if err != nil || got.Status != StatusMetadata || len(got.Formats) != 0 || calls != 2 {
			t.Fatal(got, err, calls)
		}
	}
}

func TestSpotifyNoMetadataOnServiceFailure(t *testing.T) {
	const raw = "https://open.spotify.com/episode/7makk4oTQel546B0PZlDM5"
	for _, code := range []int{302, 401, 404, 429, 503} {
		rr := NewResolver(Options{HTTPClient: &http.Client{Transport: roundTripFunc(func(req *http.Request) (*http.Response, error) {
			rsp := response(req, code, "application/json", "")
			if code == 302 {
				rsp.Header.Set("Location", "https://private.example/path")
			}
			return rsp, nil
		})}})
		got, err := rr.Resolve(context.Background(), raw)
		wantStatus := StatusMetadata
		if code == 429 || code >= 500 {
			wantStatus = StatusUnavailable
		}
		if err != nil || got.Status != wantStatus || got.Title != "" || len(got.Formats) != 0 || !strings.Contains(got.Message, "Audio downloading is not supported") {
			t.Fatal(code, got, err)
		}
	}
}

// This separate opt-in check uses the exact guarded resolver and Spotify's
// official documented public podcast example, not a stream and no cookies.
// Failure is an external/source-availability limitation, not a fake pass.
func TestLiveSpotifyPublicMetadataQA(t *testing.T) {
	if os.Getenv("YWD_LIVE_SPOTIFY_METADATA_QA") != "1" {
		t.Skip("live authorized public metadata QA not requested")
	}
	got, err := NewResolver(Options{}).Resolve(context.Background(), "https://open.spotify.com/episode/7makk4oTQel546B0PZlDM5")
	if err != nil || got.Status != StatusMetadata || !strings.Contains(got.Title, "My Path to Spotify") || len(got.Formats) != 0 || len(got.Items) != 0 {
		t.Fatalf("public metadata unavailable: title=%q status=%s %s %v", got.Title, got.Status, got.Message, err)
	}
	t.Logf("official public oEmbed title=%q artwork=%t; zero formats, no stream transfer", got.Title, got.Thumbnail != "")
}
