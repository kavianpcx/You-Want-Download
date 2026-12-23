package mediajobs

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"github.com/kavianpcx/You-Want-Download/internal/media"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"
)

type fakeTransfers struct {
	mu            sync.Mutex
	items         map[string]Transfer
	last          map[string]TransferRequest
	adds, resumes int
	resumeFails   string
}

func newTransfers() *fakeTransfers {
	return &fakeTransfers{items: map[string]Transfer{}, last: map[string]TransferRequest{}}
}
func (f *fakeTransfers) AddMedia(r TransferRequest) (string, error) {
	f.mu.Lock()
	defer f.mu.Unlock()
	id, e := newID()
	if e != nil {
		return "", e
	}
	f.adds++
	f.last[id] = r
	f.items[id] = Transfer{ID: id, Target: filepath.Join(r.Directory, r.Name), Directory: r.Directory, Identity: r.Identity, PublicMedia: true, ExpectedBytes: r.ExpectedBytes, State: "queued"}
	return id, nil
}
func (f *fakeTransfers) GetMedia(id string) (Transfer, error) {
	f.mu.Lock()
	defer f.mu.Unlock()
	v, ok := f.items[id]
	if !ok {
		return Transfer{}, errors.New("missing")
	}
	return v, nil
}
func (f *fakeTransfers) FindMedia(identity, dir string) (Transfer, error) {
	f.mu.Lock()
	defer f.mu.Unlock()
	for _, v := range f.items {
		if v.Identity == identity && samePath(v.Directory, dir) {
			return v, nil
		}
	}
	return Transfer{}, errors.New("missing")
}
func (f *fakeTransfers) PauseMedia(id string) error {
	f.mu.Lock()
	defer f.mu.Unlock()
	v, ok := f.items[id]
	if !ok {
		return errors.New("missing")
	}
	if v.State != "completed" {
		v.State = "paused"
		f.items[id] = v
	}
	return nil
}
func (f *fakeTransfers) ResumeMedia(id string) error {
	f.mu.Lock()
	defer f.mu.Unlock()
	v, ok := f.items[id]
	if !ok {
		return errors.New("missing")
	}
	if id == f.resumeFails {
		return errors.New("fixture resume refused")
	}
	f.resumes++
	v.State = "downloading"
	f.items[id] = v
	return nil
}
func (f *fakeTransfers) complete(t *testing.T, id string, b []byte) {
	t.Helper()
	f.mu.Lock()
	defer f.mu.Unlock()
	v := f.items[id]
	if int64(len(b)) != v.ExpectedBytes {
		t.Fatal("wrong fixture size")
	}
	if e := os.WriteFile(v.Target, b, 0600); e != nil {
		t.Fatal(e)
	}
	v.State = "completed"
	v.DownloadedBytes = int64(len(b))
	f.items[id] = v
}
func awaitState(t *testing.T, m *Manager, id string, state string) Job {
	t.Helper()
	deadline := time.Now().Add(20 * time.Second)
	for time.Now().Before(deadline) {
		for _, j := range m.List() {
			if j.ID == id && j.State == state {
				return j
			}
			if j.ID == id && j.State == "failed" && state != "failed" {
				t.Fatalf("media job failed: %s", j.Error)
			}
		}
		time.Sleep(30 * time.Millisecond)
	}
	t.Fatalf("did not reach %s: %+v", state, m.List())
	return Job{}
}
func actualTools(t *testing.T) (media.TrustedProcessingTool, media.TrustedProcessingTool) {
	t.Helper()
	ff, e := exec.LookPath("ffmpeg")
	if e != nil {
		t.Skip("FFmpeg unavailable; real media fixture not tested")
	}
	fp, e := exec.LookPath("ffprobe")
	if e != nil {
		t.Skip("ffprobe unavailable; real media fixture not tested")
	}
	ff, _ = filepath.Abs(ff)
	fp, _ = filepath.Abs(fp)
	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Second)
	defer cancel()
	a, e := media.TrustProcessingTool(ctx, "ffmpeg", ff)
	if e != nil {
		t.Fatal(e)
	}
	b, e := media.TrustProcessingTool(ctx, "ffprobe", fp)
	if e != nil {
		t.Fatal(e)
	}
	return a, b
}
func inputFixture(t *testing.T, ffmpeg string, mode string) []byte {
	t.Helper()
	dir := t.TempDir()
	var path string
	var args []string
	switch mode {
	case "audio":
		path = filepath.Join(dir, "audio.m4a")
		args = []string{"-f", "lavfi", "-i", "sine=frequency=440:duration=1", "-c:a", "aac", "-vn", path}
	case "video":
		path = filepath.Join(dir, "video.mp4")
		args = []string{"-f", "lavfi", "-i", "color=c=blue:s=96x64:r=10:d=1", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-an", path}
	default:
		path = filepath.Join(dir, "combined.mp4")
		args = []string{"-f", "lavfi", "-i", "color=c=red:s=96x64:r=10:d=1", "-f", "lavfi", "-i", "sine=frequency=440:duration=1", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", path}
	}
	cmd := exec.Command(ffmpeg, append([]string{"-nostdin", "-hide_banner", "-loglevel", "error"}, args...)...)
	if b, e := cmd.CombinedOutput(); e != nil {
		t.Fatalf("generate authorized local fixture: %v %s", e, b)
	}
	b, e := os.ReadFile(path)
	if e != nil {
		t.Fatal(e)
	}
	return b
}
func plan(name, id string, size int) media.Plan {
	return media.Plan{URL: "https://media.example/public-" + id + "?signed-secret=temporary", FileName: name, SourceURL: "https://media.example/watch", Source: "fixture", MediaID: "owned-generated-fixture", FormatID: id, SizeBytes: int64(size)}
}
func TestRealMediaParentLifecycleConversionCancellationAndMerge(t *testing.T) {
	ff, fp := actualTools(t)
	if !ff.SupportsAudio("flac") {
		t.Skip("local FFmpeg build lacks FLAC encoder")
	}
	combined := inputFixture(t, ff.Path, "combined")
	video := inputFixture(t, ff.Path, "video")
	audio := inputFixture(t, ff.Path, "audio")
	root, dir := t.TempDir(), t.TempDir()
	transfers := newTransfers()
	m, e := Open(root, transfers)
	if e != nil {
		t.Fatal(e)
	}
	defer m.Close()
	request := StartRequest{Title: "Authorized generated media", Primary: plan("combined.mp4", "combined", len(combined)), Mode: "audio-only", OutputFormat: "flac", Destination: filepath.Join(dir, "result.flac"), Priority: "normal", FFmpeg: ff, FFprobe: fp, Metadata: map[string]string{"title": "Fixture"}}
	j, e := m.Start(request)
	if e != nil || j.ID == "" || j.State == "completed" || len(j.Children) != 1 {
		t.Fatal(j, e)
	}
	if _, e = os.Stat(j.Destination); !os.IsNotExist(e) {
		t.Fatal("published before source complete")
	}
	if _, e = m.Start(request); e == nil {
		t.Fatal("duplicate parent accepted")
	}
	if e = m.Cancel(j.ID); e != nil {
		t.Fatal(e)
	}
	cancelled := awaitState(t, m, j.ID, "cancelled")
	if !cancelled.CanRetry || cancelled.CanCancel {
		t.Fatal(cancelled)
	}
	if e = m.Retry(j.ID); e != nil {
		t.Fatal(e)
	}
	transfers.complete(t, j.Children[0].ID, combined)
	m.signal()
	done := awaitState(t, m, j.ID, "completed")
	if done.Receipt == nil || done.Receipt.AudioCodec != "flac" || done.Receipt.VideoCodec != "" || done.OutputBytes <= 0 || done.DownloadedBytes != int64(len(combined)) {
		t.Fatalf("bad audio output %+v", done)
	}
	sha, e := media.HashJobFile(context.Background(), done.Destination, done.Receipt.SizeBytes)
	if e != nil || sha != done.Receipt.SHA256 {
		t.Fatal(sha, e)
	}
	src, e := os.ReadFile(filepath.Join(j.SourceDirectory, j.Children[0].Name))
	if e != nil || string(src) != string(combined) {
		t.Fatal("source not retained", e)
	}
	// Independently generated video-only and audio-only source children merge
	// through the existing common transfer adapter; both must be completed.
	p, q := plan("video.mp4", "video", len(video)), plan("audio.m4a", "audio", len(audio))
	merge := StartRequest{Title: "Authorized dual-stream fixture", Primary: p, Audio: &q, Mode: "merge", OutputFormat: "mp4", Destination: filepath.Join(dir, "merged.mp4"), FFmpeg: ff, FFprobe: fp}
	mj, e := m.Start(merge)
	if e != nil || len(mj.Children) != 2 {
		t.Fatal(mj, e)
	}
	transfers.complete(t, mj.Children[0].ID, video)
	m.signal()
	time.Sleep(700 * time.Millisecond)
	if _, e = os.Stat(mj.Destination); !os.IsNotExist(e) {
		t.Fatal("merged before both verified source transfers completed")
	}
	transfers.complete(t, mj.Children[1].ID, audio)
	m.signal()
	merged := awaitState(t, m, mj.ID, "completed")
	if merged.Receipt == nil || merged.Receipt.VideoCodec != "h264" || merged.Receipt.AudioCodec != "aac" {
		t.Fatal(merged)
	}
	b, e := os.ReadFile(filepath.Join(root, "jobs.json"))
	if e != nil || strings.Contains(string(b), "signed-secret") || strings.Contains(string(b), "https://media.example/") {
		t.Fatal("parent journal leaked signed URL", e)
	}
	m.Close()
	reopened, e := Open(root, transfers)
	if e != nil {
		t.Fatal(e)
	}
	defer reopened.Close()
	after := reopened.List()
	if len(after) != 2 || after[0].State != "completed" || after[1].State != "completed" {
		t.Fatal(after)
	}
	if transfers.adds != 3 || transfers.resumes != 1 {
		t.Fatal("child ownership duplication", transfers.adds, transfers.resumes)
	}
}
func localFakeTools(t *testing.T) (media.TrustedProcessingTool, media.TrustedProcessingTool) {
	t.Helper()
	dir := t.TempDir()
	data := []byte("fixture-not-executed")
	sum := sha256.Sum256(data)
	sha := hex.EncodeToString(sum[:])
	makeTool := func(kind string) media.TrustedProcessingTool {
		path := filepath.Join(dir, kind)
		if isWindows() {
			path += ".exe"
		}
		if e := os.WriteFile(path, data, 0700); e != nil {
			t.Fatal(e)
		}
		return media.TrustedProcessingTool{Kind: kind, Path: path, SHA256: sha, Version: "fixture", Encoders: []string{"flac"}, Muxers: []string{"flac", "mp4"}}
	}
	return makeTool("ffmpeg"), makeTool("ffprobe")
}
func TestCommitReceiptCrashReconciliation(t *testing.T) {
	ff, fp := localFakeTools(t)
	root, dir := t.TempDir(), t.TempDir()
	transfers := newTransfers()
	m, e := open(root, transfers, func(ctx context.Context, r media.ProcessingRequest, p func(media.ProcessingProgress)) (media.ProcessingResult, error) {
		return media.ProcessingResult{}, errors.New("fixture should not process")
	})
	if e != nil {
		t.Fatal(e)
	}
	b := []byte("synthetic receipt fixture")
	request := StartRequest{Title: "Crash fixture", Primary: plan("source.mp4", "x", len(b)), Mode: "audio-only", OutputFormat: "flac", Destination: filepath.Join(dir, "recovered.flac"), FFmpeg: ff, FFprobe: fp}
	j, e := m.Start(request)
	if e != nil {
		t.Fatal(e)
	}
	m.Close()
	// Simulate process death after verified output receipt persisted and atomic
	// file commit completed. The recovery path validates exact stored SHA/size.
	rows, e := load(root, filepath.Join(root, "jobs.json"))
	if e != nil {
		t.Fatal(e)
	}
	sum := sha256.Sum256(b)
	rows[0].State = "committing"
	rows[0].Receipt = &media.ProcessingResult{Path: j.Destination, SizeBytes: int64(len(b)), SHA256: hex.EncodeToString(sum[:]), State: "committing"}
	if e = os.WriteFile(j.Destination, b, 0600); e != nil {
		t.Fatal(e)
	}
	if e = persist(root, filepath.Join(root, "jobs.json"), rows); e != nil {
		t.Fatal(e)
	}
	recovered, e := Open(root, transfers)
	if e != nil {
		t.Fatal(e)
	}
	done := awaitState(t, recovered, j.ID, "completed")
	if done.Receipt.SHA256 != hex.EncodeToString(sum[:]) {
		t.Fatal(done)
	}
	recovered.Close()
	// Different file under same name must never be treated as completed.
	rows, e = load(root, filepath.Join(root, "jobs.json"))
	if e != nil {
		t.Fatal(e)
	}
	rows[0].State = "committing"
	rows[0].Receipt.State = "committing"
	if e = persist(root, filepath.Join(root, "jobs.json"), rows); e != nil {
		t.Fatal(e)
	}
	bad := append([]byte{}, b...)
	bad[0] ^= 1
	if e = os.WriteFile(j.Destination, bad, 0600); e != nil {
		t.Fatal(e)
	}
	mismatch, e := Open(root, transfers)
	if e != nil {
		t.Fatal(e)
	}
	defer mismatch.Close()
	failed := awaitState(t, mismatch, j.ID, "failed")
	if failed.CanRetry || failed.Error == "" {
		t.Fatal(failed)
	}
	got, e := os.ReadFile(j.Destination)
	if e != nil || string(got) != string(bad) {
		t.Fatal("unrelated destination overwritten", e)
	}
}
func TestChildReceiptReconciliationAndUserCancelPreservesPartial(t *testing.T) {
	ff, fp := localFakeTools(t)
	root, dir := t.TempDir(), t.TempDir()
	transfers := newTransfers()
	m, e := Open(root, transfers)
	if e != nil {
		t.Fatal(e)
	}
	request := StartRequest{Title: "Interrupted preparation", Primary: plan("source.mp4", "x", 32), Mode: "audio-only", OutputFormat: "flac", Destination: filepath.Join(dir, "not-created.flac"), FFmpeg: ff, FFprobe: fp}
	j, e := m.Start(request)
	if e != nil {
		t.Fatal(e)
	}
	m.Close()
	rows, e := load(root, filepath.Join(root, "jobs.json"))
	if e != nil {
		t.Fatal(e)
	}
	originalID := rows[0].Children[0].ID
	rows[0].Children[0].ID = ""
	rows[0].State = "preparing"
	if e = persist(root, filepath.Join(root, "jobs.json"), rows); e != nil {
		t.Fatal(e)
	}
	p := filepath.Join(j.SourceDirectory, "partial.part")
	if e = os.WriteFile(p, []byte("retained partial"), 0600); e != nil {
		t.Fatal(e)
	}
	m, e = Open(root, transfers)
	if e != nil {
		t.Fatal(e)
	}
	defer m.Close()
	recovered := awaitState(t, m, j.ID, "waiting")
	if recovered.Children[0].ID != originalID || transfers.adds != 1 {
		t.Fatal("did not recover existing child", recovered)
	}
	if e = m.Cancel(j.ID); e != nil {
		t.Fatal(e)
	}
	_ = awaitState(t, m, j.ID, "cancelled")
	b, e := os.ReadFile(p)
	if e != nil || string(b) != "retained partial" {
		t.Fatal("partial deleted", e)
	}
}

func TestProcessingToolSelectionPersistence(t *testing.T) {
	ff, fp := localFakeTools(t)
	root := t.TempDir()
	if _, e := SaveToolSelection(root, ff); e != nil {
		t.Fatal(e)
	}
	if _, e := SaveToolSelection(root, fp); e != nil {
		t.Fatal(e)
	}
	loaded, e := LoadToolSelection(root)
	if e != nil || loaded.FFmpeg.SHA256 != ff.SHA256 || loaded.FFprobe.Path != fp.Path {
		t.Fatal(loaded, e)
	}
	if e = loaded.FFmpeg.Check(context.Background()); e != nil {
		t.Fatal(e)
	}
	if e = os.WriteFile(ff.Path, []byte("changed fixture"), 0700); e != nil {
		t.Fatal(e)
	}
	if e = loaded.FFmpeg.Check(context.Background()); e == nil {
		t.Fatal("changed tool passed trusted pin")
	}
	if e = os.WriteFile(filepath.Join(root, "tools.json"), []byte("unknown data"), 0600); e != nil {
		t.Fatal(e)
	}
	if _, e = SaveToolSelection(root, fp); e == nil {
		t.Fatal("corrupt tool store overwritten")
	}
	b, e := os.ReadFile(filepath.Join(root, "tools.json"))
	if e != nil || string(b) != "unknown data" {
		t.Fatal("corrupt tool store changed", e)
	}
}

func TestWaitingParentAndPartialRetryFailure(t *testing.T) {
	ff, fp := actualTools(t)
	m, err := Open(t.TempDir(), newTransfers())
	if err != nil {
		t.Fatal(err)
	}
	defer m.Close()
	transfers := m.transfers.(*fakeTransfers)
	p, q := plan("video.mp4", "v", 100), plan("audio.m4a", "a", 100)
	j, err := m.Start(StartRequest{Title: "Synthetic queued parent", Primary: p, Audio: &q, Mode: "merge", OutputFormat: "mp4", Destination: filepath.Join(t.TempDir(), "output.mp4"), FFmpeg: ff, FFprobe: fp})
	if err != nil {
		t.Fatal(err)
	}
	// An engine-queued child is not an active network transfer.
	time.Sleep(700 * time.Millisecond)
	if got := m.List()[0]; got.State != "waiting" {
		t.Fatalf("false activity: %s", got.State)
	}
	if err := m.Cancel(j.ID); err != nil {
		t.Fatal(err)
	}
	awaitState(t, m, j.ID, "cancelled")
	transfers.mu.Lock()
	transfers.resumeFails = j.Children[1].ID
	transfers.mu.Unlock()
	if err := m.Retry(j.ID); err == nil {
		t.Fatal("partial retry not rejected")
	}
	awaitState(t, m, j.ID, "failed")
	for _, child := range j.Children {
		tr, err := transfers.GetMedia(child.ID)
		if err != nil || tr.State != "paused" {
			t.Fatalf("partial retry left active child: %+v %v", tr, err)
		}
	}
}

func TestActualProcessingRefusesDifferentSourceReceipt(t *testing.T) {
	ff, fp := actualTools(t)
	data := inputFixture(t, ff.Path, "combined")
	dir := t.TempDir()
	src := filepath.Join(dir, "source.mp4")
	if err := os.WriteFile(src, data, 0600); err != nil {
		t.Fatal(err)
	}
	dest := filepath.Join(dir, "result.flac")
	req := media.ProcessingRequest{FFmpegPath: ff.Path, FFprobePath: fp.Path, InputPath: src, Destination: dest, Mode: "audio-only", OutputFormat: "flac", ExpectedInputSHA256: strings.Repeat("0", 64)}
	if _, err := media.ProcessLocal(context.Background(), req, nil); err == nil || !strings.Contains(err.Error(), "source receipt") {
		t.Fatalf("unverified source admitted: %v", err)
	}
	if _, err := os.Stat(dest); !os.IsNotExist(err) {
		t.Fatalf("unexpected output: %v", err)
	}
	if got, err := os.ReadFile(src); err != nil || string(got) != string(data) {
		t.Fatalf("source not retained: %v", err)
	}
}
