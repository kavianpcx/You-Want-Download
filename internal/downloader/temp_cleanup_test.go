//go:build go1.24

package downloader

import (
	"bytes"
	"encoding/json"
	"os"
	"path/filepath"
	"testing"
)

func writeCleanupFile(t *testing.T, path string, b []byte) {
	t.Helper()
	if err := os.WriteFile(path, b, 0600); err != nil {
		t.Fatal(err)
	}
}

func expectCleanupBytes(t *testing.T, path string, b []byte) {
	t.Helper()
	got, err := os.ReadFile(path)
	if err != nil || !bytes.Equal(got, b) {
		t.Fatalf("%s changed/becomes unreadable: %v", filepath.Base(path), err)
	}
}

func journalSize(e *Engine) int {
	e.mu.Lock()
	defer e.mu.Unlock()
	return len(e.pendingCleanup)
}

func TestTemporaryCleanupRestartsAfterBlockedDeletionAndKeepsUnknownFiles(t *testing.T) {
	dir := t.TempDir()
	state := filepath.Join(dir, "state.json")
	finished := &Job{ID: newID(), Directory: dir, FileName: "exact.bin", Target: filepath.Join(dir, "exact.bin"), Status: "completed"}
	resumable := &Job{ID: newID(), Directory: dir, FileName: "resume.bin", Target: filepath.Join(dir, "resume.bin"), Status: "paused", Parts: []Part{{Start: 0, End: 100}}}
	receipt := &temporaryCleanup{ID: finished.ID, Directory: dir, PublishedFile: finished.FileName, Parts: 1}
	stale := &temporaryCleanup{ID: resumable.ID, Directory: dir, PublishedFile: resumable.FileName, Parts: 1}
	known := originalPartPath(finished, 0)
	unknown := originalPartPath(&Job{ID: newID(), Directory: dir}, 0)
	writeCleanupFile(t, finished.Target, []byte("valid published file"))
	writeCleanupFile(t, unknown, []byte("not proven to be owned"))
	writeCleanupFile(t, originalPartPath(resumable, 0), []byte("reusable prefix"))
	writeCleanupFile(t, filepath.Join(dir, "game.part01.rar"), []byte("ordinary user archive"))
	// A directory at an owned name must not be deleted or descended into.
	if err := os.Mkdir(known, 0700); err != nil {
		t.Fatal(err)
	}
	writeCleanupFile(t, filepath.Join(known, "user-data"), []byte("leave me alone"))
	seed, err := json.Marshal(downloadState{
		Snapshot: Snapshot{Items: []*Job{finished, resumable}}, TemporaryCleanup: []*temporaryCleanup{receipt, stale},
	})
	if err != nil {
		t.Fatal(err)
	}
	writeCleanupFile(t, state, seed)
	e := New(state, dir)
	if err := e.Init(); err != nil {
		t.Fatal(err)
	}
	if j, err := e.Get(finished.ID); err != nil || !j.CleanupPending {
		t.Fatalf("complete file and pending cleanup should be separate: %+v, %v", j, err)
	}
	if j, err := e.Get(resumable.ID); err != nil || j.CleanupPending || j.Downloaded != 15 {
		t.Fatalf("resumable legacy prefix must remain: %+v, %v", j, err)
	}
	// Removing a history record never deletes the final file or loses a
	// receipt: the receipt is not owned by the UI/history list.
	if err := e.Remove(finished.ID); err != nil {
		t.Fatal(err)
	}
	if err := e.Close(); err != nil {
		t.Fatal(err)
	}
	expectCleanupBytes(t, filepath.Join(known, "user-data"), []byte("leave me alone"))
	if err := os.Rename(known, filepath.Join(dir, "unrelated-user-dir")); err != nil {
		t.Fatal(err)
	}
	writeCleanupFile(t, known, []byte("verified temp bytes"))
	next := New(state, dir)
	if err := next.Init(); err != nil {
		t.Fatal(err)
	}
	defer next.Close()
	waitOnRestart(t, "durable cleanup to finish after restart", func() bool { return journalSize(next) == 0 })
	if _, err := os.Stat(known); !os.IsNotExist(err) {
		t.Fatalf("known owned artifact should be removed: %v", err)
	}
	expectCleanupBytes(t, unknown, []byte("not proven to be owned"))
	expectCleanupBytes(t, originalPartPath(resumable, 0), []byte("reusable prefix"))
	expectCleanupBytes(t, filepath.Join(dir, "game.part01.rar"), []byte("ordinary user archive"))
	expectCleanupBytes(t, finished.Target, []byte("valid published file"))
}

func TestTemporaryCleanupRefusesSymlinkAliases(t *testing.T) {
	parent := t.TempDir()
	actual := filepath.Join(parent, "actual")
	if err := os.Mkdir(actual, 0700); err != nil {
		t.Fatal(err)
	}
	r := &temporaryCleanup{ID: newID(), Directory: actual, PublishedFile: "complete.bin", Parts: 1}
	name := r.names()[0]
	link := filepath.Join(parent, "redirected")
	if err := os.Symlink(actual, link); err != nil {
		t.Skipf("symlink creation unavailable: %v", err)
	}
	writeCleanupFile(t, filepath.Join(actual, name), []byte("protected"))
	copy := *r
	copy.Directory = link
	if err := cleanTemporaryReceipt(&copy); err == nil {
		t.Fatal("redirected destination accepted")
	}
	expectCleanupBytes(t, filepath.Join(actual, name), []byte("protected"))
	if err := os.Rename(filepath.Join(actual, name), filepath.Join(actual, "ordinary.part")); err != nil {
		t.Fatal(err)
	}
	if err := os.Symlink(filepath.Join(actual, "ordinary.part"), filepath.Join(actual, name)); err != nil {
		t.Fatal(err)
	}
	if err := cleanTemporaryReceipt(r); err == nil {
		t.Fatal("symlink leaf accepted")
	}
	expectCleanupBytes(t, filepath.Join(actual, "ordinary.part"), []byte("protected"))
	if _, err := os.Lstat(filepath.Join(actual, name)); err != nil {
		t.Fatal("symlink leaf was modified")
	}
}

func TestTemporaryCleanupDoesNotRunBeforeDurableReceipt(t *testing.T) {
	dir := t.TempDir()
	e := newEngine(t, dir)
	j := &Job{ID: newID(), Directory: dir, Target: filepath.Join(dir, "complete.bin"), Parts: []Part{{Start: 0, End: 3}}}
	part := e.partPath(j, 0)
	writeCleanupFile(t, part, []byte("data"))
	e.mu.Lock()
	e.recordTemporaryCleanupLocked(j)
	e.mu.Unlock()
	// Fail the actual durable state write, then wake the worker independently.
	// A receipt held only in memory must remain ineligible.
	if err := os.Mkdir(e.stateFile+".tmp", 0700); err != nil {
		t.Fatal(err)
	}
	if err := e.save(); err == nil {
		t.Fatal("expected blocked state write")
	}
	e.kickTemporaryCleanup()
	if err := e.Close(); err == nil {
		t.Fatal("expected final state write to remain blocked")
	}
	expectCleanupBytes(t, part, []byte("data"))
}
