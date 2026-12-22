package media

import (
	"golang.org/x/sys/unix"
	"os"
)

func diskAvailable(dir string) (uint64, error) {
	var s unix.Statfs_t
	if e := unix.Statfs(dir, &s); e != nil {
		return 0, e
	}
	return uint64(s.Bavail) * uint64(s.Bsize), nil
}
func commitOutput(from, to string) error {
	e := unix.Renameat2(unix.AT_FDCWD, from, unix.AT_FDCWD, to, unix.RENAME_NOREPLACE)
	if e == unix.EINVAL || e == unix.ENOSYS || e == unix.EOPNOTSUPP {
		if e = os.Link(from, to); e != nil {
			return e
		}
		return nil
	}
	return e
}
func replacePreset(from, to string) error { return os.Rename(from, to) }
