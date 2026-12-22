//go:build !linux && !windows

package browserinbox

import (
	"errors"
	"os"
)

func lockCaptureFile(_ *os.File) error {
	return errors.New("browser capture is not available on this platform")
}
func unlockCaptureFile(_ *os.File) {}
