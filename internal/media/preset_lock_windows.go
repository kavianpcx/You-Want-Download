//go:build windows

package media

import (
	"errors"
	"os"
	"time"

	"golang.org/x/sys/windows"
)

func lockPresetFile(f *os.File) error {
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
	return errors.New("media preset storage is busy; try again")
}

func lockComponentFile(f *os.File, shared bool) error {
	flags := uint32(windows.LOCKFILE_FAIL_IMMEDIATELY)
	if !shared {
		flags |= windows.LOCKFILE_EXCLUSIVE_LOCK
	}
	var off windows.Overlapped
	if e := windows.LockFileEx(windows.Handle(f.Fd()), flags, 0, 1, 0, &off); e != nil {
		return errors.New("media component is busy in another operation; try again")
	}
	return nil
}
