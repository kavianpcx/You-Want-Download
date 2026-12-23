package downloader

import (
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"path/filepath"
	"strings"
	"testing"
)

func TestNextMediaIdentityUsesStableFormatAndDestination(t *testing.T) {
	clearMediaProxyEnv(t)
	dir := t.TempDir()
	state := filepath.Join(dir, "state.json")
	e := New(state, dir)
	identity := func(value string) string { hash := sha256.Sum256([]byte(value)); return hex.EncodeToString(hash[:]) }
	key := identity("provider|id|video+audio|format-1080p|mp4")
	other := identity("provider|id|video+audio|format-720p|mp4")
	first := AddRequest{PublicMedia: true, MediaIdentity: key, URL: "https://example.test/file.mp4?sig=one", FileName: "file.mp4"}
	id, err := e.Add(first)
	if err != nil {
		t.Fatal(err)
	}
	second := first
	second.URL = "https://example.test/file.mp4?sig=two"
	second.FileName = "different-name.mp4"
	duplicate := fmt.Sprintf("%s:%s", duplicateCode, id)
	if _, err = e.Add(second); err == nil || err.Error() != duplicate {
		t.Fatalf("stable media duplicate not recognized: %v", err)
	}
	// A completed media item remains discoverable by its actual stable ID.
	e.mu.Lock()
	job, _ := e.findLocked(id)
	job.Status = "completed"
	e.mu.Unlock()
	if _, err = e.Add(second); err == nil || err.Error() != duplicate {
		t.Fatalf("completed duplicate did not identify file: %v", err)
	}
	// Same exact media key and even same volatile URL are independently valid
	// in a different destination, not duplicate jobs in the same folder.
	separate := first
	separate.Directory = filepath.Join(dir, "other")
	if _, err = e.Add(separate); err != nil {
		t.Fatalf("different destination rejected: %v", err)
	}
	// Different format/quality has different stable identity, but must still
	// respect file name collision.
	format := first
	format.MediaIdentity = other
	if _, err = e.Add(format); err == nil || !strings.HasPrefix(err.Error(), duplicateCode+":") {
		t.Fatalf("quality overwrote same filename: %v", err)
	}
	format.FileName = "file-720p.mp4"
	if _, err = e.Add(format); err != nil {
		t.Fatalf("different quality distinct filename rejected: %v", err)
	}
	keep := first
	keep.DuplicateAction = "keep"
	kept, err := e.Add(keep)
	if err != nil {
		t.Fatal(err)
	}
	k, _ := e.Get(kept)
	if k.FileName == "file.mp4" {
		t.Fatal("explicit keep did not choose collision-safe suffix")
	}
	rename := second
	rename.DuplicateAction = "rename"
	if _, err = e.Add(rename); err != nil {
		t.Fatalf("explicit new name rejected: %v", err)
	}
	if got := len(e.Snapshot().Items); got != 5 {
		t.Fatalf("duplicate job count: %d", got)
	}
	// No false media type/identity can be installed via unguarded Add.
	for _, bad := range []AddRequest{
		{URL: "https://example.test/other", MediaIdentity: key},
		{URL: "https://example.test/other", PublicMedia: true, MediaIdentity: "not-a-hash"},
		{URL: "https://example.test/other", PublicMedia: true, MediaIdentity: strings.ToUpper(key)},
	} {
		if _, err = e.Add(bad); err == nil {
			t.Fatal("invalid/unbound key accepted")
		}
	}
	// Pause before a restart so no public network request is attempted while
	// validating stored identity and duplicate logic.
	for _, j := range e.Snapshot().Items {
		if j.Status != "completed" {
			if err = e.Pause(j.ID); err != nil {
				t.Fatal(err)
			}
		}
	}
	next := New(state, dir)
	if err = next.Init(); err != nil {
		t.Fatal(err)
	}
	defer next.Close()
	persisted, err := next.Get(id)
	if err != nil || persisted.MediaIdentity != key || !persisted.PublicMedia {
		t.Fatalf("stable media key lost on restart: %+v %v", persisted, err)
	}
	if _, err = next.Add(second); err == nil || !strings.HasPrefix(err.Error(), duplicateCode+":") {
		t.Fatalf("restart allowed duplicate key: %v", err)
	}
}
