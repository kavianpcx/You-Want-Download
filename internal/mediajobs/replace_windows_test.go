//go:build windows

package mediajobs

import (
	"os"
	"path/filepath"
	"testing"
	"time"
)

// A native reader which omits FILE_SHARE_DELETE must not cause a state
// transition to discard the previously verified snapshot. Exercise exactly
// the atomic path used by every media-job journal transition.
func TestMediaJobsAtomicReplacementWaitsForTransientReader(t *testing.T) {
	dir := t.TempDir()
	from, to := filepath.Join(dir, "temporary"), filepath.Join(dir, "state.json")
	if e := os.WriteFile(from, []byte("new intent"), 0600); e != nil {
		t.Fatal(e)
	}
	if e := os.WriteFile(to, []byte("previous intent"), 0600); e != nil {
		t.Fatal(e)
	}
	reader, e := os.Open(to)
	if e != nil {
		t.Fatal(e)
	}
	done := make(chan error, 1)
	go func() { done <- replaceState(from, to) }()
	select {
	case e := <-done:
		reader.Close()
		if e != nil {
			t.Fatalf("atomic replacement failed while a transient reader was open: %v", e)
		}
		// Filesystems that permit replacement despite this handle are valid, too.
	case <-time.After(350 * time.Millisecond):
		old, e := os.ReadFile(to)
		if e != nil || string(old) != "previous intent" {
			reader.Close()
			t.Fatalf("durable prior state changed while blocked: %q %v", old, e)
		}
		if e = reader.Close(); e != nil {
			t.Fatal(e)
		}
		select {
		case e = <-done:
			if e != nil {
				t.Fatal(e)
			}
		case <-time.After(4 * time.Second):
			t.Fatal("bounded atomic replacement did not finish")
		}
	}
	now, e := os.ReadFile(to)
	if e != nil || string(now) != "new intent" {
		t.Fatalf("new intent not committed: %q %v", now, e)
	}
	if _, e = os.Stat(from); !os.IsNotExist(e) {
		t.Fatalf("temporary state was not atomically moved: %v", e)
	}
}

func TestMediaJobsAtomicReplacementPreservesOldStateOnPermanentFailure(t *testing.T) {
	dir := t.TempDir()
	from, to := filepath.Join(dir, "missing-temp"), filepath.Join(dir, "state.json")
	if e := os.WriteFile(to, []byte("previous verified intent"), 0600); e != nil {
		t.Fatal(e)
	}
	if e := replaceState(from, to); e == nil {
		t.Fatal("nonexistent source was reported committed")
	}
	now, e := os.ReadFile(to)
	if e != nil || string(now) != "previous verified intent" {
		t.Fatalf("failed replace corrupted prior state: %q %v", now, e)
	}
}
