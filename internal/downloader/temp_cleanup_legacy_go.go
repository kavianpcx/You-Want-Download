//go:build !go1.24

package downloader

import "errors"

// Official builds already use Go 1.24. Keep source builds on the declared
// Go 1.23 floor safe: journal cleanup, but do not delete via unanchored paths.
func cleanTemporaryReceipt(_ *temporaryCleanup) error {
	return errors.New("safe background cleanup requires a Go 1.24 build")
}

func captureTemporaryFiles(_ *temporaryCleanup) map[string]string { return nil }
func inspectReceiptFile(_ *temporaryCleanup, _, _ string) (int64, error) {
	return 0, errUnsafeTemporaryPath
}
func applyReceiptFile(_ *temporaryCleanup, _, _ string) error { return errUnsafeTemporaryPath }
