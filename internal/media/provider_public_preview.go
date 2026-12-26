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

// Official public oEmbed routes are for preview metadata only. In particular,
// a TikTok embed or a SoundCloud streaming URL is not a downloadable original.
// Do not execute returned markup, follow a redirect, or send query credentials.
var (
 soundCloudPublicPath = regexp.MustCompile(`^/[A-Za-z0-9_-]+/(?:sets/)?[A-Za-z0-9_-]+/?$`)
 vimeoPublicPath = regexp.MustCompile(`^/[0-9]{1,15}/?$`)
 tikTokPublicPath = regexp.MustCompile(`^/@[A-Za-z0-9_.-]+/video/[0-9]{10,25}/?$`)
)

type publicPreviewRoute struct {
 endpoint, canonical, provider, artworkDomain string
}
func publicProviderPreview(res Result, u *url.URL) (publicPreviewRoute, bool) {
 if u == nil || u.Scheme != "https" || u.User != nil || u.Port() != "" || u.RawPath != "" || u.Opaque != "" {
  return publicPreviewRoute{}, false
 }
 h, p := u.Hostname(), strings.TrimSuffix(u.Path, "/")
 switch res.Source {
 case "soundcloud":
  if (h == "soundcloud.com" || h == "www.soundcloud.com") && soundCloudPublicPath.MatchString(p) {
   return publicPreviewRoute{"https://soundcloud.com/oembed", "https://soundcloud.com"+p, "SoundCloud", "sndcdn.com"}, true
  }
 case "vimeo":
  if (h == "vimeo.com" || h == "www.vimeo.com") && vimeoPublicPath.MatchString(p) {
   return publicPreviewRoute{"https://vimeo.com/api/oembed.json", "https://vimeo.com"+p, "Vimeo", "vimeocdn.com"}, true
  }
 case "tiktok":
  if (h == "www.tiktok.com" || h == "tiktok.com") && tikTokPublicPath.MatchString(p) {
   return publicPreviewRoute{"https://www.tiktok.com/oembed", "https://www.tiktok.com"+p, "TikTok", "tiktokcdn.com"}, true
  }
 }
 return publicPreviewRoute{}, false
}

func (r *Resolver) previewPublicProvider(ctx context.Context, res Result, u *url.URL) Result {
 route, ok := publicProviderPreview(res, u)
 if !ok { return res }
 reqCtx, cancel := context.WithTimeout(ctx, 6*time.Second)
 defer cancel()
 query := url.Values{"url": {route.canonical}}
 if res.Source == "soundcloud" { query.Set("format", "json") }
 req, err := http.NewRequestWithContext(reqCtx, http.MethodGet, route.endpoint+"?"+query.Encode(), nil)
 if err != nil { return res }
 req.Header.Set("Accept","application/json")
 req.Header.Set("User-Agent","YouWantDownload/0.6.4 (https://github.com/kavianpcx/You-Want-Download)")
 c := *r.client
 c.Jar = nil
 c.CheckRedirect = func(*http.Request, []*http.Request) error {return http.ErrUseLastResponse}
 rsp, err := c.Do(req)
 if err != nil { return res }
 defer rsp.Body.Close()
 if rsp.StatusCode != http.StatusOK || contentType(rsp.Header) != "application/json" {
  return res
 }
 const limit = 64 << 10
 data, err := io.ReadAll(io.LimitReader(rsp.Body, limit+1))
 if err != nil || len(data) > limit { return res }
 var fields struct {
  Provider string `json:"provider_name"`
  Title string `json:"title"`
  Creator string `json:"author_name"`
  Thumbnail string `json:"thumbnail_url"`
  Duration float64 `json:"duration"`
 }
 if json.Unmarshal(data, &fields) != nil || fields.Provider != route.provider {
  return res
 }
 // Current TikTok oEmbed may provide only embed data. Never invent a title,
 // duration or creator if the public endpoint omits those fields.
 if res.Title == "" { res.Title = display(fields.Title, 512) }
 if res.Creator == "" { res.Creator = display(fields.Creator, 256) }
 if res.DurationSeconds == 0 { res.DurationSeconds = scalar(fields.Duration) }
 if res.Source == "tiktok" && res.Title != "" {
  res.Message = "Metadata is available, but no independently downloadable format has been verified."
 }
 if art, err := parseHTTP(fields.Thumbnail); err == nil && art.Scheme == "https" && art.Port() == "" &&
  art.User == nil && art.Fragment == "" && publicURL(art) && belongs(art.Hostname(),route.artworkDomain) &&
  !r.options.DeferThumbnail && res.Thumbnail == "" && res.thumbnailSource == "" {
   res.Thumbnail = imageData(reqCtx,&c,art.String())
 }
 return res
}
