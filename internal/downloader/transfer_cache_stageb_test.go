//go:build go1.24 && (linux || windows)

package downloader

import (
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"testing"
)

// Do not allow a newly inserted regular file to inherit a completed transfer's
// deletion receipt merely by taking its prior filename.
func TestNovaManualCleanupBindsIdentityAndDoesNotTouchPartialData(t *testing.T) {
	dir := t.TempDir()
	e := New(filepath.Join(dir, "state.json"), dir)
	stale := &Job{ID: newID(), TempToken: newID(), Directory: dir, Target: filepath.Join(dir, "done.bin"), Status: "completed", Parts: []Part{{}}}
	active := &Job{ID: newID(), TempToken: newID(), Directory: dir, Target: filepath.Join(dir, "paused.bin"), Status: "paused", Downloaded: 7, Parts: []Part{{}}}
	for _, j := range []*Job{stale, active} {
		if err := prepareTransferCache(j); err != nil {
			t.Fatal(err)
		}
	}
	owned := e.partPath(stale, 0)
	pa := e.partPath(active, 0)
	writeCleanupFile(t, owned, []byte("discarded"))
	writeCleanupFile(t, pa, []byte("partial"))
	writeCleanupFile(t, stale.Target, []byte("published"))
	e.jobs = []*Job{stale, active}
	e.recordTemporaryCleanupLocked(stale)
	r := e.pendingCleanup[stale.ID]
	if len(r.Files) != 1 {
		t.Fatalf("receipt did not capture owned bytes: %+v", r)
	}
	r.durable = true
	plan, err := e.PreviewTemporaryCleanup()
	if err != nil || plan.RemovableFiles != 1 || plan.ReclaimableBytes != 9 || plan.ProtectedDownloads != 1 {
		t.Fatalf("preview %+v %v", plan, err)
	}
	other := owned + ".retired"
	if err := os.Rename(owned, other); err != nil {
		t.Fatal(err)
	}
	writeCleanupFile(t, owned, []byte("unrelated"))
	done, err := e.ConfirmTemporaryCleanup(plan.Token)
	if err != nil || done.RemovedFiles != 0 || done.FailedFiles != 1 {
		t.Fatalf("confirmation %+v %v", done, err)
	}
	expectCleanupBytes(t, owned, []byte("unrelated"))
	expectCleanupBytes(t, pa, []byte("partial"))
	expectCleanupBytes(t, stale.Target, []byte("published"))
	if err := cleanTemporaryReceipt(r); !errors.Is(err, errUnsafeTemporaryPath) {
		t.Fatalf("automatic alias refusal = %v", err)
	}
	expectCleanupBytes(t, owned, []byte("unrelated"))
	writeCleanupFile(t, filepath.Join(dir, "other.part"), []byte("unrelated"))
	if _, err = e.ConfirmTemporaryCleanup(plan.Token); err == nil {
		t.Fatal("cleanup confirmation permitted replay")
	}
}

func TestNovaCleanupReceiptSurvivesRestartInOwnedCache(t *testing.T) {
	dir := t.TempDir()
	state := filepath.Join(dir, "state.json")
	j := &Job{ID: newID(), TempToken: newID(), Directory: dir, Target: filepath.Join(dir, "complete.bin"), Status: "completed", Parts: []Part{{}}}
	e := New(state, dir)
	if err := prepareTransferCache(j); err != nil {
		t.Fatal(err)
	}
	writeCleanupFile(t, e.partPath(j, 0), []byte("temporary"))
	writeCleanupFile(t, j.Target, []byte("published"))
	e.recordTemporaryCleanupLocked(j)
	r := e.pendingCleanup[j.ID]
	raw, err := json.Marshal(downloadState{Snapshot: Snapshot{Items: []*Job{j}}, TemporaryCleanup: []*temporaryCleanup{r}})
	if err != nil {
		t.Fatal(err)
	}
	writeCleanupFile(t, state, raw)
	if err := e.Init(); err != nil {
		t.Fatal(err)
	}
	defer e.Close()
	waitOnRestart(t, "receipt cleared without losing the target", func() bool { return journalSize(e) == 0 })
	expectCleanupBytes(t, j.Target, []byte("published"))
	if _, err := os.Stat(transferDir(j)); !errors.Is(err, os.ErrNotExist) {
		t.Fatalf("cache child still present: %v", err)
	}
}

func TestNovaExistingJobCacheWithoutMarkerIsNeverClaimed(t *testing.T) {
	dir := t.TempDir()
	j := &Job{ID: newID(), TempToken: newID(), Directory: dir}
	if err := os.MkdirAll(transferDir(j), 0700); err != nil {
		t.Fatal(err)
	}
	unrelated := filepath.Join(transferDir(j), "other.part")
	writeCleanupFile(t, unrelated, []byte("unrelated"))
	if err := prepareTransferCache(j); !errors.Is(err, errUnsafeTemporaryPath) {
		t.Fatalf("unowned child accepted: %v", err)
	}
	expectCleanupBytes(t, unrelated, []byte("unrelated"))
}

func TestNovaCacheHardLinkDoesNotTruncateUserFile(t *testing.T) {
	dir := t.TempDir()
	j := &Job{ID: newID(), TempToken: newID(), Directory: dir}
	if err := prepareTransferCache(j); err != nil {
		t.Fatal(err)
	}
	e := New(filepath.Join(dir, "state.json"), dir)
	userFile := filepath.Join(dir, "not-a-download.bin")
	writeCleanupFile(t, userFile, []byte("do not modify this"))
	if err := os.Link(userFile, e.partPath(j, 0)); err != nil {
		t.Skipf("filesystem does not support hard links: %v", err)
	}
	f, err := partialOpen(j, e.partPath(j, 0), os.O_WRONLY|os.O_CREATE|os.O_TRUNC)
	if f != nil {
		f.Close()
	}
	if !errors.Is(err, errUnsafeTemporaryPath) {
		t.Fatalf("hard-link write returned %v", err)
	}
	expectCleanupBytes(t, userFile, []byte("do not modify this"))
}
