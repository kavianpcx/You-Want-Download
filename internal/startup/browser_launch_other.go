//go:build !windows

package startup

import "errors"

// The non-Windows build currently has no shared primary-instance guard for
// reliable native-message launch. Keep manual opening instead of creating a
// second download engine.
func RecordBrowserLaunch(string) error {
	return errors.New("automatic browser launch is not available on this platform")
}
func WakeOrLaunchBrowserReview() bool { return false }
