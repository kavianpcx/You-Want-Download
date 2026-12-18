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
	wmDestroy            = 0x0002
	wmClose              = 0x0010
	wmSettingChange      = 0x001a
	wmDisplayChange      = 0x007e
	wmThemeChanged       = 0x031a
	wmLeftButtonUp       = 0x0202
	wmRightButtonUp      = 0x0205
	trayMessage          = 0x8001
	showUpdate           = 0x8002
	balloonClick         = 0x0405
	balloonHide          = 0x0403
	balloonTimeout       = 0x0404
	showFailure          = 0x8003
	noticeUpdate         = 1
	noticeFailure        = 2
	nifInfo              = 0x10
	niifInfo             = 1
	niifWarning          = 2
	niifUser             = 4
	niifRespectQuietTime = 0x80
)

var (
	user32                     = windows.NewLazySystemDLL("user32.dll")
	shell32                    = windows.NewLazySystemDLL("shell32.dll")
	kernel32                   = windows.NewLazySystemDLL("kernel32.dll")
	createWindow               = user32.NewProc("CreateWindowExW")
	defWindowProc              = user32.NewProc("DefWindowProcW")
	destroyWindow              = user32.NewProc("DestroyWindow")
	getMessage                 = user32.NewProc("GetMessageW")
	translateMessage           = user32.NewProc("TranslateMessage")
	dispatchMessage            = user32.NewProc("DispatchMessageW")
	registerClass              = user32.NewProc("RegisterClassExW")
	unregisterClass            = user32.NewProc("UnregisterClassW")
	registerWindowMessage      = user32.NewProc("RegisterWindowMessageW")
	postMessage                = user32.NewProc("PostMessageW")
	postQuitMessage            = user32.NewProc("PostQuitMessage")
	loadIcon                   = user32.NewProc("LoadIconW")
	destroyIcon                = user32.NewProc("DestroyIcon")
	createPopupMenu            = user32.NewProc("CreatePopupMenu")
	destroyMenu                = user32.NewProc("DestroyMenu")
	appendMenu                 = user32.NewProc("AppendMenuW")
	getCursorPos               = user32.NewProc("GetCursorPos")
	setForegroundWindow        = user32.NewProc("SetForegroundWindow")
	trackPopupMenu             = user32.NewProc("TrackPopupMenu")
	extractIcon                = shell32.NewProc("ExtractIconExW")
	shellIcon                  = shell32.NewProc("Shell_NotifyIconW")
	queryUserNotificationState = shell32.NewProc("SHQueryUserNotificationState")
	getModuleHandle            = kernel32.NewProc("GetModuleHandleW")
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

type failureNotice struct{ title, message string }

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
func Start(show, exit, showFailures func()) (stop func(), updateNotice func(), failNotice func(string, string) bool, available bool) {
	failures := make(chan failureNotice, 1)
	ready := make(chan uintptr, 1)
	done := make(chan struct{})
	go func() {
		runtime.LockOSThread()
		defer runtime.UnlockOSThread()
		defer close(done)
		name := utf16("KavianPCX.YouWantDownload.Tray")
		instance, _, _ := getModuleHandle.Call(0)
		recreated, _, _ := registerWindowMessage.Call(uintptr(unsafe.Pointer(utf16("TaskbarCreated"))))
		var icon, brandedBalloon uintptr
		if exe, err := os.Executable(); err == nil {
			extractIcon.Call(uintptr(unsafe.Pointer(utf16(exe))), 0, uintptr(unsafe.Pointer(&brandedBalloon)), uintptr(unsafe.Pointer(&icon)), 1)
		}
		if icon != 0 {
			defer destroyIcon.Call(icon)
		} else {
			icon, _, _ = loadIcon.Call(0, 32512)
		}
		if brandedBalloon != 0 {
			defer destroyIcon.Call(brandedBalloon)
		}
		var data notification
		data.size = uint32(unsafe.Sizeof(data))
		data.id, data.flags, data.callback, data.icon = 1, 7, trayMessage, icon
		style := currentNovaTrayStyle()
		monoIcon := makeNovaTrayIcon(style)
		if monoIcon != 0 {
			data.icon = monoIcon
		}
		defer func() {
			if monoIcon != 0 {
				destroyIcon.Call(monoIcon)
			}
		}()
		copy(data.tip[:], windows.StringToUTF16("You Want Download"))
		notify := func(op uintptr) bool {
			ok, _, _ := shellIcon.Call(op, uintptr(unsafe.Pointer(&data)))
			return ok != 0
		}
		refreshBrand := func(recreated bool) {
			nextStyle := currentNovaTrayStyle()
			if nextStyle == style || data.window == 0 {
				return
			}
			next := makeNovaTrayIcon(nextStyle)
			old := data.icon
			data.icon = icon
			if next != 0 {
				data.icon = next
			}
			if !recreated && !notify(1) {
				data.icon = old
				if next != 0 {
					destroyIcon.Call(next)
				}
				return
			}
			if monoIcon != 0 {
				destroyIcon.Call(monoIcon)
			}
			monoIcon, style = next, nextStyle
		}

		// A single icon has a single balloon click callback. Serialize banners
		// so an update click can never be redirected to the Failed view.
		active, updatePending := 0, false
		display := func(kind int, title, message string) bool {
			flags := uint32(niifInfo | niifRespectQuietTime)
			if kind == noticeFailure {
				var state uint32
				const acceptsNotifications = 5
				status, _, _ := queryUserNotificationState.Call(uintptr(unsafe.Pointer(&state)))
				if int32(status) >= 0 && state != acceptsNotifications {
					return false
				}
				flags = niifWarning | niifRespectQuietTime
			}
			balloon := notification{size: data.size, window: data.window, id: data.id, flags: nifInfo, infoFlags: flags}
			// Updates are app-branded; download failures retain the distinct warning symbol.
			if kind == noticeUpdate && brandedBalloon != 0 {
				balloon.infoFlags = niifUser | niifRespectQuietTime
				balloon.balloonIcon = brandedBalloon
			}
			copyNotice(balloon.infoTitle[:], title)
			copyNotice(balloon.info[:], message)
			ok, _, _ := shellIcon.Call(1, uintptr(unsafe.Pointer(&balloon)))
			if ok != 0 {
				active = kind
			}
			return ok != 0
		}
		next := func() {
			if active != 0 {
				return
			}
			select {
			case failure := <-failures:
				if display(noticeFailure, failure.title, failure.message) {
					return
				}
			default:
			}
			if updatePending {
				updatePending = false
				display(noticeUpdate, "You Want Download update", "An update is available. Click to review.")
			}
		}
		// The callback is process-lifetime, and registered only once per process.
		proc := windows.NewCallback(func(window uintptr, msg uint32, w, l uintptr) uintptr {
			switch {
			case msg == trayMessage:
				switch l {
				case wmLeftButtonUp:
					go show()
				case balloonClick:
					target := active
					active = 0
					if target == noticeFailure {
						go showFailures()
					} else if target == noticeUpdate {
						go show()
					}
					next()
				case balloonHide, balloonTimeout:
					active = 0
					next()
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
				updatePending = true
				next()
				return 0
			case msg == showFailure:
				next()
				return 0
			case recreated != 0 && uintptr(msg) == recreated:
				refreshBrand(true)
				active = 0
				if notify(0) {
					next()
				}
				return 0
			case msg == wmSettingChange || msg == wmThemeChanged || msg == wmDisplayChange:
				refreshBrand(false)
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
		return func() {}, func() {}, func(string, string) bool { return false }, false
	}
	var once sync.Once
	return func() {
			once.Do(func() { postMessage.Call(window, 0x001f, 0, 0); postMessage.Call(window, wmClose, 0, 0); <-done })
		}, func() { postMessage.Call(window, showUpdate, 0, 0) }, func(title, message string) bool {
			select {
			case <-done:
				return false
			default:
			}
			select {
			case failures <- failureNotice{title, message}:
				posted, _, _ := postMessage.Call(window, showFailure, 0, 0)
				return posted != 0
			default:
				return false
			}
		}, true
}
