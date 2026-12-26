// Package media resolves public, authorized media metadata into direct-download
// plans for the existing download engine. It does not own transfers or queues.
package media

import (
	"errors"
	"fmt"
	"net/url"
	"path"
	"regexp"
	"strings"
	"time"
	"unicode"
)

const ContractVersion = 1

const (
	KindDirect        = "direct-file"
	KindVideo         = "video"
	KindAudio         = "audio"
	KindPlaylist      = "playlist"
	KindAlbum         = "album"
	KindCollection    = "collection"
	KindLive          = "live"
	KindWeb           = "webpage"
	KindUnsupported   = "unsupported"
	KindRestricted    = "restricted"
	KindInvalid       = "invalid"
	StatusDirect      = "direct"
	StatusVerified    = "verified-downloadable"
	StatusMetadata    = "metadata-only"
	StatusPartial     = "partial-support"
	StatusRestricted  = "requires-authorized-access"
	StatusUnavailable = "temporarily-unavailable"
	StatusUnsupported = "unsupported"
	StatusInvalid     = "invalid"
)

// Result is metadata safe to display. The actual direct URLs are held privately
// so a frontend cannot replace them during confirmation. A backend should keep
// its Result in a bounded request cache and accept only a selected format ID.
type Result struct {
	Diagnostic           string             `json:"diagnostic,omitempty"`
	ExitCode             int                `json:"exitCode,omitempty"`
	Version              int                `json:"version"`
	URL                  string             `json:"url"`
	Kind                 string             `json:"kind"`
	Source               string             `json:"source"`
	Status               string             `json:"status"`
	Title                string             `json:"title,omitempty"`
	MediaID              string             `json:"mediaId,omitempty"`
	Album                string             `json:"album,omitempty"`
	TrackNumber          int                `json:"trackNumber,omitempty"`
	Date                 string             `json:"date,omitempty"`
	SubtitleLanguages    []SubtitleLanguage `json:"subtitleLanguages,omitempty"`
	Chapters             []Chapter          `json:"chapters,omitempty"`
	RecommendedFormatID  string             `json:"recommendedFormatId,omitempty"`
	Recommendations      []Recommendation   `json:"recommendations,omitempty"`
	CollectionCount      int                `json:"collectionCount,omitempty"`
	EnumeratedCount      int                `json:"enumeratedCount,omitempty"`
	UnavailableCount     int                `json:"unavailableCount,omitempty"`
	Creator              string             `json:"creator,omitempty"`
	Thumbnail            string             `json:"thumbnail,omitempty"`
	thumbnailSource      string             // never returned to the renderer
	DurationSeconds      float64            `json:"durationSeconds,omitempty"`
	Formats              []Format           `json:"formats"`
	Items                []Item             `json:"items"`
	Message              string             `json:"message"`
	CanResolveCollection bool               `json:"canResolveCollection"`
	CollectionTruncated  bool               `json:"collectionTruncated,omitempty"`
	plans                map[string]Plan
	expiresAt            time.Time
}

type Format struct {
	CanHold            bool    `json:"canHold,omitempty"`
	ID                 string  `json:"id"`
	Mode               string  `json:"mode"`
	Extension          string  `json:"extension,omitempty"`
	Width              int     `json:"width,omitempty"`
	Height             int     `json:"height,omitempty"`
	BitrateKbps        float64 `json:"bitrateKbps,omitempty"`
	FPS                float64 `json:"fps,omitempty"`
	VideoCodec         string  `json:"videoCodec,omitempty"`
	AudioCodec         string  `json:"audioCodec,omitempty"`
	AudioLanguage      string  `json:"audioLanguage,omitempty"`
	AudioBitrateKbps   float64 `json:"audioBitrateKbps,omitempty"`
	SizeEstimated      bool    `json:"sizeEstimated,omitempty"`
	QualityLabel       string  `json:"qualityLabel,omitempty"`
	Recommended        bool    `json:"recommended,omitempty"`
	ProcessingRequired bool    `json:"processingRequired,omitempty"`
	SizeBytes          int64   `json:"sizeBytes,omitempty"`
	Label              string  `json:"label"`
	Downloadable       bool    `json:"downloadable"`
	Reason             string  `json:"reason,omitempty"`
}

type Item struct {
	ID              string  `json:"id"`
	URL             string  `json:"url,omitempty"`
	Title           string  `json:"title"`
	DurationSeconds float64 `json:"durationSeconds,omitempty"`
	Creator         string  `json:"creator,omitempty"`
	Album           string  `json:"album,omitempty"`
	Availability    string  `json:"availability,omitempty"`
}

type Plan struct {
	PublisherSHA1 string `json:"publisherSha1,omitempty"`
	URL           string `json:"url"`
	FileName      string `json:"fileName"`
	SizeBytes     int64  `json:"sizeBytes,omitempty"`
	SourceURL     string `json:"sourceURL"`
	FormatID      string `json:"formatId"`
	Source        string `json:"source"`
	MediaID       string `json:"mediaId,omitempty"`
}

// Plan returns only a confirmed current resolution's independently usable HTTP
// representation. Metadata from an extractor is not a guarantee of download
// availability; signed URLs can expire. Never persist extracted URLs as reusable
// credentials or accept a renderer-supplied Plan.
func (r Result) Plan(formatID string) (Plan, error) {
	if r.expiresAt.IsZero() || time.Now().After(r.expiresAt) {
		return Plan{}, errors.New("media resolution expired; identify the source again")
	}
	p, ok := r.plans[formatID]
	if !ok {
		return Plan{}, errors.New("selected media format is not available as a direct download")
	}
	return p, nil
}

// SourceID describes the requested URL's source identity, not verification of
// its current operation. No network request is made.
func SourceID(raw string) string { return Classify(raw).Source }

var knownDirectExtensions = map[string]bool{
	".zip": true, ".7z": true, ".rar": true, ".tar": true, ".gz": true, ".bz2": true, ".xz": true, ".iso": true, ".img": true, ".exe": true, ".msi": true, ".msix": true, ".deb": true, ".rpm": true, ".apk": true, ".dmg": true, ".appimage": true, ".pdf": true, ".doc": true, ".docx": true, ".xlsx": true, ".pptx": true, ".csv": true, ".txt": true, ".json": true, ".epub": true, ".jpg": true, ".jpeg": true, ".png": true, ".svg": true, ".gif": true, ".webp": true, ".mp4": true, ".m4v": true, ".mkv": true, ".webm": true, ".avi": true, ".mov": true, ".ogv": true, ".mp3": true, ".m4a": true, ".aac": true, ".wav": true, ".flac": true, ".ogg": true, ".oga": true, ".opus": true, ".wma": true, ".wmv": true, ".bin": true, ".torrent": true,
}

func parseHTTP(raw string) (*url.URL, error) {
	if len(raw) > 8192 || strings.IndexFunc(raw, unicode.IsControl) >= 0 {
		return nil, errors.New("invalid URL")
	}
	u, err := url.Parse(strings.TrimSpace(raw))
	if err != nil || u.Hostname() == "" || (u.Scheme != "https" && u.Scheme != "http") || u.User != nil || u.Opaque != "" {
		return nil, errors.New("enter an HTTP or HTTPS URL without embedded credentials")
	}
	return u, nil
}

func belongs(host, suffix string) bool { return host == suffix || strings.HasSuffix(host, "."+suffix) }
func sourceFor(u *url.URL) string {
	h := strings.TrimSuffix(strings.ToLower(u.Hostname()), ".")
	switch {
	case belongs(h, "music.youtube.com"):
		return "youtube-music"
	case belongs(h, "youtube.com") || belongs(h, "youtu.be") || belongs(h, "youtube-nocookie.com"):
		return "youtube"
	case belongs(h, "spotify.com") || belongs(h, "spotify.link"):
		return "spotify"
	case belongs(h, "soundcloud.com"):
		return "soundcloud"
	case belongs(h, "tiktok.com"):
		return "tiktok"
	case belongs(h, "vimeo.com"):
		return "vimeo"
	case belongs(h, "dailymotion.com") || belongs(h, "dai.ly"):
		return "dailymotion"
	case belongs(h, "twitch.tv"):
		return "twitch"
	case belongs(h, "bandcamp.com"):
		return "bandcamp"
	case h == "commons.wikimedia.org" && commonsTitle(u) != "":
		return "wikimedia"
	case belongs(h, "archive.org"):
		return "internet-archive"
	default:
		return "web"
	}
}

// Classify is only a local preflight. Status and Kind can change after content
// metadata is read. A direct-file hint never triggers media extraction and
// ordinary file URLs continue to use the normal Add URL workflow.
func Classify(raw string) Result {
	r := Result{Version: ContractVersion, URL: strings.TrimSpace(raw), Kind: KindInvalid, Status: StatusInvalid, Source: "web", Formats: []Format{}, Items: []Item{}, Message: "Enter a valid HTTP or HTTPS link."}
	u, err := parseHTTP(raw)
	if err != nil {
		return r
	}
	r.URL = u.String()
	r.Source = sourceFor(u)
	r.Kind = KindWeb
	r.Status = StatusPartial
	r.Message = "Identify this link, or continue with the normal file download."
	p := strings.ToLower(u.Path)
	extension := strings.ToLower(path.Ext(p))
	if r.Source == "spotify" {
		r.Kind = KindRestricted
		r.Status = StatusMetadata
		r.Message = "Spotify links are metadata only. Inspect supported public links for basic information; audio downloads are not available."
		switch {
		case strings.Contains(p, "/album/"):
			r.Kind = KindAlbum
		case strings.Contains(p, "/playlist/"):
			r.Kind = KindPlaylist
		case strings.Contains(p, "/artist/"):
			r.Kind = KindCollection
		case strings.Contains(p, "/track/") || strings.Contains(p, "/episode/"):
			r.Kind = KindAudio
		}
		return r
	}
	// Some legitimate media catalog pages end with a media filename but are
	// HTML description pages, not direct downloadable representations.
	// Preserve fast extension hints for ordinary URLs, while these known page
	// routes explicitly require metadata inspection.
	host := strings.ToLower(u.Hostname())
	descriptionPage := r.Source == "wikimedia" || (belongs(host, "wikimedia.org") && strings.HasPrefix(p, "/wiki/file:")) || (r.Source == "internet-archive" && strings.HasPrefix(p, "/details/"))
	if knownDirectExtensions[extension] && !descriptionPage {
		r.Kind = KindDirect
		r.Status = StatusDirect
		r.Message = "Use the normal file download workflow."
		return r
	}
	if extension == ".m3u8" || extension == ".mpd" {
		r.Kind = KindLive
		r.Status = StatusPartial
		r.Message = "Stream manifests require a supported media processing adapter."
		return r
	}
	switch r.Source {
	case "youtube", "youtube-music":
		switch {
		case strings.HasPrefix(p, "/playlist"):
			r.Kind = KindPlaylist
		case strings.HasPrefix(p, "/channel/") || strings.HasPrefix(p, "/@") || strings.HasPrefix(p, "/c/") || strings.HasPrefix(p, "/user/"):
			r.Kind = KindCollection
		case strings.HasPrefix(p, "/live/"):
			r.Kind = KindLive
		case strings.HasPrefix(p, "/watch") || strings.HasPrefix(p, "/shorts/") || strings.HasPrefix(p, "/embed/") || belongs(strings.ToLower(u.Hostname()), "youtu.be"):
			r.Kind = KindVideo
		}
		r.CanResolveCollection = u.Query().Get("list") != ""
	case "soundcloud":
		if strings.Contains(p, "/sets/") {
			r.Kind = KindPlaylist
		} else {
			r.Kind = KindAudio
		}
	case "bandcamp":
		if strings.Contains(p, "/album/") {
			r.Kind = KindAlbum
		} else if strings.Contains(p, "/track/") {
			r.Kind = KindAudio
		}
	case "tiktok":
		if tikTokPublicPath.MatchString(u.Path) {
			r.Kind = KindVideo
		}
		r.Status = StatusMetadata
	case "vimeo", "dailymotion":
		r.Kind = KindVideo
	case "twitch":
		if strings.HasPrefix(p, "/videos/") || strings.HasPrefix(p, "/clip/") {
			r.Kind = KindVideo
		} else {
			r.Kind = KindLive
		}
	case "internet-archive":
		r.Kind = KindCollection
	}
	if r.Source != "web" {
		r.Message = "Retrieving media information requires an enabled resolver."
	}
	return r
}

var safeExtension = regexp.MustCompile(`^[a-z0-9]{1,8}$`)

func formatLabel(f Format) string {
	quality := ""
	if f.Height > 0 {
		quality = fmt.Sprintf("%dp", f.Height)
	} else if f.BitrateKbps > 0 {
		quality = fmt.Sprintf("%.0f kbps", f.BitrateKbps)
	}
	label := strings.TrimSpace(strings.ToUpper(f.Extension) + " " + quality)
	if label == "" {
		label = "Original format"
	}
	return label
}
func filename(title, ext string) string {
	title = strings.Map(func(r rune) rune {
		if unicode.IsControl(r) || strings.ContainsRune(`<>:"/\|?*`, r) || unicode.In(r, unicode.Cf) {
			return '_'
		}
		return r
	}, title)
	chars := []rune(strings.Trim(title, " ."))
	if len(chars) > 120 {
		chars = chars[:120]
	}
	title = strings.Trim(string(chars), " .")
	if title == "" {
		title = "Media"
	}
	if safeExtension.MatchString(ext) {
		return "Media - " + title + "." + ext
	}
	return "Media - " + title
}

// Service describes resolver targets, not a promise of live compatibility.
// A real successful source inspection and completed transfer are separate
// observations. A service appearing here never means all its URLs download.
type Service struct {
	ID          string `json:"id"`
	Name        string `json:"name"`
	Status      string `json:"status"`
	Description string `json:"description"`
}

func Catalog() []Service {
	const conditional = "Recognized source. Optional trusted local resolver may expose some authorized progressive formats; live end-to-end availability is not verified."
	return []Service{
		{"youtube", "YouTube", StatusPartial, conditional + " Full support needs an approved local JavaScript runtime and challenge solver, not enabled here."},
		{"youtube-music", "YouTube Music", StatusPartial, conditional + " Full support needs an approved local JavaScript runtime and challenge solver, not enabled here."},
		{"soundcloud", "SoundCloud", StatusPartial, conditional},
		{"vimeo", "Vimeo", StatusPartial, conditional},
		{"tiktok", "TikTok", StatusMetadata, "Public official video-link metadata only where available. No verified TikTok media download route."},
		{"dailymotion", "Dailymotion", StatusPartial, conditional},
		{"twitch", "Twitch", StatusPartial, conditional + " Live recording is not available."},
		{"bandcamp", "Bandcamp", StatusPartial, conditional},
		{"internet-archive", "Internet Archive", StatusPartial, conditional},
		{"wikimedia", "Wikimedia Commons", StatusPartial, "Public File description pages use the official media API. Only separately verified progressive media formats are offered."},
		{"spotify", "Spotify", StatusMetadata, "Public Spotify oEmbed may provide title and artwork for supported links. Artist, duration and collection entries are unavailable without an authorized metadata API. No Spotify audio downloads."},
		{"direct", "Direct audio and video files", StatusDirect, "Use the existing normal file download workflow."},
	}
}
