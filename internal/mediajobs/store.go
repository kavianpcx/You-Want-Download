// Package mediajobs orchestrates media processing above the existing protected
// transfer engine. It does not own HTTP transfers, ranges, routing or retries.
package mediajobs

import (
	"encoding/hex"
	"encoding/json"
	"errors"
	"github.com/kavianpcx/You-Want-Download/internal/media"
	"io"
	"os"
	"path/filepath"
	"strings"
	"time"
)

const maxRecords = 128
const maxStoreBytes = 2 << 20

type Child struct {
	ID              string `json:"id,omitempty"`
	Identity        string `json:"identity"`
	FormatID        string `json:"formatId"`
	Name            string `json:"name"`
	Role            string `json:"role"`
	ExpectedBytes   int64  `json:"expectedBytes"`
	SHA256          string `json:"sha256,omitempty"`
	DownloadedBytes int64  `json:"downloadedBytes,omitempty"`
	State           string `json:"state,omitempty"`
}
type Job struct {
	ArtworkSHA256    string                      `json:"artworkSha256,omitempty"`
	ArtworkBytes     int64                       `json:"artworkBytes,omitempty"`
	ID               string                      `json:"id"`
	Identity         string                      `json:"identity"`
	Title            string                      `json:"title"`
	Source           string                      `json:"source"`
	MediaID          string                      `json:"mediaId,omitempty"`
	Mode             string                      `json:"mode"`
	OutputFormat     string                      `json:"outputFormat"`
	Destination      string                      `json:"destination"`
	SourceDirectory  string                      `json:"sourceDirectory"`
	State            string                      `json:"state"`
	Error            string                      `json:"error,omitempty"`
	CreatedAt        string                      `json:"createdAt"`
	UpdatedAt        string                      `json:"updatedAt"`
	Children         []Child                     `json:"children"`
	FFmpeg           media.TrustedProcessingTool `json:"ffmpeg"`
	FFprobe          media.TrustedProcessingTool `json:"ffprobe"`
	AudioBitrateKbps int                         `json:"audioBitrateKbps,omitempty"`
	Metadata         map[string]string           `json:"metadata,omitempty"`
	Receipt          *media.ProcessingResult     `json:"receipt,omitempty"`
	Progress         *media.ProcessingProgress   `json:"progress,omitempty"`
	CanRetry         bool                        `json:"canRetry,omitempty"`
	CanCancel        bool                        `json:"canCancel,omitempty"`
	DownloadedBytes  int64                       `json:"downloadedBytes,omitempty"`
	TotalBytes       int64                       `json:"totalBytes,omitempty"`
	OutputBytes      int64                       `json:"outputBytes,omitempty"`
}
type diskState struct {
	Version int   `json:"version"`
	Jobs    []Job `json:"jobs"`
}

func hexID(s string, n int) bool {
	b, e := hex.DecodeString(s)
	return e == nil && len(b) == n && s == strings.ToLower(s)
}
func safeChildName(s string) bool {
	if len(s) < 3 || len(s) > 80 || filepath.Base(s) != s || strings.ContainsAny(s, `/\\`) {
		return false
	}
	ext := strings.TrimPrefix(filepath.Ext(s), ".")
	if ext == "" || len(ext) > 8 {
		return false
	}
	for _, r := range ext {
		if !((r >= 'a' && r <= 'z') || (r >= '0' && r <= '9')) {
			return false
		}
	}
	return true
}
func samePath(a, b string) bool {
	return filepath.Clean(a) == filepath.Clean(b) || strings.EqualFold(filepath.Clean(a), filepath.Clean(b)) && isWindows()
}
func validateJob(root string, j Job) error {
	if !hexID(j.ID, 16) || !hexID(j.Identity, 32) || len(j.Title) > 2048 || len(j.Source) > 160 || len(j.MediaID) > 512 || len(j.Error) > 2048 || !filepath.IsAbs(j.Destination) || !samePath(j.SourceDirectory, filepath.Join(root, "work", j.ID)) || strings.ToLower(filepath.Ext(j.Destination)) != "."+j.OutputFormat {
		return errors.New("invalid media job identity or destination")
	}
	switch j.State {
	case "preparing", "waiting", "downloading", "paused", "processing", "committing", "completed", "failed", "cancelled", "cancelling", "interrupted":
	default:
		return errors.New("invalid media job state")
	}
	switch j.Mode {
	case "audio-only":
		switch j.OutputFormat {
		case "mp3", "m4a", "aac", "opus", "flac", "wav":
		default:
			return errors.New("invalid audio output")
		}
	case "video-only", "merge":
		switch j.OutputFormat {
		case "mp4", "webm", "mkv":
		default:
			return errors.New("invalid video output")
		}
	default:
		return errors.New("invalid media processing mode")
	}
	if j.ArtworkSHA256 != "" || j.ArtworkBytes != 0 {
		if !hexID(j.ArtworkSHA256, 32) || j.ArtworkBytes < 1 || j.ArtworkBytes > media.MaxArtworkBytes || !media.SupportsArtwork(j.Mode, j.OutputFormat) {
			return errors.New("invalid media artwork receipt")
		}
	}
	want := 1
	if j.Mode == "merge" {
		want = 2
	}
	if len(j.Children) != want {
		return errors.New("invalid media child count")
	}
	seen := map[string]bool{}
	var total int64
	for i, c := range j.Children {
		if !hexID(c.Identity, 32) || len(c.ID) > 128 || len(c.FormatID) > 128 || !safeChildName(c.Name) || seen[c.Name] || c.ExpectedBytes < 1 || c.ExpectedBytes > media.MaxProcessingSourceBytes || c.SHA256 != "" && !hexID(c.SHA256, 32) {
			return errors.New("invalid media source child")
		}
		role := "source"
		if j.Mode == "merge" {
			role = "video"
			if i == 1 {
				role = "audio"
			}
		}
		if c.Role != role || !strings.HasPrefix(c.Name, role+".") {
			return errors.New("invalid media source role")
		}
		seen[c.Name] = true
		total += c.ExpectedBytes
	}
	if total > media.MaxProcessingSourceBytes || j.FFmpeg.Kind != "ffmpeg" || j.FFprobe.Kind != "ffprobe" || !filepath.IsAbs(j.FFmpeg.Path) || !filepath.IsAbs(j.FFprobe.Path) || !hexID(j.FFmpeg.SHA256, 32) || !hexID(j.FFprobe.SHA256, 32) {
		return errors.New("invalid media tool or source bounds")
	}
	if j.Receipt != nil {
		r := j.Receipt
		if !samePath(r.Path, j.Destination) || r.SizeBytes < 1 || r.SizeBytes > 16<<30 || !hexID(r.SHA256, 32) || (j.ArtworkSHA256 != "") != r.ArtworkEmbedded {
			return errors.New("invalid media commit receipt")
		}
	}
	if (j.State == "committing" || j.State == "completed") && j.Receipt == nil {
		return errors.New("media commit state has no verified receipt")
	}
	return nil
}
func load(root, path string) ([]Job, error) {
	st, e := os.Lstat(path)
	if os.IsNotExist(e) {
		return []Job{}, nil
	}
	if e != nil {
		return nil, e
	}
	if !st.Mode().IsRegular() || st.Size() > maxStoreBytes {
		return nil, errors.New("media job state is not a valid data file")
	}
	f, e := os.Open(path)
	if e != nil {
		return nil, e
	}
	defer f.Close()
	opened, e := f.Stat()
	if e != nil || !os.SameFile(st, opened) {
		return nil, errors.New("media job state changed while opening")
	}
	data, e := io.ReadAll(io.LimitReader(f, maxStoreBytes+1))
	if e != nil || len(data) > maxStoreBytes {
		return nil, errors.New("media job store exceeded limit")
	}
	var d diskState
	if e = json.Unmarshal(data, &d); e != nil || d.Version != 1 || len(d.Jobs) > maxRecords {
		return nil, errors.New("media job state could not be read; original state retained")
	}
	seen := map[string]bool{}
	for _, j := range d.Jobs {
		if e = validateJob(root, j); e != nil || seen[j.ID] {
			return nil, errors.New("invalid persisted media job; original state retained")
		}
		seen[j.ID] = true
	}
	return d.Jobs, nil
}
func persist(root, path string, jobs []Job) error {
	if len(jobs) > maxRecords {
		return errors.New("media job limit reached")
	}
	for _, j := range jobs {
		if e := validateJob(root, j); e != nil {
			return e
		}
	}
	b, e := json.Marshal(diskState{Version: 1, Jobs: jobs})
	if e != nil || len(b) > maxStoreBytes {
		return errors.New("media job data exceeded limit")
	}
	if st, e := os.Lstat(path); e == nil && !st.Mode().IsRegular() {
		return errors.New("media job state is not a regular file")
	}
	f, e := os.CreateTemp(root, ".media-jobs-")
	if e != nil {
		return e
	}
	name := f.Name()
	defer os.Remove(name)
	_, e = f.Write(b)
	if e == nil {
		e = f.Sync()
	}
	ce := f.Close()
	if e == nil {
		e = ce
	}
	if e != nil {
		return e
	}
	return replaceState(name, path)
}
func acquire(root string) (func(), error) {
	if e := media.SafeJobDirectory(root, true); e != nil {
		return nil, e
	}
	path := filepath.Join(root, ".media-jobs.lock")
	if st, e := os.Lstat(path); e == nil && !st.Mode().IsRegular() {
		return nil, errors.New("media job lock is not a regular file")
	}
	f, e := os.OpenFile(path, os.O_CREATE|os.O_RDWR, 0600)
	if e != nil {
		return nil, e
	}
	st, e := os.Lstat(path)
	opened, e2 := f.Stat()
	if e != nil || e2 != nil || !st.Mode().IsRegular() || !os.SameFile(st, opened) {
		f.Close()
		return nil, errors.New("media job lock changed during open")
	}
	if e = lockStore(f); e != nil {
		f.Close()
		return nil, e
	}
	return func() { f.Close() }, nil
}
func nowString() string { return time.Now().UTC().Format(time.RFC3339) }
