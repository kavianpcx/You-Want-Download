//go:build windows

package downloader

import (
	"encoding/base64"
	"image/png"
	"strings"
	"testing"

	"github.com/kavianpcx/You-Want-Download/internal/fileicons"
)

func TestWindowsFileTypeIconIsShellPNG(t *testing.T) {
	// These hosted Windows types use static Shell resources. Executables may
	// be registered as "%1": their individual file contents are intentionally
	// not examined just to show a browser review.
	for _, ext := range []string{"zip", "rar", "html", "txt"} {
		t.Run(ext, func(t *testing.T) {
			data := fileicons.DataURL(ext)
			const prefix = "data:image/png;base64,"
			if !strings.HasPrefix(data, prefix) {
				t.Fatalf("no shell icon returned for %s", ext)
			}
			raw := base64.NewDecoder(base64.StdEncoding, strings.NewReader(strings.TrimPrefix(data, prefix)))
			icon, err := png.Decode(raw)
			if err != nil {
				t.Fatal(err)
			}
			if b := icon.Bounds(); b.Dx() != 32 || b.Dy() != 32 {
				t.Fatalf("unexpected icon bounds %v", b)
			}
			visible := false
			for y := 0; y < 32; y++ {
				for x := 0; x < 32; x++ {
					_, _, _, a := icon.At(x, y).RGBA()
					visible = visible || a != 0
				}
			}
			if !visible {
				t.Fatal("shell icon is fully transparent")
			}
		})
	}
}
