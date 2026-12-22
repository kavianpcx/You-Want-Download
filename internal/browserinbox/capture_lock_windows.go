//go:build windows

package browserinbox

import (
	"golang.org/x/sys/windows"
	"os"
)

func lockCaptureFile(f *os.File) error {
	var over windows.Overlapped
	return windows.LockFileEx(windows.Handle(f.Fd()), windows.LOCKFILE_EXCLUSIVE_LOCK, 0, 1, 0, &over)
}
func unlockCaptureFile(f *os.File) {
	var over windows.Overlapped
	_ = windows.UnlockFileEx(windows.Handle(f.Fd()), 0, 1, 0, &over)
}
