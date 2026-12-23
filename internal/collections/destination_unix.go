//go:build aix || darwin || dragonfly || freebsd || linux || netbsd || openbsd || solaris

package collections

import "golang.org/x/sys/unix"

func destinationWritable(path string) error {
	return unix.Access(path, unix.W_OK|unix.X_OK)
}
