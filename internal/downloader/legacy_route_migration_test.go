package downloader

import (
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"reflect"
	"testing"
)

// Migrating an omitted route must match the historical ordinary-download
// System default, not silently override an explicit or ambiguous policy.
// Exercise actual persisted legacy records, engine Init and Close, and the
// protected transfer gate without making any network request.
func TestLegacyRouteMigrationPreservesPreferencesAndProtectedGuard(t *testing.T) {
	clearMediaProxyEnv(t)
	const proxy = "http://example.test:8080"
	cases := []struct {
		name         string
		hasMode      bool
		mode         string
		withDir      bool
		interfaces   []string
		proxy        string
		expectedMode string
		reject       bool
	}{
		{name: "omitted mode", withDir: true, expectedMode: "system"},
		{name: "empty mode", hasMode: true, withDir: true, expectedMode: "system"},
		{name: "explicit system", hasMode: true, mode: "system", withDir: true, expectedMode: "system"},
		{name: "explicit combine", hasMode: true, mode: "combine", withDir: true, interfaces: []string{"Wi-Fi"}, expectedMode: "combine", reject: true},
		{name: "explicit unknown", hasMode: true, mode: "legacy-unknown", withDir: true, expectedMode: "legacy-unknown", reject: true},
		{name: "ambiguous adapter selection", withDir: true, interfaces: []string{"Wi-Fi"}, expectedMode: "", reject: true},
		{name: "omitted mode with proxy", withDir: true, proxy: proxy, expectedMode: "system", reject: true},
		{name: "explicit system proxy", hasMode: true, mode: "system", withDir: true, proxy: proxy, expectedMode: "system", reject: true},
		{name: "explicit combine without directory", hasMode: true, mode: "combine", interfaces: []string{"Ethernet"}, expectedMode: "combine", reject: true},
		{name: "explicit proxy without directory", proxy: proxy, expectedMode: "system", reject: true},
	}
	for _, c := range cases {
		t.Run(c.name, func(t *testing.T) {
			root := t.TempDir()
			state := filepath.Join(root, "state.json")
			destination := filepath.Join(root, "downloads")
			installed := filepath.Join(root, "installers")
			settings := map[string]any{"concurrency": 2, "segments": 6, "retries": 1, "autoPaste": false, "speedLimitKiB": 256, "programsDirectory": installed, "separatePrograms": true}
			if c.withDir {
				settings["downloadDirectory"] = destination
			}
			if c.hasMode {
				settings["networkMode"] = c.mode
			}
			if len(c.interfaces) > 0 {
				settings["interfaces"] = c.interfaces
			}
			if c.proxy != "" {
				settings["proxyUrl"] = c.proxy
			}
			id := "0123456789abcdef0123456789abcdef"
			fixture := map[string]any{
				"settings": settings,
				"items":    []map[string]any{{"id": id, "url": "https://example.test/old.bin", "fileName": "old.bin", "directory": destination, "target": filepath.Join(destination, "old.bin"), "status": "held", "queueId": "queue-a", "queueHeld": true, "queuePosition": 1}},
				"queues":   []map[string]any{{"id": "queue-a", "name": "Existing queue", "concurrency": 2}},
			}
			raw, err := json.Marshal(fixture)
			if err != nil {
				t.Fatal(err)
			}
			if err = os.WriteFile(state, raw, 0600); err != nil {
				t.Fatal(err)
			}
			e := New(state, root)
			if err = e.Init(); err != nil {
				t.Fatal(err)
			}
			defer e.Close()
			snapshot := e.Snapshot()
			cfg := snapshot.Settings
			if cfg.NetworkMode != c.expectedMode || cfg.ProxyURL != c.proxy || !reflect.DeepEqual(cfg.Interfaces, c.interfaces) {
				t.Fatalf("route policy changed: %+v", cfg)
			}
			if cfg.Concurrency != 2 || cfg.Segments != 6 {
				t.Fatalf("legacy transfer preferences lost: %+v", cfg)
			}
			if c.withDir && (cfg.DownloadDirectory != destination || cfg.ProgramsDirectory != installed || !cfg.SeparatePrograms || cfg.Retries != 1 || cfg.AutoPaste || cfg.SpeedLimitKiB != 256) {
				t.Fatalf("legacy settings changed: %+v", cfg)
			}
			if len(snapshot.Items) != 1 || snapshot.Items[0].ID != id || snapshot.Items[0].Status != "held" || !snapshot.Items[0].QueueHeld || len(snapshot.Queues) != 1 || snapshot.Queues[0].Name != "Existing queue" {
				t.Fatalf("existing held queue/history changed: %+v", snapshot)
			}
			err = validatePublicMediaTransfer("https://example.test/video.mp4", cfg)
			if c.reject && !errors.Is(err, errMediaRouting) || !c.reject && err != nil {
				t.Fatalf("protected route eligibility incorrect: %v", err)
			}
			if err = e.Close(); err != nil {
				t.Fatal(err)
			}
			raw, err = os.ReadFile(state)
			if err != nil {
				t.Fatal(err)
			}
			var stored downloadState
			if err = json.Unmarshal(raw, &stored); err != nil {
				t.Fatal(err)
			}
			if stored.Settings.NetworkMode != c.expectedMode || stored.Settings.ProxyURL != c.proxy || !reflect.DeepEqual(stored.Settings.Interfaces, c.interfaces) || len(stored.Items) != 1 || stored.Items[0].ID != id || len(stored.Queues) != 1 {
				t.Fatalf("persisted migration changed policy or history: %+v", stored)
			}
		})
	}
}
