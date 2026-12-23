//go:build windows

package collections

import "golang.org/x/sys/windows"

func destinationWritable(path string) error {
	name, err := windows.UTF16PtrFromString(path)
	if err != nil {
		return err
	}
	// OPEN_EXISTING only. Request creation rights on the directory handle;
	// no file creation, deletion, or other write is performed.
	const fileAddFile = 0x0002
	const fileAddSubdirectory = 0x0004
	handle, err := windows.CreateFile(name, fileAddFile|fileAddSubdirectory, windows.FILE_SHARE_READ|windows.FILE_SHARE_WRITE|windows.FILE_SHARE_DELETE, nil, windows.OPEN_EXISTING, windows.FILE_FLAG_BACKUP_SEMANTICS, 0)
	if err != nil {
		return err
	}
	return windows.CloseHandle(handle)
}
