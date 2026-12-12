package main

import (
	"bytes"
	"encoding/json"
	"path/filepath"
	"strings"
	"testing"

	"github.com/kavianpcx/You-Want-Download/internal/downloader"
)

func TestSchedulerNarrowRPC(t *testing.T) {
	dir := t.TempDir()
	a := NewApp()
	a.engine = downloader.New(filepath.Join(dir, "downloads.json"), dir)
	if err := a.engine.Init(); err != nil {
		t.Fatal(err)
	}
	defer a.engine.Close()
	call := func(method string, args ...any) schedulerRequest {
		q := schedulerRequest{Method: method}
		for _, arg := range args {
			b, err := json.Marshal(arg)
			if err != nil {
				t.Fatal(err)
			}
			q.Args = append(q.Args, b)
		}
		return q
	}
	create, err := a.schedulerCall(call("CreateQueue", "Fixture", 1))
	if err != nil {
		t.Fatal(err)
	}
	id := create.(string)
	if _, err = a.engine.SaveBatch(downloader.BatchRequest{URLs: []string{"https://example.invalid/file.zip?secret=do-not-export"}, QueueID: id, ManualOnly: true}); err != nil {
		t.Fatal(err)
	}
	for _, request := range []schedulerRequest{call("Add", map[string]string{"url": "https://example.invalid"}), call("OpenRepository"), call("UpdateSettings", nil), call("SetQueueConcurrency", id, 10), call("AssignQueue", map[string]any{"unexpected": true}), call("DeleteQueue", nil)} {
		if _, err = a.schedulerCall(request); err == nil {
			t.Fatalf("invalid request accepted: %v", request.Method)
		}
	}
	for _, request := range []schedulerRequest{call("RenameQueue", id, "Night"), call("SetQueueRetryLimit", id, 4), call("SetQueueConcurrency", id, 2), call("ScheduleQueueWindow", id, "2040-01-03T01:00:00Z", "2040-01-03T03:00:00Z"), call("ScheduleQueueWindow", id, "", "")} {
		if _, err = a.schedulerCall(request); err != nil {
			t.Fatalf("%s: %v", request.Method, err)
		}
	}
	value, err := a.schedulerCall(call("State"))
	if err != nil {
		t.Fatal(err)
	}
	snap := value.(downloader.QueueListState)
	if len(snap.Items) != 1 || !snap.Items[0].QueueHeld || snap.Items[0].FileName != "file.zip" || snap.Queues[0].Name != "Night" || snap.Queues[0].ScheduledAt != "" || snap.Queues[0].RetryLimit != 4 {
		t.Fatalf("wrong state: %#v", snap)
	}
	b, _ := json.Marshal(snap)
	if bytes.Contains(b, []byte("do-not-export")) || bytes.Contains(b, []byte(dir)) {
		t.Fatal("scheduler state leaked URL or path")
	}
	a.forceQuit.Store(true)
	if _, err = a.schedulerCall(call("DeleteQueue", id)); err == nil {
		t.Fatal("mutation during quit")
	}
}
func TestSchedulerPrivateFrames(t *testing.T) {
	var b bytes.Buffer
	choice := schedulerRequest{Method: "State"}
	if err := schedulerWrite(&b, choice); err != nil {
		t.Fatal(err)
	}
	var got schedulerRequest
	if err := schedulerRead(schedulerScanner(&b), &got); err != nil || got.Method != choice.Method {
		t.Fatalf("invalid roundtrip: %v %v", got, err)
	}
	for _, bad := range []string{"{\"method\":\"State\",\"other\":1}\n", "{} {}\n", strings.Repeat("x", schedulerFrameLimit)} {
		if err := schedulerRead(schedulerScanner(strings.NewReader(bad)), &got); err == nil {
			t.Fatal("invalid input accepted")
		}
	}
}
