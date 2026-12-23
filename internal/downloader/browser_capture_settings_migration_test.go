package downloader

// Reproduces the exact P8 native browser-import persisted-settings shape,
// independently from the packaged test's explicit safe route. No external
// network requests: only the unchanged production route admission predicate.
import (
	"encoding/json"
	"os"
	"path/filepath"
	"testing"
)

func TestBrowserCaptureLegacyNetworkModeMigration(t *testing.T) {
	clearMediaProxyEnv(t) // Fixture environment only; no external traffic.
	const raw = "https://sse-testcenter.org/download/1k.bin"
	cases := []struct {
		name    string
		saved   map[string]any
		mode    string
		allowed bool
	}{
		{"exact-legacy-native-seed", nil, "system", true},
		{"legacy-empty-no-adapters", map[string]any{"networkMode": "", "interfaces": []string{}}, "system", true},
		{"explicit-system", map[string]any{"networkMode": "system"}, "system", true},
		{"legacy-empty-explicit-adapters", map[string]any{"networkMode": "", "interfaces": []string{"Adapter A"}}, "", false},
		{"explicit-combine", map[string]any{"networkMode": "combine", "interfaces": []string{"Adapter A"}}, "combine", false},
		{"invalid-persisted-mode", map[string]any{"networkMode": "unknown"}, "unknown", false},
		{"legacy-custom-proxy", map[string]any{"proxyUrl": "https://proxy.example:8443"}, "system", false},
		{"explicit-system-custom-proxy", map[string]any{"networkMode": "system", "proxyUrl": "socks5://proxy.example:1080"}, "system", false},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			dir := t.TempDir()
			state := filepath.Join(dir, "downloads.json")
			saved := map[string]any{"concurrency": 2, "segments": 1, "downloadDirectory": dir, "autoPaste": false}
			for k, v := range tc.saved {
				saved[k] = v
			}
			data, e := json.Marshal(map[string]any{"items": []any{}, "settings": saved})
			if e != nil {
				t.Fatal(e)
			}
			if e = os.WriteFile(state, data, 0600); e != nil {
				t.Fatal(e)
			}
			engine := New(state, dir)
			if e = engine.Init(); e != nil {
				t.Fatal(e)
			}
			defer engine.Close()
			s := engine.Snapshot().Settings
			if s.NetworkMode != tc.mode {
				t.Errorf("restored mode=%q want %q", s.NetworkMode, tc.mode)
			}
			if want, ok := tc.saved["proxyUrl"]; ok && s.ProxyURL != want {
				t.Error("saved proxy setting changed")
			}
			if want, ok := tc.saved["interfaces"]; ok && len(s.Interfaces) != len(want.([]string)) {
				t.Error("saved adapter setting changed")
			}
			if err := validateCaptureRoute(raw, s); (err == nil) != tc.allowed {
				t.Errorf("guard admission=%v want %v", err == nil, tc.allowed)
			}
		})
	}
	t.Run("environment-proxy-remains-restricted", func(t *testing.T) {
		t.Setenv("HTTP_PROXY", "http://proxy.example:8080")
		if validateCaptureRoute(raw, Settings{NetworkMode: "system"}) == nil {
			t.Fatal("configured environment proxy bypassed")
		}
	})
}
