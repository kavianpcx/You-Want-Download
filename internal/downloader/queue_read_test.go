package downloader

import (
	"fmt"
	"strings"
	"testing"
)

func TestQueueImportPageWithLargeHistory(t *testing.T) {
	e := New("", "")
	for i := 0; i < 100_000; i++ {
		status := "paused"
		if i%2 == 0 {
			status = "completed"
		}
		e.jobs = append(e.jobs, &Job{
			ID: fmt.Sprint(i), FileName: fmt.Sprintf("Archive-%05d.ZIP", i),
			URL: "https://example.invalid/do-not-export", Status: status,
		})
	}
	e.jobs[5].QueueID = "later"
	state := e.QueueListState()
	if len(state.Items) != 1 || state.Items[0].ID != "5" {
		t.Fatalf("scheduler state carried unrelated history: %d", len(state.Items))
	}
	first, err := e.QueueImportPage("", 0)
	if err != nil || len(first.Items) != QueueImportPageSize || first.Total != 50_000 || first.Items[0].ID != "1" {
		t.Fatalf("first page: %+v, %v", first, err)
	}
	end, err := e.QueueImportPage("archive", 999)
	if err != nil || len(end.Items) != QueueImportPageSize || end.Total != 50_000 || end.Items[49].ID != "99999" {
		t.Fatalf("last page: %+v, %v", end, err)
	}
	filtered, err := e.QueueImportPage(" ARCHIVE-99999.zip ", 0)
	if err != nil || len(filtered.Items) != 1 || filtered.Total != 1 {
		t.Fatalf("case-insensitive query: %+v, %v", filtered, err)
	}
	completed, err := e.QueueImportPage("Archive-99998.ZIP", 0)
	if err != nil || len(completed.Items) != 0 || completed.Total != 0 {
		t.Fatalf("completed match leaked: %+v, %v", completed, err)
	}
	if _, err := e.QueueImportPage("", -1); err == nil {
		t.Fatal("negative page accepted")
	}
	if _, err := e.QueueImportPage(strings.Repeat("x", 1025), 0); err == nil {
		t.Fatal("oversized query accepted")
	}
}
