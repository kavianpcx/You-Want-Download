//go:build windows

package collections

import (
	"errors"
	"os"
	"time"

	"golang.org/x/sys/windows"
)

func lockFile(f *os.File) error {
	for _, delay := range [...]time.Duration{0, 10, 25, 50, 100, 200, 300, 500} {
		if delay > 0 {
			time.Sleep(delay * time.Millisecond)
		}
		var offset windows.Overlapped
		err := windows.LockFileEx(windows.Handle(f.Fd()), windows.LOCKFILE_EXCLUSIVE_LOCK|windows.LOCKFILE_FAIL_IMMEDIATELY, 0, 1, 0, &offset)
		if !errors.Is(err, windows.ERROR_LOCK_VIOLATION) {
			return err
		}
	}
	return errors.New("collection storage is busy; try again")
}
