package downloader

import (
	"os"
	"strings"
	"syscall"
)

func isTemporaryReparsePoint(info os.FileInfo) bool {
	attrs, ok := info.Sys().(*syscall.Win32FileAttributeData)
	return !ok || attrs.FileAttributes&syscall.FILE_ATTRIBUTE_REPARSE_POINT != 0
}

func sameTemporaryPath(a, b string) bool { return strings.EqualFold(a, b) }
