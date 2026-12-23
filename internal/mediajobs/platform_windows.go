package mediajobs

import (
	"errors"
	"os"
	"time"

	"golang.org/x/sys/windows"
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
	// Windows can transiently deny replacement while a backup, scanner or
	// other reader holds a handle to either file. Retry the same atomic
	// operation within a short bound. Never unlink the durable old state
	// before replacing it, or report a failed replacement as committed.
	for _, delay := range [...]time.Duration{0, 10, 25, 50, 100, 200, 400, 800} {
		if delay > 0 {
			time.Sleep(delay * time.Millisecond)
		}
		e = windows.MoveFileEx(a, b, windows.MOVEFILE_REPLACE_EXISTING|windows.MOVEFILE_WRITE_THROUGH)
		if !errors.Is(e, windows.ERROR_SHARING_VIOLATION) && !errors.Is(e, windows.ERROR_LOCK_VIOLATION) &&
			!errors.Is(e, windows.ERROR_ACCESS_DENIED) {
			return e
		}
	}
	return e
}
