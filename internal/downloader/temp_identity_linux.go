//go:build linux && go1.24

package downloader

import (
	"fmt"
	"os"
	"syscall"

	"golang.org/x/sys/unix"
)

func temporaryFileIdentity(f *os.File) (string, error) {
	info, err := f.Stat()
	if err != nil {
		return "", err
	}
	raw, ok := info.Sys().(*syscall.Stat_t)
	if !ok || raw.Nlink != 1 || !info.Mode().IsRegular() {
		return "", errUnsafeTemporaryPath
	}
	return fmt.Sprintf("%x:%x:%d:%d:%d:%d:%d", raw.Dev, raw.Ino, raw.Ctim.Sec, raw.Ctim.Nsec, raw.Mtim.Sec, raw.Mtim.Nsec, raw.Size), nil
}

func verifyTempEntry(root *os.Root, name string, f *os.File) error {
	old, err := f.Stat()
	if err != nil {
		return err
	}
	now, err := root.Lstat(name)
	if err != nil {
		return err
	}
	if !os.SameFile(old, now) || !now.Mode().IsRegular() || isTemporaryReparsePoint(now) {
		return errUnsafeTemporaryPath
	}
	return nil
}
func removeVerifiedTemp(root *os.Root, name string, f *os.File) error {
	if err := verifyTempEntry(root, name, f); err != nil {
		return err
	}
	return root.Remove(name)
}
func renameVerifiedTemp(root *os.Root, from, to string, f *os.File) error {
	if err := verifyTempEntry(root, from, f); err != nil {
		return err
	}
	d, err := root.Open(".")
	if err != nil {
		return err
	}
	defer d.Close()
	return unix.Renameat(int(d.Fd()), from, int(d.Fd()), to)
}
