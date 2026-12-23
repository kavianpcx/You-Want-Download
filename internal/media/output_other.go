//go:build !linux && !windows

package media

import (
	"errors"
	"os"
)

func diskAvailable(string) (uint64, error) {
	return 0, errors.New("media disk-space query unavailable on this platform")
}
func commitOutput(from, to string) error  { return os.Link(from, to) }
func replacePreset(from, to string) error { return os.Rename(from, to) }
