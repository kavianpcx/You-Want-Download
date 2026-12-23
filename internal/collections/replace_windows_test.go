//go:build windows

package collections

import (
	"os"
	"testing"
	"time"
)

func TestCollectionReplacementWaitsForExternalReadHandle(t *testing.T) {
	s := storeFixture(t)
	original := addCollection(t, s, Input{Name: "Original", Kind: Manual})
	// Native os.Open intentionally omits FILE_SHARE_DELETE, emulating an
	// external reader holding a transient sharing lock.
	reader, err := os.Open(s.Path)
	if err != nil {
		t.Fatal(err)
	}
	done := make(chan error, 1)
	go func() { _, err := s.Save(Input{Name: "Second", Kind: Manual}); done <- err }()
	select {
	case err := <-done:
		reader.Close()
		if err != nil {
			t.Fatalf("replacement failed before sharing lock released: %v", err)
		}
		// Some filesystems may support replacement despite the sharing handle.
	case <-time.After(750 * time.Millisecond):
		if err := reader.Close(); err != nil {
			t.Fatal(err)
		}
		select {
		case err := <-done:
			if err != nil {
				t.Fatal(err)
			}
		case <-time.After(6 * time.Second):
			t.Fatal("replacement did not finish")
		}
	}
	defs := listCollections(t, s, nil)
	if len(defs) != 2 || defs[0].ID != original || defs[1].Name != "Second" {
		t.Fatalf("sharing lock lost original state: %+v", defs)
	}
}
