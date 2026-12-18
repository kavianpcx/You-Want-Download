package browserinbox

import (
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"
)

func isolateReceipts(t *testing.T) string {
	t.Helper()
	p := t.TempDir()
	t.Setenv("APPDATA", p)
	t.Setenv("XDG_CONFIG_HOME", p)
	t.Setenv("HOME", p)
	return p
}

func handoffRequest(i int) HandoffReservation {
	return HandoffReservation{"reserve", fmt.Sprintf("e1287da7-1866-4174-90ed-%012x", i), strings.Repeat("1234567890abcdef", 4)}
}

func TestHandoffReservationLifecycleNeverQueues(t *testing.T) {
	root := isolateReceipts(t)
	now := time.Now().UTC()
	req := handoffRequest(1)
	check := func(action, want string) {
		t.Helper()
		req.Action = action
		if got, err := loadHandoffReservation(req, now); err != nil || got != want {
			t.Fatalf("%s: got %q with %v, want %q", action, got, err, want)
		}
		if links, err := Take(); err != nil || len(links) != 0 {
			t.Fatalf("reservation impacted actual queue: %v, %v", links, err)
		}
	}
	check("reserve", "reserved")
	check("status", "reserved")
	check("reserve", "reserved")
	check("abort", "aborted")
	check("abort", "aborted")
	check("status", "aborted")
	check("reserve", "aborted")
	req.Action = "commit"
	if _, err := loadHandoffReservation(req, now); err == nil {
		t.Fatal("unsupported commit accepted")
	}
	req.Action = "reserve"
	if _, err := loadHandoffReservation(req, now.Add(receiptLifetime)); err == nil {
		t.Fatal("expired reservation reopened")
	}
	req.Fingerprint = strings.Repeat("f", 64)
	if _, err := loadHandoffReservation(req, now); err == nil {
		t.Fatal("conflicting fingerprint accepted")
	}
	dir := filepath.Join(root, "YouWantDownload", "browser-inbox", "handoff-receipts")
	if entries, err := os.ReadDir(dir); err != nil || len(entries) != 2 {
		t.Fatalf("expected reservation plus abort only: %v, %v", entries, err)
	}
}

func TestConcurrentHandoffDuplicatesShareOneReceipt(t *testing.T) {
	isolateReceipts(t)
	req := handoffRequest(2)
	var group sync.WaitGroup
	for i := 0; i < 12; i++ {
		group.Add(1)
		go func() {
			defer group.Done()
			if got, err := HandleHandoffReservation(req); err != nil || got != "reserved" {
				t.Errorf("same reservation: %q, %v", got, err)
			}
		}()
	}
	group.Wait()
	req.Action = "abort"
	for i := 0; i < 12; i++ {
		group.Add(1)
		go func() {
			defer group.Done()
			if got, err := HandleHandoffReservation(req); err != nil || got != "aborted" {
				t.Errorf("same abort: %q, %v", got, err)
			}
		}()
	}
	group.Wait()
}

func TestHandoffReceiptRejectsInvalidRequestsAndFullQueue(t *testing.T) {
	isolateReceipts(t)
	now := time.Now().UTC()
	for _, req := range []HandoffReservation{
		{"reserve", "../outside", strings.Repeat("a", 64)},
		{"reserve", handoffRequest(3).ID, "https://example.test/a"},
		{"status", handoffRequest(3).ID, strings.Repeat("a", 64)},
	} {
		if _, err := loadHandoffReservation(req, now); err == nil {
			t.Errorf("invalid request accepted: %v", req)
		}
	}
	for i := 0; i < receiptLimit; i++ {
		if _, err := loadHandoffReservation(handoffRequest(i), now); err != nil {
			t.Fatalf("reserve %d: %v", i, err)
		}
	}
	if _, err := loadHandoffReservation(handoffRequest(receiptLimit), now); err == nil {
		t.Fatal("full reservation queue accepted extra record")
	}
}
