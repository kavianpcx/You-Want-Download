//go:build go1.24

package downloader

import (
	"context"
	"io"
	"os"
	"path/filepath"
)

func createBrowserOwnedPart(job *Job, name string) (*os.File, error) {
	root, err := openTransferCache(job, false)
	if err != nil {
		return nil, err
	}
	defer root.Close()
	if !validTemporaryName(name) {
		return nil, errUnsafeTemporaryPath
	}
	return root.OpenFile(name, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
}

// An aborted reservation is first made durable by the caller. Delete only a
// complete matching private part with a verified handle, never browser data
// or an unrecognized file in this directory.
func removeAbortedBrowserPrefix(receipt browserPreparation) error {
	if receipt.Prefix == (browserOwnedPrefix{}) {
		return nil
	}
	job := receipt.prefixJob()
	root, err := openTransferCache(job, false)
	if os.IsNotExist(err) {
		return nil
	}
	if err != nil {
		return err
	}
	defer root.Close()
	e := Engine{}
	name := filepath.Base(e.partPath(job, 0))
	f, err := openOwnedRegular(root, name, os.O_RDONLY)
	if err == nil {
		if err = receipt.Prefix.verify(context.Background(), f, io.Discard); err == nil {
			err = removeVerifiedTemp(root, name, f)
		}
		_ = f.Close()
	}
	if err != nil && !os.IsNotExist(err) {
		return err
	}
	r := temporaryCleanup{ID: job.ID, Directory: job.Directory, TempToken: job.TempToken}
	return removeEmptyOwnedCache(&r, root)
}

func discardBrowserOwnedPart(job *Job, name string, created *os.File) error {
	root, err := openTransferCache(job, false)
	if err != nil {
		return err
	}
	defer root.Close()
	return removeVerifiedTemp(root, name, created)
}
