//go:build !windows

package downloader

import "os"

func isTemporaryReparsePoint(info os.FileInfo) bool {
	return info.Mode()&os.ModeSymlink != 0
}

func sameTemporaryPath(a, b string) bool { return a == b }
