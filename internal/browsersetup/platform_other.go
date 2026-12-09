//go:build !windows

package browsersetup

import "errors"

func Browsers() []Browser { return []Browser{} }
func Locate(string) (string, string, error) {
	return "", "", errors.New("in-app extension setup is available on Windows")
}
func Register(string, string) error {
	return errors.New("in-app native messaging registration is available on Windows")
}
func Open(string, string) bool { return false }
