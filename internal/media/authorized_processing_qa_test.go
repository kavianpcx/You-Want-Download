package media_test

// Independent acceptance: generated, owner-free synthetic media through the real
// process boundary. Network extraction is deliberately not simulated as a
// successful public service download. The FFmpeg/ffprobe tools are optional, but
// the dedicated candidate QA lane sets YWD_QA_REQUIRE_FFMPEG=1 and must fail if
// unavailable. Nothing is installed or fetched by this test.
import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"testing"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/media"
)

func qaTool(t *testing.T, name string) string {
	t.Helper()
	p, e := exec.LookPath(name)
	if e != nil {
		if os.Getenv("YWD_QA_REQUIRE_FFMPEG") == "1" {
			t.Fatalf("required independent QA tool %s not installed", name)
		}
		t.Skipf("optional QA tool %s unavailable", name)
	}
	abs, e := filepath.Abs(p)
	if e != nil {
		t.Fatal(e)
	}
	return abs
}
func qaDigest(t *testing.T, p string) string {
	t.Helper()
	b, e := os.ReadFile(p)
	if e != nil {
		t.Fatal(e)
	}
	sum := sha256.Sum256(b)
	return hex.EncodeToString(sum[:])
}
func qaFFRun(t *testing.T, bin string, args ...string) []byte {
	t.Helper()
	ctx, cancel := context.WithTimeout(context.Background(), 25*time.Second)
	defer cancel()
	out, e := exec.CommandContext(ctx, bin, args...).CombinedOutput()
	if e != nil {
		t.Fatalf("fixture processor failed: %v\n%s", e, out)
	}
	return out
}
func qaProbe(t *testing.T, bin, p string, wantedVideo, wantedAudio bool) {
	t.Helper()
	out := qaFFRun(t, bin, "-v", "error", "-show_entries", "stream=codec_type,codec_name,duration:format=duration", "-of", "json", p)
	var info struct {
		Streams []struct {
			Type  string `json:"codec_type"`
			Codec string `json:"codec_name"`
		} `json:"streams"`
		Format struct {
			Duration string `json:"duration"`
		} `json:"format"`
	}
	if e := json.Unmarshal(out, &info); e != nil {
		t.Fatal(e, string(out))
	}
	video, audio := 0, 0
	for _, s := range info.Streams {
		if s.Codec == "" {
			t.Fatal("missing codec", info)
		}
		switch s.Type {
		case "video":
			video++
		case "audio":
			audio++
		default:
			t.Fatalf("unexpected extra stream %q", s.Type)
		}
	}
	if (video == 1) != wantedVideo || (audio == 1) != wantedAudio || video > 1 || audio > 1 {
		t.Fatalf("incorrect actual streams: video=%d audio=%d", video, audio)
	}
	d, e := strconv.ParseFloat(info.Format.Duration, 64)
	if e != nil || d < 0.7 || d > 1.8 {
		t.Fatalf("invalid actual duration %q %v", info.Format.Duration, e)
	}
}

func TestIndependentAuthorizedMediaProcessingPipeline(t *testing.T) {
	ffmpeg, ffprobe := qaTool(t, "ffmpeg"), qaTool(t, "ffprobe")
	root := t.TempDir()
	input := filepath.Join(root, "fixture combined.mp4")
	video := filepath.Join(root, "video only.mp4")
	audio := filepath.Join(root, "audio only.m4a")
	merged := filepath.Join(root, "assembled.mp4")
	// The generated video + sine wave is a real test fixture, no copied/DRM material.
	qaFFRun(t, ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-f", "lavfi", "-i", "testsrc2=size=128x72:rate=15", "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100", "-t", "1.2", "-c:v", "libx264", "-threads", "1", "-pix_fmt", "yuv420p", "-c:a", "aac", "-y", input)
	qaProbe(t, ffprobe, input, true, true)
	before := qaDigest(t, input)
	for _, tc := range []struct {
		mode, format, from, audio, dest string
		wantVideo, wantAudio            bool
	}{
		{"video-only", "mp4", input, "", video, true, false},
		{"audio-only", "m4a", input, "", audio, false, true},
		{"merge", "mp4", video, audio, merged, true, true},
	} {
		t.Run(tc.mode, func(t *testing.T) {
			ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
			defer cancel()
			var states []string
			result, e := media.ProcessLocal(ctx, media.ProcessingRequest{FFmpegPath: ffmpeg, FFprobePath: ffprobe, InputPath: tc.from, AudioPath: tc.audio, Destination: tc.dest, Mode: tc.mode, OutputFormat: tc.format}, func(p media.ProcessingProgress) { states = append(states, p.State) })
			if e != nil {
				t.Fatal(e)
			}
			if result.Path != tc.dest || result.SizeBytes <= 0 || result.SHA256 != qaDigest(t, tc.dest) || result.State != "completed" {
				t.Fatalf("bad output receipt: %+v", result)
			}
			qaProbe(t, ffprobe, tc.dest, tc.wantVideo, tc.wantAudio)
			if len(states) == 0 || states[len(states)-1] != "completed" {
				t.Fatalf("missing actual completion state: %v", states)
			}
			if qaDigest(t, input) != before {
				t.Fatal("processing modified source media")
			}
			t.Logf("actual %s %d bytes sha256=%s phases=%v", tc.mode, result.SizeBytes, result.SHA256, states)
		})
	}
	// No source or previously produced output may be overwritten.
	originalMerged := qaDigest(t, merged)
	_, err := media.ProcessLocal(context.Background(), media.ProcessingRequest{FFmpegPath: ffmpeg, FFprobePath: ffprobe, InputPath: input, Destination: merged, Mode: "video-only", OutputFormat: "mp4"}, nil)
	if err == nil || qaDigest(t, merged) != originalMerged {
		t.Fatal("existing output overwritten or accepted")
	}
	cancelled := filepath.Join(root, "cancelled.mp4")
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	_, err = media.ProcessLocal(ctx, media.ProcessingRequest{FFmpegPath: ffmpeg, FFprobePath: ffprobe, InputPath: input, Destination: cancelled, Mode: "video-only", OutputFormat: "mp4"}, nil)
	if err == nil || !errors.Is(ctx.Err(), context.Canceled) {
		t.Fatalf("already canceled processing unexpectedly accepted: %v", err)
	}
	if _, err = os.Stat(cancelled); !os.IsNotExist(err) {
		t.Fatalf("canceled operation published output: %v", err)
	}
	if qaDigest(t, input) != before {
		t.Fatal("failed or canceled processing modified source")
	}
	t.Log(fmt.Sprintf("source hash %s preserved; output no-clobber and cancel verified", before))
}

// The .ogv extension denotes the already allowlisted Ogg demuxer. This
// generated, authorized fixture verifies the real Theora/Vorbis → FLAC path.
func TestIndependentAuthorizedOgvAudio(t *testing.T) {
	ffmpeg, ffprobe := qaTool(t, "ffmpeg"), qaTool(t, "ffprobe")
	root := t.TempDir()
	source, output := filepath.Join(root, "publisher.ogv"), filepath.Join(root, "requested.flac")
	qaFFRun(t, ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-f", "lavfi", "-i", "testsrc2=size=128x72:rate=15", "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100", "-t", "1.2", "-c:v", "libtheora", "-threads", "1", "-c:a", "libvorbis", "-y", source)
	qaProbe(t, ffprobe, source, true, true)
	before := qaDigest(t, source)
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	receipt, err := media.ProcessLocal(ctx, media.ProcessingRequest{FFmpegPath: ffmpeg, FFprobePath: ffprobe, InputPath: source, Destination: output, Mode: "audio-only", OutputFormat: "flac"}, nil)
	if err != nil {
		t.Fatal(err)
	}
	qaProbe(t, ffprobe, output, false, true)
	if receipt.State != "completed" || receipt.AudioCodec != "flac" || receipt.SHA256 != qaDigest(t, output) || before != qaDigest(t, source) {
		t.Fatalf("invalid actual OGV/FLAC output receipt %+v", receipt)
	}
	video := filepath.Join(root, "requested-video.mkv")
	vr, err := media.ProcessLocal(ctx, media.ProcessingRequest{FFmpegPath: ffmpeg, FFprobePath: ffprobe, InputPath: source, Destination: video, Mode: "video-only", OutputFormat: "mkv"}, nil)
	if err != nil {
		t.Fatal(err)
	}
	qaProbe(t, ffprobe, video, true, false)
	if vr.State != "completed" || vr.VideoCodec != "theora" || vr.SHA256 != qaDigest(t, video) || before != qaDigest(t, source) {
		t.Fatalf("invalid actual OGV/MKV receipt %+v", vr)
	}

}
