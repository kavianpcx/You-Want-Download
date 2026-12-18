//go:build !go1.24

package downloader

import "os"

func createBrowserOwnedPart(job *Job, name string) (*os.File, error) {
	return nil, errBrowserHandoff
}

func removeAbortedBrowserPrefix(receipt browserPreparation) error {
	if receipt.Prefix == (browserOwnedPrefix{}) {
		return nil
	}
	return errBrowserHandoff
}

func discardBrowserOwnedPart(job *Job, name string, created *os.File) error {
	return errBrowserHandoff
}
