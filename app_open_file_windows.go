//go:build windows

package main

import (
	"errors"
	"golang.org/x/sys/windows"
	"runtime"
	"unsafe"
)

func openPlatformCompletedFile(path string) error {
	verb, _ := windows.UTF16PtrFromString("open")
	target, err := windows.UTF16PtrFromString(path)
	if err != nil {
		return err
	}
	proc := windows.NewLazySystemDLL("shell32.dll").NewProc("ShellExecuteW")
	if err := proc.Find(); err != nil {
		return errors.New("Windows file association could not be opened")
	}
	result, _, _ := proc.Call(0, uintptr(unsafe.Pointer(verb)), uintptr(unsafe.Pointer(target)), 0, 0, 1)
	runtime.KeepAlive(verb)
	runtime.KeepAlive(target)
	if result <= 32 {
		return errors.New("Windows could not open this completed file")
	}
	return nil
}
