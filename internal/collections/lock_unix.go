//go:build linux || darwin || freebsd || netbsd || openbsd || dragonfly

package collections

import (
	"errors"
	"os"
	"time"

	"golang.org/x/sys/unix"
)

func lockFile(f *os.File) error {
	for _, delay := range [...]time.Duration{0, 10, 25, 50, 100, 200, 300, 500} {
		if delay > 0 {
			time.Sleep(delay * time.Millisecond)
		}
		err := unix.Flock(int(f.Fd()), unix.LOCK_EX|unix.LOCK_NB)
		if !errors.Is(err, unix.EWOULDBLOCK) && !errors.Is(err, unix.EINTR) {
			return err
		}
	}
	return errors.New("collection storage is busy; try again")
}
