//go:build go1.24

package downloader

import (
	"os"
	"path/filepath"
	"strings"
)

// OpenRoot anchors operations inside the recorded destination after opening
// it. Do not follow symlink/junction aliases in the recorded absolute path.
func cleanTemporaryReceipt(r *temporaryCleanup) error {
	if !r.valid() {
		return errUnsafeTemporaryPath
	}
	dir := filepath.Clean(r.Directory)
	resolved, err := filepath.EvalSymlinks(dir)
	if err != nil {
		return err
	}
	if !sameTemporaryPath(resolved, dir) {
		return errUnsafeTemporaryPath
	}
	previously, err := os.Lstat(dir)
	if err != nil {
		return err
	}
	if !previously.IsDir() || isTemporaryReparsePoint(previously) {
		return errUnsafeTemporaryPath
	}
	root, err := os.OpenRoot(dir)
	if err != nil {
		return err
	}
	defer root.Close()
	now, err := root.Stat(".")
	if err != nil {
		return err
	}
	if !os.SameFile(previously, now) {
		return errUnsafeTemporaryPath
	}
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
			lastErr = errUnsafeTemporaryPath
			continue
		}
		if err := root.Remove(name); err != nil && !emptyTemporaryStatus(err) {
			lastErr = err
		}
	}
	return lastErr
}
