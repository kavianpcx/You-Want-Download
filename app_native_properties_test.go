package main

import (
	"encoding/json"
	"path/filepath"
	"testing"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/downloader"
)

func TestPropertiesCompanionRestrictsOperationsToOneDownload(t *testing.T) {
	dir := t.TempDir()
	e := downloader.New(filepath.Join(dir, "state.json"), dir)
	if err := e.Init(); err != nil {
		t.Fatal(err)
	}
	defer e.Close()
	add := func(name string) string {
		id, err := e.Add(downloader.AddRequest{URL: "https://example.test/" + name, ScheduledAt: time.Now().Add(time.Hour).Format(time.RFC3339)})
		if err != nil {
			t.Fatal(err)
		}
		return id
	}
	id, other := add("one.zip"), add("other.zip")
	a := &App{engine: e}
	s := &propertiesSession{id: id}
	arg := func(v any) json.RawMessage { result, _ := json.Marshal(v); return result }
	for _, req := range []schedulerRequest{
		{Method: "Pause", Args: []json.RawMessage{arg(other)}},
		{Method: "State", Args: []json.RawMessage{arg(other)}},
		{Method: "ShowWindowsProperties", Args: []json.RawMessage{arg(other)}},
		{Method: "CompletedFileActions", Args: []json.RawMessage{arg(other)}},
		{Method: "ShowWindowsProperties", Args: []json.RawMessage{arg(id), arg("/arbitrary/path")}},
		{Method: "Remove", Args: []json.RawMessage{arg(id)}},
		{Method: "UpdateSettings", Args: []json.RawMessage{arg(id)}},
	} {
		if _, err := a.propertiesCall(s, req); err == nil {
			t.Fatalf("allowed %+v", req)
		}
	}
	state, err := a.propertiesCall(s, schedulerRequest{Method: "State"})
	if err != nil {
		t.Fatal(err)
	}
	if n, ok := state.(map[string]any)["configuredConnections"].(int); !ok || n <= 0 {
		t.Fatalf("read-only configured connection default not exposed: %v", state)
	}
	items := state.(map[string]any)["items"].([]*downloader.Job)
	if len(items) != 1 || items[0].ID != id {
		t.Fatal(items)
	}
	if _, err = a.propertiesCall(s, schedulerRequest{Method: "Pause", Args: []json.RawMessage{arg(id)}}); err != nil {
		t.Fatal(err)
	}
	j, err := e.Get(id)
	if err != nil || j.Status != "paused" {
		t.Fatalf("Pause didn't reach job: %+v %v", j, err)
	}
}

func TestPropertiesCompanionReadsOnlyTheCurrentQueueName(t *testing.T) {
	dir := t.TempDir()
	e := downloader.New(filepath.Join(dir, "state.json"), dir)
	if err := e.Init(); err != nil {
		t.Fatal(err)
	}
	defer e.Close()
	const name = "Work گزارش"
	qid, err := e.SaveBatch(downloader.BatchRequest{URLs: []string{"https://example.test/one.zip"}, QueueName: name})
	if err != nil {
		t.Fatal(err)
	}
	jobs := e.QueueListState().Items
	if len(jobs) != 1 || jobs[0].QueueID != qid {
		t.Fatalf("fixture queue unexpected: %+v", jobs)
	}
	a := &App{engine: e}
	get := func() string {
		t.Helper()
		s, err := a.propertiesCall(&propertiesSession{id: jobs[0].ID}, schedulerRequest{Method: "State"})
		if err != nil {
			t.Fatal(err)
		}
		return s.(map[string]any)["queueName"].(string)
	}
	if got := get(); got != name {
		t.Fatalf("queue = %q, want %q", got, name)
	}
	if err := e.RenameQueue(qid, "Renamed"); err != nil {
		t.Fatal(err)
	}
	if got := get(); got != "Renamed" {
		t.Fatalf("the companion did not observe the new queue name: %q", got)
	}
}
