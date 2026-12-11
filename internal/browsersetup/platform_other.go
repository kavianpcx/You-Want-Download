//go:build !windows

package browsersetup

import (
	"errors"
	"os/exec"
	"runtime"
)

func Browsers() []Browser { return []Browser{} }
func Locate(string) (string, string, error) {
	return "", "", errors.New("in-app extension setup is available on Windows")
}
func Register(string, string) error {
	return errors.New("in-app native messaging registration is available on Windows")
}
func Open(string, string) bool { return false }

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
