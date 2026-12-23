package downloader

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
	"unicode/utf8"
)

func TestDownloadCleanNameRetainsUTF8ExtensionAndReservedSafety(t *testing.T) {
	for _, suffix := range []string{".zip", ".tar.gz", ".part013.rar", ".7z.001"} {
		input := strings.Repeat("پرونده📁資料", 35) + suffix
		got := cleanName(input)
		if !utf8.ValidString(got) || len(got) > 170 || !strings.HasSuffix(got, suffix) || cleanName(got) != got {
			t.Fatal(got, len(got))
		}
	}
	for _, name := range []string{"CON.zip", "nul.txt", "LPT1", "COM².zip", "con .bin", "CONOUT$"} {
		got := cleanName(name)
		if !strings.HasPrefix(got, "_") || cleanName(got) != got {
			t.Fatal(name, got)
		}
	}
	if got := cleanName("report-فارسی.mp4"); got != "report-فارسی.mp4" {
		t.Fatal(got)
	}
}
func TestPreviewBatchTargetsUsesSameSanitizerAndCollisionSuffix(t *testing.T) {
	root := t.TempDir()
	engine := New(filepath.Join(root, "state.json"), root)
	name := strings.Repeat("آ📁", 70) + ".zip"
	first := cleanName(name)
	if err := os.WriteFile(filepath.Join(root, first), []byte("existing"), 0600); err != nil {
		t.Fatal(err)
	}
	paths := []string{filepath.Join(root, name), filepath.Join(root, name)}
	targets, msg := engine.PreviewBatchTargets(paths, true)
	if msg[0] != "" || msg[1] != "" || targets[0] == targets[1] || !strings.HasSuffix(targets[0], " (1).zip") || !strings.HasSuffix(targets[1], " (2).zip") || !utf8.ValidString(targets[0]) || !utf8.ValidString(targets[1]) {
		t.Fatal(targets, msg)
	}
	if _, err := os.Stat(targets[0]); !os.IsNotExist(err) {
		t.Fatal("preview wrote destination", err)
	}
	rejected, msg := engine.PreviewBatchTargets(paths, false)
	if rejected[0] != "" || msg[0] == "" {
		t.Fatal(rejected, msg)
	}
}
