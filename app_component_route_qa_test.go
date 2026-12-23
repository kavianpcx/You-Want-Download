package main

import (
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/kavianpcx/You-Want-Download/internal/downloader"
)

// The actual application entrypoints (not the lower-level HTTP client) must
// refuse managed download/check when an explicit system proxy is configured.
func TestIndependentManagedComponentRespectsProxy(t *testing.T) {
	root := t.TempDir()
	engine := downloader.New(filepath.Join(root, "downloads.json"), root)
	if err := engine.Init(); err != nil {
		t.Fatal(err)
	}
	defer engine.Close()
	app := &App{engine: engine, startupConfig: root}
	t.Setenv("HTTPS_PROXY", "http://example.test:8080") // no contact is permitted
	if _, err := app.CheckMediaComponentUpdate(); err == nil || !strings.Contains(err.Error(), "configured system proxy") {
		t.Fatalf("actual check did not refuse configured environment route: %v", err)
	} else {
		t.Logf("actual check rejected: %v", err)
	}
	if _, err := app.InspectExtractorDownload(); err == nil || !strings.Contains(err.Error(), "configured system proxy") {
		t.Fatalf("actual exact asset inspection did not refuse: %v", err)
	}
	if _, err := app.InstallMediaExtractor(); err == nil || !strings.Contains(err.Error(), "configured system proxy") {
		t.Fatalf("actual installation did not refuse: %v", err)
	} else {
		t.Logf("actual install rejected: %v", err)
	}
	if _, err := os.Stat(filepath.Join(root, "YouWantDownload", "media-components")); !os.IsNotExist(err) {
		t.Fatalf("guard failure left component files: %v", err)
	}
}
