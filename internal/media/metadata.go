package media

import (
	"errors"
	"fmt"
	"regexp"
	"sort"
	"strconv"
	"strings"
	"time"
	"unicode"
)

type SubtitleLanguage struct {
	Language     string `json:"language"`
	Label        string `json:"label,omitempty"`
	Automatic    bool   `json:"automatic"`
	Downloadable bool   `json:"downloadable"`
}
type Chapter struct {
	Title        string  `json:"title,omitempty"`
	StartSeconds float64 `json:"startSeconds"`
	EndSeconds   float64 `json:"endSeconds"`
}
type Recommendation struct {
	Mode     string `json:"mode"`
	Kind     string `json:"kind"`
	FormatID string `json:"formatId"`
}

func qualityLabel(f Format) string {
	if f.Mode == "audio-only" {
		if f.AudioBitrateKbps > 0 {
			return fmt.Sprintf("Source %.0f kbps", f.AudioBitrateKbps)
		}
		if f.BitrateKbps > 0 {
			return fmt.Sprintf("Source %.0f kbps", f.BitrateKbps)
		}
		return "Source quality"
	}
	if f.Height > 0 {
		if f.FPS > 0 {
			return fmt.Sprintf("%dp · %.1f fps", f.Height, f.FPS)
		}
		return fmt.Sprintf("%dp", f.Height)
	}
	return "Source quality"
}
func compatible(f Format) bool {
	v, a := strings.ToLower(f.VideoCodec), strings.ToLower(f.AudioCodec)
	h264 := strings.HasPrefix(v, "avc1") || strings.HasPrefix(v, "h264") || strings.HasPrefix(v, "avc3")
	aac := strings.HasPrefix(a, "mp4a") || strings.HasPrefix(a, "aac")
	switch f.Mode {
	case "video-audio":
		return f.Extension == "mp4" && h264 && aac
	case "video-only":
		return f.Extension == "mp4" && h264
	case "audio-only":
		return (f.Extension == "m4a" || f.Extension == "aac") && aac || f.Extension == "mp3" && strings.HasPrefix(a, "mp3")
	}
	return false
}
func better(a, b Format) bool {
	if a.Mode != "audio-only" {
		if a.Height != b.Height {
			return a.Height > b.Height
		}
		if a.Width != b.Width {
			return a.Width > b.Width
		}
		if a.FPS != b.FPS {
			return a.FPS > b.FPS
		}
	}
	if a.AudioBitrateKbps != b.AudioBitrateKbps && a.Mode == "audio-only" {
		return a.AudioBitrateKbps > b.AudioBitrateKbps
	}
	if a.BitrateKbps != b.BitrateKbps {
		return a.BitrateKbps > b.BitrateKbps
	}
	return a.ID < b.ID
}
func computeRecommendations(r *Result) {
	// Recommendations are aliases to *verified eligible format IDs*, not invented
	// output profiles. Compatibility is a conservative H264/AAC or MP3 heuristic,
	// not a guarantee of playback on every device.
	for _, mode := range []string{"video-audio", "audio-only", "video-only"} {
		var all []Format
		for _, f := range r.Formats {
			if f.Mode == mode && f.Downloadable {
				all = append(all, f)
			}
		}
		if len(all) == 0 {
			continue
		}
		sort.SliceStable(all, func(i, j int) bool { return better(all[i], all[j]) })
		best := all[0]
		r.Recommendations = append(r.Recommendations, Recommendation{Mode: mode, Kind: "best-quality", FormatID: best.ID})
		rec := best
		for _, f := range all {
			if compatible(f) {
				r.Recommendations = append(r.Recommendations, Recommendation{Mode: mode, Kind: "compatible", FormatID: f.ID})
				rec = f
				break
			}
		}
		// Prefer a verified publisher-original representation when one exists.
		// Other sources expose original streams without a distinct publisher
		// original; retaining the best eligible stream avoids transcoding.
		original := best
		if r.Source == "wikimedia" {
			// A derivative is not the publisher original, even if it is native.
			original = Format{}
		}
		for _, f := range all {
			if f.ID == "original" {
				original = f
				break
			}
		}
		r.Recommendations = append(r.Recommendations, Recommendation{Mode: mode, Kind: "recommended", FormatID: rec.ID})
		if original.ID != "" {
			r.Recommendations = append(r.Recommendations, Recommendation{Mode: mode, Kind: "original", FormatID: original.ID})
		}
		if r.RecommendedFormatID == "" {
			r.RecommendedFormatID = rec.ID
		}
		for i := range r.Formats {
			if r.Formats[i].ID == rec.ID {
				r.Formats[i].Recommended = true
				break
			}
		}
	}
}

const DefaultNamingTemplate = "{title}.{ext}"

var namePlaceholder = regexp.MustCompile(`\{([a-zA-Z][a-zA-Z0-9-]*)\}`)
var windowsReserved = regexp.MustCompile(`(?i)^(con|prn|aux|nul|com[1-9]|lpt[1-9])(\..*)?$`)

func safeBaseName(s string) string {
	s = strings.Map(func(r rune) rune {
		if unicode.IsControl(r) || unicode.In(r, unicode.Cf) || strings.ContainsRune(`<>:"/\|?*`, r) {
			return '_'
		}
		return r
	}, s)
	s = strings.Trim(s, " .")
	if s == "" {
		s = "Media"
	}
	if windowsReserved.MatchString(s) {
		s = "Media_" + s
	}
	// Windows component limit is 255 UTF-16 code units; leave room for extension
	// even with supplementary-plane characters. Byte limit also protects Linux.
	var out []rune
	size := 0
	for _, r := range s {
		n := len(string(r))
		if len(out) >= 100 || size+n > 190 {
			break
		}
		out = append(out, r)
		size += n
	}
	s = strings.Trim(string(out), " .")
	if s == "" {
		return "Media"
	}
	return s
}
func (r Result) OutputName(formatID, template string) (string, error) {
	var format Format
	found := false
	for _, f := range r.Formats {
		if f.ID == formatID {
			format = f
			found = true
			break
		}
	}
	if !found || !safeExtension.MatchString(format.Extension) {
		return "", errors.New("select an available format with a known extension")
	}
	return r.outputName(format, format.Extension, template)
}
func (r Result) outputName(f Format, extension, template string) (string, error) {
	if template == "" {
		template = DefaultNamingTemplate
	}
	if len(template) > 512 {
		return "", errors.New("naming template is too long")
	}
	if strings.ContainsAny(template, "/\\") || strings.Contains(template, "..") || strings.IndexFunc(template, unicode.IsControl) >= 0 {
		return "", errors.New("a naming template must be a file name, not a path")
	}
	values := map[string]string{"title": r.Title, "creator": r.Creator, "album": r.Album, "media-id": r.MediaID, "id": r.MediaID, "date": r.Date, "ext": extension, "extension": extension, "resolution": "", "track": "", "track-number": ""}
	if f.Mode != "audio-only" && f.Height > 0 {
		values["resolution"] = strconv.Itoa(f.Height) + "p"
	}
	if r.TrackNumber > 0 {
		values["track"] = strconv.Itoa(r.TrackNumber)
		values["track-number"] = values["track"]
	}
	invalid := false
	result := namePlaceholder.ReplaceAllStringFunc(template, func(token string) string {
		k := strings.Trim(token, "{}")
		v, ok := values[k]
		if !ok {
			invalid = true
			return ""
		}
		if k == "ext" || k == "extension" {
			return v
		}
		return safeToken(v)
	})
	if invalid || strings.ContainsAny(result, "{}") {
		return "", errors.New("unknown naming template field")
	}
	// The selected output extension is authoritative regardless of template text.
	suffix := "." + extension
	if strings.HasSuffix(strings.ToLower(result), suffix) {
		result = result[:len(result)-len(suffix)]
	}
	return safeBaseName(result) + suffix, nil
}
func safeToken(s string) string {
	if strings.TrimSpace(s) == "" {
		return ""
	}
	return safeBaseName(s)
}
func (r Result) PlanWithName(formatID, template string) (Plan, error) {
	p, e := r.Plan(formatID)
	if e != nil {
		return p, e
	}
	p.FileName, e = r.OutputName(formatID, template)
	return p, e
}
func validDate(raw string) string {
	if len(raw) == 8 {
		if d, e := time.Parse("20060102", raw); e == nil {
			return d.Format("2006-01-02")
		}
	}
	if len(raw) == 10 {
		if d, e := time.Parse("2006-01-02", raw); e == nil {
			return d.Format("2006-01-02")
		}
	}
	return ""
}
