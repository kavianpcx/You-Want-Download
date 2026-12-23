package mediajobs

import (
	"bytes"
	"encoding/base64"
	"image"
	"image/color"
	"image/png"
	"os"
	"path/filepath"
	"testing"
)

func TestActualArtworkReceiptSurvivesMediaJobRestartAndDetectsTamper(t *testing.T) {
	ff, fp := actualTools(t)
	if !ff.SupportsAudio("mp3") {
		t.Skip("MP3 encoder unavailable")
	}
	fixture := inputFixture(t, ff.Path, "audio")
	img := image.NewRGBA(image.Rect(0, 0, 64, 64))
	for y := 0; y < 64; y++ {
		for x := 0; x < 64; x++ {
			img.SetRGBA(x, y, color.RGBA{R: 120, G: uint8(x * 3), B: uint8(y * 2), A: 255})
		}
	}
	var data bytes.Buffer
	if e := png.Encode(&data, img); e != nil {
		t.Fatal(e)
	}
	encoded := "data:image/png;base64," + base64.StdEncoding.EncodeToString(data.Bytes())
	root, out := t.TempDir(), t.TempDir()
	transfers := newTransfers()
	m, e := Open(root, transfers)
	if e != nil {
		t.Fatal(e)
	}
	req := StartRequest{Title: "Artwork fixture", Primary: plan("audio.m4a", "artwork-input", len(fixture)), Mode: "audio-only", OutputFormat: "mp3", Destination: filepath.Join(out, "media.mp3"), FFmpeg: ff, FFprobe: fp, Metadata: map[string]string{"title": "Actual artwork"}, ArtworkDataURL: encoded}
	j, e := m.Start(req)
	if e != nil {
		m.Close()
		t.Fatal(e)
	}
	if j.ArtworkSHA256 == "" || j.ArtworkBytes < 1 {
		m.Close()
		t.Fatal("cover receipt missing", j)
	}
	raw, e := os.ReadFile(artworkPath(j))
	if e != nil || artworkDigest(raw) != j.ArtworkSHA256 {
		m.Close()
		t.Fatal("owned cover file mismatch", e)
	}
	persisted, e := os.ReadFile(filepath.Join(root, "jobs.json"))
	if e != nil || bytes.Contains(persisted, []byte("data:image/")) {
		m.Close()
		t.Fatal("raw cover persisted in JSON store", e)
	}
	m.Close()
	next, e := Open(root, transfers)
	if e != nil {
		t.Fatal(e)
	}
	defer next.Close()
	if got, e := readArtwork(j); e != nil || !bytes.Equal(got, raw) {
		t.Fatal("restart lost artwork", e)
	}
	// Parent recovery may pause unfinished child; retry explicitly if so.
	for _, current := range next.List() {
		if current.ID == j.ID && current.CanRetry {
			if e = next.Retry(j.ID); e != nil {
				t.Fatal(e)
			}
		}
	}
	transfers.complete(t, j.Children[0].ID, fixture)
	next.signal()
	done := awaitState(t, next, j.ID, "completed")
	if done.Receipt == nil || !done.Receipt.ArtworkEmbedded || !done.Receipt.MetadataEmbedded {
		t.Fatalf("actual output lacked attachment/metadata: %+v", done)
	}
	if e = os.WriteFile(artworkPath(j), bytes.Repeat([]byte{0}, len(raw)), 0600); e != nil {
		t.Fatal(e)
	}
	if _, e = readArtwork(j); e == nil {
		t.Fatal("tampered retained artwork accepted")
	}
	t.Logf("persisted artwork %d bytes %s, committed output %s", j.ArtworkBytes, j.ArtworkSHA256, done.Receipt.SHA256)
}
