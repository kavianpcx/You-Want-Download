package browserhandoff

import (
	"bytes"
	"context"
	"crypto/sha256"
	"errors"
	"os"
	"path/filepath"
	"testing"
	"time"
)

func testPrefixLock(string) (func(), error)        { return func() {}, nil }
func testPrefixOpen(path string) (*os.File, error) { return os.Open(path) }

func prefixStageFixture(t *testing.T) (*PrefixLease, HeldPrefixEvidence, IndependentPrefixPin, []byte) {
	t.Helper()
	lease, err := newPrefixLease(t.TempDir(), testPrefixLock)
	if err != nil {
		t.Fatal(err)
	}
	relative, expected := lease.DownloadBoundary()
	if relative == "" || filepath.IsAbs(relative) || filepath.Dir(expected) != lease.directory {
		t.Fatalf("invalid stage: %q, %q", relative, expected)
	}
	held := HeldPrefixEvidence{Browser: BrowserIdentity{"actual-browser", "approved-profile"},
		DownloadID: 19, Filename: expected, VerifiedPausedAt: time.Now().UTC()}
	prefix := bytes.Repeat([]byte{7, 18, 33}, 256)
	full := append(append([]byte(nil), prefix...), []byte("trusted finish")...)
	if err := os.WriteFile(expected+".crdownload", prefix, 0600); err != nil {
		t.Fatal(err)
	}
	pin := IndependentPrefixPin{int64(len(full)), int64(len(prefix)), sha256.Sum256(full), sha256.Sum256(prefix)}
	return lease, held, pin, prefix
}

func TestBrowserHeldPrefixCopyRequiresIndependentExactPin(t *testing.T) {
	lease, held, pin, original := prefixStageFixture(t)
	got := lease.observeHeldPrefix(time.Now().UTC(), held, testPrefixLock, testPrefixOpen)
	if !got.Available || got.Size != pin.PrefixSize {
		t.Fatalf("read-only held size: %+v", got)
	}
	out, err := lease.copyHeldPrefix(context.Background(), time.Now().UTC(), held, pin, testPrefixLock, testPrefixOpen)
	if err != nil || out.Size != pin.PrefixSize || out.SHA256 != pin.PrefixSHA256 {
		t.Fatalf("private prefix stage: %v %+v", err, out)
	}
	saved, err := os.ReadFile(out.stageFile)
	if err != nil || !bytes.Equal(saved, original) {
		t.Fatal("server-pinned prefix was not copied correctly")
	}
	userSource, err := os.ReadFile(held.Filename + ".crdownload")
	if err != nil || !bytes.Equal(userSource, original) {
		t.Fatal("browser partial was altered")
	}
	if _, err := lease.copyHeldPrefix(context.Background(), time.Now().UTC(), held, pin, testPrefixLock, testPrefixOpen); err == nil {
		t.Fatal("duplicate copy overwrote a held prefix")
	}
}

func TestBrowserHeldPrefixRejectsForeignOrUnlockedSource(t *testing.T) {
	lease, held, pin, original := prefixStageFixture(t)
	now := time.Now().UTC()
	copies := []struct {
		name    string
		rewrite func(*HeldPrefixEvidence, *IndependentPrefixPin)
	}{
		{"foreign", func(h *HeldPrefixEvidence, _ *IndependentPrefixPin) {
			h.Filename = filepath.Join(t.TempDir(), "foreign")
		}},
		{"alias", func(h *HeldPrefixEvidence, _ *IndependentPrefixPin) {
			h.Filename = filepath.Dir(h.Filename) + string(filepath.Separator) + "." + string(filepath.Separator) + stagedBrowserName
		}},
		{"old-pause", func(h *HeldPrefixEvidence, _ *IndependentPrefixPin) { h.VerifiedPausedAt = now.Add(-time.Hour) }},
		{"missing-profile", func(h *HeldPrefixEvidence, _ *IndependentPrefixPin) { h.Browser.Profile = "" }},
		{"full-file-sha-only", func(_ *HeldPrefixEvidence, p *IndependentPrefixPin) { p.PrefixSHA256 = [sha256.Size]byte{} }},
		{"wrong-prefix", func(_ *HeldPrefixEvidence, p *IndependentPrefixPin) {
			p.PrefixSHA256 = sha256.Sum256([]byte("forged prefix"))
		}},
		{"wrong-length", func(_ *HeldPrefixEvidence, p *IndependentPrefixPin) { p.PrefixSize-- }},
	}
	for _, tc := range copies {
		t.Run(tc.name, func(t *testing.T) {
			h, p := held, pin
			tc.rewrite(&h, &p)
			if _, err := lease.copyHeldPrefix(context.Background(), now, h, p, testPrefixLock, testPrefixOpen); err == nil {
				t.Fatal("unproved browser partial accepted")
			}
			if _, err := os.Lstat(filepath.Join(lease.directory, "native-prefix.held")); !errors.Is(err, os.ErrNotExist) {
				t.Fatal("failed proof should leave no native-held file")
			}
		})
	}
	current, err := os.ReadFile(held.Filename + ".crdownload")
	if err != nil || !bytes.Equal(current, original) {
		t.Fatal("negative proof path changed browser source")
	}
}
