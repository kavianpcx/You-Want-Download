//go:build !linux && !windows

package downloader

import "errors"

func assemblyAvailableBytes(_ string) (uint64, error) {
	return 0, errors.New("disk availability not known")
}
