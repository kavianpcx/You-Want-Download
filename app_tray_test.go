package main

import "testing"

func TestWindowCloseTrayPolicy(t *testing.T) {
	for _, tc := range []struct {
		name                           string
		tray, enabled, exiting, update bool
		want                           bool
	}{
		{name: "Windows opted in", tray: true, enabled: true, want: true},
		{name: "Windows declined", tray: true},
		{name: "Shell registration failed", enabled: true},
		{name: "Explicit Exit", tray: true, enabled: true, exiting: true},
		{name: "Verified updater restart", tray: true, enabled: true, update: true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			if got := shouldHideForWindowClose(tc.tray, tc.enabled, tc.exiting, tc.update); got != tc.want {
				t.Fatalf("got hide=%t, want %t", got, tc.want)
			}
		})
	}
}
