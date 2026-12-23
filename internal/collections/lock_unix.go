//go:build linux || darwin || freebsd || netbsd || openbsd || dragonfly

package collections

import (
	"errors"
	"os"
	"time"

	"golang.org/x/sys/unix"
)

func lockFile(f *os.File) error {
	deadline := time.Now().Add(collectionLockWait)
	for {
		err := unix.Flock(int(f.Fd()), unix.LOCK_EX|unix.LOCK_NB)
		if !errors.Is(err, unix.EWOULDBLOCK) && !errors.Is(err, unix.EINTR) {
			return err
		}
		if !sleepLockRetry(deadline) {
			return errors.New("collection storage is busy; try again")
		}
	}
}

func unlockFile(f *os.File) {
	_ = unix.Flock(int(f.Fd()), unix.LOCK_UN)
}
