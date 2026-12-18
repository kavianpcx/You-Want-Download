//go:build !go1.24

package downloader

import "os"

const transferCacheSupported = false

func prepareTransferCache(j *Job) error {
	if j.TempToken != "" {
		return errUnsafeTemporaryPath
	}
	return nil
}
func openTransferCacheFile(_ *Job, _ string, _ int) (*os.File, error) {
	return nil, errUnsafeTemporaryPath
}
func statTransferCacheFile(_ *Job, _ string) (os.FileInfo, error) { return nil, errUnsafeTemporaryPath }
func removeTransferCacheFile(_ *Job, _ string) error              { return errUnsafeTemporaryPath }
func renameTransferCacheFile(_ *Job, _, _ string) error           { return errUnsafeTemporaryPath }
