//go:build go1.24

package downloader

import (
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"runtime"
)

const transferCacheSupported = runtime.GOOS == "windows" || runtime.GOOS == "linux"
const transferOwnerName = ".ywd-owner-v1"

// Refuse existing aliases at every path segment. A fresh random child is
// claimed exclusively and has a token persisted in the job before first use.
// Unknown or copied/mismatched owner artifacts are never repaired in place.
func openTransferCacheParent(j *Job, create bool) (*os.Root, error) {
	if !validCacheToken(j.ID) || !validCacheToken(j.TempToken) || !filepath.IsAbs(j.Directory) {
		return nil, errUnsafeTemporaryPath
	}
	dest, err := openTemporaryRoot(j.Directory)
	if err != nil {
		return nil, err
	}
	defer dest.Close()
	if create {
		if err := dest.Mkdir(transferCacheName, 0700); err != nil && !errors.Is(err, os.ErrExist) {
			return nil, err
		}
	}
	return ownedDirectoryChild(dest, transferCacheName)
}

func ownedDirectoryChild(root *os.Root, name string) (*os.Root, error) {
	before, err := root.Lstat(name)
	if err != nil {
		return nil, err
	}
	if !before.IsDir() || isTemporaryReparsePoint(before) {
		return nil, errUnsafeTemporaryPath
	}
	child, err := root.OpenRoot(name)
	if err != nil {
		return nil, err
	}
	after, err := child.Lstat(".")
	if err != nil || !os.SameFile(before, after) || isTemporaryReparsePoint(after) {
		child.Close()
		return nil, errUnsafeTemporaryPath
	}
	return child, nil
}

func openTransferCache(j *Job, create bool) (*os.Root, error) {
	parent, err := openTransferCacheParent(j, create)
	if err != nil {
		return nil, err
	}
	defer parent.Close()
	fresh := false
	if create {
		err = parent.Mkdir(j.ID, 0700)
		switch {
		case err == nil:
			fresh = true
		case !errors.Is(err, os.ErrExist):
			return nil, err
		}
	}
	root, err := ownedDirectoryChild(parent, j.ID)
	if err != nil {
		return nil, err
	}
	if fresh {
		f, err := root.OpenFile(transferOwnerName, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
		if err != nil {
			root.Close()
			return nil, err
		}
		_, werr := io.WriteString(f, j.TempToken)
		if err = errors.Join(werr, f.Sync(), f.Close()); err != nil {
			root.Close()
			return nil, err
		}
	}
	if err = verifyCacheMarker(root, j.TempToken); err != nil {
		root.Close()
		return nil, err
	}
	return root, nil
}

func verifyCacheMarker(root *os.Root, token string) error {
	f, err := openOwnedRegular(root, transferOwnerName, os.O_RDONLY)
	if err != nil {
		return fmt.Errorf("download cache has no verified owner marker: %w", errUnsafeTemporaryPath)
	}
	defer f.Close()
	b, err := io.ReadAll(io.LimitReader(f, 33))
	if err != nil || string(b) != token {
		return errUnsafeTemporaryPath
	}
	return nil
}

func prepareTransferCache(j *Job) error {
	if j.TempToken == "" {
		return nil
	}
	r, err := openTransferCache(j, true)
	if err != nil {
		return fmt.Errorf("could not open owned download cache: %w", err)
	}
	return r.Close()
}
func validTemporaryName(name string) bool {
	return filepath.IsLocal(name) && filepath.Base(name) == name
}

func openOwnedRegular(root *os.Root, name string, flags int) (*os.File, error) {
	if !validTemporaryName(name) {
		return nil, errUnsafeTemporaryPath
	}
	info, err := root.Lstat(name)
	if errors.Is(err, os.ErrNotExist) && flags&os.O_CREATE != 0 {
		return root.OpenFile(name, flags|os.O_EXCL, 0600)
	}
	if err != nil {
		return nil, err
	}
	if !info.Mode().IsRegular() || isTemporaryReparsePoint(info) {
		return nil, errUnsafeTemporaryPath
	}
	// Validate the opened object before any truncation. os.Root prevents a
	// path traversal, and SameFile ensures a rejected alias isn't modified.
	f, err := root.OpenFile(name, flags&^(os.O_TRUNC|os.O_CREATE), 0600)
	if err != nil {
		return nil, err
	}
	actual, err := f.Stat()
	if err != nil || !os.SameFile(info, actual) || isTemporaryReparsePoint(actual) {
		f.Close()
		return nil, errUnsafeTemporaryPath
	}
	// A hard-link alias is not an owned single cache entry. In particular,
	// never truncate through one to a user's ordinary file.
	if _, err := temporaryFileIdentity(f); err != nil {
		f.Close()
		return nil, err
	}
	if flags&os.O_TRUNC != 0 {
		if err = f.Truncate(0); err != nil {
			f.Close()
			return nil, err
		}
	}
	return f, nil
}

func openTransferCacheFile(j *Job, name string, flags int) (*os.File, error) {
	root, err := openTransferCache(j, false)
	if err != nil {
		return nil, err
	}
	defer root.Close()
	return openOwnedRegular(root, name, flags)
}

func statTransferCacheFile(j *Job, name string) (os.FileInfo, error) {
	root, err := openTransferCache(j, false)
	if err != nil {
		return nil, err
	}
	defer root.Close()
	info, err := root.Lstat(name)
	if err != nil {
		return nil, err
	}
	if !info.Mode().IsRegular() || isTemporaryReparsePoint(info) {
		return nil, errUnsafeTemporaryPath
	}
	return info, nil
}
func removeTransferCacheFile(j *Job, name string) error {
	root, err := openTransferCache(j, false)
	if err != nil {
		return err
	}
	defer root.Close()
	f, err := openOwnedRegular(root, name, os.O_RDONLY)
	if err != nil {
		return err
	}
	defer f.Close()
	return removeVerifiedTemp(root, name, f)
}
func renameTransferCacheFile(j *Job, from, to string) error {
	root, err := openTransferCache(j, false)
	if err != nil {
		return err
	}
	defer root.Close()
	f, err := openOwnedRegular(root, from, os.O_RDONLY)
	if err != nil {
		return err
	}
	defer f.Close()
	d, err := root.Lstat(to)
	if err != nil && !errors.Is(err, os.ErrNotExist) {
		return err
	}
	if d != nil && (!d.Mode().IsRegular() || isTemporaryReparsePoint(d)) {
		return errUnsafeTemporaryPath
	}
	return renameVerifiedTemp(root, from, to, f)
}
