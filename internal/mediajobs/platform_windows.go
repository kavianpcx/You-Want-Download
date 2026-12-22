package mediajobs

import (
	"errors"
	"golang.org/x/sys/windows"
	"os"
)

func isWindows() bool { return true }
func lockStore(f *os.File) error {
	var over windows.Overlapped
	if e := windows.LockFileEx(windows.Handle(f.Fd()), windows.LOCKFILE_EXCLUSIVE_LOCK|windows.LOCKFILE_FAIL_IMMEDIATELY, 0, 1, 0, &over); e != nil {
		return errors.New("media jobs are owned by another running application")
	}
	return nil
}
func replaceState(from, to string) error {
	a, e := windows.UTF16PtrFromString(from)
	if e != nil {
		return e
	}
	b, e := windows.UTF16PtrFromString(to)
	if e != nil {
		return e
	}
	return windows.MoveFileEx(a, b, windows.MOVEFILE_REPLACE_EXISTING|windows.MOVEFILE_WRITE_THROUGH)
}
