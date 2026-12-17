//go:build windows

package fileicons

import (
	"image"
	"os"
	"path/filepath"
	"regexp"
	"runtime"
	"strings"
	"sync"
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

var rootsOnce sync.Once
var knownRoots []string
var knownVariables map[string]string
var systemRoot string

func locations() {
	rootsOnce.Do(func() {
		fixed := func(id *windows.KNOWNFOLDERID) string {
			v, err := windows.KnownFolderPath(id, windows.KF_FLAG_DEFAULT_PATH|windows.KF_FLAG_DONT_VERIFY)
			if err != nil || !localFixedPath(v) {
				return ""
			}
			return v
		}
		pf, pf86, pf64 := fixed(windows.FOLDERID_ProgramFiles), fixed(windows.FOLDERID_ProgramFilesX86), fixed(windows.FOLDERID_ProgramFilesX64)
		for _, root := range []string{pf, pf86, pf64} {
			if root != "" {
				knownRoots = append(knownRoots, root)
			}
		}
		systemRoot, _ = windows.GetWindowsDirectory()
		if localFixedPath(systemRoot) {
			for _, dir := range []string{"System32", "SysWOW64", "SystemResources", "WinSxS"} {
				knownRoots = append(knownRoots, filepath.Join(systemRoot, dir))
			}
		}
		knownVariables = map[string]string{"programfiles": pf, "programfiles(x86)": pf86, "programw6432": pf64, "systemroot": systemRoot, "windir": systemRoot, "systemdrive": filepath.VolumeName(systemRoot)}
	})
}

var environmentVariable = regexp.MustCompile(`%[a-zA-Z0-9_()]+%`)

func staticIconPath(name string) string {
	locations()
	name = environmentVariable.ReplaceAllStringFunc(name, func(v string) string {
		if x := knownVariables[strings.ToLower(v[1:len(v)-1])]; x != "" {
			return x
		}
		return v
	})
	// Bare DLL names are eligible only in the actual system directory, never PATH.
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
	allowed := func(path string) bool {
		return insideRoots(path, knownRoots) || systemRoot != "" && strings.EqualFold(filepath.Dir(path), systemRoot)
	}
	// Fence both before path resolution and after it: no unsafe original path,
	// and no escaping a protected installation folder through a junction.
	if !allowed(filepath.Clean(name)) {
		return ""
	}
	resolved, err := filepath.EvalSymlinks(name)
	if err != nil || !localFixedPath(resolved) || !allowed(resolved) {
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

func readStaticIcon(location string, size int) []byte {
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
		return icoData(f, info.Size(), size)
	}
	if data := peIconData(f, index, size); len(data) > 0 {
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
					return peIconData(h, index, size)
				}
			}
		}
	}
	return nil
}

func associatedIcon(ext string, size int) image.Image {
	data := readStaticIcon(associationString(ext, 15), size) // ASSOCSTR_DEFAULTICON
	if len(data) == 0 {
		// Some safe installed handlers expose only their application icon. This is
		// a registry lookup and a read-only resource parse, not a Shell open action.
		app := strings.TrimSpace(associationString(ext, 2)) // ASSOCSTR_EXECUTABLE
		if strings.EqualFold(filepath.Ext(strings.Trim(app, `"`)), ".exe") {
			data = readStaticIcon(app, size)
		}
	}
	if !validIconBody(data) {
		return nil
	}
	runtime.LockOSThread()
	defer runtime.UnlockOSThread()
	handle, _, _ := iconFromImage.Call(uintptr(unsafe.Pointer(&data[0])), uintptr(len(data)), 1, 0x00030000, uintptr(size), uintptr(size), 0)
	if handle == 0 {
		return nil
	}
	defer destroyIcon.Call(handle)

	dc, _, _ := compatDC.Call(0)
	if dc == 0 {
		return nil
	}
	defer deleteDC.Call(dc)
	header := dibInfo{size: 40, width: int32(size), height: -int32(size), planes: 1, bits: 32}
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
		ok, _, _ := drawIcon.Call(dc, 0, 0, handle, uintptr(size), uintptr(size), 0, 0, 3)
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
