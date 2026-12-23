//go:build !windows && !linux && !darwin && !freebsd && !netbsd && !openbsd && !dragonfly

package media

import (
	"errors"
	"os"
)

func lockPresetFile(*os.File) error {
	return errors.New("media preset persistence is not supported on this platform")
}

func lockComponentFile(*os.File, bool) error {
	return errors.New("media component locking unavailable on this platform")
}
