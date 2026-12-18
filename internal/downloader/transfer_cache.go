package downloader

import (
	"encoding/hex"
	"os"
	"path/filepath"
)

const transferCacheName = ".ywd-cache"

func validCacheToken(s string) bool {
	b, err := hex.DecodeString(s)
	return err == nil && len(b) == 16
}

func transferDir(j *Job) string {
	if j.TempToken != "" && validCacheToken(j.TempToken) && validCacheToken(j.ID) {
		return filepath.Join(j.Directory, transferCacheName, j.ID)
	}
	return j.Directory
}

// Only the new on-disk layout is registered for newly added jobs. An older
// job without this marker always reads and writes its historical paths.
func setNewTransferLayout(j *Job) {
	if transferCacheSupported {
		j.TempToken = newID()
	}
}

func removeCacheOrLegacy(j *Job, p string) error {
	if j.TempToken == "" {
		return os.Remove(p)
	}
	return removeTransferCacheFile(j, filepath.Base(p))
}

func renameCacheOrLegacy(j *Job, from, to string) error {
	if j.TempToken == "" {
		return os.Rename(from, to)
	}
	return renameTransferCacheFile(j, filepath.Base(from), filepath.Base(to))
}

func partialStat(j *Job, p string) (os.FileInfo, error) {
	if j.TempToken == "" {
		return os.Stat(p)
	}
	return statTransferCacheFile(j, filepath.Base(p))
}

func partialOpen(j *Job, p string, flags int) (*os.File, error) {
	if j.TempToken == "" {
		return os.OpenFile(p, flags, 0600)
	}
	return openTransferCacheFile(j, filepath.Base(p), flags)
}
