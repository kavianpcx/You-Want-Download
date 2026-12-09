//go:build !windows

package updater

import (
	"context"
	"errors"
)

func installMode() Mode { return Manual }
func Prepare(context.Context, string, string, func() error, func(Progress)) (string, error) {
	return "", errors.New("in-app installation isn't supported on this platform; use the release page")
}
func RunHelper(string) bool { return false }
