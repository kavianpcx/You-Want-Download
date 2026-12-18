package downloader

import (
	"golang.org/x/sys/windows"
	"unsafe"
)

var windowsFreeDiskBytes = windows.NewLazySystemDLL("kernel32.dll").NewProc("GetDiskFreeSpaceExW")

func assemblyAvailableBytes(directory string) (uint64, error) {
	path, err := windows.UTF16PtrFromString(directory)
	if err != nil {
		return 0, err
	}
	var a uint64
	result, _, callErr := windowsFreeDiskBytes.Call(uintptr(unsafe.Pointer(path)), uintptr(unsafe.Pointer(&a)), 0, 0)
	if result == 0 {
		return 0, callErr
	}
	return a, nil
}
