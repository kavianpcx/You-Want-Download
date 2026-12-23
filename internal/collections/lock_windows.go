//go:build windows

package collections

import (
	"errors"
	"os"
	"time"

	"golang.org/x/sys/windows"
)

func lockFile(f *os.File) error {
	deadline := time.Now().Add(collectionLockWait)
	for {
		var offset windows.Overlapped
		err := windows.LockFileEx(windows.Handle(f.Fd()), windows.LOCKFILE_EXCLUSIVE_LOCK|windows.LOCKFILE_FAIL_IMMEDIATELY, 0, 1, 0, &offset)
		if !errors.Is(err, windows.ERROR_LOCK_VIOLATION) {
			return err
		}
		if !sleepLockRetry(deadline) {
			return errors.New("collection storage is busy; try again")
		}
	}
}

func unlockFile(f *os.File) {
	var offset windows.Overlapped
	_ = windows.UnlockFileEx(windows.Handle(f.Fd()), 0, 1, 0, &offset)
}
