//go:build windows

package tray

import (
	_ "embed"
	"runtime"
	"unsafe"

	"golang.org/x/sys/windows/registry"
)

// DIB frames are conversions of approved Stage A transparent PNG exports,
// without geometry or pixel changes (bottom-up pixel order and BGRA swizzle
// are required by the RT_ICON resource format).
//
//go:embed nova_dark_16.dib
var novaDark16 []byte

//go:embed nova_dark_32.dib
var novaDark32 []byte

//go:embed nova_dark_64.dib
var novaDark64 []byte

//go:embed nova_light_16.dib
var novaLight16 []byte

//go:embed nova_light_32.dib
var novaLight32 []byte

//go:embed nova_light_64.dib
var novaLight64 []byte

var (
	createIconFromResource = user32.NewProc("CreateIconFromResourceEx")
	getSystemMetrics       = user32.NewProc("GetSystemMetrics")
	getSystemMetricsForDPI = user32.NewProc("GetSystemMetricsForDpi")
	getDPIForWindow        = user32.NewProc("GetDpiForWindow")
	findWindow             = user32.NewProc("FindWindowW")
	systemParametersInfo   = user32.NewProc("SystemParametersInfoW")
	getSysColor            = user32.NewProc("GetSysColor")
)

type novaTrayStyle struct {
	lightBackground bool
	known           bool
	size            int
}

func currentNovaTrayStyle() novaTrayStyle {
	const smCXSMIcon = 49
	size, _, _ := getSystemMetrics.Call(smCXSMIcon)
	if getDPIForWindow.Find() == nil && getSystemMetricsForDPI.Find() == nil {
		shellClass := utf16("Shell_TrayWnd")
		shell, _, _ := findWindow.Call(uintptr(unsafe.Pointer(shellClass)), 0)
		if shell != 0 {
			dpi, _, _ := getDPIForWindow.Call(shell)
			if dpi != 0 {
				if scaled, _, _ := getSystemMetricsForDPI.Call(smCXSMIcon, dpi); scaled != 0 {
					size = scaled
				}
			}
		}
	}
	if size < 12 || size > 96 {
		size = 16
	}
	style := novaTrayStyle{size: int(size)}
	// Honor the Windows high-contrast palette before the light/dark setting.
	const spiGetHighContrast = 0x0042
	const hcfHighContrastOn = 0x0001
	const colorWindow = 5
	var contrast struct {
		size, flags uint32
		scheme      *uint16
	}
	contrast.size = uint32(unsafe.Sizeof(contrast))
	if ok, _, _ := systemParametersInfo.Call(spiGetHighContrast, uintptr(contrast.size), uintptr(unsafe.Pointer(&contrast)), 0); ok != 0 && contrast.flags&hcfHighContrastOn != 0 {
		c, _, _ := getSysColor.Call(colorWindow)
		r, g, b := c&255, (c>>8)&255, (c>>16)&255
		style.lightBackground = r*299+g*587+b*114 >= 128000
		style.known = true
		return style
	}
	key, err := registry.OpenKey(registry.CURRENT_USER, `Software\Microsoft\Windows\CurrentVersion\Themes\Personalize`, registry.QUERY_VALUE)
	if err != nil {
		return style // Use the full-color brand when no shell preference is available.
	}
	defer key.Close()
	light, _, err := key.GetIntegerValue("SystemUsesLightTheme")
	if err == nil {
		style.lightBackground, style.known = light != 0, true
	}
	return style
}

func novaTrayFrame(lightBackground bool, size int) []byte {
	// Use a native frame no smaller than the desired shell icon.
	frames := [3][]byte{novaLight16, novaLight32, novaLight64}
	if lightBackground {
		frames = [3][]byte{novaDark16, novaDark32, novaDark64}
	}
	if size <= 16 {
		return frames[0]
	}
	if size <= 32 {
		return frames[1]
	}
	return frames[2]
}

func makeNovaTrayIcon(style novaTrayStyle) uintptr {
	if !style.known {
		return 0
	}
	frame := novaTrayFrame(style.lightBackground, style.size)
	// CreateIconFromResourceEx requires DWORD alignment. Do not rely on the
	// alignment of an embedded []byte's backing array.
	aligned := make([]uint32, (len(frame)+3)/4)
	copy(unsafe.Slice((*byte)(unsafe.Pointer(&aligned[0])), len(frame)), frame)
	side := uintptr(style.size)
	icon, _, _ := createIconFromResource.Call(uintptr(unsafe.Pointer(&aligned[0])), uintptr(len(frame)), 1, 0x00030000, side, side, 0)
	runtime.KeepAlive(aligned)
	return icon
}
