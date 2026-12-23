package media

// Wikimedia Commons public File pages are authoritative descriptions, not
// playlists. The official TimedMediaHandler API publishes playable sources:
// https://www.mediawiki.org/wiki/Extension:TimedMediaHandler/API
// https://github.com/wikimedia/mediawiki-extensions-TimedMediaHandler/blob/master/includes/WebVideoTranscode/WebVideoTranscode.php
// We use only exact public upload origin, codecs declared by the publisher,
// independent HEAD verification and the existing public-only transfer guard.
import (
	"context"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"math/big"
	"mime"
	"net/http"
	"net/url"
	"path"
	"strconv"
	"strings"
	"unicode"
)

func commonsTitle(u *url.URL) string {
	if !strings.EqualFold(u.Hostname(), "commons.wikimedia.org") {
		return ""
	}
	var name string
	if strings.HasPrefix(u.Path, "/wiki/") {
		name = strings.TrimPrefix(u.Path, "/wiki/")
	} else if u.Path == "/w/index.php" && u.Query().Get("action") == "" {
		name = u.Query().Get("title")
	}
	if len(name) <= 5 || len(name) > 1024 || !strings.EqualFold(name[:5], "File:") || strings.ContainsAny(name, "|#") || strings.IndexFunc(name, unicode.IsControl) >= 0 {
		return ""
	}
	return "File:" + strings.ReplaceAll(name[5:], "_", " ")
}

// The exact public Commons File API (observed hosted diagnostic 50995567609)
// appends three analytics parameters to original URLs. They identify the
// publisher page, not an authenticated or signed media representation.
// Strip only that literal, complete tuple; any other query is ineligible.
func commonsOriginalURL(raw string) (*url.URL, error) {
	u, e := parseHTTP(raw)
	if e != nil || !publicURL(u) || u.Scheme != "https" || u.Hostname() != "upload.wikimedia.org" ||
		!strings.HasPrefix(u.Path, "/wikipedia/commons/") || u.Fragment != "" || u.ForceQuery {
		return nil, fmt.Errorf("publisher original upload URL is not eligible")
	}
	if u.RawQuery == "" {
		return u, nil
	}
	expected := map[string]string{"utm_source": "commons.wikimedia.org", "utm_campaign": "imageinfo", "utm_content": "original"}
	seen := map[string]bool{}
	for _, field := range strings.Split(u.RawQuery, "&") {
		key, value, ok := strings.Cut(field, "=")
		if !ok || seen[key] || expected[key] == "" || expected[key] != value {
			return nil, fmt.Errorf("publisher original contains unsupported query parameters")
		}
		seen[key] = true
	}
	if len(seen) != len(expected) {
		return nil, fmt.Errorf("publisher original analytics tuple is incomplete")
	}
	u.RawQuery = ""
	return u, nil
}

// Accept only a publisher-provided thumbnail tied to the exact original path.
// Do not guess a poster URL, follow arbitrary provider metadata, or substitute
// a remote cover for the item. Existing imageData independently bounds and
// decodes the response; width and height here are only a metadata guard.
func commonsThumbnailURL(original *url.URL, raw, mediaType string, width, height int) string {
	if original == nil || raw == "" || width < 1 || height < 1 || width > 2048 || height > 2048 {
		return ""
	}
	if mediaType != "image/jpeg" && mediaType != "image/png" {
		return ""
	}
	thumb, err := parseHTTP(raw)
	if err != nil || thumb.Scheme != "https" || (thumb.Host != "upload.wikimedia.org" && thumb.Host != "thumb.wikimedia.org") ||
		!publicURL(thumb) || thumb.ForceQuery || thumb.Fragment != "" ||
		!strings.HasPrefix(original.Path, "/wikipedia/commons/") {
		return ""
	}

	// Live official API returns exactly these two publisher analytics fields for
	// generated video posters. Strip only that complete literal tuple; refuse
	// every other query (including credentials or duplicates).
	if thumb.RawQuery != "" {
		if thumb.RawQuery != "utm_source=commons.wikimedia.org&utm_campaign=imageinfo" &&
			thumb.RawQuery != "utm_campaign=imageinfo&utm_source=commons.wikimedia.org" {
			return ""
		}
		thumb.RawQuery = ""
	}
	expected := "/wikipedia/commons/thumb/" + strings.TrimPrefix(original.Path, "/wikipedia/commons/") + "/"
	name, ok := strings.CutPrefix(thumb.Path, expected)
	if !ok || name == "" || strings.Contains(name, "/") || path.Clean(thumb.Path) != thumb.Path {
		return ""
	}
	ext := strings.ToLower(path.Ext(name))
	if mediaType == "image/jpeg" && ext != ".jpg" && ext != ".jpeg" || mediaType == "image/png" && ext != ".png" {
		return ""
	}
	return thumb.String()
}

type commonsSource struct {
	Src       string  `json:"src"`
	Type      string  `json:"type"`
	Width     int     `json:"width"`
	Height    int     `json:"height"`
	Bandwidth float64 `json:"bandwidth"`
	Key       string  `json:"transcodekey"`
}

func commonsFormat(d commonsSource, original string, size int64) (extractorFormat, bool) {
	u, e := parseHTTP(d.Src)
	if e != nil || !publicURL(u) || u.Scheme != "https" || u.Hostname() != "upload.wikimedia.org" || !strings.HasPrefix(u.Path, "/wikipedia/commons/") || u.RawQuery != "" || u.Fragment != "" {
		return extractorFormat{}, false
	}
	t, params, e := mime.ParseMediaType(d.Type)
	if e != nil || isManifest(t) {
		return extractorFormat{}, false
	}
	origin, e := parseHTTP(original)
	if e != nil || origin.Scheme != "https" || origin.Hostname() != "upload.wikimedia.org" ||
		!strings.HasPrefix(origin.Path, "/wikipedia/commons/") || origin.RawQuery != "" || origin.Fragment != "" {
		return extractorFormat{}, false
	}
	if d.Src != original {
		rel := strings.TrimPrefix(origin.Path, "/wikipedia/commons/")
		expected := "/wikipedia/commons/transcoded/" + rel + "/" + path.Base(origin.Path) + "."
		if !strings.HasPrefix(u.Path, expected) || strings.Contains(strings.TrimPrefix(u.Path, expected), "/") {
			return extractorFormat{}, false
		}
	}
	ext := strings.TrimPrefix(strings.ToLower(path.Ext(u.Path)), ".")
	if !map[string]bool{"ogv": true, "ogg": true, "oga": true, "opus": true, "webm": true, "mp4": true, "m4a": true, "mp3": true, "flac": true, "wav": true}[ext] {
		return extractorFormat{}, false
	}
	v, a := "none", "none"
	codecs := strings.Split(params["codecs"], ",")
	for _, raw := range codecs {
		c := strings.ToLower(strings.TrimSpace(raw))
		switch {
		case c == "theora" || c == "vp8" || c == "vp9" || strings.HasPrefix(c, "vp09") || strings.HasPrefix(c, "av01") || strings.HasPrefix(c, "avc1") || strings.HasPrefix(c, "avc3"):
			if v != "none" {
				return extractorFormat{}, false
			}
			v = c
		case c == "vorbis" || c == "opus" || c == "mp3" || c == "flac" || strings.HasPrefix(c, "mp4a"):
			if a != "none" {
				return extractorFormat{}, false
			}
			a = c
		default:
			return extractorFormat{}, false
		}
	}
	if (strings.HasPrefix(t, "video/") && v == "none") || (strings.HasPrefix(t, "audio/") && (a == "none" || v != "none")) || (!strings.HasPrefix(t, "video/") && !strings.HasPrefix(t, "audio/")) {
		return extractorFormat{}, false
	}
	id := d.Key
	if d.Src == original {
		id = "original"
	} else {
		size = 0
	}
	if id == "" {
		return extractorFormat{}, false
	}
	return extractorFormat{ID: id, URL: d.Src, Extension: ext, Protocol: "https", Vcodec: v, Acodec: a, Width: d.Width, Height: d.Height, Bitrate: scalar(d.Bandwidth) / 1000, Filesize: size}, true
}
func (r *Resolver) resolveCommons(ctx context.Context, res Result, u *url.URL) Result {
	res.Status = StatusUnavailable
	res.Message = "Wikimedia Commons media information is unavailable."
	if u.Scheme != "https" {
		return res
	}
	title := commonsTitle(u)
	values := url.Values{"action": {"query"}, "format": {"json"}, "formatversion": {"2"}, "prop": {"videoinfo|imageinfo"}, "iiprop": {"url|size|sha1"}, "iilimit": {"1"}, "viprop": {"url|size|mime|derivatives|thumbmime"}, "viurlwidth": {"384"}, "titles": {title}, "vilimit": {"1"}}
	req, e := http.NewRequestWithContext(ctx, http.MethodGet, "https://commons.wikimedia.org/w/api.php?"+values.Encode(), nil)
	if e != nil {
		return res
	}
	req.Header.Set("Accept", "application/json")
	req.Header.Set("User-Agent", "YouWantDownload/0.6.2 (https://github.com/kavianpcx/You-Want-Download)")
	rsp, e := r.client.Do(req)
	if e != nil {
		return res
	}
	defer rsp.Body.Close()
	if rsp.StatusCode != 200 || rsp.Request == nil || rsp.Request.URL.Hostname() != "commons.wikimedia.org" || rsp.Request.URL.Scheme != "https" || contentType(rsp.Header) != "application/json" {
		return res
	}
	body, e := io.ReadAll(io.LimitReader(rsp.Body, (2<<20)+1))
	if e != nil || len(body) > 2<<20 {
		return res
	}
	var data struct {
		Query struct {
			Pages []struct {
				PageID  int64  `json:"pageid"`
				Title   string `json:"title"`
				NS      int    `json:"ns"`
				Missing bool   `json:"missing"`
				Images  []struct {
					URL  string `json:"url"`
					Size int64  `json:"size"`
					SHA1 string `json:"sha1"`
				} `json:"imageinfo"`
				Videos []struct {
					URL         string          `json:"url"`
					Size        int64           `json:"size"`
					MIME        string          `json:"mime"`
					Width       int             `json:"width"`
					Height      int             `json:"height"`
					Duration    float64         `json:"duration"`
					ThumbURL    string          `json:"thumburl"`
					ThumbMIME   string          `json:"thumbmime"`
					ThumbWidth  int             `json:"thumbwidth"`
					ThumbHeight int             `json:"thumbheight"`
					Sources     []commonsSource `json:"derivatives"`
				} `json:"videoinfo"`
			} `json:"pages"`
		} `json:"query"`
	}
	if json.Unmarshal(body, &data) != nil || len(data.Query.Pages) != 1 {
		return res
	}
	p := data.Query.Pages[0]
	if p.Missing || p.NS != 6 || p.PageID <= 0 || len(p.Videos) != 1 || !strings.EqualFold(strings.ReplaceAll(p.Title, "_", " "), title) {
		return res
	}
	vi := p.Videos[0]
	original, e := commonsOriginalURL(vi.URL)
	if e != nil || !strings.EqualFold(strings.ReplaceAll(path.Base(original.Path), "_", " "), strings.TrimPrefix(p.Title, "File:")) {
		return res
	}
	canonicalOriginal := original.String()
	info := extractorInfo{ID: strconv.FormatInt(p.PageID, 10), Title: strings.TrimPrefix(p.Title, "File:"), Duration: vi.Duration}
	// File name is the title, not a second extension in the generated output.
	info.Title = strings.TrimSuffix(info.Title, path.Ext(info.Title))
	info.Thumbnail = commonsThumbnailURL(original, vi.ThumbURL, vi.ThumbMIME, vi.ThumbWidth, vi.ThumbHeight)
	for _, d := range vi.Sources {
		if len(info.Formats) >= 18 {
			break
		}
		// Normalize the original record when the publisher repeats its
		// analytics-decorated URL; derivative URLs must remain query-free.
		if candidate, err := commonsOriginalURL(d.Src); err == nil && candidate.String() == canonicalOriginal {
			d.Src = canonicalOriginal
		}
		if f, ok := commonsFormat(d, canonicalOriginal, vi.Size); ok {
			info.Formats = append(info.Formats, f)
		}
	}
	originalProbe := "publisher declared original codec metadata"
	hasOriginal := false
	for _, f := range info.Formats {
		if f.ID == "original" {
			hasOriginal = true
			break
		}
	}
	if !hasOriginal {
		if f, reason := r.probeCommonsOggOriginal(ctx, original, vi.Size, vi.Width, vi.Height, vi.MIME); reason == "" {
			info.Formats = append([]extractorFormat{f}, info.Formats...)
			originalProbe = "original Ogg codec identification verified"
		} else {
			originalProbe = reason
		}
	}
	res = r.fromInfo(ctx, res, info, false)
	// Only the publisher's matching original file has a content identity.
	// Derivatives, missing/invalid digest, and inconsistent metadata still retain
	// their pre-existing immediate options but are never eligible for delay.
	if plan, ok := res.plans["original"]; ok && len(p.Images) == 1 && u.RawQuery == "" && u.Fragment == "" && u.User == nil && u.Host == "commons.wikimedia.org" {
		image := p.Images[0]
		published, err := commonsOriginalURL(image.URL)
		digest := normalizePublisherSHA1(image.SHA1)
		if err == nil && published.String() == canonicalOriginal && plan.URL == canonicalOriginal && image.Size > 0 && image.Size == vi.Size && image.Size == plan.SizeBytes && digest != "" {
			plan.PublisherSHA1 = digest
			res.plans["original"] = plan
			for i := range res.Formats {
				if res.Formats[i].ID == "original" {
					res.Formats[i].CanHold = true
				}
			}
		}
	}

	if len(res.Formats) == 0 {
		res.Message = fmt.Sprintf("Publisher reported %d representations; no independently identified progressive format (%s).", len(vi.Sources), originalProbe)
	}
	return res
}

// MediaWiki's imageinfo exposes publisher SHA1 in hex. Strictly accept a
// 31-digit base36 MediaWiki storage representation as well (canonicalized
// to the same 160-bit hex). This is publisher content identity, not a signature.
func normalizePublisherSHA1(raw string) string {
	raw = strings.ToLower(raw)
	if len(raw) == 40 {
		if b, err := hex.DecodeString(raw); err == nil && len(b) == 20 && strings.Trim(raw, "0") != "" {
			return raw
		}
		return ""
	}
	if len(raw) != 31 {
		return ""
	}
	for _, c := range raw {
		if !(c >= '0' && c <= '9' || c >= 'a' && c <= 'z') {
			return ""
		}
	}
	n, ok := new(big.Int).SetString(raw, 36)
	if !ok || n.Sign() <= 0 || n.BitLen() > 160 {
		return ""
	}
	return fmt.Sprintf("%040x", n)
}
