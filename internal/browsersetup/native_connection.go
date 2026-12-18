package browsersetup

import (
	"encoding/json"
	"errors"
	"io"
	"os"
	"path/filepath"
	"time"
)

const nativeConnectionMaxAge = 2 * time.Minute

type nativeConnectionReceipt struct {
	PID            uint32 `json:"pid"`
	ProcessStarted int64  `json:"processStarted"`
	Observed       int64  `json:"observed"`
}

func connectionReceiptPath(root, browser string) (string, error) {
	if a, ok := findAdapter(browser); !ok || a.InstallMode != GuidedLocal || !filepath.IsAbs(root) {
		return "", errors.New("unknown browser connection")
	}
	return filepath.Join(filepath.Dir(ExtensionDirectory(root)), "native-connection-"+browser+".json"), nil
}

func recentNativeReceipt(root, browser string, now time.Time) (nativeConnectionReceipt, bool) {
	var receipt nativeConnectionReceipt
	path, err := connectionReceiptPath(root, browser)
	if err != nil {
		return receipt, false
	}
	if _, err := VerifyDirectory(root); err != nil {
		return receipt, false
	}
	st, err := os.Lstat(path)
	if err != nil || !st.Mode().IsRegular() || st.Size() > 1024 {
		return receipt, false
	}
	f, err := os.Open(path)
	if err != nil {
		return receipt, false
	}
	defer f.Close()
	data, err := io.ReadAll(io.LimitReader(f, 1025))
	if err != nil || len(data) > 1024 || json.Unmarshal(data, &receipt) != nil ||
		receipt.PID == 0 || receipt.ProcessStarted <= 0 || receipt.Observed <= 0 {
		return nativeConnectionReceipt{}, false
	}
	age := now.Sub(time.UnixMilli(receipt.Observed))
	if age < 0 || age > nativeConnectionMaxAge {
		return nativeConnectionReceipt{}, false
	}
	return receipt, true
}

type browserAncestor struct {
	pid     uint32
	started int64
	image   string
}

// identifyNativeLauncher only follows a known OS pipe launcher. It stops at
// the first unknown parent, so an arbitrary executable launched from a
// browser cannot claim a connection merely by having a browser grandparent.
// Creation times reject a stale snapshot referring to a recycled PID.
func identifyNativeLauncher(pid uint32, childStart int64, parent map[uint32]uint32, lookup func(uint32) (browserAncestor, bool),
	browserID func(string) string, isOSPipeLauncher func(string) bool) (string, browserAncestor, bool) {
	for n := 0; n < 3; n++ {
		p := parent[pid]
		if p == 0 || p == pid {
			break
		}
		process, ok := lookup(p)
		if !ok || process.pid != p || process.started <= 0 || process.started > childStart {
			break
		}
		if id := browserID(process.image); id != "" {
			return id, process, true
		}
		if !isOSPipeLauncher(process.image) {
			break
		}
		pid, childStart = p, process.started
	}
	return "", browserAncestor{}, false
}
