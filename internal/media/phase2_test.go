package media

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestMetadataRecommendationsNaming(t *testing.T) {
	raw := `{"id":"movie42","title":"Track / \u202Eclip","artist":"Creator","album":"Album","track_number":3,"release_date":"20261220","duration":20,"subtitles":{"en":[{"name":"English","url":"https://private.example/caption"}]},"automatic_captions":{"fa":[{"name":"Persian","url":"https://private.example/auto"}]},"chapters":[{"title":"Intro","start_time":0,"end_time":3},{"title":"Bad","start_time":-1,"end_time":2}],"formats":[{"format_id":"best","ext":"webm","url":"https://cdn.example/high","protocol":"https","vcodec":"vp9","acodec":"opus","height":2160,"fps":60,"filesize_approx":100},{"format_id":"compat","ext":"mp4","url":"https://cdn.example/compat","protocol":"https","vcodec":"avc1.4d","acodec":"mp4a.40.2","height":1080,"fps":30,"language":"en","abr":128,"filesize":123},{"format_id":"audio","ext":"m4a","url":"https://cdn.example/audio","protocol":"https","vcodec":"none","acodec":"mp4a.40.2","abr":128,"fps":30,"height":100,"language":"fa","filesize":123}]}`
	client := &http.Client{Transport: roundTripFunc(func(r *http.Request) (*http.Response, error) { return response(r, 200, "video/mp4", "123"), nil })}
	r := NewResolver(Options{ExtractorPath: "fixture", HTTPClient: client, DirectPlanSupported: true})
	r.run = func(context.Context, string, bool) ([]byte, error) { return []byte(raw), nil }
	res, e := r.Resolve(context.Background(), "https://youtube.com/watch?v=fixture")
	if e != nil {
		t.Fatal(e)
	}
	if res.MediaID != "movie42" || res.Album != "Album" || res.TrackNumber != 3 || res.Date != "2026-12-20" || len(res.SubtitleLanguages) != 2 || len(res.Chapters) != 1 || res.RecommendedFormatID != "compat" {
		t.Fatalf("unexpected metadata %+v", res)
	}
	if res.Formats[0].SizeEstimated || res.Formats[0].SizeBytes != 123 || res.Formats[0].FPS != 60 || res.Formats[1].AudioLanguage != "en" || res.Formats[2].Height != 0 || res.Formats[2].FPS != 0 || res.Formats[2].VideoCodec != "" {
		t.Fatalf("bad format scope %+v", res.Formats)
	}
	name, e := res.OutputName("compat", "{creator} - {album} - {track} - {title} - {resolution} - {date} - {media-id}.{ext}")
	if e != nil || !strings.HasSuffix(name, ".mp4") || strings.ContainsAny(name, `/\\`) {
		t.Fatal(name, e)
	}
	for _, template := range []string{"../{title}", "foo\\bar", "{unknown}", "{title}{bad}"} {
		if _, e = res.OutputName("compat", template); e == nil {
			t.Fatalf("accepted unsafe template %q", template)
		}
	}
	name, e = res.OutputName("compat", "CON.{ext}")
	if e != nil || strings.EqualFold(name, "CON.mp4") {
		t.Fatal(name, e)
	}
	plan, e := res.PlanWithName("audio", "{title}.{ext}")
	if e != nil || plan.MediaID != "movie42" || !strings.HasSuffix(plan.FileName, ".m4a") {
		t.Fatal(plan, e)
	}
}
func TestPresetCRUDPersistence(t *testing.T) {
	path := filepath.Join(t.TempDir(), "presets.json")
	s, e := OpenPresets(path)
	if e != nil {
		t.Fatal(e)
	}
	first, e := s.Save(Preset{Name: "Audio original", Mode: "audio-only", Preference: "original"})
	if e != nil || first.ID == "" || first.OutputFormat != "original" {
		t.Fatal(first, e)
	}
	if e = s.SetDefault(first.ID); e != nil {
		t.Fatal(e)
	}
	second, e := s.Save(Preset{Name: "Video", Mode: "video-audio", Preference: "compatible", OutputFormat: "original", NamingTemplate: "{title}-{resolution}.{ext}"})
	if e != nil {
		t.Fatal(e)
	}
	if _, e = s.Save(Preset{Name: "video", Mode: "video-audio", Preference: "recommended"}); e == nil {
		t.Fatal("accepted duplicate name")
	}
	if _, e = s.Save(Preset{Name: "Unsafe", Mode: "audio-only", Preference: "recommended", NamingTemplate: "../{title}"}); e == nil {
		t.Fatal("accepted traversal")
	}
	second.Name = "Video updated"
	if _, e = s.Save(second); e != nil {
		t.Fatal(e)
	}
	reopened, e := OpenPresets(path)
	if e != nil || reopened.List().DefaultID != first.ID || len(reopened.List().Presets) != 2 {
		t.Fatal(reopened, e)
	}
	if e = reopened.Remove(first.ID); e != nil {
		t.Fatal(e)
	}
	again, e := OpenPresets(path)
	if e != nil || again.List().DefaultID != "" || len(again.List().Presets) != 1 || again.List().Presets[0].Name != "Video updated" {
		t.Fatal(again, e)
	}
	if e = os.WriteFile(path, []byte("invalid JSON"), 0600); e != nil {
		t.Fatal(e)
	}
	if _, e = OpenPresets(path); e == nil {
		t.Fatal("corruption silently reset")
	}
	b, e := os.ReadFile(path)
	if e != nil || string(b) != "invalid JSON" {
		t.Fatal("corrupt data overwritten", e)
	}
}
func TestPinnedComponentInstallationIntegrityCancellation(t *testing.T) {
	fixture := []byte("controller supplied binary fixture, never executed")
	digest := sha256.Sum256(fixture)
	pin := dependencyPin{asset: "fixture", filename: "yt-dlp", digest: hex.EncodeToString(digest[:])}
	var progress []string
	root := t.TempDir()
	client := &http.Client{Transport: roundTripFunc(func(req *http.Request) (*http.Response, error) {
		if req.Method != "GET" || req.URL.Host != "github.com" {
			t.Fatal(req.URL)
		}
		return &http.Response{StatusCode: 200, ContentLength: int64(len(fixture)), Body: io.NopCloser(strings.NewReader(string(fixture))), Request: req}, nil
	})}
	d, e := installWithClient(context.Background(), root, pin, client, func(p DependencyProgress) { progress = append(progress, p.State) })
	if e != nil || d.Status != "verified-file" || d.DownloadBytes != int64(len(fixture)) || len(progress) < 4 || progress[len(progress)-1] != "completed" {
		t.Fatal(d, e, progress)
	}
	b, e := os.ReadFile(d.Path)
	if e != nil || string(b) != string(fixture) {
		t.Fatal(e)
	}
	d2, e := installWithClient(context.Background(), root, pin, client, nil)
	if e != nil || d2.Path != d.Path {
		t.Fatal(e)
	}
	if e = os.WriteFile(d.Path, []byte("tampered"), 0700); e != nil {
		t.Fatal(e)
	}
	if _, e = installWithClient(context.Background(), root, pin, client, nil); e == nil {
		t.Fatal("existing unknown component replaced")
	}
	b, _ = os.ReadFile(d.Path)
	if string(b) != "tampered" {
		t.Fatal("tampered path overwritten")
	}
	mismatch := pin
	mismatch.digest = strings.Repeat("0", 64)
	other := t.TempDir()
	if _, e = installWithClient(context.Background(), other, mismatch, client, nil); e == nil {
		t.Fatal("unverified file installed")
	}
	dir, _ := toolDir(other)
	if _, e = os.Stat(dir); !os.IsNotExist(e) {
		t.Fatal("failed staged component directory escaped")
	}
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	other = t.TempDir()
	if _, e = installWithClient(ctx, other, pin, client, nil); e == nil {
		t.Fatal("cancelled component installed")
	}
	dir, _ = toolDir(other)
	if _, e = os.Stat(dir); !os.IsNotExist(e) {
		t.Fatal("cancelled staged component escaped")
	}
	for _, platform := range []string{"windows/amd64", "windows/arm64", "linux/amd64", "linux/arm64"} {
		parts := strings.Split(platform, "/")
		p, ok := extractorPin(parts[0], parts[1])
		if !ok || len(p.digest) != 64 {
			t.Fatal(platform, p)
		}
	}
	if _, ok := extractorPin("plan9", "amd64"); ok {
		t.Fatal("unsupported platform received pin")
	}
	t.Logf("fixture integrity %s, %d bytes", fmt.Sprintf("%x", digest), len(fixture))
}

func TestPresetCrossStoreTransactionsAndCompatibleCap(t *testing.T) {
	path := filepath.Join(t.TempDir(), "presets.json")
	a, e := OpenPresets(path)
	if e != nil {
		t.Fatal(e)
	}
	b, e := OpenPresets(path)
	if e != nil {
		t.Fatal(e)
	}
	errs := make(chan error, 2)
	go func() {
		_, e := a.Save(Preset{Name: "1080p compatible", Mode: "video-audio", Preference: "compatible", OutputFormat: "mp4", MaxHeight: 1080})
		errs <- e
	}()
	go func() {
		_, e := b.Save(Preset{Name: "Audio original", Mode: "audio-only", Preference: "original"})
		errs <- e
	}()
	for i := 0; i < 2; i++ {
		if e = <-errs; e != nil {
			t.Fatal(e)
		}
	}
	state, e := a.Reload()
	if e != nil || len(state.Presets) != 2 {
		t.Fatal(state, e)
	}
	r := Result{Formats: []Format{{ID: "high", Mode: "video-audio", Extension: "mp4", Height: 2160, VideoCodec: "avc1", AudioCodec: "aac", Downloadable: true}, {ID: "compatible", Mode: "video-audio", Extension: "mp4", Height: 1080, VideoCodec: "avc1", AudioCodec: "aac", Downloadable: true}, {ID: "webm", Mode: "video-audio", Extension: "webm", Height: 1080, VideoCodec: "vp9", AudioCodec: "opus", Downloadable: true}}}
	var compatiblePreset Preset
	for _, p := range state.Presets {
		if p.Mode == "video-audio" {
			compatiblePreset = p
		}
	}
	f, ok := SelectPresetFormat(r, compatiblePreset)
	if !ok || f.ID != "compatible" {
		t.Fatal(f, ok)
	}
	compatiblePreset.MaxHeight = 720
	if _, ok = SelectPresetFormat(r, compatiblePreset); ok {
		t.Fatal("wrong quality fallback selected")
	}
}

func TestComponentLockSharedLeaseExcludesRemoval(t *testing.T) {
	root := t.TempDir()
	a, e := componentLock(root, true, true)
	if e != nil {
		t.Fatal(e)
	}
	b, e := componentLock(root, true, false)
	if e != nil {
		a()
		t.Fatal(e)
	}
	if release, e := componentLock(root, false, false); e == nil {
		release()
		a()
		b()
		t.Fatal("exclusive component lock acquired while leased")
	}
	a()
	if release, e := componentLock(root, false, false); e == nil {
		release()
		b()
		t.Fatal("exclusive component lock acquired while one lease remained")
	}
	b()
	release, e := componentLock(root, false, false)
	if e != nil {
		t.Fatal(e)
	}
	if shared, e := componentLock(root, true, false); e == nil {
		shared()
		release()
		t.Fatal("new resolver lease while removing/installation lock active")
	}
	release()
	final, e := componentLock(root, true, false)
	if e != nil {
		t.Fatal(e)
	}
	final()
}

func TestComponentDirectoryRejectsSymlinkBeforeMkdir(t *testing.T) {
	root := t.TempDir()
	target := filepath.Join(root, "target")
	if e := os.Mkdir(target, 0700); e != nil {
		t.Fatal(e)
	}
	link := filepath.Join(root, "link")
	if e := os.Symlink(target, link); e != nil {
		t.Skipf("symlink creation unavailable: %v", e)
	}
	defer os.Remove(link)
	if release, e := componentLock(link, false, true); e == nil {
		release()
		t.Fatal("symlink storage accepted")
	}
	if _, e := os.Stat(filepath.Join(target, "yt-dlp")); !os.IsNotExist(e) {
		t.Fatal("rejected storage created files through symlink", e)
	}
}
