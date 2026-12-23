//go:build !windows && !linux && !darwin && !freebsd && !netbsd && !openbsd && !dragonfly

package collections

import (
	"errors"
	"os"
)

func lockFile(*os.File) error {
	return errors.New("collection persistence is not supported on this platform")
}

func unlockFile(*os.File) {}
