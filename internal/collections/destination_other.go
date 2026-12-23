//go:build !windows && !aix && !darwin && !dragonfly && !freebsd && !linux && !netbsd && !openbsd && !solaris

package collections

import "errors"

func destinationWritable(path string) error {
	return errors.New("folder permission inspection is not available on this platform")
}
