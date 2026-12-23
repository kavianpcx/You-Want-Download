//go:build !windows

package browsersetup

import (
	"errors"
	"os/exec"
	"runtime"
)

func Choices() []Browser {
	choices := catalogWithDetected(nil)
	for i := range choices {
		choices[i].DetectionUnavailable = true
	}
	return choices
}

func Browsers() []Browser { return []Browser{} }
func Locate(string) (string, string, error) {
	return "", "", errors.New("in-app extension setup is available on Windows")
}
func Register(string, string) error {
	return errors.New("in-app native messaging registration is available on Windows")
}
func IdentifyPortable(string) (Browser, error) {
	return Browser{}, errors.New("portable browser inspection is available on Windows")
}
func Open(string) bool               { return false }
func Registered(string, string) bool { return false }

func Reveal(directory string) bool {
	program := "xdg-open"
	if runtime.GOOS == "darwin" {
		program = "open"
	}
	cmd := exec.Command(program, directory)
	if cmd.Start() != nil {
		return false
	}
	go cmd.Wait()
	return true
}

// Linux setup may continue to use existing manual native registration without
// a desktop-readable process-attributed setup receipt.
func RecordNativeConnection()                               {}
func HasRecentNativeConnection(string, string, string) bool { return false }
