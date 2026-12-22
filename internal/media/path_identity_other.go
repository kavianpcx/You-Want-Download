//go:build !windows

package media

import "path/filepath"

func sameCleanPath(resolved, original string) bool {
	return filepath.Clean(resolved) == filepath.Clean(original)
}
