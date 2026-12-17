//go:build windows

package main

import (
	"errors"
	"runtime"
	"unsafe"

	"golang.org/x/sys/windows"
)

const windowsFilePropertiesSupported = true

var (
	filePropertyShell   = windows.NewLazySystemDLL("shell32.dll").NewProc("SHObjectProperties")
	filePropertyOLE     = windows.NewLazySystemDLL("ole32.dll")
	filePropertyCOMInit = filePropertyOLE.NewProc("CoInitializeEx")
	filePropertyCOMDone = filePropertyOLE.NewProc("CoUninitialize")
)

func showPlatformFileProperties(path string) error {
	// Native shell property sheet for an absolute file path. No execution,
	// Explorer command string, intermediary script, or UI-supplied target.
	const shopFilePath = 2
	const apartmentThreaded = 2
	utf16, err := windows.UTF16PtrFromString(path)
	if err != nil {
		return errFilePropertiesUnavailable
	}
	runtime.LockOSThread()
	defer runtime.UnlockOSThread()
	if err := filePropertyShell.Find(); err != nil {
		return errors.New("Windows could not open this file's Properties")
	}
	result, _, _ := filePropertyCOMInit.Call(0, apartmentThreaded)
	if int32(result) < 0 {
		return errors.New("Windows could not open this file's Properties")
	}
	defer filePropertyCOMDone.Call()
	ok, _, _ := filePropertyShell.Call(0, shopFilePath, uintptr(unsafe.Pointer(utf16)), 0)
	runtime.KeepAlive(utf16)
	if ok == 0 {
		return errors.New("Windows could not open this file's Properties")
	}
	return nil
}
