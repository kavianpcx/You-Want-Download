//go:build windows

package fileicons

import (
	"image"
	"runtime"
	"strings"
	"unsafe"

	"golang.org/x/sys/windows"
)

var (
	shell       = windows.NewLazySystemDLL("shell32.dll")
	shlwapi     = windows.NewLazySystemDLL("shlwapi.dll")
	gdi         = windows.NewLazySystemDLL("gdi32.dll")
	user        = windows.NewLazySystemDLL("user32.dll")
	ole32       = windows.NewLazySystemDLL("ole32.dll")
	shellIcon   = shell.NewProc("SHGetFileInfoW")
	assocString = shlwapi.NewProc("AssocQueryStringW")
	compatDC    = gdi.NewProc("CreateCompatibleDC")
	dibSection  = gdi.NewProc("CreateDIBSection")
	selectObj   = gdi.NewProc("SelectObject")
	deleteObj   = gdi.NewProc("DeleteObject")
	deleteDC    = gdi.NewProc("DeleteDC")
	flushGDI    = gdi.NewProc("GdiFlush")
	drawIcon    = user.NewProc("DrawIconEx")
	destroyIcon = user.NewProc("DestroyIcon")
	initCOM     = ole32.NewProc("CoInitializeEx")
	doneCOM     = ole32.NewProc("CoUninitialize")
)

type shellFileInfo struct {
	icon  uintptr
	index int32
	attr  uint32
	name  [260]uint16
	kind  [80]uint16
}

type dibInfo struct {
	size               uint32
	width, height      int32
	planes, bits       uint16
	compression, bytes uint32
	xppm, yppm         int32
	used, important    uint32
}

// SHGetFileInfoW alone can succeed with the generic system icon for an
// unregistered type. Keep the product's type-specific fallback in that case.
func hasRegisteredIcon(ext string) bool {
	extension, err := windows.UTF16PtrFromString("." + ext)
	if err != nil {
		return false
	}
	var location [1024]uint16
	size := uint32(len(location))
	const ignoreUnknown = 0x400 // ASSOCF_INIT_IGNOREUNKNOWN
	const defaultIcon = 15      // ASSOCSTR_DEFAULTICON
	status, _, _ := assocString.Call(ignoreUnknown, defaultIcon, uintptr(unsafe.Pointer(extension)), 0,
		uintptr(unsafe.Pointer(&location[0])), uintptr(unsafe.Pointer(&size)))
	if int32(status) != 0 || size == 0 || location[0] == 0 {
		return false
	}
	// A %1 icon has to be read from the specific file, which we intentionally
	// never download, open, or execute merely to populate the review.
	return !strings.Contains(windows.UTF16ToString(location[:]), "%1")
}

func associatedIcon(ext string) image.Image {
	if !hasRegisteredIcon(ext) {
		return nil
	}
	runtime.LockOSThread()
	defer runtime.UnlockOSThread()
	hresult, _, _ := initCOM.Call(0, 2) // COINIT_APARTMENTTHREADED
	if int32(hresult) < 0 {
		return nil
	}
	defer doneCOM.Call()

	// No pathname or URL from a download reaches the Shell. FILE_ATTRIBUTE_NORMAL
	// with SHGFI_USEFILEATTRIBUTES asks for the registered extension icon only.
	extension, err := windows.UTF16PtrFromString("placeholder." + ext)
	if err != nil {
		return nil
	}
	var info shellFileInfo
	const iconWithAttributes = 0x100 | 0x10 // SHGFI_ICON | SHGFI_USEFILEATTRIBUTES
	ok, _, _ := shellIcon.Call(uintptr(unsafe.Pointer(extension)), 0x80, uintptr(unsafe.Pointer(&info)), unsafe.Sizeof(info), iconWithAttributes)
	if info.icon != 0 {
		defer destroyIcon.Call(info.icon)
	}
	if ok == 0 || info.icon == 0 {
		return nil
	}

	const size = 32
	dc, _, _ := compatDC.Call(0)
	if dc == 0 {
		return nil
	}
	defer deleteDC.Call(dc)
	header := dibInfo{size: 40, width: size, height: -size, planes: 1, bits: 32}
	var pixels unsafe.Pointer
	bitmap, _, _ := dibSection.Call(dc, uintptr(unsafe.Pointer(&header)), 0, uintptr(unsafe.Pointer(&pixels)), 0, 0)
	if bitmap != 0 {
		defer deleteObj.Call(bitmap)
	}
	if bitmap == 0 || pixels == nil {
		return nil
	}
	original, _, _ := selectObj.Call(dc, bitmap)
	if original == 0 || original == ^uintptr(0) {
		return nil
	}
	defer selectObj.Call(dc, original)
	raster := unsafe.Slice((*byte)(pixels), size*size*4)
	paint := func(fill byte) []byte {
		for at := 0; at < len(raster); at += 4 {
			raster[at], raster[at+1], raster[at+2], raster[at+3] = fill, fill, fill, 255
		}
		ok, _, _ := drawIcon.Call(dc, 0, 0, info.icon, size, size, 0, 0, 3) // DI_NORMAL
		if ok == 0 {
			return nil
		}
		flushGDI.Call()
		return append([]byte(nil), raster...)
	}
	dark, light := paint(0), paint(255)
	if dark == nil || light == nil {
		return nil
	}
	return fromBackgrounds(dark, light, size)
}
