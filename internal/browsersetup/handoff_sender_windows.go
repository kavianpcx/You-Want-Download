//go:build windows

package browsersetup

import (
	"os"
	"path/filepath"
	"strings"

	"golang.org/x/sys/windows"
)

// IdentifyNativeHandoffPeer performs a live check for each offer frame. A
// prior Connected receipt, browser string supplied by the extension, or mere
// possession of chrome-extension:// arguments is insufficient.
func IdentifyNativeHandoffPeer() (NativeHandoffPeer, bool) {
	root, err := os.UserConfigDir()
	if err != nil {
		return NativeHandoffPeer{}, false
	}
	manifest, err := VerifyChromiumHost(root)
	if err != nil || !chromiumHostMatchesCurrentExecutable(manifest) {
		return NativeHandoffPeer{}, false
	}
	pid := uint32(os.Getpid())
	self, ok := browserProcess(pid)
	if !ok {
		return NativeHandoffPeer{}, false
	}
	parents, err := nativeProcessAncestors()
	if err != nil {
		return NativeHandoffPeer{}, false
	}
	windowsRoot, err := windows.GetWindowsDirectory()
	if err != nil {
		return NativeHandoffPeer{}, false
	}
	id, browser, ok := identifyNativeLauncher(pid, self.started, parents, browserProcess, nativeBrowserID,
		func(image string) bool {
			return strings.EqualFold(image, filepath.Join(windowsRoot, "System32", "cmd.exe")) ||
				strings.EqualFold(image, filepath.Join(windowsRoot, "SysWOW64", "cmd.exe"))
		})
	if !ok || !Registered(id, manifest) {
		return NativeHandoffPeer{}, false
	}
	return NativeHandoffPeer{Browser: id, PID: browser.pid, Started: browser.started}, true
}

// IsLiveNativeHandoffPeer rechecks the verified process generation before an
// exact desktop review / issue action. The prior authenticated observation
// is mandatory; this function isn't a substitute for observing its sender.
func IsLiveNativeHandoffPeer(peer NativeHandoffPeer) bool {
	if !peer.Valid() {
		return false
	}
	root, err := os.UserConfigDir()
	if err != nil {
		return false
	}
	manifest, err := VerifyChromiumHost(root)
	if err != nil || !Registered(peer.Browser, manifest) {
		return false
	}
	process, ok := browserProcess(peer.PID)
	return ok && process.started == peer.Started && nativeBrowserID(process.image) == peer.Browser
}
