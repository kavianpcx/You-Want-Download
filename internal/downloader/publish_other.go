//go:build !windows

package downloader

import "os"

// Link publishes the assembled file atomically and fails if the target exists.
func publishFile(from, to string) error { return os.Link(from, to) }
