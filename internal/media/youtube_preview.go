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

var youtubeVideoID = regexp.MustCompile(`^[A-Za-z0-9_-]{11}$`)

// Public oEmbed provides preview fields only; it never admits a media plan.
func (r *Resolver) previewYouTube(ctx context.Context, res Result, u *url.URL) Result {
	if u.Scheme != "https" || u.User != nil || u.Port() != "" {
		return res
	}
	var id string
	switch u.Hostname() {
	case "youtu.be":
		id = strings.Trim(u.Path, "/")
	case "youtube.com", "www.youtube.com", "m.youtube.com":
		switch {
		case u.Path == "/watch":
			id = u.Query().Get("v")
		case strings.HasPrefix(u.Path, "/shorts/"):
			id = strings.TrimPrefix(u.Path, "/shorts/")
		}
	}
	if !youtubeVideoID.MatchString(id) {
		return res
	}

	previewCtx, cancel := context.WithTimeout(ctx, 6*time.Second)
	defer cancel()
	canonical := "https://www.youtube.com/watch?v=" + id
	endpoint := "https://www.youtube.com/oembed?" + url.Values{"url": {canonical}, "format": {"json"}}.Encode()
	req, err := http.NewRequestWithContext(previewCtx, http.MethodGet, endpoint, nil)
	if err != nil {
		return res
	}
	req.Header.Set("Accept", "application/json")
	client := *r.client
	client.Jar = nil
	client.CheckRedirect = func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }
	rsp, err := client.Do(req)
	if err != nil {
		return res
	}
	defer rsp.Body.Close()
	if rsp.StatusCode != http.StatusOK || contentType(rsp.Header) != "application/json" {
		return res
	}

	const limit = 64 << 10
	data, err := io.ReadAll(io.LimitReader(rsp.Body, limit+1))
	if err != nil || len(data) > limit {
		return res
	}
	var item struct {
		Provider string `json:"provider_name"`
		Title string `json:"title"`
		Creator string `json:"author_name"`
		Thumbnail string `json:"thumbnail_url"`
	}
	if json.Unmarshal(data, &item) != nil || item.Provider != "YouTube" || strings.TrimSpace(item.Title) == "" {
		return res
	}
	if res.Title == "" {
		res.Title = display(item.Title, 512)
	}
	if res.Creator == "" {
		res.Creator = display(item.Creator, 256)
	}
	if art, err := parseHTTP(item.Thumbnail); res.Thumbnail == "" && err == nil && art.Scheme == "https" && art.User == nil &&
		art.Port() == "" && art.Hostname() == "i.ytimg.com" && strings.HasPrefix(art.Path, "/vi/"+id+"/") &&
		art.RawQuery == "" && art.Fragment == "" && !r.options.DeferThumbnail {
		res.Thumbnail = imageData(previewCtx, &client, art.String())
	}
	return res
}
