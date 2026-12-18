//go:build windows

package downloader

import (
	"errors"
	"time"

	"golang.org/x/sys/windows"
)

func replaceStateFile(from, to string) error {
	src, err := windows.UTF16PtrFromString(from)
	if err != nil {
		return err
	}
	dst, err := windows.UTF16PtrFromString(to)
	if err != nil {
		return err
	}
	// A reader that omitted FILE_SHARE_DELETE (including a backup tool or
	// virus scanner) can briefly prevent replacement. Keep the durable previous
	// snapshot in place and retry the same atomic operation, never delete first.
	for _, delay := range [...]time.Duration{0, 10, 25, 50, 100, 200} {
		if delay > 0 {
			time.Sleep(delay * time.Millisecond)
		}
		err = windows.MoveFileEx(src, dst, windows.MOVEFILE_REPLACE_EXISTING|windows.MOVEFILE_WRITE_THROUGH)
		if !errors.Is(err, windows.ERROR_SHARING_VIOLATION) && !errors.Is(err, windows.ERROR_LOCK_VIOLATION) &&
			!errors.Is(err, windows.ERROR_ACCESS_DENIED) {
			return err
		}
	}
	return err
}
