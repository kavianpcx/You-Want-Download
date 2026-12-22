//go:build !windows && !linux && !darwin && !freebsd && !netbsd && !openbsd && !dragonfly

package mediajobs

import (
	"errors"
	"os"
)

func isWindows() bool                    { return false }
func lockStore(*os.File) error           { return errors.New("media job storage unavailable on this platform") }
func replaceState(from, to string) error { return os.Rename(from, to) }
