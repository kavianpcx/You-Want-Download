package media

import (
	"bytes"
	"context"
	"encoding/base64"
	"image"
	"image/color"
	"image/png"
	"os"
	"os/exec"
	"path/filepath"
	"testing"
	"time"
)

func coverFixture(t *testing.T) string {
	t.Helper()
	img := image.NewRGBA(image.Rect(0, 0, 96, 64))
	for y := 0; y < 64; y++ {
		for x := 0; x < 96; x++ {
			img.SetRGBA(x, y, color.RGBA{R: uint8(x * 2), G: uint8(y * 3), B: 90, A: 255})
		}
	}
	var b bytes.Buffer
	if e := png.Encode(&b, img); e != nil {
		t.Fatal(e)
	}
	return "data:image/png;base64," + base64.StdEncoding.EncodeToString(b.Bytes())
}
func TestArtworkNormalizationRejectsRemoteAndUnsafe(t *testing.T) {
	data := coverFixture(t)
	jpg, e := NormalizeArtworkDataURL(data)
	if e != nil {
		t.Fatal(e)
	}
	w, h, e := ValidateArtworkJPEG(jpg)
	if e != nil || w != 96 || h != 64 {
		t.Fatal(w, h, e)
	}
	for _, bad := range []string{"https://example.com/cover.jpg", "file:///tmp/cover.jpg", "data:image/svg+xml;base64,PHN2Zz4=", "data:image/jpeg;base64,AAAA"} {
		if _, e = NormalizeArtworkDataURL(bad); e == nil {
			t.Fatalf("unsafe artwork accepted: %s", bad)
		}
	}
	if SupportsArtwork("merge", "mp4") || SupportsArtwork("audio-only", "flac") || !SupportsArtwork("audio-only", "m4a") {
		t.Fatal("unverified artwork profile advertised")
	}
}
func TestActualMP3M4AAttachedArtworkAndMetadata(t *testing.T) {
	ff, e := exec.LookPath("ffmpeg")
	if e != nil {
		t.Skip("FFmpeg unavailable")
	}
	fp, e := exec.LookPath("ffprobe")
	if e != nil {
		t.Skip("ffprobe unavailable")
	}
	root := t.TempDir()
	input := filepath.Join(root, "input.wav")
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	cmd := exec.CommandContext(ctx, ff, "-nostdin", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=1.2", "-c:a", "pcm_s16le", input)
	if out, e := cmd.CombinedOutput(); e != nil {
		t.Fatalf("fixture %v %s", e, out)
	}
	jpg, e := NormalizeArtworkDataURL(coverFixture(t))
	if e != nil {
		t.Fatal(e)
	}
	tags := map[string]string{"title": "Controlled cover", "artist": "Fixture artist", "album": "Fixture album", "track": "3", "date": "2026"}
	for _, format := range []string{"mp3", "m4a"} {
		t.Run(format, func(t *testing.T) {
			destination := filepath.Join(root, "output."+format)
			result, e := ProcessLocal(ctx, ProcessingRequest{FFmpegPath: ff, FFprobePath: fp, InputPath: input, Destination: destination, Mode: "audio-only", OutputFormat: format, CoverJPEG: jpg, Metadata: tags}, nil)
			if e != nil {
				t.Fatal(e)
			}
			if !result.ArtworkEmbedded || !result.MetadataRequested || !result.MetadataEmbedded || result.VideoCodec != "" {
				t.Fatalf("receipt %+v", result)
			}
			file, e := checkInput(destination)
			if e != nil {
				t.Fatal(e)
			}
			doc, e := probeLocal(ctx, fp, root, file)
			if e != nil {
				t.Fatal(e)
			}
			v, a, _, _ := doc.counts()
			if v != 0 || a != 1 {
				t.Fatalf("unwanted moving video: %+v", doc)
			}
			count := 0
			for _, s := range doc.Streams {
				if s.Disposition.AttachedPic == 1 {
					count++
					if s.Width != 96 || s.Height != 64 || s.CodecName != "mjpeg" {
						t.Fatal(s)
					}
				}
			}
			if count != 1 {
				t.Fatalf("missing actual attachment: %+v", doc)
			}
			requested, matched := verifiedOutputMetadata(doc.Format.Tags, tags)
			if !requested || !matched {
				t.Fatalf("actual tags %+v", doc.Format.Tags)
			}
			t.Logf("actual %s attachment 96x64, one audio, SHA %s metadata %+v", format, result.SHA256, doc.Format.Tags)
		})
	}
	// Explicit no artwork/tags must remain absent. A source containing an
	// attached picture cannot accidentally become video-only output.
	source := filepath.Join(root, "output.mp3")
	result, e := ProcessLocal(ctx, ProcessingRequest{FFmpegPath: ff, FFprobePath: fp, InputPath: source, Destination: filepath.Join(root, "plain.m4a"), Mode: "audio-only", OutputFormat: "m4a"}, nil)
	if e != nil || result.ArtworkEmbedded || result.MetadataRequested || result.MetadataEmbedded {
		t.Fatalf("optional metadata/cover unexpectedly retained: %+v %v", result, e)
	}
	plain, e := checkInput(filepath.Join(root, "plain.m4a"))
	if e != nil {
		t.Fatal(e)
	}
	doc, e := probeLocal(ctx, fp, root, plain)
	if e != nil {
		t.Fatal(e)
	}
	for _, key := range []string{"title", "artist", "album", "track", "date"} {
		if doc.Format.Tags[key] != "" {
			t.Fatalf("opted-out source tag survived: %+v", doc.Format.Tags)
		}
	}
	bad := filepath.Join(root, "not-video.mp4")
	if _, e = ProcessLocal(ctx, ProcessingRequest{FFmpegPath: ff, FFprobePath: fp, InputPath: source, Destination: bad, Mode: "video-only", OutputFormat: "mp4"}, nil); e == nil {
		t.Fatal("attached artwork mistaken for actual video")
	}
	if _, e = os.Stat(bad); !os.IsNotExist(e) {
		t.Fatal("unsupported video published")
	}
}
