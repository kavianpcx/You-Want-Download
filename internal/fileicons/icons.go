// Package fileicons looks up local operating-system icons by extension only.
// It never takes a downloaded path, opens a download, or contacts a site.
package fileicons

import (
	"bytes"
	"encoding/base64"
	"image"
	"image/png"
	"strings"
	"sync"
	"time"
)

var extensions = strings.Fields("zip rar 7z tar gz bz2 xz zst tgz tbz2 txz pdf txt doc docx xls xlsx ppt pptx csv rtf epub odt ods md jpg jpeg png gif webp svg avif bmp tif tiff ico heic mp3 wav flac m4a aac ogg oga opus wma exe msi msix appx mp4 m4v mkv avi mov webm ogv wmv mpg mpeg ts html htm iso cab")

// Keys are restricted to the finite extensions table before allocation.
var cache sync.Map
var workers = make(chan struct{}, 2)

type iconKey struct {
	ext  string
	size int
}

type iconResult struct {
	checked time.Time
	mu      sync.Mutex
	data    string
	expires time.Time
}

func extension(raw string) string {
	name := strings.ToLower(raw)
	for _, ext := range extensions {
		if name == ext {
			return ext
		}
	}
	return ""
}

// DataURL returns a PNG data URL or an empty string when unavailable.
func DataURL(raw string) string { return DataURLAt(raw, 32, false) }

// DataURLAt accepts only the 32/64px buckets. Foreground refresh is throttled
// independently of the ordinary cache expiry.
func DataURLAt(raw string, size int, refresh bool) string {
	if size != 32 && size != 64 {
		return ""
	}

	ext := extension(raw)
	if ext == "" {
		return ""
	}
	entry, _ := cache.LoadOrStore(iconKey{ext, size}, &iconResult{})
	result := entry.(*iconResult)
	result.mu.Lock()
	defer result.mu.Unlock()
	if time.Now().Before(result.expires) && (!refresh || time.Since(result.checked) < 3*time.Second) {
		return result.data
	}
	result.data = ""
	workers <- struct{}{}
	defer func() { <-workers }()
	if icon := associatedIcon(ext, size); icon != nil {
		var buffer bytes.Buffer
		if png.Encode(&buffer, icon) == nil && buffer.Len() <= 20000 {
			result.data = "data:image/png;base64," + base64.StdEncoding.EncodeToString(buffer.Bytes())
		}
	}
	ttl := 15 * time.Second
	if result.data != "" {
		ttl = 75 * time.Second
	}
	result.checked = time.Now()
	result.expires = result.checked.Add(ttl)

	return result.data
}

// The two images contain the same icon painted over black and white. The
// difference recovers the mask even for old icon formats without alpha.
func fromBackgrounds(dark, light []uint8, size int) *image.NRGBA {
	result := image.NewNRGBA(image.Rect(0, 0, size, size))
	for p := 0; p < len(result.Pix); p += 4 {
		diff := 0
		for k := 0; k < 3; k++ {
			diff += max(0, int(light[p+k])-int(dark[p+k]))
		}
		a := 255 - (diff+1)/3
		if a == 0 {
			continue
		}
		for k := range 3 {
			result.Pix[p+k] = uint8(min(255, (int(dark[p+2-k])*255+a/2)/a))
		}
		result.Pix[p+3] = uint8(a)
	}
	return result
}
