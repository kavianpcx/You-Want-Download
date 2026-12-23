package media

import (
	"bytes"
	"encoding/base64"
	"errors"
	"image"
	"image/color"
	"image/jpeg"
	_ "image/png"
	"net/http"
	"strings"
)

const MaxArtworkBytes = 1 << 20
const maxArtworkDimension = 2048
const artworkOutputDimension = 640

var errArtwork = errors.New("Artwork must be an existing bounded PNG or JPEG preview")

func SupportsArtwork(mode, format string) bool {
	return mode == "audio-only" && (format == "mp3" || format == "m4a")
}

// NormalizeArtworkDataURL accepts only already received resolver thumbnail
// bytes. No external URL, network request, path, SVG, animated or arbitrary
// image type can enter the local processing tool. Re-encoding strips EXIF
// and other image metadata while bounding dimensions.
func NormalizeArtworkDataURL(data string) ([]byte, error) {
	if len(data) > base64.StdEncoding.EncodedLen(MaxArtworkBytes)+64 {
		return nil, errArtwork
	}
	mime, encoded, ok := strings.Cut(data, ",")
	if !ok || mime != "data:image/jpeg;base64" && mime != "data:image/png;base64" {
		return nil, errArtwork
	}
	raw, e := base64.StdEncoding.Strict().DecodeString(encoded)
	if e != nil || len(raw) < 1 || len(raw) > MaxArtworkBytes || "data:"+http.DetectContentType(raw)+";base64" != mime {
		return nil, errArtwork
	}
	cfg, _, e := image.DecodeConfig(bytes.NewReader(raw))
	if e != nil || cfg.Width < 1 || cfg.Height < 1 || cfg.Width > maxArtworkDimension || cfg.Height > maxArtworkDimension {
		return nil, errArtwork
	}
	src, _, e := image.Decode(bytes.NewReader(raw))
	if e != nil {
		return nil, errArtwork
	}
	w, h := cfg.Width, cfg.Height
	if max(w, h) > artworkOutputDimension {
		longest := max(w, h)
		w = max(1, w*artworkOutputDimension/longest)
		h = max(1, h*artworkOutputDimension/longest)
	}
	dst := image.NewRGBA(image.Rect(0, 0, w, h))
	bounds := src.Bounds()
	for y := 0; y < h; y++ {
		for x := 0; x < w; x++ {
			r, g, b, a := src.At(bounds.Min.X+x*cfg.Width/w, bounds.Min.Y+y*cfg.Height/h).RGBA()
			// JPEG has no alpha. Composite transparent pixels over white.
			white := uint32(0xffff) - a
			dst.SetRGBA(x, y, color.RGBA{R: uint8((r + white) >> 8), G: uint8((g + white) >> 8), B: uint8((b + white) >> 8), A: 255})
		}
	}
	var result bytes.Buffer
	if e = jpeg.Encode(&result, dst, &jpeg.Options{Quality: 86}); e != nil || result.Len() > MaxArtworkBytes {
		return nil, errArtwork
	}
	return result.Bytes(), nil
}

// ValidateArtworkJPEG rechecks the persisted normalized image, not its
// claimed extension or MIME. Call only on bounded app-owned bytes.
func ValidateArtworkJPEG(data []byte) (int, int, error) {
	if len(data) < 1 || len(data) > MaxArtworkBytes || http.DetectContentType(data) != "image/jpeg" {
		return 0, 0, errArtwork
	}
	cfg, e := jpeg.DecodeConfig(bytes.NewReader(data))
	if e != nil || cfg.Width < 1 || cfg.Height < 1 || cfg.Width > artworkOutputDimension || cfg.Height > artworkOutputDimension {
		return 0, 0, errArtwork
	}
	if _, e = jpeg.Decode(bytes.NewReader(data)); e != nil {
		return 0, 0, errArtwork
	}
	return cfg.Width, cfg.Height, nil
}

// Compare tags ffprobe actually reports, not simply the FFmpeg arguments.
// Container-specific track "3/0" is equivalent to requested track "3".
func verifiedOutputMetadata(actual, requested map[string]string) (bool, bool) {
	requestedAny, match := false, true
	for _, key := range []string{"title", "artist", "album", "track", "date"} {
		want := display(requested[key], 256)
		if want == "" {
			continue
		}
		requestedAny = true
		got := ""
		for k, v := range actual {
			if strings.EqualFold(k, key) {
				got = v
				break
			}
		}
		if key == "track" {
			got = strings.SplitN(got, "/", 2)[0]
		}
		if got != want {
			match = false
		}
	}
	return requestedAny, requestedAny && match
}
