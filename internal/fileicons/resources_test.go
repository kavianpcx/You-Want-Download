package fileicons

import (
	"bytes"
	"encoding/binary"
	"image"
	"image/png"
	"testing"
)

func validPNGForIcon(t *testing.T, n int) []byte {
	t.Helper()
	var b bytes.Buffer
	if err := png.Encode(&b, image.NewNRGBA(image.Rect(0, 0, n, n))); err != nil {
		t.Fatal(err)
	}
	return b.Bytes()
}
func TestIconResourceSelectsNearestUsefulSize(t *testing.T) {
	p16, p32, p256 := validPNGForIcon(t, 16), validPNGForIcon(t, 32), validPNGForIcon(t, 64)
	p := make([]byte, 6+3*16)
	binary.LittleEndian.PutUint16(p[2:], 1)
	binary.LittleEndian.PutUint16(p[4:], 3)
	for i, x := range [][]byte{p16, p256, p32} {
		d := p[6+i*16 : 6+(i+1)*16]
		width := []byte{16, 64, 32}[i]
		d[0], d[1] = width, width
		binary.LittleEndian.PutUint16(d[6:], 32)
		binary.LittleEndian.PutUint32(d[8:], uint32(len(x)))
		binary.LittleEndian.PutUint32(d[12:], uint32(len(p)))
		p = append(p, x...)
	}
	if got := icoData(bytes.NewReader(p), int64(len(p)), 32); !bytes.Equal(got, p32) {
		t.Fatal("32px RGBA variant not selected")
	}
	if got := icoData(bytes.NewReader(p), int64(len(p)), 64); !bytes.Equal(got, p256) {
		t.Fatal("64px variant not selected")
	}
	if got := icoData(bytes.NewReader(p[:18]), 18, 32); got != nil {
		t.Fatal("truncated directory accepted")
	}
	if validIconBody(validPNGForIcon(t, 257)) {
		t.Fatal("oversized image accepted")
	}
	if validIconBody([]byte("<svg>not a png or bitmap</svg>")) {
		t.Fatal("non-raster input accepted")
	}
}

func TestRegistryIconLocationCannotOpenDownload(t *testing.T) {
	for _, raw := range []string{"%1,0", "@{package}", "", `some.dll,2147483648`, `some.dll,-2147483648`, "broken\x00.ico"} {
		if _, _, err := splitIconLocation(raw); err == nil {
			t.Errorf("accepted unsafe or unsupported %q", raw)
		}
	}
	path, index, err := splitIconLocation(`"C:\Program Files\Safe Vendor, Inc\assets.dll", -12`)
	if err != nil || path != `C:\Program Files\Safe Vendor, Inc\assets.dll` || index != -12 {
		t.Fatalf("quoted path/index: %q %d %v", path, index, err)
	}
}
