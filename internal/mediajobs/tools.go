package mediajobs

import (
	"encoding/json"
	"errors"
	"github.com/kavianpcx/You-Want-Download/internal/media"
	"io"
	"os"
	"path/filepath"
)

type ToolSelection struct {
	Version int                         `json:"version"`
	FFmpeg  media.TrustedProcessingTool `json:"ffmpeg"`
	FFprobe media.TrustedProcessingTool `json:"ffprobe"`
}

func validSelected(t media.TrustedProcessingTool, kind string) bool {
	if t.Path == "" {
		return t.SHA256 == "" && t.Kind == ""
	}
	return t.Kind == kind && filepath.IsAbs(t.Path) && hexID(t.SHA256, 32) && len(t.Version) <= 120 && len(t.Encoders) <= 256 && len(t.Muxers) <= 512
}
func LoadToolSelection(root string) (ToolSelection, error) {
	empty := ToolSelection{Version: 1}
	path := filepath.Join(root, "tools.json")
	st, e := os.Lstat(path)
	if os.IsNotExist(e) {
		return empty, nil
	}
	if e != nil {
		return empty, e
	}
	if !st.Mode().IsRegular() || st.Size() > 64<<10 {
		return empty, errors.New("media tool selection is not a valid data file")
	}
	f, e := os.Open(path)
	if e != nil {
		return empty, e
	}
	defer f.Close()
	opened, e := f.Stat()
	if e != nil || !os.SameFile(st, opened) {
		return empty, errors.New("media tool selection changed during open")
	}
	b, e := io.ReadAll(io.LimitReader(f, (64<<10)+1))
	var data ToolSelection
	if e != nil || len(b) > 64<<10 || json.Unmarshal(b, &data) != nil || data.Version != 1 || !validSelected(data.FFmpeg, "ffmpeg") || !validSelected(data.FFprobe, "ffprobe") {
		return empty, errors.New("media tool selection could not be read; original data retained")
	}
	return data, nil
}
func SaveToolSelection(root string, t media.TrustedProcessingTool) (ToolSelection, error) {
	if !validSelected(t, t.Kind) || t.Path == "" || (t.Kind != "ffmpeg" && t.Kind != "ffprobe") {
		return ToolSelection{}, errors.New("invalid trusted tool selection")
	}
	if e := media.SafeJobDirectory(root, true); e != nil {
		return ToolSelection{}, e
	}
	lock := filepath.Join(root, ".media-tools.lock")
	if st, e := os.Lstat(lock); e == nil && !st.Mode().IsRegular() {
		return ToolSelection{}, errors.New("media tool lock not a regular file")
	}
	f, e := os.OpenFile(lock, os.O_CREATE|os.O_RDWR, 0600)
	if e != nil {
		return ToolSelection{}, e
	}
	defer f.Close()
	st, e := os.Lstat(lock)
	opened, e2 := f.Stat()
	if e != nil || e2 != nil || !st.Mode().IsRegular() || !os.SameFile(st, opened) {
		return ToolSelection{}, errors.New("media tool lock changed during open")
	}
	if e = lockStore(f); e != nil {
		return ToolSelection{}, e
	}
	data, e := LoadToolSelection(root)
	if e != nil {
		return ToolSelection{}, e
	}
	if t.Kind == "ffmpeg" {
		data.FFmpeg = t
	} else {
		data.FFprobe = t
	}
	path := filepath.Join(root, "tools.json")
	tmp, e := os.CreateTemp(root, ".media-tools-")
	if e != nil {
		return ToolSelection{}, e
	}
	name := tmp.Name()
	defer os.Remove(name)
	e = json.NewEncoder(tmp).Encode(data)
	if e == nil {
		e = tmp.Sync()
	}
	ce := tmp.Close()
	if e == nil {
		e = ce
	}
	if e != nil {
		return ToolSelection{}, e
	}
	if e = replaceState(name, path); e != nil {
		return ToolSelection{}, e
	}
	return data, nil
}
