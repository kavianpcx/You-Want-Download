//go:build windows

package tray

import (
	"os"
	"runtime"
	"sync"
	"unsafe"

	"golang.org/x/sys/windows"
)

const (
	wmDestroy       = 0x0002
	wmClose         = 0x0010
	wmLeftButtonUp  = 0x0202
	wmRightButtonUp = 0x0205
	trayMessage     = 0x8001
	showUpdate      = 0x8002
	balloonClick    = 0x0405
)

var (
	user32                = windows.NewLazySystemDLL("user32.dll")
	shell32               = windows.NewLazySystemDLL("shell32.dll")
	kernel32              = windows.NewLazySystemDLL("kernel32.dll")
	createWindow          = user32.NewProc("CreateWindowExW")
	defWindowProc         = user32.NewProc("DefWindowProcW")
	destroyWindow         = user32.NewProc("DestroyWindow")
	getMessage            = user32.NewProc("GetMessageW")
	translateMessage      = user32.NewProc("TranslateMessage")
	dispatchMessage       = user32.NewProc("DispatchMessageW")
	registerClass         = user32.NewProc("RegisterClassExW")
	unregisterClass       = user32.NewProc("UnregisterClassW")
	registerWindowMessage = user32.NewProc("RegisterWindowMessageW")
	postMessage           = user32.NewProc("PostMessageW")
	postQuitMessage       = user32.NewProc("PostQuitMessage")
	loadIcon              = user32.NewProc("LoadIconW")
	destroyIcon           = user32.NewProc("DestroyIcon")
	createPopupMenu       = user32.NewProc("CreatePopupMenu")
	destroyMenu           = user32.NewProc("DestroyMenu")
	appendMenu            = user32.NewProc("AppendMenuW")
	getCursorPos          = user32.NewProc("GetCursorPos")
	setForegroundWindow   = user32.NewProc("SetForegroundWindow")
	trackPopupMenu        = user32.NewProc("TrackPopupMenu")
	extractIcon           = shell32.NewProc("ExtractIconExW")
	shellIcon             = shell32.NewProc("Shell_NotifyIconW")
	getModuleHandle       = kernel32.NewProc("GetModuleHandleW")
)

type point struct{ x, y int32 }
type winMessage struct {
	window         uintptr
	msg            uint32
	wParam, lParam uintptr
	time           uint32
	at             point
	private        uint32
}
type windowClass struct {
	size, style                        uint32
	proc                               uintptr
	classExtra, windowExtra            int32
	instance, icon, cursor, background uintptr
	menu, class                        *uint16
	smallIcon                          uintptr
}
type notification struct {
	size                uint32
	window              uintptr
	id, flags, callback uint32
	icon                uintptr
	tip                 [128]uint16
	state, stateMask    uint32
	info                [256]uint16
	timeout             uint32
	infoTitle           [64]uint16
	infoFlags           uint32
	guid                windows.GUID
	balloonIcon         uintptr
}

func utf16(s string) *uint16 {
	p, _ := windows.UTF16PtrFromString(s)
	return p
}

func popup(window uintptr) uintptr {
	var at point
	if ok, _, _ := getCursorPos.Call(uintptr(unsafe.Pointer(&at))); ok == 0 {
		return 0
	}
	menu, _, _ := createPopupMenu.Call()
	if menu == 0 {
		return 0
	}
	defer destroyMenu.Call(menu)
	appendMenu.Call(menu, 0, 1, uintptr(unsafe.Pointer(utf16("Open You Want Download"))))
	appendMenu.Call(menu, 0, 2, uintptr(unsafe.Pointer(utf16("Exit You Want Download"))))
	setForegroundWindow.Call(window)
	const returnCommand = 0x100
	const rightButton = 2
	item, _, _ := trackPopupMenu.Call(menu, returnCommand|rightButton, uintptr(at.x), uintptr(at.y), 0, window, 0)
	// Required to dismiss the next menu when the user clicks elsewhere.
	postMessage.Call(window, 0, 0, 0)
	return item
}

// Start registers the app's notification area icon on a dedicated Win32 message
// thread. The UI can keep its own normal native webview thread and lifecycle.
func Start(show, exit func()) (stop func(), updateNotice func(), available bool) {
	ready := make(chan uintptr, 1)
	done := make(chan struct{})
	go func() {
		runtime.LockOSThread()
		defer runtime.UnlockOSThread()
		defer close(done)
		name := utf16("KavianPCX.YouWantDownload.Tray")
		instance, _, _ := getModuleHandle.Call(0)
		recreated, _, _ := registerWindowMessage.Call(uintptr(unsafe.Pointer(utf16("TaskbarCreated"))))
		var icon uintptr
		if exe, err := os.Executable(); err == nil {
			extractIcon.Call(uintptr(unsafe.Pointer(utf16(exe))), 0, 0, uintptr(unsafe.Pointer(&icon)), 1)
		}
		if icon != 0 {
			defer destroyIcon.Call(icon)
		} else {
			icon, _, _ = loadIcon.Call(0, 32512)
		}
		var data notification
		data.size = uint32(unsafe.Sizeof(data))
		data.id, data.flags, data.callback, data.icon = 1, 7, trayMessage, icon
		copy(data.tip[:], windows.StringToUTF16("You Want Download"))
		notify := func(op uintptr) bool {
			ok, _, _ := shellIcon.Call(op, uintptr(unsafe.Pointer(&data)))
			return ok != 0
		}
		// The callback is process-lifetime, and registered only once per process.
		proc := windows.NewCallback(func(window uintptr, msg uint32, w, l uintptr) uintptr {
			switch {
			case msg == trayMessage:
				switch l {
				case wmLeftButtonUp, balloonClick:
					go show()
				case wmRightButtonUp:
					switch popup(window) {
					case 1:
						go show()
					case 2:
						go exit()
					}
				}
				return 0
			case msg == showUpdate:
				// NIM_MODIFY with NIF_INFO changes only the balloon, keeping the
				// registered icon/callback untouched. Respect Windows quiet time.
				balloon := notification{size: data.size, window: window, id: data.id, flags: 0x10, infoFlags: 0x81}
				copy(balloon.infoTitle[:], windows.StringToUTF16("You Want Download update"))
				copy(balloon.info[:], windows.StringToUTF16("An update is available. Click to review."))
				shellIcon.Call(1, uintptr(unsafe.Pointer(&balloon)))
				return 0
			case recreated != 0 && uintptr(msg) == recreated:
				notify(0)
				return 0
			case msg == wmClose:
				destroyWindow.Call(window)
				return 0
			case msg == wmDestroy:
				notify(2)
				postQuitMessage.Call(0)
				return 0
			default:
				result, _, _ := defWindowProc.Call(window, uintptr(msg), w, l)
				return result
			}
		})
		class := windowClass{proc: proc, instance: instance, class: name}
		class.size = uint32(unsafe.Sizeof(class))
		id, _, _ := registerClass.Call(uintptr(unsafe.Pointer(&class)))
		if id == 0 {
			ready <- 0
			return
		}
		defer unregisterClass.Call(uintptr(unsafe.Pointer(name)), instance)
		window, _, _ := createWindow.Call(0, uintptr(unsafe.Pointer(name)), uintptr(unsafe.Pointer(name)), 0, 0, 0, 0, 0, 0, 0, instance, 0)
		if window == 0 {
			ready <- 0
			return
		}
		data.window = window
		if !notify(0) {
			destroyWindow.Call(window)
			ready <- 0
			return
		}
		ready <- window
		var m winMessage
		for {
			status, _, _ := getMessage.Call(uintptr(unsafe.Pointer(&m)), 0, 0, 0)
			if int32(status) <= 0 {
				break
			}
			translateMessage.Call(uintptr(unsafe.Pointer(&m)))
			dispatchMessage.Call(uintptr(unsafe.Pointer(&m)))
		}
		notify(2)
	}()
	window := <-ready
	if window == 0 {
		return func() {}, func() {}, false
	}
	var once sync.Once
	return func() {
		once.Do(func() { postMessage.Call(window, 0x001f, 0, 0); postMessage.Call(window, wmClose, 0, 0); <-done })
	}, func() { postMessage.Call(window, showUpdate, 0, 0) }, true
}
