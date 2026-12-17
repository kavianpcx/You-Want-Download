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
