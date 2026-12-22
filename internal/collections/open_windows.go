//go:build windows

package collections

import (
	"errors"
	"os"
	"time"

	"golang.org/x/sys/windows"
)

func openLockFile(path string) (*os.File, error) {
	// Lock identity must remain stable: do not share delete on this file.
	deadline := time.Now().Add(collectionLockWait)
	for {
		f, err := os.OpenFile(path, os.O_CREATE|os.O_RDWR, 0600)
		if !errors.Is(err, windows.ERROR_SHARING_VIOLATION) && !errors.Is(err, windows.ERROR_LOCK_VIOLATION) {
			return f, err
		}
		if !sleepLockRetry(deadline) {
			return nil, err
		}
	}
}

func openStateFile(path string) (*os.File, error) {
	// A reader sees one complete version through its handle. Allow replacement
	// while that handle remains open: os.Open normally omits FILE_SHARE_DELETE.
	p, err := windows.UTF16PtrFromString(path)
	if err != nil {
		return nil, err
	}
	deadline := time.Now().Add(collectionLockWait)
	for {
		h, err := windows.CreateFile(p, windows.GENERIC_READ, windows.FILE_SHARE_READ|windows.FILE_SHARE_WRITE|windows.FILE_SHARE_DELETE, nil, windows.OPEN_EXISTING, windows.FILE_ATTRIBUTE_NORMAL, 0)
		if err == nil {
			return os.NewFile(uintptr(h), path), nil
		}
		if !errors.Is(err, windows.ERROR_SHARING_VIOLATION) && !errors.Is(err, windows.ERROR_LOCK_VIOLATION) {
			return nil, &os.PathError{Op: "open", Path: path, Err: err}
		}
		if !sleepLockRetry(deadline) {
			return nil, &os.PathError{Op: "open", Path: path, Err: err}
		}
	}
}
