//go:build go1.24

package downloader

import (
	"fmt"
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
	root, err := openTemporaryRoot(r.Directory)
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
		if err := root.Remove(name); err != nil && !emptyTemporaryStatus(err) {
			lastErr = err
		}
	}
	return lastErr
}
