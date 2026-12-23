package media

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"io"
	"math"
	"net/http"
	"net/url"
	"os"
	"os/exec"
	"path/filepath"
	"sort"
	"strings"
	"sync"
	"time"
	"unicode"
)

// Options deliberately do not discover or install a helper automatically.
// ExtractorPath must name an absolute path to a trusted standalone yt-dlp
// executable explicitly enabled by the user. No Python packages or JS runtimes
// are installed. HTTPClient is only for a trusted, route-aware, non-authenticated
// transport; nil selects the protected public-only transport. The app must not
// use the optional helper when explicit custom transfer routing cannot be honored.
type Options struct {
	ExtractorPath string
	HTTPClient    *http.Client
	Timeout       time.Duration
	// EnableGeneric opts in to generic extraction of public web pages. By
	// default only the recognized adapters are queried; direct files are not.
	EnableGeneric bool
	// DirectPlanSupported may be true only when the caller can enforce a
	// durable public-only transfer guard on every actual download request.
	// A metadata HEAD does not secure subsequent GETs. Without that integration
	// formats are listed for information, never offered as ready downloads.
	DirectPlanSupported bool
	// DeferThumbnail keeps only the backend-owned artwork URL for lazy batch display.
	DeferThumbnail bool
}

type Resolver struct {
	options Options
	client  *http.Client
	run     func(context.Context, string, bool) ([]byte, error)
}

func NewResolver(options Options) *Resolver {
	c := options.HTTPClient
	if c == nil {
		c = defaultHTTPClient()
	}
	if options.Timeout <= 0 || options.Timeout > 45*time.Second {
		options.Timeout = 25 * time.Second
	}
	r := &Resolver{options: options, client: c}
	r.run = r.extract
	return r
}
func (r *Resolver) Resolve(ctx context.Context, raw string) (Result, error) {
	return r.resolve(ctx, raw, false)
}

// ResolveCollection is an explicit user choice. It lists at most 1000 entries for
// review and never downloads or starts all entries. Each chosen entry should
// then be independently resolved by Resolve before accepting a download.
func (r *Resolver) ResolveCollection(ctx context.Context, raw string) (Result, error) {
	return r.resolve(ctx, raw, true)
}
func (r *Resolver) resolve(parent context.Context, raw string, wantCollection bool) (Result, error) {
	res := Classify(raw)
	if res.Kind == KindInvalid || res.Kind == KindDirect {
		return res, nil
	}
	if err := parent.Err(); err != nil {
		return res, err
	}
	ctx, cancel := context.WithTimeout(parent, r.options.Timeout)
	defer cancel()
	u, e := parseHTTP(res.URL)
	if e != nil {
		return res, e
	}
	if fixture, ok := playlistFixtureResolve(ctx, res, wantCollection); ok {
		return fixture, parent.Err()
	}
	if res.Source == "spotify" {
		return r.resolveSpotify(ctx, res, u), parent.Err()
	}
	if !publicURL(u) {
		res.Status = StatusUnsupported
		res.Message = "Media resolution is limited to public HTTP(S) sources. You may use the normal file download workflow."
		return res, nil
	}
	if res.Source == "wikimedia" {
		return r.resolveCommons(ctx, res, u), parent.Err()
	}
	if res.Source == "web" && res.Kind == KindWeb {
		// An ordinary extensionless file is identified by its response metadata;
		// the user can always skip identification and use the normal Add URL flow.
		h, code, err := requestHead(ctx, r.client, res.URL)
		if err == nil && code >= 200 && code < 300 {
			t := contentType(h)
			disposition := strings.ToLower(h.Get("Content-Disposition"))
			if !isManifest(t) && (strings.Contains(disposition, "attachment") || t != "" && !strings.Contains(t, "html") && !strings.Contains(t, "xhtml")) {
				res.Kind = KindDirect
				res.Status = StatusDirect
				res.Message = "Use the normal file download workflow."
				return res, nil
			}
			if isManifest(t) {
				res.Kind = KindLive
				res.Status = StatusPartial
				res.Message = "Stream manifests require a supported media processing adapter."
				return res, nil
			}
		} else if err == nil && (code == 401 || code == 403) {
			res.Kind = KindRestricted
			res.Status = StatusRestricted
			res.Message = "This source requires authorized access."
			return res, nil
		}
		if !r.options.EnableGeneric {
			res.Status = StatusUnsupported
			res.Message = "No downloadable media could be identified. Use a direct file link or open the source in your browser."
			return res, parent.Err()
		}
	}
	if r.options.ExtractorPath == "" {
		res.Status = StatusPartial
		res.Message = "Media metadata requires a trusted local resolver. No download has started."
		return res, nil
	}
	if u.Scheme != "https" {
		res.Status = StatusUnsupported
		res.Message = "Media extraction requires an HTTPS source."
		return res, nil
	}
	collection := wantCollection || res.Kind == KindPlaylist || res.Kind == KindAlbum || res.Kind == KindCollection && !res.CanResolveCollection && res.Source != "internet-archive"
	rawData, e := r.run(ctx, res.URL, collection)
	if e != nil {
		if parent.Err() != nil {
			return res, parent.Err()
		}
		if errors.Is(e, errAccess) {
			res.Status = StatusRestricted
			res.Kind = KindRestricted
			res.Message = "This source requires authorized access."
		} else if errors.Is(e, errRateLimited) {
			res.Status = StatusUnavailable
			res.Message = "The source is rate limiting requests. Wait before retrying."
		} else if errors.Is(e, context.DeadlineExceeded) || errors.Is(ctx.Err(), context.DeadlineExceeded) {
			res.Status = StatusUnavailable
			res.Message = "Media inspection timed out. Retry when the source responds."
		} else if errors.Is(e, errUnsupportedSource) {
			res.Status = StatusUnsupported
			res.Message = "This source is not supported by the configured resolver. Open the source instead."
		} else {
			res.Status = StatusUnavailable
			res.Message = "Media information is unavailable. Check the trusted resolver or retry later."
			if res.Source == "youtube" || res.Source == "youtube-music" {
				res.Message = "YouTube media is unavailable with this restricted resolver. Full YouTube support requires a reviewed local JavaScript runtime and challenge solver; neither is enabled. Open the source instead."
			}
		}
		return res, nil
	}
	var info extractorInfo
	if e = json.Unmarshal(rawData, &info); e != nil {
		res.Status = StatusUnavailable
		res.Message = "The resolver returned invalid media information."
		return res, nil
	}
	res = r.fromInfo(ctx, res, info, collection)
	if parent.Err() != nil {
		return res, parent.Err()
	}
	return res, nil
}

var errAccess = errors.New("media access restricted")
var errRateLimited = errors.New("media source rate limited")
var errUnsupportedSource = errors.New("media source unsupported")

// Use a limited buffer and fail the command if it emits excessive metadata.
type outputBuffer struct {
	bytes.Buffer
	limit int
}

func (b *outputBuffer) Write(p []byte) (int, error) {
	if len(p) > b.limit-b.Len() {
		return 0, errors.New("extractor output exceeded limit")
	}
	return b.Buffer.Write(p)
}

func (r *Resolver) extract(ctx context.Context, raw string, collection bool) ([]byte, error) {
	bin := r.options.ExtractorPath
	if !filepath.IsAbs(bin) {
		return nil, errors.New("resolver path must be absolute")
	}
	info, e := os.Stat(bin)
	if e != nil || !info.Mode().IsRegular() {
		return nil, errors.New("resolver is unavailable")
	}
	proxy, closeProxy, e := extractorProxy(ctx)
	if e != nil {
		return nil, e
	}
	defer closeProxy()
	dir, e := os.MkdirTemp("", "ywd-media-resolve-")
	if e != nil {
		return nil, e
	}
	defer os.RemoveAll(dir)
	args := extractorArgs(raw, proxy, collection)
	cmd := exec.CommandContext(ctx, bin, args...)
	configureCommand(cmd)
	cmd.Dir = dir
	// Restrict the environment to OS basics necessary for a standalone executable.
	// Do not inherit auth tokens, proxy credentials, PYTHONPATH, netrc paths or
	// user tool configuration locations. Empty temporary home also blocks config.
	cmd.Env = extractorEnvironment(dir)
	out := outputBuffer{limit: 8 << 20}
	diag := outputBuffer{limit: 64 << 10}
	cmd.Stdout = &out
	cmd.Stderr = &diag
	e = runConfigured(cmd)
	if e != nil {
		if ctx.Err() != nil {
			return nil, ctx.Err()
		}
		d := strings.ToLower(diag.String())
		if strings.Contains(d, "login required") || strings.Contains(d, "sign in") || strings.Contains(d, "private video") || strings.Contains(d, "paywall") || strings.Contains(d, "drm protected") {
			return nil, errAccess
		}
		if strings.Contains(d, "http error 429") || strings.Contains(d, "too many requests") {
			return nil, errRateLimited
		}
		if strings.Contains(d, "unsupported url") {
			return nil, errUnsupportedSource
		}
		return nil, errors.New("trusted media resolver failed")
	}
	return out.Bytes(), nil
}
func extractorArgs(raw, proxy string, collection bool) []string {
	args := []string{"--ignore-config", "--no-config-locations", "--no-plugin-dirs", "--no-cookies", "--no-cookies-from-browser", "--no-cache-dir", "--no-js-runtimes", "--no-remote-components", "--no-mark-watched", "--default-search", "error", "--simulate", "--skip-download", "--dump-single-json", "--socket-timeout", "7", "--retries", "0", "--extractor-retries", "0", "--proxy", proxy, "--no-wait-for-video"}
	if collection {
		args = append(args, "--flat-playlist", "--playlist-end", "1001")
	} else {
		args = append(args, "--no-playlist")
	}
	return append(args, "--", raw)
}
func extractorEnvironment(dir string) []string {
	env := []string{"HOME=" + dir, "USERPROFILE=" + dir, "APPDATA=" + dir, "LOCALAPPDATA=" + dir, "XDG_CONFIG_HOME=" + dir, "XDG_CACHE_HOME=" + dir, "TMPDIR=" + dir, "TMP=" + dir, "TEMP=" + dir, "PYTHONNOUSERSITE=1", "PYTHONUTF8=1"}
	for _, name := range []string{"SystemRoot", "WINDIR", "SystemDrive", "LANG", "LC_ALL"} {
		if s := os.Getenv(name); s != "" {
			env = append(env, name+"="+s)
		}
	}
	return env
}

type extractorInfo struct {
	Type              string                         `json:"_type"`
	Title             string                         `json:"title"`
	ID                string                         `json:"id"`
	Album             string                         `json:"album"`
	TrackNumber       int                            `json:"track_number"`
	UploadDate        string                         `json:"upload_date"`
	ReleaseDate       string                         `json:"release_date"`
	Subtitles         map[string][]extractorSubtitle `json:"subtitles"`
	AutomaticCaptions map[string][]extractorSubtitle `json:"automatic_captions"`
	Chapters          []extractorChapter             `json:"chapters"`
	Uploader          string                         `json:"uploader"`
	Channel           string                         `json:"channel"`
	Artist            string                         `json:"artist"`
	Thumbnail         string                         `json:"thumbnail"`
	Duration          float64                        `json:"duration"`
	Live              bool                           `json:"is_live"`
	LiveStatus        string                         `json:"live_status"`
	Availability      string                         `json:"availability"`
	DRM               bool                           `json:"has_drm"`
	Formats           []extractorFormat              `json:"formats"`
	Entries           []extractorEntry               `json:"entries"`
	PlaylistCount     int                            `json:"playlist_count"`
	extractorFormat
}
type extractorFormat struct {
	ID             string            `json:"format_id"`
	URL            string            `json:"url"`
	Extension      string            `json:"ext"`
	Protocol       string            `json:"protocol"`
	Vcodec         string            `json:"vcodec"`
	Acodec         string            `json:"acodec"`
	Width          int               `json:"width"`
	Height         int               `json:"height"`
	FPS            float64           `json:"fps"`
	Language       string            `json:"language"`
	FormatNote     string            `json:"format_note"`
	Bitrate        float64           `json:"tbr"`
	AudioBitrate   float64           `json:"abr"`
	Filesize       int64             `json:"filesize"`
	FilesizeApprox int64             `json:"filesize_approx"`
	HasDRM         any               `json:"has_drm"`
	Fragments      []json.RawMessage `json:"fragments"`
	Headers        map[string]string `json:"http_headers"`
}
type extractorEntry struct {
	ID           string  `json:"id"`
	Title        string  `json:"title"`
	URL          string  `json:"url"`
	WebpageURL   string  `json:"webpage_url"`
	Duration     float64 `json:"duration"`
	Availability string  `json:"availability"`
	Artist       string  `json:"artist"`
	Creator      string  `json:"uploader"`
	Album        string  `json:"album"`
}
type extractorSubtitle struct {
	Name string `json:"name"`
}
type extractorChapter struct {
	Title string  `json:"title"`
	Start float64 `json:"start_time"`
	End   float64 `json:"end_time"`
}

func display(s string, max int) string {
	clean := strings.Map(func(r rune) rune {
		if unicode.IsControl(r) || unicode.In(r, unicode.Cf) {
			return ' '
		}
		return r
	}, s)
	chars := []rune(strings.TrimSpace(clean))
	if len(chars) > max {
		chars = chars[:max]
	}
	return string(chars)
}
func scalar(n float64) float64 {
	if math.IsNaN(n) || math.IsInf(n, 0) || n < 0 {
		return 0
	}
	return n
}
func (r *Resolver) fromInfo(ctx context.Context, res Result, info extractorInfo, collection bool) Result {
	res.Title = display(info.Title, 512)
	res.Creator = display(info.Artist, 160)
	if res.Creator == "" {
		res.Creator = display(info.Channel, 160)
	}
	if res.Creator == "" {
		res.Creator = display(info.Uploader, 160)
	}
	res.DurationSeconds = scalar(info.Duration)
	res.MediaID = display(info.ID, 192)
	res.Album = display(info.Album, 256)
	res.TrackNumber = max(0, info.TrackNumber)
	res.Date = validDate(info.ReleaseDate)
	if res.Date == "" {
		res.Date = validDate(info.UploadDate)
	}
	for _, group := range []struct {
		list      map[string][]extractorSubtitle
		automatic bool
	}{{info.Subtitles, false}, {info.AutomaticCaptions, true}} {
		keys := make([]string, 0, len(group.list))
		for key := range group.list {
			keys = append(keys, key)
		}
		sort.Strings(keys)
		for _, key := range keys {
			if len(res.SubtitleLanguages) >= 200 {
				break
			}
			if len(group.list[key]) == 0 {
				continue
			}
			res.SubtitleLanguages = append(res.SubtitleLanguages, SubtitleLanguage{Language: display(key, 48), Label: display(group.list[key][0].Name, 100), Automatic: group.automatic})
		}
	}
	for _, c := range info.Chapters {
		if len(res.Chapters) >= 500 {
			break
		}
		if c.Start < 0 || c.End <= c.Start || math.IsNaN(c.Start) || math.IsNaN(c.End) || math.IsInf(c.Start, 0) || math.IsInf(c.End, 0) || res.DurationSeconds > 0 && c.End > res.DurationSeconds+1 {
			continue
		}
		res.Chapters = append(res.Chapters, Chapter{Title: display(c.Title, 200), StartSeconds: c.Start, EndSeconds: c.End})
	}

	if info.DRM || info.Availability == "private" || info.Availability == "premium_only" || info.Availability == "subscriber_only" || info.Availability == "needs_auth" {
		res.Kind = KindRestricted
		res.Status = StatusRestricted
		res.Message = "Protected or restricted media cannot be downloaded by this resolver."
		return res
	}
	if info.Live || info.LiveStatus == "is_live" || info.LiveStatus == "is_upcoming" {
		res.Kind = KindLive
		res.Status = StatusMetadata
		res.Message = "Live media requires a recording adapter that is not available."
		return res
	}
	if info.Type == "playlist" || info.Type == "multi_video" || len(info.Entries) > 0 {
		if res.Kind != KindAlbum && res.Kind != KindCollection {
			res.Kind = KindPlaylist
		}
		res.Status = StatusMetadata
		res.Message = "Collection identified. Resolve each selected item before downloading."
		res.CanResolveCollection = true
		res.CollectionCount = max(0, info.PlaylistCount)
		res.EnumeratedCount = min(1000, len(info.Entries))
		if len(info.Entries) > 1000 || info.PlaylistCount > 1000 {
			res.CollectionTruncated = true
		}
		if len(info.Entries) > 1000 {
			info.Entries = info.Entries[:1000]
		}
		for _, e := range info.Entries {
			if e.ID == "" || e.Availability == "private" || e.Availability == "premium_only" || e.Availability == "subscriber_only" {
				continue
			}
			raw := e.WebpageURL
			if raw == "" {
				raw = e.URL
			}
			if !strings.Contains(raw, "://") && (res.Source == "youtube" || res.Source == "youtube-music") && len(e.ID) == 11 {
				raw = "https://www.youtube.com/watch?v=" + url.QueryEscape(e.ID)
			}
			u, err := parseHTTP(raw)
			if err != nil || !publicURL(u) || sourceFor(u) != res.Source && !(res.Source == "youtube-music" && sourceFor(u) == "youtube") {
				continue
			}
			creator := e.Artist
			if creator == "" {
				creator = e.Creator
			}
			res.Items = append(res.Items, Item{ID: display(e.ID, 128), URL: u.String(), Title: display(e.Title, 512), DurationSeconds: scalar(e.Duration), Creator: display(creator, 160), Album: display(e.Album, 256), Availability: display(e.Availability, 48)})
		}
		res.UnavailableCount = max(0, res.EnumeratedCount-len(res.Items))
		if len(res.Items) == 0 {
			res.Message = "No independently identifiable collection entries are available."
		}
		return res
	}
	if len(info.Formats) == 0 && info.extractorFormat.URL != "" {
		info.Formats = []extractorFormat{info.extractorFormat}
	}
	res.plans = map[string]Plan{}
	res.expiresAt = time.Now().Add(2 * time.Minute)
	res.Status = StatusMetadata
	res.Message = "Metadata is available, but no independently downloadable format has been verified."
	if info.Thumbnail != "" {
		if r.options.DeferThumbnail {
			if u, e := parseHTTP(info.Thumbnail); e == nil && publicURL(u) {
				res.thumbnailSource = u.String()
			}
		} else {
			thumbCtx, cancel := context.WithTimeout(ctx, 4*time.Second)
			res.Thumbnail = imageData(thumbCtx, r.client, info.Thumbnail)
			cancel()
		}
	}
	rawCandidates := map[int]extractorFormat{}
	seen := map[string]bool{}
	hasVideo, hasAudio := false, false
	for _, f := range info.Formats {
		if len(res.Formats) >= 120 || f.ID == "" || len(f.ID) > 128 || seen[f.ID] {
			continue
		}
		seen[f.ID] = true
		mode := codecMode(f)
		if mode == "" {
			continue
		}
		if mode == "audio-only" {
			hasAudio = true
		} else {
			hasVideo = true
		}
		ext := strings.ToLower(f.Extension)
		if !safeExtension.MatchString(ext) {
			ext = ""
		}
		size := max(0, f.Filesize)
		estimated := false
		if size == 0 && f.FilesizeApprox > 0 {
			size = f.FilesizeApprox
			estimated = true
		}
		bitrate := scalar(f.Bitrate)
		if mode == "audio-only" && f.AudioBitrate > 0 {
			bitrate = scalar(f.AudioBitrate)
		}
		mf := Format{ID: f.ID, Mode: mode, Extension: ext, Width: max(0, f.Width), Height: max(0, f.Height), BitrateKbps: bitrate, SizeBytes: size, SizeEstimated: estimated, FPS: scalar(f.FPS), VideoCodec: display(f.Vcodec, 64), AudioCodec: display(f.Acodec, 64), AudioLanguage: display(f.Language, 48), AudioBitrateKbps: scalar(f.AudioBitrate)}
		if mode == "audio-only" {
			mf.Width = 0
			mf.Height = 0
			mf.FPS = 0
			mf.VideoCodec = ""
		}
		if mode == "video-only" {
			mf.AudioCodec = ""
			mf.AudioBitrateKbps = 0
			mf.AudioLanguage = ""
		}
		mf.QualityLabel = qualityLabel(mf)
		mf.ProcessingRequired = f.Protocol != "http" && f.Protocol != "https" || len(f.Fragments) != 0
		mf.Label = formatLabel(mf)
		reason := unusableReason(f)
		if reason == "" && !r.options.DirectPlanSupported {
			mf.Reason = "Secure direct media transfer is not available in this build."
		} else if reason == "" {
			rawCandidates[len(res.Formats)] = f
			mf.Reason = "Availability not verified."
		} else {
			mf.Reason = reason
		}
		res.Formats = append(res.Formats, mf)
	}
	if hasVideo {
		res.Kind = KindVideo
	} else if hasAudio {
		res.Kind = KindAudio
	}
	// Verify a bounded set without any body transfer, in at most three parallel
	// requests. A GET, merge/transcode, authenticated or manifest transfer is not
	// approved by this metadata step, and is never falsely presented as ready.
	// Extractors may order formats from low to high quality. Reserve useful
	// choices across modes rather than accidentally probing only the first 18.
	// Keep the total request budget unchanged.
	rawCandidates = chooseProbeCandidates(res.Formats, rawCandidates, 18)
	for i := range res.Formats {
		if res.Formats[i].Reason == "Availability not verified." {
			if _, selected := rawCandidates[i]; !selected {
				res.Formats[i].Reason = "Verification limit reached; choose another available format."
			}
		}
	}
	var wg sync.WaitGroup
	lim := make(chan struct{}, 3)
	var mu sync.Mutex
	for i, f := range rawCandidates {
		wg.Add(1)
		go func(i int, f extractorFormat) {
			defer wg.Done()
			select {
			case lim <- struct{}{}:
			case <-ctx.Done():
				return
			}
			defer func() { <-lim }()
			h, code, e := requestHead(ctx, r.client, f.URL)
			if e != nil || code < 200 || code >= 300 {
				return
			}
			t := contentType(h)
			commonsOgg := res.Source == "wikimedia" && f.ID == "original" &&
				(f.Extension == "ogv" || f.Extension == "ogg" || f.Extension == "oga" || f.Extension == "opus") &&
				t == "application/ogg"
			if !(strings.HasPrefix(t, "audio/") || strings.HasPrefix(t, "video/") || t == "application/octet-stream" || commonsOgg) || isManifest(t) {
				return
			}
			mu.Lock()
			defer mu.Unlock()
			format := &res.Formats[i]
			if n := contentLength(h); n > 0 {
				if format.SizeBytes > 0 && !format.SizeEstimated && n != format.SizeBytes {
					format.Reason = "Source size changed during identification."
					return
				}
				format.SizeBytes = n
				format.SizeEstimated = false
			}
			format.Downloadable = true
			format.Reason = ""
			name, _ := res.outputName(*format, format.Extension, DefaultNamingTemplate)
			verifiedSize := format.SizeBytes
			if format.SizeEstimated {
				verifiedSize = 0
			}
			res.plans[format.ID] = Plan{URL: f.URL, FileName: name, SizeBytes: verifiedSize, SourceURL: res.URL, FormatID: format.ID, Source: res.Source, MediaID: res.MediaID}
		}(i, f)
	}
	wg.Wait()
	computeRecommendations(&res)
	if len(res.plans) > 0 {
		res.Status = StatusPartial
		res.Message = "Available formats passed a metadata request. Review the selection and confirm to start; the full transfer is not yet verified and source availability can still change."
	} else if len(res.Formats) > 0 {
		res.Status = StatusPartial
		res.Message = "Formats were detected, but none are verified as independent direct downloads."
	}
	return res
}

// chooseProbeCandidates uses deterministic ranks for each mode, reserving
// both a best-known source choice and a widely compatible one before filling
// the remaining budget in equally rotating modes. Actual availability is still
// determined independently by the metadata checks.
func chooseProbeCandidates(formats []Format, candidates map[int]extractorFormat, budget int) map[int]extractorFormat {
	if len(candidates) <= budget {
		return candidates
	}
	out := make(map[int]extractorFormat, budget)
	add := func(i int) {
		if len(out) < budget {
			out[i] = candidates[i]
		}
	}
	groups := make([][]int, 3)
	for i := range candidates {
		switch formats[i].Mode {
		case "video-audio":
			groups[0] = append(groups[0], i)
		case "audio-only":
			groups[1] = append(groups[1], i)
		case "video-only":
			groups[2] = append(groups[2], i)
		}
	}
	for _, group := range groups {
		sort.Slice(group, func(a, b int) bool { return better(formats[group[a]], formats[group[b]]) })
		if len(group) > 0 {
			add(group[0])
		}
		for _, j := range group {
			if formats[j].ID == "original" {
				add(j)
				break
			}
		}
		for _, j := range group {
			if compatible(formats[j]) {
				add(j)
				break
			}
		}
	}
	for rank := 0; len(out) < budget; rank++ {
		any := false
		for _, group := range groups {
			if rank < len(group) {
				any = true
				add(group[rank])
			}
		}
		if !any {
			break
		}
	}
	return out
}

func codecMode(f extractorFormat) string {
	v := f.Vcodec != "" && f.Vcodec != "none"
	a := f.Acodec != "" && f.Acodec != "none"
	switch {
	case v && a:
		return "video-audio"
	case v && f.Acodec == "none":
		return "video-only"
	case a && f.Vcodec == "none":
		return "audio-only"
	}
	return ""
}
func unusableReason(f extractorFormat) string {
	if f.HasDRM != nil && f.HasDRM != false {
		return "Protected media is not supported."
	}
	if (f.Protocol != "http" && f.Protocol != "https") || len(f.Fragments) != 0 {
		return "Stream processing is not available for this format."
	}
	u, e := parseHTTP(f.URL)
	if e != nil || u.Scheme != "https" || !publicURL(u) {
		return "The format has no supported public HTTPS download URL."
	}
	if !safeExtension.MatchString(strings.ToLower(f.Extension)) {
		return "Unknown output file format."
	}
	for k, v := range f.Headers {
		if v == "" {
			continue
		}
		switch strings.ToLower(k) {
		case "user-agent", "accept", "accept-language", "accept-encoding", "sec-fetch-mode":
		default:
			return "Additional source headers are required; this format cannot be safely handed to the normal download engine."
		}
	}
	return ""
}

// Prevent unused imports when future adapters extend these contracts.
var _ io.Writer = (*outputBuffer)(nil)
