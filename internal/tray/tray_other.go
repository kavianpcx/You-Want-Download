//go:build !windows

package tray

func Start(show, exit func()) (func(), func(), bool) { return func() {}, func() {}, false }
