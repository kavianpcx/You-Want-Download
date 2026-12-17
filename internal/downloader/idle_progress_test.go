package downloader

import (
	"fmt"
	"path/filepath"
	"sync/atomic"
	"testing"
	"time"
)

func TestPumpDoesNotPublishIdleHistory(t *testing.T) {
	e := New("", "")
	for i := 0; i < 10_000; i++ {
		e.jobs = append(e.jobs, &Job{ID: fmt.Sprint(i), Status: "completed"})
	}
	var calls atomic.Int32
	e.SetOnChange(func() { calls.Add(1) })
	for i := 0; i < 3; i++ {
		e.lastEvent.Store(0) // Simulate ticks with elapsed throttling interval.
		e.pump()
	}
	if got := calls.Load(); got != 0 {
		t.Fatalf("idle pump published %d unchanged histories", got)
	}
}

func TestEnginePublishesFinalTransferThenGoesQuiet(t *testing.T) {
	server, _ := fixture(t, false)
	dir := t.TempDir()
	e := New(filepath.Join(dir, "state.json"), dir)
	completed := make(chan *Job, 1)
	settled := make(chan struct{}, 1)
	var changes atomic.Int32
	e.SetOnChange(func() {
		changes.Add(1)
		for _, j := range e.Snapshot().Items {
			if j.Status == "completed" {
				if !j.CleanupPending {
					select {
					case settled <- struct{}{}:
					default:
					}
				}
				select {
				case completed <- j:
				default:
				}
			}
		}
	})
	if err := e.Init(); err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = e.Close() })
	if _, err := e.Add(AddRequest{URL: server.URL + "/completed.zip"}); err != nil {
		t.Fatal(err)
	}
	select {
	case j := <-completed:
		checkFile(t, j)
	case <-time.After(5 * time.Second):
		t.Fatal("terminal completion was not published")
	}
	// Receipt completion is a real state change. Idle ticks still must not
	// broadcast once the download and its maintenance have settled.
	select {
	case <-settled:
	case <-time.After(5 * time.Second):
		t.Fatal("cleanup completion was not published")
	}
	atCompletion := changes.Load()
	time.Sleep(800 * time.Millisecond)
	if n := changes.Load(); n != atCompletion {
		t.Fatalf("idle scheduler emitted %d extra histories after completion", n-atCompletion)
	}
}

func BenchmarkIdlePumpWithSnapshot(b *testing.B) {
	e := New("", "")
	for i := 0; i < 10_000; i++ {
		e.jobs = append(e.jobs, &Job{ID: fmt.Sprint(i), Status: "completed"})
	}
	e.SetOnChange(func() { _ = e.Snapshot() })
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		e.lastEvent.Store(0)
		e.pump()
	}
}
