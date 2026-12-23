package media

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"time"
)

const MaxProcessingSourceBytes int64 = 8 << 30

// SafeJobDirectory enforces the same no-junction/no-symlink rule as managed
// components and processing destinations. create is for private app-owned paths
// only; the user-facing destination must already exist.
func SafeJobDirectory(path string, create bool) error {
	if !filepath.IsAbs(path) {
		return errors.New("media job directory must be absolute")
	}
	if create {
		return makeNoReparseDir(path)
	}
	st, e := os.Stat(path)
	if e != nil || !st.IsDir() {
		return errors.New("media job directory unavailable")
	}
	canonical, e := filepath.EvalSymlinks(path)
	if e != nil || !sameCleanPath(canonical, path) {
		return errors.New("media job directory traverses a symbolic link or reparse point")
	}
	return nil
}
func AvailableJobBytes(path string) (uint64, error) {
	if e := SafeJobDirectory(path, false); e != nil {
		return 0, e
	}
	return diskAvailable(path)
}

// HashJobFile verifies a completed job-owned regular file against an expected
// size, with cancellation and stable identity checks. No file is changed.
func HashJobFile(ctx context.Context, path string, expected int64) (string, error) {
	if expected < 1 || expected > 16<<30 {
		return "", errors.New("media file size outside verification bounds")
	}
	if e := SafeJobDirectory(filepath.Dir(path), false); e != nil {
		return "", e
	}
	f, e := checkInput(path)
	if e != nil || f.stat.Size() != expected {
		return "", errors.New("media source or output size changed")
	}
	in, e := os.Open(path)
	if e != nil {
		return "", e
	}
	defer in.Close()
	st, e := in.Stat()
	if e != nil || !os.SameFile(st, f.stat) {
		return "", errors.New("media file changed during open")
	}
	h := sha256.New()
	n, e := hashContext(ctx, h, in)
	if e != nil {
		return "", e
	}
	if n != expected || !unchanged(f) {
		return "", errors.New("media file changed during verification")
	}
	return hex.EncodeToString(h.Sum(nil)), nil
}

type TrustedProcessingTool struct {
	Kind     string   `json:"kind"`
	Path     string   `json:"path"`
	SHA256   string   `json:"sha256"`
	Version  string   `json:"version"`
	Encoders []string `json:"encoders,omitempty"`
	Muxers   []string `json:"muxers,omitempty"`
}

func digestTool(ctx context.Context, path string) (string, error) {
	st, e := os.Stat(path)
	if e != nil || !st.Mode().IsRegular() || st.Size() < 1 || st.Size() > 256<<20 {
		return "", errors.New("media tool is not a bounded regular executable")
	}
	f, e := os.Open(path)
	if e != nil {
		return "", e
	}
	defer f.Close()
	opened, e := f.Stat()
	if e != nil || !os.SameFile(st, opened) {
		return "", errors.New("media tool changed during verification")
	}
	h := sha256.New()
	n, e := hashContext(ctx, h, f)
	after, e2 := os.Stat(path)
	if e != nil || e2 != nil || n != st.Size() || !os.SameFile(st, after) || !st.ModTime().Equal(after.ModTime()) {
		return "", errors.New("media tool changed during verification")
	}
	return hex.EncodeToString(h.Sum(nil)), nil
}
func (t TrustedProcessingTool) Check(ctx context.Context) error {
	if t.Kind != "ffmpeg" && t.Kind != "ffprobe" {
		return errors.New("invalid media tool identity")
	}
	if e := toolPath(t.Path, t.Kind); e != nil {
		return e
	}
	got, e := digestTool(ctx, t.Path)
	if e != nil || got != t.SHA256 {
		return errors.New("media tool changed since explicit selection; select and verify it again")
	}
	return nil
}

// TrustProcessingTool is called only after the user picks a local executable.
// A hash pins the explicitly selected binary; it does not claim a publisher
// signature. FFmpeg encoders are enumerated by the actual chosen build.
func TrustProcessingTool(parent context.Context, kind, path string) (TrustedProcessingTool, error) {
	ctx, cancel := context.WithTimeout(parent, 12*time.Second)
	defer cancel()
	if kind != "ffmpeg" && kind != "ffprobe" {
		return TrustedProcessingTool{}, errors.New("choose FFmpeg or ffprobe")
	}
	if e := toolPath(path, kind); e != nil {
		return TrustedProcessingTool{}, e
	}
	hash, e := digestTool(ctx, path)
	if e != nil {
		return TrustedProcessingTool{}, e
	}
	info, e := InspectLocalTool(ctx, kind, path)
	if e != nil {
		return TrustedProcessingTool{}, e
	}
	tool := TrustedProcessingTool{Kind: kind, Path: path, SHA256: hash, Version: info.Version}
	if kind == "ffmpeg" {
		dir, e := os.MkdirTemp("", "ywd-media-encoders-")
		if e != nil {
			return TrustedProcessingTool{}, e
		}
		defer os.RemoveAll(dir)
		cmd := exec.CommandContext(ctx, path, "-hide_banner", "-encoders")
		configureCommand(cmd)
		cmd.Dir = dir
		cmd.Env = extractorEnvironment(dir)
		out := outputBuffer{limit: 256 << 10}
		diag := outputBuffer{limit: 64 << 10}
		cmd.Stdout = &out
		cmd.Stderr = &diag
		if e = runConfigured(cmd); e != nil {
			return TrustedProcessingTool{}, errors.New("could not enumerate the actual FFmpeg encoders")
		}
		for _, line := range strings.Split(out.String(), "\n") {
			fields := strings.Fields(line)
			if len(fields) > 1 && len(fields[0]) == 6 && strings.HasPrefix(fields[0], "A") {
				tool.Encoders = append(tool.Encoders, fields[1])
			}
		}
		muxCmd := exec.CommandContext(ctx, path, "-hide_banner", "-muxers")
		configureCommand(muxCmd)
		muxCmd.Dir = dir
		muxCmd.Env = extractorEnvironment(dir)
		muxOut := outputBuffer{limit: 256 << 10}
		muxDiag := outputBuffer{limit: 64 << 10}
		muxCmd.Stdout = &muxOut
		muxCmd.Stderr = &muxDiag
		if e = runConfigured(muxCmd); e != nil {
			return TrustedProcessingTool{}, errors.New("could not enumerate the actual FFmpeg output containers")
		}
		for _, line := range strings.Split(muxOut.String(), "\n") {
			fields := strings.Fields(line)
			if len(fields) > 1 && (fields[0] == "E" || fields[0] == "DE") {
				tool.Muxers = append(tool.Muxers, strings.Split(fields[1], ",")...)
			}
		}
	}
	if e = tool.Check(ctx); e != nil {
		return TrustedProcessingTool{}, e
	}
	return tool, nil
}
func (t TrustedProcessingTool) SupportsAudio(output string) bool {
	p, ok := audioProfiles[output]
	if !ok || t.Kind != "ffmpeg" || !t.supportsMuxer(p.Container) {
		return false
	}
	for _, encoder := range t.Encoders {
		if encoder == p.Encoder {
			return true
		}
	}
	return false
}
func (t TrustedProcessingTool) supportsMuxer(name string) bool {
	for _, v := range t.Muxers {
		if v == name {
			return true
		}
	}
	return false
}
func (t TrustedProcessingTool) SupportsVideo(output string) bool {
	container, ok := videoProfiles[output]
	return ok && t.Kind == "ffmpeg" && t.supportsMuxer(container)
}
func FindFormat(r Result, id string) (Format, bool) {
	for _, f := range r.Formats {
		if f.ID == id {
			return f, true
		}
	}
	return Format{}, false
}
func knownProcessable(f Format) bool {
	return f.Downloadable && f.SizeBytes > 0 && !f.SizeEstimated && f.SizeBytes <= MaxProcessingSourceBytes && demuxers["."+f.Extension] != ""
}
func videoCompatible(f Format, output string) bool {
	v := strings.ToLower(f.VideoCodec)
	switch output {
	case "mp4":
		return strings.HasPrefix(v, "avc1") || strings.HasPrefix(v, "avc3") || strings.HasPrefix(v, "h264") || strings.HasPrefix(v, "hev1") || strings.HasPrefix(v, "hvc1") || strings.HasPrefix(v, "hevc") || strings.HasPrefix(v, "av01")
	case "webm":
		return strings.HasPrefix(v, "vp8") || strings.HasPrefix(v, "vp9") || strings.HasPrefix(v, "vp09") || strings.HasPrefix(v, "av01") || strings.HasPrefix(v, "av1")
	case "mkv":
		return v != "" && v != "none"
	}
	return false
}
func audioCompatible(f Format, output string) bool {
	a := strings.ToLower(f.AudioCodec)
	switch output {
	case "mp4":
		return strings.HasPrefix(a, "mp4a") || strings.HasPrefix(a, "aac")
	case "webm":
		return strings.HasPrefix(a, "opus") || strings.HasPrefix(a, "vorbis")
	case "mkv":
		return a != "" && a != "none"
	}
	return false
}

// ProcessingPlan never adds URLs from the frontend. Both selected format IDs
// must refer to current, bounded, independently verified progressive plans.
func (r Result) ProcessingPlan(primary, audio, mode, output, template string) (Plan, *Plan, string, error) {
	f, ok := FindFormat(r, primary)
	if !ok || !knownProcessable(f) {
		return Plan{}, nil, "", errors.New("select an independently downloadable media format with verified size")
	}
	p, e := r.Plan(primary)
	if e != nil {
		return Plan{}, nil, "", e
	}
	if p.SizeBytes != f.SizeBytes {
		return Plan{}, nil, "", errors.New("source size is not verified")
	}
	var second *Plan
	switch mode {
	case "audio-only":
		if audio != "" || (f.Mode != "audio-only" && f.Mode != "video-audio") {
			return Plan{}, nil, "", errors.New("selected source does not contain audio")
		}
		if _, ok := audioProfiles[output]; !ok {
			return Plan{}, nil, "", errors.New("unsupported audio conversion")
		}
		f.Mode = "audio-only"
		f.Height = 0
		f.Width = 0
	case "video-only":
		if audio != "" || (f.Mode != "video-only" && f.Mode != "video-audio") || !videoCompatible(f, output) {
			return Plan{}, nil, "", errors.New("selected video stream/container is not compatible")
		}
	case "merge":
		a, ok := FindFormat(r, audio)
		if primary == audio || f.Mode != "video-only" || !ok || a.Mode != "audio-only" || !knownProcessable(a) || !videoCompatible(f, output) || !audioCompatible(a, output) {
			return Plan{}, nil, "", errors.New("choose independently downloadable compatible video-only and audio-only formats")
		}
		q, e := r.Plan(audio)
		if e != nil || q.SizeBytes != a.SizeBytes {
			return Plan{}, nil, "", errors.New("audio source size is not verified")
		}
		second = &q
	default:
		return Plan{}, nil, "", errors.New("unsupported media processing operation")
	}
	name, e := r.outputName(f, output, template)
	return p, second, name, e
}

// ProcessingFilename previews without enqueueing; it uses only the actual
// source format's metadata and explicitly chosen output profile.
func (r Result) ProcessingFilename(primary, audio, mode, output, template string) (string, error) {
	_, _, name, e := r.ProcessingPlan(primary, audio, mode, output, template)
	return name, e
}

type ProcessingChoice struct {
	Mode          string `json:"mode"`
	OutputFormat  string `json:"outputFormat"`
	AudioFormatID string `json:"audioFormatId,omitempty"`
	Description   string `json:"description"`
}

func (r Result) ProcessingChoices(primary string, tool TrustedProcessingTool) []ProcessingChoice {
	out := []ProcessingChoice{}
	for _, p := range OutputProfiles() {
		if !tool.SupportsAudio(p.ID) {
			continue
		}
		if _, _, _, e := r.ProcessingPlan(primary, "", "audio-only", p.ID, ""); e == nil {
			out = append(out, ProcessingChoice{Mode: "audio-only", OutputFormat: p.ID, Description: p.Description})
		}
	}
	for _, container := range []string{"mp4", "webm", "mkv"} {
		if !tool.SupportsVideo(container) {
			continue
		}
		if _, _, _, e := r.ProcessingPlan(primary, "", "video-only", container, ""); e == nil {
			out = append(out, ProcessingChoice{Mode: "video-only", OutputFormat: container, Description: "Copy video stream without audio"})
		}
		for _, a := range r.Formats {
			if _, _, _, e := r.ProcessingPlan(primary, a.ID, "merge", container, ""); e == nil {
				out = append(out, ProcessingChoice{Mode: "merge", OutputFormat: container, AudioFormatID: a.ID, Description: "Merge independently downloaded video and audio streams"})
			}
		}
	}
	return out
}
