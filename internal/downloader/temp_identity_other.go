//go:build !linux && !windows && go1.24

package downloader

import "os"

func temporaryFileIdentity(_ *os.File) (string, error)             { return "", errUnsafeTemporaryPath }
func removeVerifiedTemp(_ *os.Root, _ string, _ *os.File) error    { return errUnsafeTemporaryPath }
func renameVerifiedTemp(_ *os.Root, _, _ string, _ *os.File) error { return errUnsafeTemporaryPath }
