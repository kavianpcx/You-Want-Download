//go:build windows

package startup

import (
	"errors"
	"os"
	"sync"

	"golang.org/x/sys/windows"
	"golang.org/x/sys/windows/registry"
)

const runKey = `Software\Microsoft\Windows\CurrentVersion\Run`

var startupMu sync.Mutex
var errUnexpectedEntry = errors.New("could not update the Windows startup entry safely")

func Supported() bool { return true }

func Enabled() (bool, error) {
	startupMu.Lock()
	defer startupMu.Unlock()
	key, err := registry.OpenKey(registry.CURRENT_USER, runKey, registry.QUERY_VALUE)
	if errors.Is(err, registry.ErrNotExist) {
		return false, nil
	}
	if err != nil {
		return false, err
	}
	defer key.Close()
	return entryEnabled(key)
}

func entryEnabled(key registry.Key) (bool, error) {
	value, kind, err := key.GetStringValue(valueName)
	if errors.Is(err, registry.ErrNotExist) {
		return false, nil
	}
	if err != nil {
		return false, err
	}
	if _, ours := ownedPath(value); !ours || kind != registry.SZ {
		return false, errUnexpectedEntry
	}
	return true, nil
}

func SetEnabled(enabled bool) (bool, error) {
	startupMu.Lock()
	defer startupMu.Unlock()
	var command string
	if enabled {
		exe, err := os.Executable()
		if err != nil {
			return false, err
		}
		command, err = commandFor(exe)
		if err != nil {
			return false, err
		}
	}

	key, err := registry.OpenKey(registry.CURRENT_USER, runKey, registry.QUERY_VALUE|registry.SET_VALUE)
	if errors.Is(err, registry.ErrNotExist) {
		if !enabled {
			return false, nil
		}
		key, _, err = registry.CreateKey(registry.CURRENT_USER, runKey, registry.QUERY_VALUE|registry.SET_VALUE)
	}
	if err != nil {
		return false, err
	}
	defer key.Close()

	// Refuse to overwrite nonconforming data under even our own value name.
	current, err := entryEnabled(key)
	if err != nil {
		return false, err
	}
	if enabled {
		if err := key.SetStringValue(valueName, command); err != nil {
			return current, err
		}
	} else if current {
		if err := key.DeleteValue(valueName); err != nil && !errors.Is(err, registry.ErrNotExist) {
			return current, err
		}
	}
	return enabled, nil
}

const windowEventName = `Local\KavianPCX.YouWantDownload.Window.v1`

// NotifyRunningWindow wakes the app after the optional browser helper has
// staged a valid review. It does not create an event or start the application.
func NotifyRunningWindow() { signalExistingWindow(windowEventName) }

func signalExistingWindow(name string) bool {
	id, err := windows.UTF16PtrFromString(name)
	if err != nil {
		return false
	}
	event, err := windows.OpenEvent(windows.EVENT_MODIFY_STATE, false, id)
	if err != nil {
		return false
	}
	defer windows.CloseHandle(event)
	return windows.SetEvent(event) == nil
}

// PrimaryWindow provides one app instance per Windows desktop session. A
// normal shortcut launch requests to show the existing taskbar window;
// a duplicate sign-in launch never steals focus.
func PrimaryWindow(quiet bool) (listen func(func()), closeEvent func(), primary bool, err error) {
	id, err := windows.UTF16PtrFromString(windowEventName)
	if err != nil {
		return nil, nil, false, err
	}
	event, err := windows.CreateEvent(nil, 0, 0, id)
	if errors.Is(err, windows.ERROR_ALREADY_EXISTS) {
		defer windows.CloseHandle(event)
		if !quiet {
			err = windows.SetEvent(event)
		} else {
			err = nil
		}
		return nil, nil, false, err
	}
	if err != nil {
		return nil, nil, false, err
	}
	done := make(chan struct{})
	var worker sync.WaitGroup
	var lifecycle sync.Mutex
	started, closed := false, false
	listen = func(restore func()) {
		lifecycle.Lock()
		defer lifecycle.Unlock()
		if started || closed {
			return
		}
		started = true
		worker.Add(1)
		go func() {
			defer worker.Done()
			for {
				status, err := windows.WaitForSingleObject(event, 250)
				if err != nil {
					return
				}
				select {
				case <-done:
					return
				default:
				}
				if status == windows.WAIT_OBJECT_0 {
					restore()
				}
			}
		}()
	}
	closeEvent = func() {
		lifecycle.Lock()
		if closed {
			lifecycle.Unlock()
			return
		}
		closed = true
		close(done)
		lifecycle.Unlock()
		worker.Wait()
		_ = windows.CloseHandle(event)
	}
	return listen, closeEvent, true, nil
}
