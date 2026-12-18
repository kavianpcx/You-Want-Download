//go:build windows

package browserhandoff

import (
	"context"
	"crypto/sha256"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"strconv"
	"testing"
	"time"
)

func TestWindowsBrowserPrefixRefusesConcurrentWritingHandle(t *testing.T) {
	lease, err := NewPrefixLease(t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	_, fn := lease.DownloadBoundary()
	source := fn + ".crdownload"
	writer, err := os.OpenFile(source, os.O_CREATE|os.O_WRONLY, 0600)
	if err != nil {
		t.Fatal(err)
	}
	defer writer.Close()
	if _, err := writer.Write([]byte("held")); err != nil {
		t.Fatal(err)
	}
	held := HeldPrefixEvidence{Browser: BrowserIdentity{"real-fixture", "profile"}, DownloadID: 4, Filename: fn, VerifiedPausedAt: time.Now().UTC()}
	if count := lease.ObserveHeldPrefix(held); count.Available {
		t.Fatal("accepted unstable browser-write handle")
	}
	if err := writer.Close(); err != nil {
		t.Fatal(err)
	}
	held.VerifiedPausedAt = time.Now().UTC()
	count := lease.ObserveHeldPrefix(held)
	if !count.Available || count.Size != 4 {
		t.Fatalf("read-only length on closed writer: %+v", count)
	}
}

func writeBrowserPrefixFixture(path string, value any) error {
	data, err := json.Marshal(value)
	if err != nil {
		return err
	}
	tmp := path + ".tmp"
	if err := os.WriteFile(tmp, data, 0600); err != nil {
		return err
	}
	return os.Rename(tmp, path)
}

// TestIsolatedWindowsBrowserHeldPrefixBridge is only a disposable QA harness.
// The Python runner operates real Chromium; this test process retains a native
// application-owned lease identity and validates the real filesystem boundary.
func TestIsolatedWindowsBrowserHeldPrefixBridge(t *testing.T) {
	root := os.Getenv("YWD_PREFIX_FIXTURE_ROOT")
	if root == "" {
		t.Skip("requires disposable Chrome prefix fixture")
	}
	control := os.Getenv("YWD_PREFIX_FIXTURE_CONTROL")
	if !filepath.IsAbs(root) || !filepath.IsAbs(control) || filepath.Dir(root) != filepath.Dir(control) {
		t.Fatal("invalid isolated fixture roots")
	}
	n, err := strconv.Atoi(os.Getenv("YWD_PREFIX_FIXTURE_LENGTH"))
	if err != nil || n != 131072 {
		t.Fatal("unrecognized independently pinned fixture prefix")
	}
	lease, err := NewPrefixLease(root)
	if err != nil {
		t.Fatal(err)
	}
	relative, expected := lease.DownloadBoundary()
	if err := writeBrowserPrefixFixture(filepath.Join(control, "lease.json"), map[string]string{"relative": relative, "expected": expected}); err != nil {
		t.Fatal(err)
	}
	proof := filepath.Join(control, "paused.json")
	var h struct {
		Filename   string
		ID         int64
		VerifiedAt time.Time
	}
	var packet []byte
	deadline := time.Now().Add(time.Minute)
	for time.Now().Before(deadline) {
		packet, err = os.ReadFile(proof)
		if err == nil {
			break
		}
		if !errors.Is(err, os.ErrNotExist) {
			t.Fatal(err)
		}
		time.Sleep(25 * time.Millisecond)
	}
	if err != nil || json.Unmarshal(packet, &h) != nil {
		t.Fatal("no real Chromium pause diagnostic received")
	}
	held := HeldPrefixEvidence{Browser: BrowserIdentity{"isolated-real-chrome", "disposable-profile"}, DownloadID: h.ID,
		Filename: h.Filename, VerifiedPausedAt: h.VerifiedAt}
	count := lease.ObserveHeldPrefix(held)
	body := make([]byte, n*8)
	for i := range body {
		body[i] = byte(i % 256)
	}
	pin := IndependentPrefixPin{int64(len(body)), int64(n), sha256.Sum256(body), sha256.Sum256(body[:n])}
	out, copyErr := lease.copyHeldPrefix(context.Background(), time.Now().UTC(), held, pin, lockPrefixParents, openStableBrowserPrefix)
	evidence := map[string]any{
		"stable_held_prefix_available": count.Available, "stable_held_prefix_size": count.Size,
		"pinned_prefix_copy_verified":      copyErr == nil && out.Size == pin.PrefixSize && out.SHA256 == pin.PrefixSHA256,
		"expected_independent_prefix_size": n, "browser_cancelled_by_desktop": false, "desktop_transfer_started": false,
	}
	if info, err := os.Lstat(expected + ".crdownload"); err == nil && !count.Available && info.Mode().IsRegular() {
		evidence["unlocked_file_length_diagnostic_not_proof"] = info.Size()
	}
	if copyErr != nil {
		evidence["status"] = "uncertain while browser paused; keep browser ownership"
	} else {
		evidence["status"] = "verified private prefix copy only; do not infer zero duplicate network bytes"
	}
	if err := writeBrowserPrefixFixture(filepath.Join(control, "prefix-result.json"), evidence); err != nil {
		t.Fatal(err)
	}
}
