package main

import (
	"encoding/json"
	"os"
	"path/filepath"
	"testing"

	"github.com/kavianpcx/You-Want-Download/internal/downloader"
)

// These phases isolate the backend work; they intentionally exclude Wails
// transport, JS parsing and rendering. Test data never uses a real profile.
func BenchmarkHistoryBackendPhases(b *testing.B) {
	a := historyFixture(b, 10000)
	snapshot := a.engine.Snapshot()
	retained := appStateForSnapshot(snapshot)
	data, err := json.Marshal(snapshot)
	if err != nil {
		b.Fatal(err)
	}
	root := b.TempDir()
	file := filepath.Join(root, "downloads.json")
	if err := os.WriteFile(file, data, 0600); err != nil {
		b.Fatal(err)
	}
	b.Run("durable-read-cached", func(b *testing.B) {
		b.ReportAllocs()
		b.SetBytes(int64(len(data)))
		for i := 0; i < b.N; i++ {
			if _, err := os.ReadFile(file); err != nil {
				b.Fatal(err)
			}
		}
	})
	b.Run("durable-json-decode", func(b *testing.B) {
		b.ReportAllocs()
		b.SetBytes(int64(len(data)))
		for i := 0; i < b.N; i++ {
			var decoded downloader.Snapshot
			if err := json.Unmarshal(data, &decoded); err != nil {
				b.Fatal(err)
			}
		}
	})
	b.Run("snapshot-clone", func(b *testing.B) {
		b.ReportAllocs()
		for i := 0; i < b.N; i++ {
			if got := a.engine.Snapshot(); len(got.Items) != len(snapshot.Items) {
				b.Fatal("snapshot length changed")
			}
		}
	})
	b.Run("event-json-encode", func(b *testing.B) {
		b.ReportAllocs()
		for i := 0; i < b.N; i++ {
			raw, err := json.Marshal(retained)
			if err != nil {
				b.Fatal(err)
			}
			b.ReportMetric(float64(len(raw)), "payload_bytes")
		}
	})
}
