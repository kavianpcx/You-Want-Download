package media

import (
	"golang.org/x/sys/windows"
	"path/filepath"
	"strings"
)

// Win32 short (8.3) aliases are not reparse points. Go EvalSymlinks on
// Windows expands those aliases using FindFirstFile, so a plain EqualFold
// comparison incorrectly rejects ordinary runner/user temp directories such
// as C:\Users\RUNNER~1\... . Do not use os.SameFile alone: a junction and its
// target have the same file identity after following the junction.
// First reject every reparse-point ancestor of the ORIGINAL path, including
// directory junctions/mount points; only then compare long-name spelling.
// GetFileAttributesW returns the link's own attributes for a final symlink.
func sameCleanPath(resolved, original string) bool {
	original = normalWinPrefix(filepath.Clean(original))
	resolved = normalWinPrefix(filepath.Clean(resolved))
	if !filepath.IsAbs(original) || !filepath.IsAbs(resolved) || !ordinaryWindowsPath(original) || !ordinaryWindowsPath(resolved) {
		return false
	}
	if !noReparseDirectory(original) {
		return false
	}
	a, ok := longWindowsPath(resolved)
	if !ok {
		return false
	}
	b, ok := longWindowsPath(original)
	if !ok {
		return false
	}
	return strings.EqualFold(a, b)
}

// Remove only the equivalent DOS/UNC extended-length prefix. Other NT device
// namespaces are not ordinary storage paths and must never be treated as equal.
func normalWinPrefix(path string) string {
	if len(path) >= 8 && strings.EqualFold(path[:8], `\\?\UNC\`) {
		return `\\` + path[8:]
	}
	if len(path) >= 7 && strings.HasPrefix(path, `\\?\`) && path[5] == ':' && path[6] == '\\' {
		return path[4:]
	}
	return path
}
func ordinaryWindowsPath(path string) bool {
	if strings.HasPrefix(path, `\\?\`) || strings.HasPrefix(path, `\\.\`) || strings.HasPrefix(path, `\??\`) {
		return false
	}
	return filepath.VolumeName(path) != ""
}
func apiWindowsPath(path string) string {
	if strings.HasPrefix(path, `\\`) {
		return `\\?\UNC\` + path[2:]
	}
	return `\\?\` + path
}
func noReparseDirectory(path string) bool {
	// Check from original leaf to root. A link in any intermediate component is
	// then queried as a FINAL component, not followed by GetFileAttributesW.
	for {
		ptr, e := windows.UTF16PtrFromString(apiWindowsPath(path))
		if e != nil {
			return false
		}
		attrs, e := windows.GetFileAttributes(ptr)
		if e != nil || attrs&windows.FILE_ATTRIBUTE_REPARSE_POINT != 0 || attrs&windows.FILE_ATTRIBUTE_DIRECTORY == 0 {
			return false
		}
		parent := filepath.Dir(path)
		if parent == path {
			break
		}
		if parent == "." || parent == "" {
			return false
		}
		path = parent
	}
	return true
}
func longWindowsPath(path string) (string, bool) {
	ptr, e := windows.UTF16PtrFromString(apiWindowsPath(path))
	if e != nil {
		return "", false
	}
	// The extended Win32 namespace permits at most 32767 UTF-16 code units.
	// Allocate that fixed bound only for this brief validation, not per transfer.
	buf := make([]uint16, 32768)
	n, e := windows.GetLongPathName(ptr, &buf[0], uint32(len(buf)))
	if e != nil || n == 0 || n >= uint32(len(buf)) {
		return "", false
	}
	out := normalWinPrefix(filepath.Clean(windows.UTF16ToString(buf[:n])))
	if !ordinaryWindowsPath(out) {
		return "", false
	}
	return out, true
}
