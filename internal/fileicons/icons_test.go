package fileicons

import (
	"image/color"
	"testing"
)

func TestIconsNeverAcceptPaths(t *testing.T) {
	for _, raw := range []string{"file.rar", ".zip", "https://example.test/zip", `C:\Downloads\setup.exe`, `\\files\share\rar`, "lnk", "url", "rar\x00"} {
		if got := DataURL(raw); got != "" {
			t.Errorf("unsafe lookup accepted: %q", raw)
		}
	}
	for _, raw := range []string{"RAR", "zip", "exe", "html", "oga", "ogv"} {
		if extension(raw) == "" {
			t.Errorf("known extension rejected: %q", raw)
		}
	}
}

func TestRecoverIconAlphaFromBackgrounds(t *testing.T) {
	dark := []uint8{30, 20, 10, 255, 0, 0, 0, 255, 11, 22, 33, 255, 0, 0, 0, 255}
	light := []uint8{157, 147, 137, 255, 255, 255, 255, 255, 11, 22, 33, 255, 0, 0, 0, 255}
	i := fromBackgrounds(dark, light, 2)
	want := []color.NRGBA{{20, 40, 60, 128}, {}, {33, 22, 11, 255}, {0, 0, 0, 255}}
	for k, c := range want {
		if got := i.NRGBAAt(k%2, k/2); got != c {
			t.Errorf("pixel %d: got %+v, want %+v", k, got, c)
		}
	}
}
