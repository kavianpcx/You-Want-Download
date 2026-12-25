package media

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"io"
	"math"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"time"
)

// ProcessingRequest is an internal orchestration contract. The caller must pass
// completed job-owned input paths, not arbitrary paths from the renderer. The
// processor never makes a network request or downloads a manifest/segment.
type ProcessingRequest struct {
	CoverJPEG        []byte // validated app-owned artwork bytes; never renderer paths
	FFmpegPath       string
	FFprobePath      string
	InputPath        string
	AudioPath        string
	Destination      string
	Mode             string
	OutputFormat     string
	AudioBitrateKbps int
	Metadata         map[string]string
	Timeout          time.Duration
	MaxBytes         int64
	// BeforeCommit persists orchestration intent only after actual output has
	// passed stream/duration/hash verification, and before no-clobber publication.
	BeforeCommit func(ProcessingResult) error
	// Durable orchestration receipts bind the staged bytes to the verified source.
	ExpectedInputSHA256 string
	ExpectedAudioSHA256 string
}
type ProcessingProgress struct {
	State           string  `json:"state"`
	Bytes           int64   `json:"bytes,omitempty"`
	DurationSeconds float64 `json:"durationSeconds,omitempty"`
	Message         string  `json:"message,omitempty"`
}
type ProcessingResult struct {
	ArtworkEmbedded   bool    `json:"artworkEmbedded,omitempty"`
	MetadataRequested bool    `json:"metadataRequested,omitempty"`
	MetadataEmbedded  bool    `json:"metadataEmbedded,omitempty"`
	Path              string  `json:"path"`
	SizeBytes         int64   `json:"sizeBytes"`
	SHA256            string  `json:"sha256"`
	DurationSeconds   float64 `json:"durationSeconds"`
	VideoCodec        string  `json:"videoCodec,omitempty"`
	AudioCodec        string  `json:"audioCodec,omitempty"`
	State             string  `json:"state"`
}
type OutputProfile struct {
	ID          string `json:"id"`
	Encoder     string `json:"encoder"`
	Container   string `json:"container"`
	Lossless    bool   `json:"lossless"`
	Description string `json:"description"`
}

var audioProfiles = map[string]OutputProfile{
	"mp3":  {"mp3", "libmp3lame", "mp3", false, "MP3 (conversion; does not increase source quality)."},
	"m4a":  {"m4a", "aac", "ipod", false, "AAC audio in M4A container."},
	"aac":  {"aac", "aac", "adts", false, "Raw AAC audio; output quality can differ from source."},
	"opus": {"opus", "libopus", "opus", false, "Opus audio; conversion requires encoder support."},
	"flac": {"flac", "flac", "flac", true, "Lossless encoding of decoded source; cannot restore lost detail."},
	"wav":  {"wav", "pcm_s16le", "wav", true, "Uncompressed 16-bit PCM; cannot restore lost detail and may reduce higher-bit-depth precision."},
}

func OutputProfiles() []OutputProfile {
	result := []OutputProfile{}
	for _, id := range []string{"mp3", "m4a", "aac", "opus", "flac", "wav"} {
		result = append(result, audioProfiles[id])
	}
	return result
}

var videoProfiles = map[string]string{"mp4": "mp4", "mkv": "matroska", "webm": "webm"}
var demuxers = map[string]string{".mp4": "mov", ".m4a": "mov", ".mov": "mov", ".m4v": "mov", ".mkv": "matroska", ".webm": "matroska", ".wav": "wav", ".mp3": "mp3", ".aac": "aac", ".flac": "flac", ".ogg": "ogg", ".oga": "ogg", ".ogv": "ogg", ".opus": "ogg"}

type inspectedFile struct {
	path, demuxer string
	stat          os.FileInfo
}

func checkInput(path string) (inspectedFile, error) {
	if !filepath.IsAbs(path) {
		return inspectedFile{}, errors.New("media input must be an absolute completed local file")
	}
	dm := demuxers[strings.ToLower(filepath.Ext(path))]
	if dm == "" {
		return inspectedFile{}, errors.New("input container is not supported for local processing")
	}
	st, e := os.Lstat(path)
	if e != nil || !st.Mode().IsRegular() || st.Size() < 1 {
		return inspectedFile{}, errors.New("media input is missing, empty, or not a regular file")
	}
	return inspectedFile{path: filepath.Clean(path), demuxer: dm, stat: st}, nil
}

// Pin each input inside the private work directory. On the same filesystem a
// hard link avoids duplicating large downloads. Cross-volume or FAT paths use
// a bounded verified-handle copy with an extra disk-space check. A path swap or
// symlink substituted between Lstat and Link/Open is rejected before ffmpeg.
func stageInput(ctx context.Context, orig inspectedFile, dir, tag string) (inspectedFile, error) {
	target := filepath.Join(dir, tag+strings.ToLower(filepath.Ext(orig.path)))
	if e := os.Link(orig.path, target); e == nil {
		p, e := checkInput(target)
		if e != nil || !os.SameFile(orig.stat, p.stat) || !unchanged(orig) {
			return inspectedFile{}, errors.New("media input changed during staging")
		}
		return p, nil
	}
	free, e := diskAvailable(dir)
	if e != nil || free < uint64(orig.stat.Size())+(32<<20) {
		return inspectedFile{}, errors.New("not enough free space to safely stage a cross-volume input")
	}
	src, e := os.Open(orig.path)
	if e != nil {
		return inspectedFile{}, e
	}
	defer src.Close()
	st, e := src.Stat()
	if e != nil || !os.SameFile(st, orig.stat) || !unchanged(orig) {
		return inspectedFile{}, errors.New("media input changed during staging")
	}
	dst, e := os.OpenFile(target, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
	if e != nil {
		return inspectedFile{}, e
	}
	n, e := hashContext(ctx, dst, io.LimitReader(src, orig.stat.Size()+1))
	if e == nil {
		e = dst.Sync()
	}
	ce := dst.Close()
	if e == nil {
		e = ce
	}
	if e != nil || n != orig.stat.Size() || !unchanged(orig) {
		return inspectedFile{}, errors.New("media input staging failed")
	}
	return checkInput(target)
}
func unchanged(f inspectedFile) bool {
	st, e := os.Lstat(f.path)
	return e == nil && st.Mode().IsRegular() && os.SameFile(st, f.stat) && st.Size() == f.stat.Size() && st.ModTime() == f.stat.ModTime()
}
func inputArgs(f inspectedFile) []string {
	args := []string{"-protocol_whitelist", "file", "-f", f.demuxer}
	if f.demuxer == "mov" {
		args = append(args, "-enable_drefs", "0", "-use_absolute_path", "0")
	}
	return append(args, "-i", f.path)
}
func toolPath(path, kind string) error {
	if !filepath.IsAbs(path) {
		return errors.New("choose an absolute trusted local " + kind + " executable")
	}
	name := strings.ToLower(filepath.Base(path))
	if name != kind && name != kind+".exe" {
		return errors.New("selected component does not match " + kind)
	}
	st, e := os.Stat(path)
	if e != nil || !st.Mode().IsRegular() {
		return errors.New(kind + " executable unavailable")
	}
	return nil
}

type probeDoc struct {
	Streams []struct {
		CodecName   string `json:"codec_name"`
		CodecType   string `json:"codec_type"`
		Duration    string `json:"duration"`
		Width       int    `json:"width"`
		Height      int    `json:"height"`
		Disposition struct {
			AttachedPic int `json:"attached_pic"`
		} `json:"disposition"`
	} `json:"streams"`
	Format struct {
		Duration   string            `json:"duration"`
		FormatName string            `json:"format_name"`
		Tags       map[string]string `json:"tags"`
	} `json:"format"`
}

func (d probeDoc) counts() (video, audio int, vc, ac string) {
	for _, s := range d.Streams {
		if s.CodecType == "video" && s.Disposition.AttachedPic == 0 {
			video++
			if vc == "" {
				vc = s.CodecName
			}
		} else if s.CodecType == "audio" {
			audio++
			if ac == "" {
				ac = s.CodecName
			}
		}
	}
	return
}
func (d probeDoc) selectedDuration(kind string) float64 {
	for _, stream := range d.Streams {
		if stream.CodecType == kind && stream.Disposition.AttachedPic == 0 {
			if v, e := strconv.ParseFloat(stream.Duration, 64); e == nil && v > 0 && !math.IsNaN(v) && !math.IsInf(v, 0) {
				return v
			}
			break
		}
	}
	return d.duration()
}
func (d probeDoc) duration() float64 {
	v, e := strconv.ParseFloat(d.Format.Duration, 64)
	if e != nil || v < 0 || math.IsNaN(v) || math.IsInf(v, 0) {
		return 0
	}
	return v
}
func probeLocal(parent context.Context, tool, dir string, f inspectedFile) (probeDoc, error) {
	ctx, cancel := context.WithTimeout(parent, 30*time.Second)
	defer cancel()
	args := []string{"-v", "error", "-show_entries", "stream=codec_name,codec_type,duration,width,height:stream_disposition=attached_pic:format=duration,format_name:format_tags=title,artist,album,track,date", "-of", "json", "-max_alloc", "67108864", "-probesize", "8388608", "-analyzeduration", "10000000"}
	args = append(args, inputArgs(f)...)
	cmd := exec.CommandContext(ctx, tool, args...)
	configureCommand(cmd)
	cmd.Dir = dir
	cmd.Env = extractorEnvironment(dir)
	var d probeDoc
	out := outputBuffer{limit: 256 << 10}
	diag := outputBuffer{limit: 64 << 10}
	cmd.Stdout = &out
	cmd.Stderr = &diag
	if e := runConfigured(cmd); e != nil {
		if ctx.Err() != nil {
			return d, ctx.Err()
		}
		return d, errors.New("ffprobe could not inspect the selected local media")
	}
	if json.Unmarshal(out.Bytes(), &d) != nil || len(d.Streams) > 64 {
		return d, errors.New("invalid media inspection output")
	}
	return d, nil
}
func processState(callback func(ProcessingProgress), state string, n int64, duration float64, message string) {
	if callback != nil {
		callback(ProcessingProgress{State: state, Bytes: n, DurationSeconds: duration, Message: message})
	}
}

func ProcessLocal(parent context.Context, req ProcessingRequest, progress func(ProcessingProgress)) (ProcessingResult, error) {
	empty := ProcessingResult{State: "failed"}
	if e := parent.Err(); e != nil {
		empty.State = "cancelled"
		return empty, e
	}
	if e := toolPath(req.FFmpegPath, "ffmpeg"); e != nil {
		return empty, e
	}
	if e := toolPath(req.FFprobePath, "ffprobe"); e != nil {
		return empty, e
	}
	input, e := checkInput(req.InputPath)
	if e != nil {
		return empty, e
	}
	var audio inspectedFile
	if req.Mode == "merge" {
		audio, e = checkInput(req.AudioPath)
		if e != nil {
			return empty, e
		}
		if os.SameFile(audio.stat, input.stat) {
			return empty, errors.New("merge inputs must be distinct files")
		}
	} else if req.AudioPath != "" {
		return empty, errors.New("unexpected additional media input")
	}
	coverWidth, coverHeight := 0, 0
	if len(req.CoverJPEG) > 0 {
		if !SupportsArtwork(req.Mode, req.OutputFormat) {
			return empty, errors.New("embedded artwork is supported only for MP3 or M4A audio output")
		}
		coverWidth, coverHeight, e = ValidateArtworkJPEG(req.CoverJPEG)
		if e != nil {
			return empty, e
		}
	}
	var profile OutputProfile
	var mux string
	if req.AudioBitrateKbps < 0 || req.AudioBitrateKbps > 0 && (req.AudioBitrateKbps < 32 || req.AudioBitrateKbps > 320 || req.Mode != "audio-only") {
		return empty, errors.New("invalid output audio bitrate")
	}
	switch req.Mode {
	case "audio-only":
		p, ok := audioProfiles[req.OutputFormat]
		if !ok {
			return empty, errors.New("unsupported audio conversion output")
		}
		profile = p
		mux = p.Container
	case "merge", "video-only":
		mux = videoProfiles[req.OutputFormat]
		if mux == "" {
			return empty, errors.New("unsupported video output container")
		}
	default:
		return empty, errors.New("unsupported processing mode")
	}
	if !filepath.IsAbs(req.Destination) || strings.ToLower(filepath.Ext(req.Destination)) != "."+req.OutputFormat {
		return empty, errors.New("destination must be an absolute path using the selected output extension")
	}
	dest := filepath.Clean(req.Destination)
	if _, e = os.Lstat(dest); !os.IsNotExist(e) {
		return empty, errors.New("destination already exists or is inaccessible; no file will be replaced")
	}
	dir := filepath.Dir(dest)
	canonical, e := filepath.EvalSymlinks(dir)
	if e != nil || !sameCleanPath(canonical, dir) {
		return empty, errors.New("destination directory is unavailable or traverses a symbolic link")
	}
	st, e := os.Stat(dir)
	if e != nil || !st.IsDir() {
		return empty, errors.New("destination directory unavailable")
	}
	if req.Timeout <= 0 || req.Timeout > 2*time.Hour {
		req.Timeout = 2 * time.Hour
	}
	if req.MaxBytes <= 0 || req.MaxBytes > 16<<30 {
		req.MaxBytes = 16 << 30
	}
	ctx, cancel := context.WithTimeout(parent, req.Timeout)
	defer cancel()
	work, e := os.MkdirTemp(dir, ".ywd-media-")
	if e != nil {
		return empty, e
	}
	defer os.RemoveAll(work)
	processState(progress, "verifying-input", 0, 0, "Inspecting actual local media streams")
	pinnedInput, e := stageInput(ctx, input, work, "input")
	if e != nil {
		return empty, e
	}
	var pinnedAudio inspectedFile
	if req.Mode == "merge" {
		pinnedAudio, e = stageInput(ctx, audio, work, "audio")
		if e != nil {
			return empty, e
		}
	}
	verifyStaged := func() error {
		for _, source := range []struct {
			file   inspectedFile
			digest string
		}{{pinnedInput, req.ExpectedInputSHA256}, {pinnedAudio, req.ExpectedAudioSHA256}} {
			if source.digest == "" {
				continue
			}
			if source.file.stat == nil {
				return errors.New("source receipt does not match the requested stream")
			}
			hash, err := HashJobFile(ctx, source.file.path, source.file.stat.Size())
			if err != nil || hash != source.digest {
				return errors.New("staged media source does not match verified source receipt")
			}
		}
		return nil
	}
	if e := verifyStaged(); e != nil {
		return empty, e
	}
	inDoc, e := probeLocal(ctx, req.FFprobePath, work, pinnedInput)
	if e != nil {
		return empty, e
	}
	v, a, _, _ := inDoc.counts()
	duration := inDoc.selectedDuration("video")
	if req.Mode == "audio-only" {
		duration = inDoc.selectedDuration("audio")
	}
	var secondDoc probeDoc
	if req.Mode == "audio-only" && a < 1 {
		return empty, errors.New("input has no audio stream")
	}
	if req.Mode != "audio-only" && v < 1 {
		return empty, errors.New("input has no video stream")
	}
	if req.Mode == "merge" {
		secondDoc, e = probeLocal(ctx, req.FFprobePath, work, pinnedAudio)
		if e != nil {
			return empty, e
		}
		_, a2, _, _ := secondDoc.counts()
		if a2 < 1 {
			return empty, errors.New("second input has no audio stream")
		}
		if d := secondDoc.selectedDuration("audio"); d > duration {
			duration = d
		}
	}
	// Bound output by explicit byte limit and available storage with a 32 MiB
	// reserve. For lossy output estimate conservatively from longest duration;
	// unknown duration uses at least the input bytes as the working estimate.
	need := input.stat.Size()
	if req.Mode == "merge" {
		need += audio.stat.Size()
	}
	if req.Mode == "audio-only" && duration > 0 {
		rate := float64(320000 / 8)
		if profile.Lossless {
			rate = 192000 * 8 * 4
		}
		estimated := int64(duration * rate)
		if estimated > need {
			need = estimated
		}
	}
	if need < 1 || need > req.MaxBytes {
		return empty, errors.New("estimated output exceeds media processing limit")
	}
	free, e := diskAvailable(dir)
	if e != nil || free < uint64(need)+(32<<20) {
		return empty, errors.New("not enough verified free space for media output")
	}
	limit := min(req.MaxBytes, int64(min(free-(32<<20), uint64(math.MaxInt64))))
	if !unchanged(input) || !unchanged(pinnedInput) || req.Mode == "merge" && (!unchanged(audio) || !unchanged(pinnedAudio)) {
		return empty, errors.New("media input changed during inspection")
	}
	args := []string{"-nostdin", "-hide_banner", "-loglevel", "error", "-n", "-max_alloc", "67108864", "-threads", "2", "-filter_threads", "2", "-probesize", "8388608", "-analyzeduration", "10000000"}
	args = append(args, inputArgs(pinnedInput)...)
	if req.Mode == "merge" {
		args = append(args, inputArgs(pinnedAudio)...)
	}
	if len(req.CoverJPEG) > 0 {
		cover := filepath.Join(work, "cover.jpg")
		f, err := os.OpenFile(cover, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
		if err != nil {
			return empty, err
		}
		_, err = f.Write(req.CoverJPEG)
		if closeErr := f.Close(); err == nil {
			err = closeErr
		}
		if err != nil {
			return empty, err
		}
		args = append(args, "-protocol_whitelist", "file", "-f", "mjpeg", "-i", cover)
	}
	switch req.Mode {
	case "audio-only":
		args = append(args, "-map", "0:a:0", "-c:a", profile.Encoder)
		if len(req.CoverJPEG) > 0 {
			args = append(args, "-map", "1:v:0", "-c:v", "copy", "-disposition:v:0", "attached_pic")
		} else {
			args = append(args, "-vn")
		}
		if req.AudioBitrateKbps > 0 && !profile.Lossless {
			if req.AudioBitrateKbps < 32 || req.AudioBitrateKbps > 320 {
				return empty, errors.New("unsupported audio output bitrate")
			}
			args = append(args, "-b:a", strconv.Itoa(req.AudioBitrateKbps)+"k")
		}
	case "video-only":
		args = append(args, "-map", "0:V:0", "-an", "-c:v", "copy")
	case "merge":
		args = append(args, "-map", "0:V:0", "-map", "1:a:0", "-c", "copy")
	}
	args = append(args, "-map_metadata", "-1", "-map_metadata:s", "-1", "-map_chapters", "-1", "-sn", "-dn")
	for _, key := range []string{"title", "artist", "album", "track", "date"} {
		if s := display(req.Metadata[key], 256); s != "" {
			args = append(args, "-metadata", key+"="+s)
		}
	}
	stage := filepath.Join(work, "output."+req.OutputFormat)
	args = append(args, "-fs", strconv.FormatInt(limit, 10), "-f", mux, stage)
	phase := "converting"
	if req.Mode == "merge" {
		phase = "merging"
	}
	processState(progress, phase, 0, duration, "Processing completed media locally")
	cmd := exec.CommandContext(ctx, req.FFmpegPath, args...)
	configureCommand(cmd)
	cmd.Dir = work
	cmd.Env = extractorEnvironment(work)
	out := outputBuffer{limit: 64 << 10}
	diag := outputBuffer{limit: 64 << 10}
	cmd.Stdout = &out
	cmd.Stderr = &diag
	cleanup, e := startConfigured(cmd)
	if e != nil {
		return empty, e
	}
	defer cleanup()
	done := make(chan error, 1)
	go func() { done <- cmd.Wait() }()
	ticker := time.NewTicker(250 * time.Millisecond)
	defer ticker.Stop()
wait:
	for {
		select {
		case e = <-done:
			break wait
		case <-ticker.C:
			if info, se := os.Stat(stage); se == nil {
				processState(progress, phase, info.Size(), duration, "")
			}
		case <-ctx.Done():
			e = <-done
			empty.State = "cancelled"
			return empty, ctx.Err()
		}
	}
	if ctx.Err() != nil {
		empty.State = "cancelled"
		return empty, ctx.Err()
	}
	if e != nil {
		return empty, processingFailure(diag.String())
	}
	if !unchanged(input) || !unchanged(pinnedInput) || req.Mode == "merge" && (!unchanged(audio) || !unchanged(pinnedAudio)) {
		return empty, errors.New("media input changed during processing")
	}
	if e := verifyStaged(); e != nil {
		return empty, e
	}
	processed, e := checkInput(stage)
	if e != nil || processed.stat.Size() >= limit {
		return empty, errors.New("media output missing or reached processing size limit")
	}
	processState(progress, "verifying", processed.stat.Size(), duration, "Checking output streams and checksum")
	doc, e := probeLocal(ctx, req.FFprobePath, work, processed)
	if e != nil {
		return empty, e
	}
	ov, oa, vc, ac := doc.counts()
	if req.Mode == "audio-only" && (ov != 0 || oa != 1) || req.Mode == "video-only" && (ov != 1 || oa != 0) || req.Mode == "merge" && (ov != 1 || oa != 1) {
		return empty, errors.New("processed output stream layout did not match request")
	}
	artworkCount := 0
	for _, stream := range doc.Streams {
		if stream.Disposition.AttachedPic != 0 {
			artworkCount++
			if stream.CodecName != "mjpeg" || stream.Width != coverWidth || stream.Height != coverHeight {
				return empty, errors.New("embedded artwork dimensions or codec did not match request")
			}
		}
	}
	if len(req.CoverJPEG) > 0 && artworkCount != 1 || len(req.CoverJPEG) == 0 && artworkCount != 0 {
		return empty, errors.New("embedded artwork did not match request")
	}
	metadataRequested, metadataEmbedded := verifiedOutputMetadata(doc.Format.Tags, req.Metadata)
	gotDuration := doc.duration()
	if duration > 0 && (gotDuration <= 0 || math.Abs(gotDuration-duration) > max(1.0, duration*.08)) {
		return empty, errors.New("processed output duration did not match source")
	}
	f, e := os.OpenFile(stage, os.O_RDWR, 0)
	if e != nil {
		return empty, e
	}
	h := sha256.New()
	n, e := hashContext(ctx, h, f)
	if e == nil {
		e = f.Sync()
	}
	ce := f.Close()
	if e == nil {
		e = ce
	}
	if e != nil || n != processed.stat.Size() || !unchanged(processed) {
		return empty, errors.New("processed output verification failed")
	}
	if e = ctx.Err(); e != nil {
		empty.State = "cancelled"
		return empty, e
	}
	receipt := ProcessingResult{Path: dest, SizeBytes: n, SHA256: hex.EncodeToString(h.Sum(nil)), DurationSeconds: gotDuration, VideoCodec: vc, AudioCodec: ac, ArtworkEmbedded: artworkCount == 1, MetadataRequested: metadataRequested, MetadataEmbedded: metadataEmbedded, State: "committing"}
	if req.BeforeCommit != nil {
		if e = req.BeforeCommit(receipt); e != nil {
			return empty, e
		}
	}
	if e = ctx.Err(); e != nil {
		empty.State = "cancelled"
		return empty, e
	}
	processState(progress, "moving", n, gotDuration, "Publishing verified local output")
	if e = commitOutput(stage, dest); e != nil {
		return empty, errors.New("could not move output without replacing an existing file")
	}
	processState(progress, "completed", n, gotDuration, "Local output verified")
	receipt.State = "completed"
	return receipt, nil
}
func hashContext(ctx context.Context, w io.Writer, r io.Reader) (int64, error) {
	var n int64
	buf := make([]byte, 128<<10)
	for {
		if e := ctx.Err(); e != nil {
			return n, e
		}
		k, e := r.Read(buf)
		if k > 0 {
			m, we := w.Write(buf[:k])
			n += int64(m)
			if we != nil {
				return n, we
			}
			if m != k {
				return n, io.ErrShortWrite
			}
		}
		if e == io.EOF {
			return n, nil
		}
		if e != nil {
			return n, e
		}
	}
}

// Return actionable media tool failures without leaking private local paths or
// unbounded raw diagnostics. A failed stage never publishes a final output.
func processingFailure(raw string) error {
	v := strings.ToLower(raw)
	msg := "Local media processing failed"
	switch {
	case strings.Contains(v, "unknown encoder") || strings.Contains(v, "encoder not found"):
		msg = "Selected FFmpeg build lacks the required encoder"
	case strings.Contains(v, "not supported in container") || strings.Contains(v, "could not find tag") || strings.Contains(v, "codec not currently supported"):
		msg = "Selected streams cannot be copied into this output container"
	case strings.Contains(v, "invalid data") || strings.Contains(v, "moov atom not found"):
		msg = "Source media could not be decoded or has incomplete container data"
	case strings.Contains(v, "no space left"):
		msg = "Storage ran out of free space during media processing"
	case strings.Contains(v, "permission denied"):
		msg = "Permission denied while accessing local media"
	}
	return errors.New(msg + "; original input files were retained")
}
