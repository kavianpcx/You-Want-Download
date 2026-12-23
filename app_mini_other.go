//go:build !windows

package main

// Wails exposes screen dimensions but not portable monitor work-area origins.
// Without native bounds verification, don't persist or replay coordinates.
// The existing WindowCenter on the current display is the safe fallback.
func currentMiniPoint() *miniPoint  { return nil }
func moveMiniPoint(*miniPoint) bool { return false }

// Non-Windows work-area origins cannot be verified through Wails; retain
// the current platform-managed position during a transition.
func fitMiniWindow() bool { return true }
