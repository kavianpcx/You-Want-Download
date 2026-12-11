//go:build !windows

package startup

import "errors"

func Supported() bool        { return false }
func Enabled() (bool, error) { return false, nil }
func SetEnabled(bool) (bool, error) {
	return false, errors.New("launch at sign-in is only available on Windows")
}

// PrimaryWindow has no Windows startup work on other platforms.
func PrimaryWindow(bool) (func(func()), func(), bool, error) {
	return func(func()) {}, func() {}, true, nil
}

// NotifyRunningWindow is a no-op on platforms without a Windows tray.
func NotifyRunningWindow() {}
