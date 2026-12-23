package media

import (
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"errors"
	"io"
	"os"
	"path/filepath"
	"strings"
	"sync"
)

type Preset struct {
	ID             string `json:"id"`
	Name           string `json:"name"`
	Mode           string `json:"mode"`
	Preference     string `json:"preference"`
	OutputFormat   string `json:"outputFormat"`
	MaxHeight      int    `json:"maxHeight,omitempty"`
	NamingTemplate string `json:"namingTemplate"`
	Directory      string `json:"directory,omitempty"`
}
type PresetSnapshot struct {
	Presets   []Preset `json:"presets"`
	DefaultID string   `json:"defaultId,omitempty"`
}
type presetFile struct {
	Version int `json:"version"`
	PresetSnapshot
}
type PresetStore struct {
	mu       sync.Mutex
	path     string
	snapshot PresetSnapshot
}

func OpenPresets(path string) (*PresetStore, error) {
	if !filepath.IsAbs(path) {
		return nil, errors.New("preset storage must be an absolute app-owned file")
	}
	s := &PresetStore{path: filepath.Clean(path), snapshot: PresetSnapshot{Presets: []Preset{}}}
	st, e := os.Lstat(path)
	if os.IsNotExist(e) {
		return s, nil
	}
	if e != nil {
		return nil, e
	}
	if !st.Mode().IsRegular() || st.Size() > 256<<10 {
		return nil, errors.New("preset storage is not a valid data file")
	}
	f, e := os.Open(path)
	if e != nil {
		return nil, e
	}
	defer f.Close()
	var disk presetFile
	d := json.NewDecoder(io.LimitReader(f, (256<<10)+1))
	d.DisallowUnknownFields()
	if e = d.Decode(&disk); e != nil || disk.Version != 1 || len(disk.Presets) > 100 {
		return nil, errors.New("preset storage could not be read; original data is retained")
	}
	if d.Decode(new(any)) != io.EOF {
		return nil, errors.New("invalid trailing preset data")
	}
	seen := map[string]bool{}
	names := map[string]bool{}
	for _, p := range disk.Presets {
		if validatePreset(p) != nil || p.ID == "" || seen[p.ID] || names[strings.ToLower(p.Name)] {
			return nil, errors.New("invalid stored media preset")
		}
		seen[p.ID] = true
		names[strings.ToLower(p.Name)] = true
	}
	if disk.DefaultID != "" && !seen[disk.DefaultID] {
		return nil, errors.New("invalid stored default media preset")
	}
	s.snapshot = disk.PresetSnapshot
	if s.snapshot.Presets == nil {
		s.snapshot.Presets = []Preset{}
	}
	return s, nil
}
func copySnapshot(s PresetSnapshot) PresetSnapshot {
	s.Presets = append([]Preset{}, s.Presets...)
	return s
}
func (s *PresetStore) List() PresetSnapshot {
	s.mu.Lock()
	defer s.mu.Unlock()
	return copySnapshot(s.snapshot)
}
func validatePreset(p Preset) error {
	if len([]rune(strings.TrimSpace(p.Name))) == 0 || len([]rune(p.Name)) > 80 {
		return errors.New("preset name must contain 1–80 characters")
	}
	switch p.Mode {
	case "video-audio", "audio-only", "video-only":
	default:
		return errors.New("unsupported media mode")
	}
	switch p.Preference {
	case "recommended", "best-quality", "compatible", "original":
	default:
		return errors.New("unsupported quality preference")
	}
	if p.MaxHeight < 0 || p.MaxHeight > 10000 || p.Mode == "audio-only" && p.MaxHeight != 0 {
		return errors.New("video resolution preference is invalid")
	}
	if p.OutputFormat != "original" {
		if p.Mode == "audio-only" {
			if _, ok := audioProfiles[p.OutputFormat]; !ok {
				return errors.New("unsupported audio output preference")
			}
		} else if _, ok := videoProfiles[p.OutputFormat]; !ok {
			return errors.New("unsupported video container preference")
		}
	}

	f := Format{ID: "fixture", Mode: p.Mode, Extension: "mp4"}
	r := Result{Title: "Title", Creator: "Creator", Formats: []Format{f}}
	if _, e := r.OutputName(f.ID, p.NamingTemplate); e != nil {
		return e
	}
	if p.Directory != "" && !filepath.IsAbs(p.Directory) {
		return errors.New("preset destination must be an absolute folder")
	}
	if p.ID != "" {
		b, e := hex.DecodeString(p.ID)
		if e != nil || len(b) != 16 {
			return errors.New("invalid preset identity")
		}
	}
	return nil
}
func (s *PresetStore) Save(p Preset) (Preset, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	release, e := s.mutationStart()
	if e != nil {
		return Preset{}, e
	}
	defer release()
	p.Name = strings.TrimSpace(p.Name)
	if p.OutputFormat == "" {
		p.OutputFormat = "original"
	}
	if p.NamingTemplate == "" {
		p.NamingTemplate = DefaultNamingTemplate
	}
	if p.Directory != "" {
		p.Directory = filepath.Clean(p.Directory)
	}
	if e := validatePreset(p); e != nil {
		return Preset{}, e
	}
	next := copySnapshot(s.snapshot)
	index := -1
	for i, old := range next.Presets {
		if p.ID == old.ID {
			index = i
			continue
		}
		if strings.EqualFold(old.Name, p.Name) {
			return Preset{}, errors.New("another preset has this name")
		}
	}
	if p.ID == "" {
		if len(next.Presets) >= 100 {
			return Preset{}, errors.New("media preset limit reached")
		}
		var random [16]byte
		if _, e := rand.Read(random[:]); e != nil {
			return Preset{}, e
		}
		p.ID = hex.EncodeToString(random[:])
		next.Presets = append(next.Presets, p)
	} else if index < 0 {
		return Preset{}, errors.New("media preset not found")
	} else {
		next.Presets[index] = p
	}
	if e := s.commit(next); e != nil {
		return Preset{}, e
	}
	return p, nil
}
func (s *PresetStore) Remove(id string) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	release, e := s.mutationStart()
	if e != nil {
		return e
	}
	defer release()
	next := copySnapshot(s.snapshot)
	for i, p := range next.Presets {
		if p.ID == id {
			next.Presets = append(next.Presets[:i], next.Presets[i+1:]...)
			if next.DefaultID == id {
				next.DefaultID = ""
			}
			return s.commit(next)
		}
	}
	return errors.New("media preset not found")
}
func (s *PresetStore) SetDefault(id string) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	release, e := s.mutationStart()
	if e != nil {
		return e
	}
	defer release()
	next := copySnapshot(s.snapshot)
	if id != "" {
		found := false
		for _, p := range next.Presets {
			if p.ID == id {
				found = true
				break
			}
		}
		if !found {
			return errors.New("media preset not found")
		}
	}
	next.DefaultID = id
	return s.commit(next)
}
func (s *PresetStore) commit(next PresetSnapshot) error {
	dir := filepath.Dir(s.path)
	if e := os.MkdirAll(dir, 0700); e != nil {
		return e
	}
	if st, e := os.Lstat(s.path); e == nil && !st.Mode().IsRegular() {
		return errors.New("preset storage is not a regular file")
	}
	f, e := os.CreateTemp(dir, ".media-presets-")
	if e != nil {
		return e
	}
	name := f.Name()
	defer os.Remove(name)
	enc := json.NewEncoder(f)
	enc.SetIndent("", "  ")
	e = enc.Encode(presetFile{Version: 1, PresetSnapshot: next})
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
	if e = replacePreset(name, s.path); e != nil {
		return e
	}
	s.snapshot = next
	return nil
}

// SelectPresetFormat matches only currently verified direct formats. No preset
// triggers conversion, network work, or an incompatible automatic fallback.
func SelectPresetFormat(r Result, p Preset) (Format, bool) {
	var best Format
	found := false
	for _, f := range r.Formats {
		if !f.Downloadable || f.Mode != p.Mode || p.OutputFormat != "" && p.OutputFormat != "original" && f.Extension != p.OutputFormat || p.MaxHeight > 0 && (f.Height <= 0 || f.Height > p.MaxHeight) {
			continue
		}
		if r.Source == "wikimedia" && p.Preference == "original" && f.ID != "original" {
			continue
		}
		if p.Preference == "compatible" && !compatible(f) {
			continue
		}
		if !found {
			best = f
			found = true
			continue
		}
		if p.Preference == "recommended" && compatible(best) != compatible(f) {
			if compatible(f) {
				best = f
			}
			continue
		}
		if better(f, best) {
			best = f
		}
	}
	return best, found
}

// Lock identity is stable across atomic replacements; never remove this lock
// file. Mutations reload the small sidecar while locked so another process's
// newly committed presets cannot be overwritten by a stale in-memory snapshot.
func (s *PresetStore) mutationStart() (func(), error) {
	dir := filepath.Dir(s.path)
	if e := os.MkdirAll(dir, 0700); e != nil {
		return nil, e
	}
	lockPath := s.path + ".lock"
	if st, e := os.Lstat(lockPath); e == nil && !st.Mode().IsRegular() {
		return nil, errors.New("preset lock is not a regular file")
	}
	f, e := os.OpenFile(lockPath, os.O_CREATE|os.O_RDWR, 0600)
	if e != nil {
		return nil, e
	}
	st, e := os.Lstat(lockPath)
	opened, ferr := f.Stat()
	if e != nil || ferr != nil || !st.Mode().IsRegular() || !os.SameFile(st, opened) {
		f.Close()
		return nil, errors.New("preset lock changed during open")
	}
	if e = lockPresetFile(f); e != nil {
		f.Close()
		return nil, e
	}
	fresh, e := OpenPresets(s.path)
	if e != nil {
		f.Close()
		return nil, e
	}
	s.snapshot = fresh.snapshot
	return func() { f.Close() }, nil
}
func (s *PresetStore) Reload() (PresetSnapshot, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	fresh, e := OpenPresets(s.path)
	if e != nil {
		return PresetSnapshot{}, e
	}
	s.snapshot = fresh.snapshot
	return copySnapshot(s.snapshot), nil
}
