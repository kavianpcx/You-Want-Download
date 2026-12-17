//go:build windows

package fileicons

import (
	"image"
	"os"
	"path/filepath"
	"regexp"
	"runtime"
	"strings"
	"unsafe"

	"golang.org/x/sys/windows"
)

var (
	shlwapi       = windows.NewLazySystemDLL("shlwapi.dll")
	gdi           = windows.NewLazySystemDLL("gdi32.dll")
	user          = windows.NewLazySystemDLL("user32.dll")
	assocString   = shlwapi.NewProc("AssocQueryStringW")
	iconFromImage = user.NewProc("CreateIconFromResourceEx")
	compatDC      = gdi.NewProc("CreateCompatibleDC")
	dibSection    = gdi.NewProc("CreateDIBSection")
	selectObj     = gdi.NewProc("SelectObject")
	deleteObj     = gdi.NewProc("DeleteObject")
	deleteDC      = gdi.NewProc("DeleteDC")
	flushGDI      = gdi.NewProc("GdiFlush")
	drawIcon      = user.NewProc("DrawIconEx")
	destroyIcon   = user.NewProc("DestroyIcon")
)

type dibInfo struct {
	size               uint32
	width, height      int32
	planes, bits       uint16
	compression, bytes uint32
	xppm, yppm         int32
	used, important    uint32
}

func associationString(ext string, kind uintptr) string {
	suffix, err := windows.UTF16PtrFromString("." + ext)
	if err != nil {
		return ""
	}
	var value [1024]uint16
	size := uint32(len(value))
	const ignoreUnknown = 0x400 // ASSOCF_INIT_IGNOREUNKNOWN: don't substitute Unknown's shell association.
	status, _, _ := assocString.Call(ignoreUnknown, kind, uintptr(unsafe.Pointer(suffix)), 0, uintptr(unsafe.Pointer(&value[0])), uintptr(unsafe.Pointer(&size)))
	if int32(status) != 0 || size == 0 || size > uint32(len(value)) {
		return ""
	}
	return windows.UTF16ToString(value[:])
}

var environmentVariable = regexp.MustCompile(`%[a-zA-Z0-9_()]+%`)

func staticIconPath(name string) string {
	name = environmentVariable.ReplaceAllStringFunc(name, func(v string) string { return os.Getenv(v[1 : len(v)-1]) })
	// A bare module name can refer only to a system resource, never the current directory/PATH.
	if name == filepath.Base(name) && strings.EqualFold(filepath.Ext(name), ".dll") {
		directory, err := windows.GetSystemDirectory()
		if err != nil {
			return ""
		}
		name = filepath.Join(directory, name)
	}
	suffix := strings.ToLower(filepath.Ext(name))
	if suffix != ".exe" && suffix != ".dll" && suffix != ".ico" && suffix != ".icl" && suffix != ".mun" {
		return ""
	}
	if !localFixedPath(name) {
		return ""
	}
	roots := []string{os.Getenv("ProgramFiles"), os.Getenv("ProgramFiles(x86)"), os.Getenv("ProgramW6432")}
	if sys, err := windows.GetWindowsDirectory(); err == nil {
		// Do not permit locations like Windows\Temp merely because they're under Windows.
		for _, dir := range []string{"System32", "SysWOW64", "SystemResources", "WinSxS"} {
			roots = append(roots, filepath.Join(sys, dir))
		}
		if strings.EqualFold(filepath.Dir(name), sys) {
			roots = append(roots, sys)
		} // direct Windows system resources only
	}
	// Validate before resolution so user-writable or network paths are not probed.
	// Validate the resolved path as well, so a mounted volume or redirected resource can't escape.
	if !insideRoots(name, roots) {
		return ""
	}
	resolved, err := filepath.EvalSymlinks(name)
	if err != nil || !localFixedPath(resolved) || !insideRoots(resolved, roots) {
		return ""
	}
	if sys, err := windows.GetWindowsDirectory(); err == nil && strings.EqualFold(filepath.Dir(name), sys) && !strings.EqualFold(filepath.Dir(resolved), sys) {
		return ""
	}
	return resolved
}
func localFixedPath(name string) bool {
	volume := filepath.VolumeName(name)
	if !filepath.IsAbs(name) || len(volume) != 2 || volume[1] != ':' || strings.ContainsAny(name[2:], ":*?%") {
		return false
	}
	root, err := windows.UTF16PtrFromString(volume + `\`)
	return err == nil && windows.GetDriveType(root) == windows.DRIVE_FIXED
}
func insideRoots(name string, roots []string) bool {
	lower := strings.ToLower(filepath.Clean(name))
	for _, r := range roots {
		if r == "" || !filepath.IsAbs(r) {
			continue
		}
		root := strings.TrimRight(strings.ToLower(filepath.Clean(r)), `\/ `)
		if len(root) > 2 && strings.HasPrefix(lower, root+`\`) {
			return true
		}
	}
	return false
}

func readStaticIcon(location string) []byte {
	p, index, err := splitIconLocation(location)
	if err != nil {
		return nil
	}
	local := staticIconPath(p)
	if local == "" {
		return nil
	}
	f, err := os.Open(local)
	if err != nil {
		return nil
	}
	defer f.Close()
	info, err := f.Stat()
	if err != nil || !info.Mode().IsRegular() || info.Size() < 6 || info.Size() > 256<<20 {
		return nil
	}
	// PE/ICO bytes are inspected without mapping or loading the .exe/.dll,
	// creating a Shell Item, invoking an icon handler, or starting a program.
	if strings.EqualFold(filepath.Ext(local), ".ico") {
		if index != 0 {
			return nil
		}
		return icoData(f, info.Size())
	}
	if data := peIconData(f, index); len(data) > 0 {
		return data
	}
	// New Windows releases may keep the static icon groups in SystemResources
	// companion files. Only look there for a verified system-module source.
	if sys, err := windows.GetWindowsDirectory(); err == nil && insideRoots(local, []string{filepath.Join(sys, "System32"), filepath.Join(sys, "SysWOW64")}) {
		alternate := staticIconPath(filepath.Join(sys, "SystemResources", filepath.Base(local)+".mun"))
		if alternate != "" {
			if h, err := os.Open(alternate); err == nil {
				defer h.Close()
				if meta, err := h.Stat(); err == nil && meta.Mode().IsRegular() && meta.Size() <= 256<<20 {
					return peIconData(h, index)
				}
			}
		}
	}
	return nil
}

func associatedIcon(ext string) image.Image {
	data := readStaticIcon(associationString(ext, 15)) // ASSOCSTR_DEFAULTICON
	if len(data) == 0 {
		// Some safe installed handlers expose only their application icon. This is
		// a registry lookup and a read-only resource parse, not a Shell open action.
		app := strings.TrimSpace(associationString(ext, 2)) // ASSOCSTR_EXECUTABLE
		if strings.EqualFold(filepath.Ext(strings.Trim(app, `"`)), ".exe") {
			data = readStaticIcon(app)
		}
	}
	if !validIconBody(data) {
		return nil
	}
	runtime.LockOSThread()
	defer runtime.UnlockOSThread()
	const size = 32
	handle, _, _ := iconFromImage.Call(uintptr(unsafe.Pointer(&data[0])), uintptr(len(data)), 1, 0x00030000, size, size, 0)
	if handle == 0 {
		return nil
	}
	defer destroyIcon.Call(handle)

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
		ok, _, _ := drawIcon.Call(dc, 0, 0, handle, size, size, 0, 0, 3)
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
