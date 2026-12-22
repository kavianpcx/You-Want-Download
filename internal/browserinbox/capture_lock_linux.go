//go:build linux

package browserinbox

import (
	"os"
	"syscall"
)

func lockCaptureFile(f *os.File) error { return syscall.Flock(int(f.Fd()), syscall.LOCK_EX) }
func unlockCaptureFile(f *os.File)     { _ = syscall.Flock(int(f.Fd()), syscall.LOCK_UN) }
