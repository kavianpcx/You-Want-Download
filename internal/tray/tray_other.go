//go:build !windows

package tray

func Start(show, exit func()) (func(), bool) { return func() {}, false }
