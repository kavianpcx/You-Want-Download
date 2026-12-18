//go:build windows

package downloader

import (
	"os"
	"path/filepath"
	"testing"
	"time"

	"golang.org/x/sys/windows"
)

func TestStateReplaceWaitsForTransientReaderWithoutDeletingSnapshot(t *testing.T) {
	dir := t.TempDir()
	dest, pending := filepath.Join(dir, "downloads.json"), filepath.Join(dir, "downloads.json.tmp")
	for path, body := range map[string]string{dest: "previous", pending: "next"} {
		if err := os.WriteFile(path, []byte(body), 0600); err != nil {
			t.Fatal(err)
		}
	}
	ptr, err := windows.UTF16PtrFromString(dest)
	if err != nil {
		t.Fatal(err)
	}
	reader, err := windows.CreateFile(ptr, windows.GENERIC_READ, windows.FILE_SHARE_READ|windows.FILE_SHARE_WRITE, nil, windows.OPEN_EXISTING, windows.FILE_ATTRIBUTE_NORMAL, 0)
	if err != nil {
		t.Fatal(err)
	}
	result := make(chan error, 1)
	go func() { result <- replaceStateFile(pending, dest) }()
	select {
	case err := <-result:
		windows.CloseHandle(reader)
		t.Fatalf("replacement returned before reader closed: %v", err)
	case <-time.After(45 * time.Millisecond):
	}
	previous, readErr := os.ReadFile(dest)
	if err := windows.CloseHandle(reader); err != nil {
		t.Fatal(err)
	}
	if readErr != nil || string(previous) != "previous" {
		t.Fatalf("durable snapshot changed during contention: %q, %v", previous, readErr)
	}
	if err := <-result; err != nil {
		t.Fatal(err)
	}
	next, err := os.ReadFile(dest)
	if err != nil || string(next) != "next" {
		t.Fatalf("atomic replacement missing: %q, %v", next, err)
	}
}
