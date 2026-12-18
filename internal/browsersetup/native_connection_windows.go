package browsersetup

import (
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"time"
	"unsafe"

	"golang.org/x/sys/windows"
)

func nativeProcessAncestors() (map[uint32]uint32, error) {
	snapshot, err := windows.CreateToolhelp32Snapshot(windows.TH32CS_SNAPPROCESS, 0)
	if err != nil {
		return nil, err
	}
	defer windows.CloseHandle(snapshot)
	parents := make(map[uint32]uint32)
	entry := windows.ProcessEntry32{Size: uint32(unsafe.Sizeof(windows.ProcessEntry32{}))}
	for err = windows.Process32First(snapshot, &entry); err == nil; err = windows.Process32Next(snapshot, &entry) {
		parents[entry.ProcessID] = entry.ParentProcessID
	}
	return parents, nil
}

func browserProcess(pid uint32) (browserAncestor, bool) {
	var ownSession, session uint32
	if windows.ProcessIdToSessionId(uint32(os.Getpid()), &ownSession) != nil ||
		windows.ProcessIdToSessionId(pid, &session) != nil || ownSession != session {
		return browserAncestor{}, false
	}
	process, err := windows.OpenProcess(windows.PROCESS_QUERY_LIMITED_INFORMATION, false, pid)
	if err != nil {
		return browserAncestor{}, false
	}
	defer windows.CloseHandle(process)
	var token windows.Token
	if windows.OpenProcessToken(process, windows.TOKEN_QUERY, &token) != nil {
		return browserAncestor{}, false
	}
	defer token.Close()
	user, err := token.GetTokenUser()
	ownUser, ownErr := windows.GetCurrentProcessToken().GetTokenUser()
	if err != nil || ownErr != nil || !user.User.Sid.Equals(ownUser.User.Sid) {
		return browserAncestor{}, false
	}

	var created, exited, kernel, userTime windows.Filetime
	if windows.GetProcessTimes(process, &created, &exited, &kernel, &userTime) != nil ||
		exited.HighDateTime != 0 || exited.LowDateTime != 0 {
		return browserAncestor{}, false
	}
	buf := make([]uint16, 32768)
	size := uint32(len(buf))
	if windows.QueryFullProcessImageName(process, 0, &buf[0], &size) != nil || size == 0 {
		return browserAncestor{}, false
	}
	return browserAncestor{pid: pid, started: created.Nanoseconds(), image: windows.UTF16ToString(buf[:size])}, true
}

func nativeBrowserID(image string) string {
	for _, a := range supported {
		if a.InstallMode != GuidedLocal || !matchesBrowserLocation(image, a) {
			continue
		}
		expected, _, err := Locate(a.ID)
		if err == nil && strings.EqualFold(expected, image) {
			return a.ID
		}
	}
	return ""
}

func chromiumHostMatchesCurrentExecutable(manifest string) bool {
	exe, err := os.Executable()
	if err != nil {
		return false
	}
	data, err := os.ReadFile(manifest)
	if err != nil || len(data) > 8192 {
		return false
	}
	var definition hostManifest
	return json.Unmarshal(data, &definition) == nil && strings.EqualFold(definition.Path, exe)
}

// RecordNativeConnection may be called only after receiving a valid native
// extension hello. Attribution comes from the live OS process tree, never the
// native message. This records a recent same-user browser observation, not an
// identity credential or proof that other profiles installed the extension.
func RecordNativeConnection() {
	root, err := os.UserConfigDir()
	if err != nil {
		return
	}
	manifest, err := VerifyChromiumHost(root)
	if err != nil || !chromiumHostMatchesCurrentExecutable(manifest) {
		return
	}
	pid := uint32(os.Getpid())
	self, ok := browserProcess(pid)
	if !ok {
		return
	}
	parents, err := nativeProcessAncestors()
	if err != nil {
		return
	}
	windowsRoot, err := windows.GetWindowsDirectory()
	if err != nil {
		return
	}
	isPipeLauncher := func(image string) bool {
		return strings.EqualFold(image, filepath.Join(windowsRoot, "System32", "cmd.exe")) ||
			strings.EqualFold(image, filepath.Join(windowsRoot, "SysWOW64", "cmd.exe"))
	}
	id, browser, ok := identifyNativeLauncher(pid, self.started, parents, browserProcess, nativeBrowserID, isPipeLauncher)
	if !ok || !Registered(id, manifest) {
		return
	}
	path, err := connectionReceiptPath(root, id)
	if err != nil {
		return
	}
	proof := nativeConnectionReceipt{PID: browser.pid, ProcessStarted: browser.started, Observed: time.Now().UnixMilli()}
	if data, err := json.Marshal(proof); err == nil {
		// One replaceable, bounded receipt per supported browser. No URLs,
		// profile names, environment variables, or browser data are recorded.
		_ = replace(path, data, 0600)
	}
}

// HasRecentNativeConnection rejects expired or cross-browser observations,
// and closes immediately when the specific browser process has exited.
func HasRecentNativeConnection(root, id, expectedImage string) bool {
	if expectedImage == "" {
		return false
	}
	proof, ok := recentNativeReceipt(root, id, time.Now())
	if !ok {
		return false
	}
	process, ok := browserProcess(proof.PID)
	return ok && process.started == proof.ProcessStarted && strings.EqualFold(process.image, expectedImage)
}
