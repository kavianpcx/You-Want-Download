package downloader

import (
	"os"
	"path/filepath"
	"testing"
)

func TestEditDownloadPreservesRenameAndRequiresConsentForFreshSource(t *testing.T) {
	root := t.TempDir()
	state := filepath.Join(root, "state.json")
	e := New(state, root)
	if err := e.Init(); err != nil {
		t.Fatal(err)
	}
	defer e.Close()
	const original = "https://example.net/original.zip"
	qid, err := e.SaveBatch(BatchRequest{URLs: []string{original}, QueueName: "Later"})
	if err != nil {
		t.Fatal(err)
	}
	id := e.Snapshot().Items[0].ID
	e.mu.Lock()
	j, _ := e.findLocked(id)
	j.Parts = []Part{{Start: 0, End: 10}}
	part := e.partPath(j, 0)
	e.mu.Unlock()
	if err := os.WriteFile(part, []byte("old"), 0600); err != nil {
		t.Fatal(err)
	}

	edit := DownloadEdit{URL: original, Directory: root, FileName: "renamed.zip"}
	if got, err := e.EditDownload(id, edit); err != nil || got != id {
		t.Fatalf("rename = %s, %v", got, err)
	}
	if buf, err := os.ReadFile(part); err != nil || string(buf) != "old" {
		t.Fatal("rename lost partial data")
	}
	edit.URL = "https://example.net/refresh.zip"
	edit.Directory = filepath.Join(root, "new")
	if _, err := e.EditDownload(id, edit); err == nil {
		t.Fatal("edited with saved bytes and no consent")
	}
	if err := os.Mkdir(state+".tmp", 0700); err != nil {
		t.Fatal(err)
	}
	edit.Restart = true
	if _, err := e.EditDownload(id, edit); err == nil {
		t.Fatal("unexpected success with blocked persistence")
	}
	if buf, err := os.ReadFile(part); err != nil || string(buf) != "old" {
		t.Fatal("failed commit lost partial data")
	}
	if err := os.Remove(state + ".tmp"); err != nil {
		t.Fatal(err)
	}
	newID, err := e.EditDownload(id, edit)
	if err != nil || newID == id {
		t.Fatalf("replace = %s, %v", newID, err)
	}
	if _, err := os.Stat(part); !os.IsNotExist(err) {
		t.Fatalf("expected old partial cleaned up, got %v", err)
	}
	if err := e.Close(); err != nil {
		t.Fatal(err)
	}
	reopen := New(state, root)
	if err := reopen.Init(); err != nil {
		t.Fatal(err)
	}
	defer reopen.Close()
	newJob, err := reopen.Get(newID)
	if err != nil || newJob.QueueID != qid || !newJob.QueueHeld || newJob.Status != "held" ||
		newJob.URL != edit.URL || newJob.Target != filepath.Join(edit.Directory, edit.FileName) || newJob.Downloaded != 0 {
		t.Fatalf("unexpected edited download: %+v, %v", newJob, err)
	}
	for _, bad := range []DownloadEdit{
		{URL: "file:///test", Directory: root, FileName: "file.zip"},
		{URL: original, Directory: "relative", FileName: "file.zip"},
		{URL: original, Directory: root, FileName: "../file.zip"},
	} {
		if _, err := reopen.EditDownload(newID, bad); err == nil {
			t.Fatalf("invalid edit accepted: %+v", bad)
		}
	}
}
