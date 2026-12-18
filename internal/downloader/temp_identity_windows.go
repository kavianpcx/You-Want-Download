//go:build windows && go1.24

package downloader

import (
	"fmt"
	"os"
	"unsafe"

	"golang.org/x/sys/windows"
)

func temporaryFileIdentity(f *os.File) (string, error) {
	var info windows.ByHandleFileInformation
	if err := windows.GetFileInformationByHandle(windows.Handle(f.Fd()), &info); err != nil {
		return "", err
	}
	if info.NumberOfLinks != 1 || info.FileAttributes&(windows.FILE_ATTRIBUTE_REPARSE_POINT|windows.FILE_ATTRIBUTE_DIRECTORY) != 0 {
		return "", errUnsafeTemporaryPath
	}
	return fmt.Sprintf("%08x:%08x%08x:%08x%08x:%08x%08x:%08x%08x", info.VolumeSerialNumber, info.FileIndexHigh, info.FileIndexLow, info.CreationTime.HighDateTime, info.CreationTime.LowDateTime, info.LastWriteTime.HighDateTime, info.LastWriteTime.LowDateTime, info.FileSizeHigh, info.FileSizeLow), nil
}

func verifiedTempWindowsHandle(root *os.Root, name string, verified *os.File) (windows.Handle, *os.File, error) {
	d, err := root.Open(".")
	if err != nil {
		return 0, nil, err
	}
	h := windows.InvalidHandle
	obj, err := windows.NewNTUnicodeString(name)
	if err != nil {
		d.Close()
		return 0, nil, err
	}
	oa := &windows.OBJECT_ATTRIBUTES{ObjectName: obj, RootDirectory: windows.Handle(d.Fd()), Attributes: windows.OBJ_CASE_INSENSITIVE}
	oa.Length = uint32(unsafe.Sizeof(*oa))
	var io windows.IO_STATUS_BLOCK
	// Request DELETE on an anchored directory-relative handle; Windows checks
	// sharing before opening. Never follow a final-component reparse point.
	err = windows.NtCreateFile(&h, windows.DELETE|windows.FILE_READ_ATTRIBUTES|windows.SYNCHRONIZE, oa, &io, nil, 0,
		windows.FILE_SHARE_READ|windows.FILE_SHARE_WRITE|windows.FILE_SHARE_DELETE, windows.FILE_OPEN,
		windows.FILE_NON_DIRECTORY_FILE|windows.FILE_OPEN_REPARSE_POINT|windows.FILE_SYNCHRONOUS_IO_NONALERT, 0, 0)
	if err != nil {
		d.Close()
		return 0, nil, err
	}
	var a, b windows.ByHandleFileInformation
	err1 := windows.GetFileInformationByHandle(h, &a)
	err2 := windows.GetFileInformationByHandle(windows.Handle(verified.Fd()), &b)
	if err1 != nil || err2 != nil || a.FileAttributes&(windows.FILE_ATTRIBUTE_REPARSE_POINT|windows.FILE_ATTRIBUTE_DIRECTORY) != 0 || a.NumberOfLinks != 1 ||
		a.VolumeSerialNumber != b.VolumeSerialNumber || a.FileIndexLow != b.FileIndexLow || a.FileIndexHigh != b.FileIndexHigh {
		windows.CloseHandle(h)
		d.Close()
		return 0, nil, errUnsafeTemporaryPath
	}
	return h, d, nil
}

func removeVerifiedTemp(root *os.Root, name string, f *os.File) error {
	h, d, err := verifiedTempWindowsHandle(root, name, f)
	if err != nil {
		return err
	}
	defer d.Close()
	defer windows.CloseHandle(h)
	flag := byte(1)
	return windows.SetFileInformationByHandle(h, windows.FileDispositionInfo, &flag, 1)
}

func renameVerifiedTemp(root *os.Root, from, to string, f *os.File) error {
	name, err := windows.UTF16FromString(to)
	if err != nil {
		return err
	}
	h, d, err := verifiedTempWindowsHandle(root, from, f)
	if err != nil {
		return err
	}
	defer d.Close()
	defer windows.CloseHandle(h)
	type renameInfo struct {
		Replace uint32
		Root    windows.Handle
		Length  uint32
		Name    uint16
	}
	var layout renameInfo
	length := len(name) - 1
	b := make([]byte, int(unsafe.Offsetof(layout.Name))+length*2)
	form := (*renameInfo)(unsafe.Pointer(&b[0]))
	form.Replace = 1
	form.Root = windows.Handle(d.Fd())
	form.Length = uint32(length * 2)
	copy(unsafe.Slice(&form.Name, length), name[:length])
	var io windows.IO_STATUS_BLOCK
	return windows.NtSetInformationFile(h, &io, &b[0], uint32(len(b)), windows.FileRenameInformation)
}
