//go:build !windows

package collections

import "os"

func openLockFile(path string) (*os.File, error) {
	return os.OpenFile(path, os.O_CREATE|os.O_RDWR, 0600)
}
func openStateFile(path string) (*os.File, error) { return os.Open(path) }
