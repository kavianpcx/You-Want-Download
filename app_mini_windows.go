//go:build windows

package main

import (
	"os"
	"syscall"
	"unsafe"

	"golang.org/x/sys/windows"
)

var miniUser32 = windows.NewLazySystemDLL("user32.dll")
var miniFindWindow = miniUser32.NewProc("FindWindowW")
var miniWindowPID = miniUser32.NewProc("GetWindowThreadProcessId")
var miniGetRect = miniUser32.NewProc("GetWindowRect")
var miniMonitor = miniUser32.NewProc("MonitorFromRect")
var miniMonitorInfo = miniUser32.NewProc("GetMonitorInfoW")
var miniSetWindowPos = miniUser32.NewProc("SetWindowPos")

func miniMainWindow() (uintptr, miniRect, bool) {
	var r miniRect
	title, _ := syscall.UTF16PtrFromString("You Want Download")
	hwnd, _, _ := miniFindWindow.Call(0, uintptr(unsafe.Pointer(title)))
	if hwnd == 0 {
		return 0, r, false
	}
	var pid uint32
	miniWindowPID.Call(hwnd, uintptr(unsafe.Pointer(&pid)))
	if pid != uint32(os.Getpid()) {
		return 0, r, false
	}
	ok, _, _ := miniGetRect.Call(hwnd, uintptr(unsafe.Pointer(&r)))
	return hwnd, r, ok != 0 && r.Right > r.Left && r.Bottom > r.Top
}
func miniWorkArea(r miniRect) (miniRect, bool) {
	var info struct {
		Size          uint32
		Monitor, Work miniRect
		Flags         uint32
	}
	// MONITOR_DEFAULTTONULL: don't choose another screen for off-screen points.
	mon, _, _ := miniMonitor.Call(uintptr(unsafe.Pointer(&r)), 0)
	if mon == 0 {
		return miniRect{}, false
	}
	info.Size = uint32(unsafe.Sizeof(info))
	ok, _, _ := miniMonitorInfo.Call(mon, uintptr(unsafe.Pointer(&info)))
	return info.Work, ok != 0
}
func currentMiniPoint() *miniPoint {
	_, r, ok := miniMainWindow()
	if !ok {
		return nil
	}
	work, ok := miniWorkArea(r)
	if !ok || !miniContained(r, work) {
		return nil
	}
	return &miniPoint{r.Left, r.Top}
}
func moveMiniPoint(p *miniPoint) bool {
	hwnd, old, ok := miniMainWindow()
	if !ok {
		return false
	}
	r, ok := miniRectAt(p, old.Right-old.Left, old.Bottom-old.Top)
	if !ok {
		return false
	}
	work, ok := miniWorkArea(r)
	if !ok || !miniContained(r, work) {
		return false
	}
	// Wails' Windows WindowSetPosition uses *current work-area* offsets but
	// WindowGetPosition returns absolute physical coordinates. Use verified
	// Win32 coordinates on this process' own top-level window, not renderer
	// supplied monitor values. SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE.
	moved, _, _ := miniSetWindowPos.Call(hwnd, 0, uintptr(int64(p.X)), uintptr(int64(p.Y)), 0, 0, 0x15)
	if moved == 0 {
		return false
	}
	// Crossing monitors may change the window size via WM_DPICHANGED. If the
	// resulting rectangle no longer fits, caller centers as a safe fallback.
	return currentMiniPoint() != nil
}

// fitMiniWindow observes actual Windows geometry after a fixed mini resize.
func fitMiniWindow() bool {
	_, rect, ok := miniMainWindow()
	if !ok {
		return false
	}
	work, ok := miniWorkArea(rect)
	if !ok {
		return false
	}
	if miniContained(rect, work) {
		return true
	}
	position, ok := miniClampPosition(rect, work)
	return ok && moveMiniPoint(position)
}
