//go:build windows

package browserhandoff

import (
	"os"
	"path/filepath"
	"strings"

	"golang.org/x/sys/windows"
)

func lockPrefixParents(dir string) (func(), error) {
	volume := filepath.VolumeName(dir)
	if len(volume) != 2 || volume[1] != ':' || strings.Contains(dir[len(volume):], ":") {
		return nil, errPrefixUnsupported
	}
	root := volume + `\`
	folder, err := windows.UTF16PtrFromString(root)
	if err != nil || windows.GetDriveType(folder) != windows.DRIVE_FIXED {
		return nil, errPrefixUnsupported
	}
	var paths []string
	for d := filepath.Clean(dir); ; d = filepath.Dir(d) {
		paths = append(paths, d)
		if d == filepath.Dir(d) {
			break
		}
	}
	var held []windows.Handle
	unlock := func() {
		for i := len(held) - 1; i >= 0; i-- {
			_ = windows.CloseHandle(held[i])
		}
	}
	// Lock from volume root downward, denying opens for rename/deletion.
	// Open reparse points as objects, never follow them and trust a target.
	for i := len(paths) - 1; i >= 0; i-- {
		name, err := windows.UTF16PtrFromString(paths[i])
		if err != nil {
			unlock()
			return nil, errPrefixUnsupported
		}
		handle, err := windows.CreateFile(name, windows.FILE_READ_ATTRIBUTES,
			windows.FILE_SHARE_READ|windows.FILE_SHARE_WRITE, nil, windows.OPEN_EXISTING,
			windows.FILE_FLAG_BACKUP_SEMANTICS|windows.FILE_FLAG_OPEN_REPARSE_POINT, 0)
		if err != nil {
			unlock()
			return nil, errPrefixUnsupported
		}
		held = append(held, handle)
		var info windows.ByHandleFileInformation
		if windows.GetFileInformationByHandle(handle, &info) != nil ||
			info.FileAttributes&windows.FILE_ATTRIBUTE_REPARSE_POINT != 0 ||
			info.FileAttributes&windows.FILE_ATTRIBUTE_DIRECTORY == 0 {
			unlock()
			return nil, errPrefixUnsupported
		}
	}
	return unlock, nil
}

func openStableBrowserPrefix(path string) (*os.File, error) {
	name, err := windows.UTF16PtrFromString(path)
	if err != nil {
		return nil, errPrefixUnsupported
	}
	// Read-only sharing: deny other writers, deletion, or rename for the
	// duration of the snapshot. If Chrome keeps a write handle while
	// paused, this will fail safely; never request broader sharing.
	handle, err := windows.CreateFile(name, windows.GENERIC_READ, windows.FILE_SHARE_READ, nil, windows.OPEN_EXISTING,
		windows.FILE_FLAG_OPEN_REPARSE_POINT|windows.FILE_FLAG_SEQUENTIAL_SCAN, 0)
	if err != nil {
		return nil, err
	}
	var info windows.ByHandleFileInformation
	if windows.GetFileInformationByHandle(handle, &info) != nil || info.NumberOfLinks != 1 ||
		info.FileAttributes&(windows.FILE_ATTRIBUTE_REPARSE_POINT|windows.FILE_ATTRIBUTE_DIRECTORY) != 0 {
		_ = windows.CloseHandle(handle)
		return nil, errPrefixUnsupported
	}
	file := os.NewFile(uintptr(handle), path)
	if file == nil {
		_ = windows.CloseHandle(handle)
		return nil, errPrefixUnsupported
	}
	return file, nil
}
