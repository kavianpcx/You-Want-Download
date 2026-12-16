package downloader

import (
	"os"
	"path/filepath"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

func TestDuplicateAddRejectsRepeatedURLAndFilenameUntilDecision(t *testing.T) {
	dir := t.TempDir()
	e := newEngine(t, dir)
	future := time.Now().Add(time.Hour).Format(time.RFC3339)
	request := AddRequest{URL: "https://example.test/one.zip", ScheduledAt: future}
	var wins atomic.Int32
	var wg sync.WaitGroup
	for i := 0; i < 12; i++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			_, err := e.Add(request)
			if err == nil {
				wins.Add(1)
			} else if !strings.HasPrefix(err.Error(), duplicateCode+":") {
				t.Error(err)
			}
		}()
	}
	wg.Wait()
	if wins.Load() != 1 || len(e.Snapshot().Items) != 1 {
		t.Fatalf("wins %d", wins.Load())
	}
	for _, candidate := range []AddRequest{
		{URL: request.URL, FileName: "different.zip", ScheduledAt: future},
		{URL: "https://example.test/folder/one.zip", ScheduledAt: future},
	} {
		if _, err := e.Add(candidate); err == nil || !strings.HasPrefix(err.Error(), duplicateCode+":") {
			t.Fatalf("not rejected: %v", err)
		}
	}
	if err := os.WriteFile(filepath.Join(dir, "one (1).zip"), []byte("untouched"), 0600); err != nil {
		t.Fatal(err)
	}
	request.DuplicateAction = "keep"
	id, err := e.Add(request)
	if err != nil {
		t.Fatal(err)
	}
	job, _ := e.Get(id)
	if job.FileName != "one (2).zip" {
		t.Fatal(job.FileName)
	}
	request.FileName = "different.zip"
	request.DuplicateAction = "rename"
	id, err = e.Add(request)
	if err != nil {
		t.Fatal(err)
	}
	job, _ = e.Get(id)
	if job.FileName != "different.zip" {
		t.Fatal(job.FileName)
	}
}

func TestDuplicateBatchRollsBackBeforeStartingAnything(t *testing.T) {
	dir := t.TempDir()
	e := newEngine(t, dir)
	if err := os.WriteFile(filepath.Join(dir, "exists.zip"), []byte("untouched"), 0600); err != nil {
		t.Fatal(err)
	}
	urls := []string{"https://example.test/first.zip", "https://example.test/exists.zip"}
	if _, err := e.AddReviewedDownloads(ReviewedDownloadsRequest{URLs: urls}); err == nil || !strings.HasPrefix(err.Error(), duplicateCode+":") {
		t.Fatal(err)
	}
	if _, err := e.SaveBatch(BatchRequest{URLs: urls, QueueName: "test"}); err == nil || !strings.HasPrefix(err.Error(), duplicateCode+":") {
		t.Fatal(err)
	}
	snapshot := e.Snapshot()
	if len(snapshot.Items) != 0 || len(snapshot.Queues) != 0 {
		t.Fatal(snapshot)
	}
}
