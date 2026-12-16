package downloader

import (
	"path/filepath"
	"testing"
)

func TestReviewedDownloadsRespectSavedRoutingAndConnections(t *testing.T) {
	srv, _ := fixture(t, false)
	root := t.TempDir()
	e := newEngine(t, root)
	downloadDir := filepath.Join(root, "regular")
	installerDir := filepath.Join(root, "installers")
	alternateDir := filepath.Join(root, "alternate")
	if err := e.UpdateSettings(Settings{Concurrency: 2, Segments: 8, DownloadDirectory: downloadDir, ProgramsDirectory: installerDir, SeparatePrograms: true, NetworkMode: "system"}); err != nil {
		t.Fatal(err)
	}
	ids, err := e.AddReviewedDownloads(ReviewedDownloadsRequest{URLs: []string{srv.URL + "/regular.zip", srv.URL + "/setup.exe"}})
	if err != nil {
		t.Fatal(err)
	}
	overrides, err := e.AddReviewedDownloads(ReviewedDownloadsRequest{URLs: []string{srv.URL + "/another.exe"}, Directory: alternateDir})
	if err != nil {
		t.Fatal(err)
	}
	want := map[string]string{ids[0]: downloadDir, ids[1]: installerDir, overrides[0]: alternateDir}
	for id, dir := range want {
		job := await(t, e, id)
		if job.Directory != dir || e.Snapshot().Settings.Segments != 8 {
			t.Fatalf("destination or saved connections not applied: want %q and 8, got %q and %d", dir, job.Directory, e.Snapshot().Settings.Segments)
		}
	}
	saved := e.Snapshot().Settings
	if saved.DownloadDirectory != downloadDir || saved.ProgramsDirectory != installerDir {
		t.Fatalf("the one-time destination overwrote saved settings: %+v", saved)
	}
}
