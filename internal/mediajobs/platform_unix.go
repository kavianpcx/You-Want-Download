//go:build linux || darwin || freebsd || netbsd || openbsd || dragonfly

package mediajobs

import (
	"errors"
	"golang.org/x/sys/unix"
	"os"
)

func isWindows() bool { return false }
func lockStore(f *os.File) error {
	if e := unix.Flock(int(f.Fd()), unix.LOCK_EX|unix.LOCK_NB); e != nil {
		return errors.New("media jobs are owned by another running application")
	}
	return nil
}
func replaceState(from, to string) error { return os.Rename(from, to) }
