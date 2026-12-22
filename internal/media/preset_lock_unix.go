//go:build linux || darwin || freebsd || netbsd || openbsd || dragonfly

package media

import (
	"errors"
	"os"
	"time"

	"golang.org/x/sys/unix"
)

func lockPresetFile(f *os.File) error {
	for _, delay := range [...]time.Duration{0, 10, 25, 50, 100, 200, 300, 500} {
		if delay > 0 {
			time.Sleep(delay * time.Millisecond)
		}
		err := unix.Flock(int(f.Fd()), unix.LOCK_EX|unix.LOCK_NB)
		if !errors.Is(err, unix.EWOULDBLOCK) && !errors.Is(err, unix.EINTR) {
			return err
		}
	}
	return errors.New("media preset storage is busy; try again")
}

func lockComponentFile(f *os.File, shared bool) error {
	mode := unix.LOCK_EX
	if shared {
		mode = unix.LOCK_SH
	}
	if e := unix.Flock(int(f.Fd()), mode|unix.LOCK_NB); e != nil {
		return errors.New("media component is busy in another operation; try again")
	}
	return nil
}
