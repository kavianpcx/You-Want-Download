//go:build windows

package tray

import (
	"encoding/binary"
	"testing"
)

func TestNovaTrayFramesLoadWithNativeAPI(t *testing.T) {
	for _, light := range []bool{false, true} {
		for _, size := range []int{16, 20, 24, 32, 48, 64} {
			frame := novaTrayFrame(light, size)
			width := int(binary.LittleEndian.Uint32(frame[4:8]))
			height := int(binary.LittleEndian.Uint32(frame[8:12]))
			if width < size || height != 2*width {
				t.Fatalf("unexpected tray source: %dx%d for %d", width, height, size)
			}
			icon := makeNovaTrayIcon(novaTrayStyle{lightBackground: light, known: true, size: size})
			if icon == 0 {
				t.Fatalf("Windows could not create the approved tray icon: light background=%v, size=%d", light, size)
			}
			destroyIcon.Call(icon)
		}
	}
	if icon := makeNovaTrayIcon(novaTrayStyle{size: 16}); icon != 0 {
		t.Fatal("unknown shell theme must use full-color fallback")
	}
}
