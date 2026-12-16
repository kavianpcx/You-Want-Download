//go:build !windows

package tray

func Start(show, exit, showFailures func()) (func(), func(), func(string, string) bool, bool) {
	return func() {}, func() {}, func(string, string) bool { return false }, false
}
