//go:build go1.24

package downloader

import (
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
)

// Follow the destination from an open volume root one component at a
// time. Root.Lstat uses handles, so directory identity does not depend on
// opening a second path-based handle with Windows' exclusive sharing flags.
// Short aliases are fine; symlinks, junctions, and other reparse points are
// not. Ownership still comes from the successful-publication receipt.
func openTemporaryRoot(dir string) (*os.Root, error) {
	dir = filepath.Clean(dir)
	volume := filepath.VolumeName(dir)
	relative := strings.TrimPrefix(dir[len(volume):], string(filepath.Separator))
	anchor, err := os.OpenRoot(volume + string(filepath.Separator))
	if err != nil {
		return nil, fmt.Errorf("open recorded volume: %w", err)
	}
	for _, base := range strings.Split(relative, string(filepath.Separator)) {
		if base == "" {
			continue
		}
		before, err := anchor.Lstat(base)
		if err != nil {
			_ = anchor.Close()
			return nil, fmt.Errorf("inspect destination component: %w", err)
		}
		if !before.IsDir() || isTemporaryReparsePoint(before) {
			_ = anchor.Close()
			return nil, fmt.Errorf("destination component is redirected or not a directory: %w", errUnsafeTemporaryPath)
		}
		child, err := anchor.OpenRoot(base)
		_ = anchor.Close()
		if err != nil {
			return nil, fmt.Errorf("open destination component: %w", err)
		}
		after, err := child.Lstat(".")
		if err != nil {
			_ = child.Close()
			return nil, fmt.Errorf("inspect opened destination: %w", err)
		}
		if !os.SameFile(before, after) || isTemporaryReparsePoint(after) {
			_ = child.Close()
			return nil, fmt.Errorf("destination changed during open: %w", errUnsafeTemporaryPath)
		}
		anchor = child
	}
	return anchor, nil
}

func cleanTemporaryReceipt(r *temporaryCleanup) error {
	if !r.valid() {
		return fmt.Errorf("invalid cleanup receipt: %w", errUnsafeTemporaryPath)
	}
	root, err := openReceiptDirectory(r)
	if r.TempToken != "" && emptyTemporaryStatus(err) {
		return nil
	}
	if err != nil {
		return err
	}
	defer root.Close()
	var lastErr error
	for _, name := range r.names() {
		// Case-fold subtraction even on case-sensitive directories: never
		// remove a path that could name the published ordinary file.
		if strings.EqualFold(name, r.PublishedFile) {
			lastErr = errUnsafeTemporaryPath
			continue
		}
		info, err := root.Lstat(name)
		if emptyTemporaryStatus(err) {
			continue
		}
		if err != nil {
			lastErr = err
			continue
		}
		if !info.Mode().IsRegular() || isTemporaryReparsePoint(info) {
			lastErr = fmt.Errorf("temporary entry is redirected or not a regular file: %w", errUnsafeTemporaryPath)
			continue
		}
		if r.TempToken == "" {
			// Previous releases persisted only exact paths. Keep recovery of
			// those receipts compatible; do not expose them to manual cleanup.
			if err := root.Remove(name); err != nil && !emptyTemporaryStatus(err) {
				lastErr = err
			}
			continue
		}
		id, ok := r.Files[name]
		if !ok {
			lastErr = errUnsafeTemporaryPath
			continue
		}
		if err := removeReceiptFile(root, name, id); err != nil && !emptyTemporaryStatus(err) {
			lastErr = err
		}
	}
	if lastErr == nil && r.TempToken != "" {
		lastErr = removeEmptyOwnedCache(r, root)
	}
	return lastErr
}

func openReceiptDirectory(r *temporaryCleanup) (*os.Root, error) {
	if r.TempToken == "" {
		return openTemporaryRoot(r.Directory)
	}
	return openTransferCache(&Job{ID: r.ID, Directory: r.Directory, TempToken: r.TempToken}, false)
}

func captureTemporaryFiles(r *temporaryCleanup) map[string]string {
	found := make(map[string]string)
	root, err := openReceiptDirectory(r)
	if err != nil {
		return found
	}
	defer root.Close()
	for _, name := range r.names() {
		f, err := openOwnedRegular(root, name, os.O_RDONLY)
		if err != nil {
			continue
		}
		id, err := temporaryFileIdentity(f)
		f.Close()
		if err == nil {
			found[name] = id
		}
	}
	return found
}

func removeReceiptFile(root *os.Root, name, expected string) error {
	f, err := openOwnedRegular(root, name, os.O_RDONLY)
	if err != nil {
		return err
	}
	defer f.Close()
	id, err := temporaryFileIdentity(f)
	if err != nil || id != expected {
		return errUnsafeTemporaryPath
	}
	return removeVerifiedTemp(root, name, f)
}

func inspectReceiptFile(r *temporaryCleanup, name, expected string) (int64, error) {
	root, err := openReceiptDirectory(r)
	if err != nil {
		return 0, err
	}
	defer root.Close()
	f, err := openOwnedRegular(root, name, os.O_RDONLY)
	if err != nil {
		return 0, err
	}
	defer f.Close()
	id, err := temporaryFileIdentity(f)
	if err != nil || id != expected {
		return 0, errUnsafeTemporaryPath
	}
	info, err := f.Stat()
	if err != nil {
		return 0, err
	}
	return info.Size(), nil
}

func applyReceiptFile(r *temporaryCleanup, name, expected string) error {
	root, err := openReceiptDirectory(r)
	if err != nil {
		return err
	}
	defer root.Close()
	return removeReceiptFile(root, name, expected)
}

func receiptCacheLocation(r *temporaryCleanup) *Job {
	return &Job{ID: r.ID, Directory: r.Directory, TempToken: r.TempToken}
}

func removeEmptyOwnedCache(r *temporaryCleanup, root *os.Root) error {
	dir, err := root.Open(".")
	if err != nil {
		return err
	}
	entries, err := dir.ReadDir(2)
	dir.Close()
	if err != nil && !errors.Is(err, io.EOF) {
		return err
	}
	// An unknown entry, even a plausible segment/mirror name, stays untouched.
	if len(entries) != 1 || entries[0].Name() != transferOwnerName {
		return errUnsafeTemporaryPath
	}
	marker, err := openOwnedRegular(root, transferOwnerName, os.O_RDONLY)
	if err != nil {
		return err
	}
	token, err := io.ReadAll(io.LimitReader(marker, 33))
	if err != nil || string(token) != r.TempToken {
		marker.Close()
		return errUnsafeTemporaryPath
	}
	err = removeVerifiedTemp(root, transferOwnerName, marker)
	marker.Close()
	if err != nil {
		return err
	}
	parent, err := openTransferCacheParent(receiptCacheLocation(r), false)
	if err != nil {
		return err
	}
	defer parent.Close()
	old, err := root.Lstat(".")
	if err != nil {
		return err
	}
	current, err := parent.Lstat(r.ID)
	if emptyTemporaryStatus(err) {
		return nil
	}
	if err != nil {
		return err
	}
	if !os.SameFile(old, current) || isTemporaryReparsePoint(current) {
		return errUnsafeTemporaryPath
	}
	// Never use recursive removal: if a new entry appeared, leave it in place.
	return parent.Remove(r.ID)
}
