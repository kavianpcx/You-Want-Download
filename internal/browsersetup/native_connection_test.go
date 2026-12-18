package browsersetup

import (
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func TestNativeChromeConnectionCannotInheritUnrelatedParent(t *testing.T) {
	launcher, bridge, browser := uint32(9), uint32(8), uint32(7)
	processes := map[uint32]browserAncestor{
		bridge:  {pid: bridge, started: 120, image: "system cmd"},
		browser: {pid: browser, started: 105, image: "real chrome"},
	}
	match := func(image string) string {
		if image == "real chrome" {
			return "chrome"
		}
		return ""
	}
	lookup := func(pid uint32) (browserAncestor, bool) { p, ok := processes[pid]; return p, ok }
	pipe := func(image string) bool { return image == "system cmd" }
	for _, c := range []struct {
		name    string
		parents map[uint32]uint32
		process browserAncestor
		start   int64
		want    bool
	}{
		{"direct native browser parent", map[uint32]uint32{launcher: browser}, processes[bridge], 135, true},
		{"actual Windows command bridge", map[uint32]uint32{launcher: bridge, bridge: browser}, processes[bridge], 135, true},
		{"arbitrary script parent", map[uint32]uint32{launcher: bridge, bridge: browser}, browserAncestor{bridge, 120, "shell from Downloads"}, 135, false},
		{"reused bridge PID", map[uint32]uint32{launcher: bridge, bridge: browser}, browserAncestor{bridge, 180, "system cmd"}, 135, false},
		{"reused browser PID", map[uint32]uint32{launcher: browser}, processes[bridge], 100, false},
		{"missing parent", map[uint32]uint32{launcher: 9999}, processes[bridge], 135, false},
		{"cycle", map[uint32]uint32{launcher: bridge, bridge: bridge}, processes[bridge], 135, false},
	} {
		t.Run(c.name, func(t *testing.T) {
			processes[bridge] = c.process
			id, p, ok := identifyNativeLauncher(launcher, c.start, c.parents, lookup, match, pipe)
			if ok != c.want || ok && (id != "chrome" || p.pid != browser || p.started != 105) {
				t.Fatalf("unexpected attribution: %q %+v %v", id, p, ok)
			}
		})
	}
}

func TestRecentNativeReceiptExpiresAndIsScopedByBrowser(t *testing.T) {
	root := t.TempDir()
	folder := ExtensionDirectory(root)
	if err := os.MkdirAll(folder, 0700); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(folder, "manifest.json"), []byte("{}"), 0600); err != nil {
		t.Fatal(err)
	}
	file, err := connectionReceiptPath(root, "chrome")
	if err != nil {
		t.Fatal(err)
	}
	now := time.Now().Truncate(time.Millisecond)
	write := func(receipt nativeConnectionReceipt) {
		t.Helper()
		data, err := json.Marshal(receipt)
		if err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(file, data, 0600); err != nil {
			t.Fatal(err)
		}
	}
	valid := nativeConnectionReceipt{PID: 7, ProcessStarted: now.Add(-time.Hour).UnixNano(), Observed: now.UnixMilli()}
	write(valid)
	if got, ok := recentNativeReceipt(root, "chrome", now); !ok || got != valid {
		t.Fatalf("valid receipt rejected: %+v", got)
	}
	for _, id := range []string{"chrome-beta", "edge", "manual", "../Chrome"} {
		if _, ok := recentNativeReceipt(root, id, now); ok {
			t.Errorf("wrong browser %q accepted shared proof", id)
		}
	}
	for _, dt := range []time.Duration{-time.Millisecond, nativeConnectionMaxAge + time.Millisecond} {
		if _, ok := recentNativeReceipt(root, "chrome", now.Add(dt)); ok {
			t.Errorf("receipt accepted outside lifetime %+v", dt)
		}
	}
	write(nativeConnectionReceipt{PID: 0, ProcessStarted: valid.ProcessStarted, Observed: valid.Observed})
	if _, ok := recentNativeReceipt(root, "chrome", now); ok {
		t.Fatal("receipt missing process identity")
	}
	if err := os.WriteFile(file, []byte(strings.Repeat("x", 1025)), 0600); err != nil {
		t.Fatal(err)
	}
	if _, ok := recentNativeReceipt(root, "chrome", now); ok {
		t.Fatal("oversized receipt accepted")
	}
}
