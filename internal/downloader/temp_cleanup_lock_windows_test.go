//go:build windows && go1.24

package downloader

import (
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"testing"

	"golang.org/x/sys/windows"
)

func TestTemporaryCleanupRetriesWindowsSharingViolation(t *testing.T) {
	dir := t.TempDir()
	r := &temporaryCleanup{ID: newID(), Directory: dir, PublishedFile: "complete.bin", Parts: 1}
	temp := filepath.Join(dir, r.names()[0])
	writeCleanupFile(t, temp, []byte("complete segment"))
	h, err := windows.CreateFile(windows.StringToUTF16Ptr(temp), windows.GENERIC_READ,
		windows.FILE_SHARE_READ|windows.FILE_SHARE_WRITE, nil, windows.OPEN_EXISTING, windows.FILE_ATTRIBUTE_NORMAL, 0)
	if err != nil {
		t.Fatal(err)
	}
	defer func() {
		if h != windows.InvalidHandle {
			_ = windows.CloseHandle(h)
		}
	}()
	j := &Job{ID: r.ID, Directory: dir, Target: filepath.Join(dir, r.PublishedFile), Status: "completed"}
	writeCleanupFile(t, j.Target, []byte("published data"))
	if err := cleanTemporaryReceipt(r); !errors.Is(err, windows.ERROR_SHARING_VIOLATION) && !errors.Is(err, windows.ERROR_ACCESS_DENIED) {
		t.Fatalf("expected a Windows sharing failure, got %v", err)
	}
	snapshot, err := json.Marshal(downloadState{Snapshot: Snapshot{Items: []*Job{j}}, TemporaryCleanup: []*temporaryCleanup{r}})
	if err != nil {
		t.Fatal(err)
	}
	state := filepath.Join(dir, "state.json")
	writeCleanupFile(t, state, snapshot)
	e := New(state, dir)
	if err := e.Init(); err != nil {
		t.Fatal(err)
	}
	defer e.Close()
	saved, err := e.Get(j.ID)
	if err != nil || saved.Status != "completed" || !saved.CleanupPending {
		t.Fatalf("sharing failure should not roll back completion: %+v, %v", saved, err)
	}
	if err := windows.CloseHandle(h); err != nil {
		t.Fatal(err)
	}
	h = windows.InvalidHandle
	waitOnRestart(t, "temporary segment to be cleaned when Windows unlocks it", func() bool {
		_, err := os.Stat(temp)
		return os.IsNotExist(err) && journalSize(e) == 0
	})
	expectCleanupBytes(t, j.Target, []byte("published data"))
}

func TestTemporaryCleanupOpensDestinationWithExistingReadHandle(t *testing.T) {
	dir := filepath.Join(t.TempDir(), "Download destination with spaces")
	if err := os.Mkdir(dir, 0700); err != nil {
		t.Fatal(err)
	}
	held, err := os.Open(dir)
	if err != nil {
		t.Fatal(err)
	}
	defer held.Close()
	r := &temporaryCleanup{ID: newID(), Directory: dir, PublishedFile: "complete.bin", Parts: 1}
	p := filepath.Join(dir, r.names()[0])
	writeCleanupFile(t, p, []byte("complete segment"))
	if err := cleanTemporaryReceipt(r); err != nil {
		t.Fatalf("ordinary destination with another open read handle must support cleanup: %v", err)
	}
	if _, err := os.Stat(p); !os.IsNotExist(err) {
		t.Fatalf("verified temporary file not removed: %v", err)
	}
}

func TestNovaOwnedCacheLockedFileSurvivesUntilNativeRetry(t *testing.T) {
	dir := t.TempDir()
	state := filepath.Join(dir, "state.json")
	j := &Job{ID: newID(), TempToken: newID(), Directory: dir, Target: filepath.Join(dir, "published.bin"), Status: "completed", Parts: []Part{{}}}
	e := New(state, dir)
	if err := prepareTransferCache(j); err != nil {
		t.Fatal(err)
	}
	temp := e.partPath(j, 0)
	writeCleanupFile(t, temp, []byte("completed segment"))
	writeCleanupFile(t, j.Target, []byte("published"))
	e.recordTemporaryCleanupLocked(j)
	r := e.pendingCleanup[j.ID]
	if len(r.Files) != 1 {
		t.Fatalf("missing owned identity: %+v", r)
	}
	h, err := windows.CreateFile(windows.StringToUTF16Ptr(temp), windows.GENERIC_READ, windows.FILE_SHARE_READ|windows.FILE_SHARE_WRITE, nil, windows.OPEN_EXISTING, windows.FILE_ATTRIBUTE_NORMAL, 0)
	if err != nil {
		t.Fatal(err)
	}
	defer func() {
		if h != windows.InvalidHandle {
			_ = windows.CloseHandle(h)
		}
	}()
	if err := cleanTemporaryReceipt(r); err == nil {
		t.Fatal("cleanup removed a Windows file with deletion sharing denied")
	}
	expectCleanupBytes(t, temp, []byte("completed segment"))
	raw, err := json.Marshal(downloadState{Snapshot: Snapshot{Items: []*Job{j}}, TemporaryCleanup: []*temporaryCleanup{r}})
	if err != nil {
		t.Fatal(err)
	}
	writeCleanupFile(t, state, raw)
	if err := e.Init(); err != nil {
		t.Fatal(err)
	}
	defer e.Close()
	preview, err := e.PreviewTemporaryCleanup()
	if err != nil || preview.RemovableFiles != 1 {
		t.Fatalf("unexpected preview: %+v %v", preview, err)
	}
	result, err := e.ConfirmTemporaryCleanup(preview.Token)
	if err != nil || result.RemovedFiles != 0 || result.FailedFiles != 1 {
		t.Fatalf("unexpected result: %+v %v", result, err)
	}
	if err := windows.CloseHandle(h); err != nil {
		t.Fatal(err)
	}
	h = windows.InvalidHandle
	waitOnRestart(t, "locked file and its receipt removed only after unlock", func() bool {
		_, err := os.Stat(temp)
		return os.IsNotExist(err) && journalSize(e) == 0
	})
	expectCleanupBytes(t, j.Target, []byte("published"))
}
