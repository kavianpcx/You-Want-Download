package media

import (
	"context"
	"encoding/json"
	"io"
	"net/http"
	"net/url"
	"regexp"
	"strings"
	"time"
)

// Only the documented public oEmbed endpoint is used. Do not execute returned
// HTML, fetch protected audio, retain credentials, or infer missing metadata.
// Strip query/fragment from the public item URI sent to Spotify.
var spotifyItemPath = regexp.MustCompile(`^/(?:intl-[a-zA-Z]{2}/)?(track|album|playlist|artist|episode|show)/([a-zA-Z0-9]{22})/?$`)

func (r *Resolver) resolveSpotify(ctx context.Context, res Result, u *url.URL) Result {
	res.Status = StatusMetadata
	res.Message = "Spotify public metadata is unavailable for this link. Open in Spotify. Audio downloading is not supported."
	if u.Scheme != "https" || u.Hostname() != "open.spotify.com" || !publicURL(u) {
		return res
	}
	m := spotifyItemPath.FindStringSubmatch(u.Path)
	if len(m) == 0 {
		return res
	}
	canonical := "https://open.spotify.com/" + m[1] + "/" + m[2]
	endpoint := "https://open.spotify.com/oembed?" + url.Values{"url": {canonical}}.Encode()
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, endpoint, nil)
	if err != nil {
		return res
	}
	req.Header.Set("Accept", "application/json")
	// The client is already public-IP guarded; further confine all metadata
	// redirects to the official endpoint and never follow arbitrary iframe URLs.
	c := *r.client
	c.Jar = nil
	c.CheckRedirect = func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }
	rsp, err := c.Do(req)
	if err != nil {
		res.Status = StatusUnavailable
		res.Message = "Public metadata temporarily unavailable. Audio downloading is not supported."
		return res
	}
	defer rsp.Body.Close()
	if rsp.StatusCode != 200 || rsp.Request == nil || rsp.Request.URL.Hostname() != "open.spotify.com" || rsp.Request.URL.Path != "/oembed" || contentType(rsp.Header) != "application/json" {
		if rsp.StatusCode == 429 || rsp.StatusCode >= 500 {
			res.Status = StatusUnavailable
			res.Message = "Public metadata temporarily unavailable. Audio downloading is not supported."
		}
		return res
	}
	b, err := io.ReadAll(io.LimitReader(rsp.Body, 65537))
	if err != nil {
		res.Status = StatusUnavailable
		res.Message = "Public metadata temporarily unavailable. Audio downloading is not supported."
		return res
	}
	if len(b) > 65536 {
		return res
	}
	var data struct {
		Title     string `json:"title"`
		Provider  string `json:"provider_name"`
		Thumbnail string `json:"thumbnail_url"`
	}
	if json.Unmarshal(b, &data) != nil || data.Provider != "Spotify" || strings.TrimSpace(data.Title) == "" {
		return res
	}
	res.Title = display(data.Title, 512)
	res.Message = "Spotify public title and optional artwork only. Artist, duration and collection items are not available through this metadata endpoint. Audio downloading is not supported."
	// Artwork is optional and sourced only from Spotify's documented CDN
	// families, decoded and bounded using the normal media image guard.
	if art, err := parseHTTP(data.Thumbnail); err == nil && art.Scheme == "https" && publicURL(art) && (belongs(art.Hostname(), "scdn.co") || belongs(art.Hostname(), "spotifycdn.com")) {
		if !r.options.DeferThumbnail {
			thumbCtx, cancel := context.WithTimeout(ctx, 4*time.Second)
			res.Thumbnail = imageData(thumbCtx, &c, data.Thumbnail)
			cancel()
		} // batch keeps a neutral metadata-only tile; no unnecessary CDN request
	}
	return res
}
