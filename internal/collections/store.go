// Package collections stores user-curated and smart views of existing downloads.
// A collection never owns a job or its files, and never starts, pauses, moves or deletes them.
package collections

import (
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"sync"
	"unicode"
	"unicode/utf8"
)

const (
	Manual         = "manual"
	Smart          = "smart"
	schemaVersion  = 1
	maxCollections = 200
	maxMemberships = 100000
	maxStoreBytes  = 16 << 20
)

// Rule combines conditions using AND; alternatives within each slice use OR.
// A waiting status includes held, queued and paused downloads, matching the
// existing waiting view. Empty fields do not restrict the result.
type Rule struct {
	Statuses  []string `json:"statuses"`
	FileTypes []string `json:"fileTypes"`
	Query     string   `json:"query"`
}

// Definition exposes stable IDs for editing and filtering, never file paths.
// For a manual collection, JobIDs contains only currently existing jobs.
type Definition struct {
	ID     string   `json:"id"`
	Name   string   `json:"name"`
	Kind   string   `json:"kind"`
	Rule   Rule     `json:"rule"`
	JobIDs []string `json:"jobIds"`
	Count  int      `json:"count"`
}

type Input struct {
	ID   string `json:"id"`
	Name string `json:"name"`
	Kind string `json:"kind"`
	Rule Rule   `json:"rule"`
}

// Job is the subset of download state needed by this module; the downloader
// remains the authoritative source of every field.
type Job struct {
	ID, FileName, Title, URL, Status string
	Held                             bool
	Total                            *int64
	CreatedAt, CompletedAt, FailedAt string
}

type record struct {
	ID     string   `json:"id"`
	Name   string   `json:"name"`
	Kind   string   `json:"kind"`
	Rule   Rule     `json:"rule"`
	JobIDs []string `json:"jobIds"`
}

type diskState struct {
	Version     int               `json:"version"`
	Collections []record          `json:"collections"`
	SmartRules  []SmartRule       `json:"smartRules,omitempty"`
	Tags        []namedMembership `json:"tags,omitempty"`
	Categories  []namedMembership `json:"categories,omitempty"`
}

// Serializes read-modify-write transactions within the single running app.
// Reloading the small sidecar on operations avoids stale in-memory catalogues
// and makes an unsuccessful write leave the previous disk state untouched.
var storeMu sync.Mutex

type Store struct{ Path string }

// The separate lock file remains stable across atomic replacements. It also
// coordinates Linux processes, which have no application-wide single-instance
// guard, and Windows processes in different desktop sessions. Never unlink the
// lock file: doing so could create a second lock identity while one is held.
func (s Store) mutationLock() (func(), error) {
	if s.Path == "" {
		return nil, errors.New("missing collection storage path")
	}
	if err := os.MkdirAll(filepath.Dir(s.Path), 0700); err != nil {
		return nil, err
	}
	f, err := openLockFile(s.Path + ".lock")
	if err != nil {
		return nil, fmt.Errorf("open collection lock: %w", err)
	}
	if err = lockFile(f); err != nil {
		f.Close()
		return nil, fmt.Errorf("acquire collection lock: %w", err)
	}
	return func() {
		// Explicit unlock releases the Windows byte-range lock before closing the handle.
		// Close is still the fallback if the OS has already released the lock.
		unlockFile(f)
		f.Close()
	}, nil
}

func (s Store) load() (diskState, error) {
	var state diskState
	f, err := openStateFile(s.Path)
	if errors.Is(err, os.ErrNotExist) {
		return diskState{Version: schemaVersion, Collections: []record{}}, nil
	}
	if err != nil {
		return diskState{}, fmt.Errorf("open collection state: %w", err)
	}
	defer f.Close()
	raw, err := io.ReadAll(io.LimitReader(f, maxStoreBytes+1))
	if err != nil {
		return diskState{}, err
	}
	if len(raw) > maxStoreBytes {
		return diskState{}, errors.New("collection data exceeds supported size")
	}
	if err := json.Unmarshal(raw, &state); err != nil {
		return diskState{}, fmt.Errorf("invalid collection data; original file preserved: %w", err)
	}
	if err := validateState(state); err != nil {
		return diskState{}, fmt.Errorf("invalid collection data; original file preserved: %w", err)
	}
	return state, nil
}

func (s Store) save(state diskState) error {
	if err := validateState(state); err != nil {
		return err
	}
	raw, err := json.MarshalIndent(state, "", "  ")
	if err != nil {
		return err
	}
	if len(raw) > maxStoreBytes {
		return errors.New("collection storage size limit reached")
	}
	dir := filepath.Dir(s.Path)
	if err := os.MkdirAll(dir, 0700); err != nil {
		return err
	}
	f, err := os.CreateTemp(dir, ".collections-*.tmp")
	if err != nil {
		return err
	}
	defer os.Remove(f.Name())
	_, werr := f.Write(raw)
	if werr == nil {
		werr = f.Sync()
	}
	cerr := f.Close()
	if werr != nil {
		return fmt.Errorf("write collection candidate: %w", werr)
	}
	if cerr != nil {
		return fmt.Errorf("close collection candidate: %w", cerr)
	}
	if err := replaceFile(f.Name(), s.Path); err != nil {
		return fmt.Errorf("replace collection state: %w", err)
	}
	return nil
}

func cleanString(s string, max int) bool {
	if !utf8.ValidString(s) || utf8.RuneCountInString(s) > max {
		return false
	}
	for _, r := range s {
		if unicode.IsControl(r) {
			return false
		}
	}
	return true
}

func normalizeRule(r Rule) (Rule, error) {
	var err error
	r.Statuses, err = normalizeValues(r.Statuses, []string{"queued", "downloading", "paused", "completed", "error", "waiting"})
	if err != nil {
		return Rule{}, fmt.Errorf("invalid status rule: %w", err)
	}
	r.FileTypes, err = normalizeValues(r.FileTypes, []string{"archives", "documents", "images", "music", "programs", "video", "other"})
	if err != nil {
		return Rule{}, fmt.Errorf("invalid file-type rule: %w", err)
	}
	r.Query = strings.TrimSpace(r.Query)
	if !cleanString(r.Query, 256) {
		return Rule{}, errors.New("invalid smart collection search")
	}
	return r, nil
}

func normalizeValues(values, allowed []string) ([]string, error) {
	out := make([]string, 0, len(allowed))
	if len(values) > len(allowed)*4 {
		return nil, errors.New("too many rule values")
	}
	seen := map[string]bool{}
	for _, v := range values {
		v = strings.TrimSpace(strings.ToLower(v))
		// Friendly alias for UI users; actual failed status in the engine is error.
		if v == "failed" {
			v = "error"
		}
		if !contains(allowed, v) {
			return nil, fmt.Errorf("unknown value %q", v)
		}
		if !seen[v] {
			out = append(out, v)
			seen[v] = true
		}
	}
	sort.Strings(out)
	return out, nil
}

func contains(ss []string, s string) bool {
	for _, v := range ss {
		if s == v {
			return true
		}
	}
	return false
}

func validateState(state diskState) error {
	if state.Version != schemaVersion {
		return errors.New("unsupported collections version")
	}
	if state.Collections == nil {
		return errors.New("missing collections array")
	}
	if len(state.Collections) > maxCollections {
		return errors.New("too many collections")
	}
	ids := map[string]bool{}
	total := 0
	for i, c := range state.Collections {
		if c.ID == "" || !cleanString(c.ID, 256) || ids[c.ID] {
			return errors.New("invalid or duplicate collection ID")
		}
		ids[c.ID] = true
		if c.Name == "" || c.Name != strings.TrimSpace(c.Name) || !cleanString(c.Name, 80) {
			return errors.New("invalid collection name")
		}
		for _, prev := range state.Collections[:i] {
			if strings.EqualFold(prev.Name, c.Name) {
				return errors.New("duplicate collection name")
			}
		}
		if c.Kind != Manual && c.Kind != Smart {
			return errors.New("invalid collection kind")
		}
		r, err := normalizeRule(c.Rule)
		if err != nil {
			return err
		}
		if c.Kind == Manual && (len(r.Statuses)+len(r.FileTypes) > 0 || r.Query != "") {
			return errors.New("manual collections cannot have smart rules")
		}
		if c.Kind == Smart && (len(c.JobIDs) > 0 || (len(r.Statuses)+len(r.FileTypes) == 0 && r.Query == "")) {
			return errors.New("smart collections require a rule and no manual members")
		}
		seen := map[string]bool{}
		for _, id := range c.JobIDs {
			if id == "" || !cleanString(id, 256) || seen[id] {
				return errors.New("invalid or duplicate member ID")
			}
			seen[id] = true
		}
		total += len(c.JobIDs)
		if total > maxMemberships {
			return errors.New("too many stored memberships")
		}
	}
	return validateAutomationState(state, total)
}

func newID() (string, error) {
	var b [16]byte
	if _, err := rand.Read(b[:]); err != nil {
		return "", err
	}
	return hex.EncodeToString(b[:]), nil
}

// Save creates a collection, or edits its name and smart rule. Membership is
// deliberately managed separately. Changing a collection's kind is unsupported.
func (s Store) Save(in Input) (string, error) {
	storeMu.Lock()
	defer storeMu.Unlock()
	release, err := s.mutationLock()
	if err != nil {
		return "", err
	}
	defer release()
	state, err := s.load()
	if err != nil {
		return "", err
	}
	in.Name = strings.TrimSpace(in.Name)
	if in.Name == "" || !cleanString(in.Name, 80) {
		return "", errors.New("enter a collection name (1–80 characters)")
	}
	if in.Kind != Manual && in.Kind != Smart {
		return "", errors.New("unknown collection type")
	}
	r, err := normalizeRule(in.Rule)
	if err != nil {
		return "", err
	}
	if in.Kind == Manual && (len(r.Statuses)+len(r.FileTypes) > 0 || r.Query != "") {
		return "", errors.New("manual collections do not accept smart rules")
	}
	if in.Kind == Smart && len(r.Statuses)+len(r.FileTypes) == 0 && r.Query == "" {
		return "", errors.New("choose at least one smart collection rule")
	}
	var found int = -1
	for i, c := range state.Collections {
		if c.ID == in.ID {
			found = i
		}
		if c.ID != in.ID && strings.EqualFold(c.Name, in.Name) {
			return "", errors.New("a collection with that name already exists")
		}
	}
	if in.ID == "" {
		if len(state.Collections) >= maxCollections {
			return "", errors.New("collection limit reached")
		}
		in.ID, err = newID()
		if err != nil {
			return "", err
		}
		state.Collections = append(state.Collections, record{ID: in.ID, Name: in.Name, Kind: in.Kind, Rule: r, JobIDs: []string{}})
	} else {
		if found < 0 {
			return "", errors.New("collection not found")
		}
		if in.Kind != state.Collections[found].Kind {
			return "", errors.New("collection type cannot be changed")
		}
		state.Collections[found].Name = in.Name
		state.Collections[found].Rule = r
	}
	if err = s.save(state); err != nil {
		return "", err
	}
	return in.ID, nil
}

// SetItems changes manual membership only. New IDs must belong to real jobs;
// an invalid member rejects the entire operation, not a partially applied batch.
func (s Store) SetItems(id string, ids []string, include bool, jobs []Job) error {
	storeMu.Lock()
	defer storeMu.Unlock()
	if len(ids) > maxMemberships {
		return errors.New("too many selected downloads")
	}
	release, err := s.mutationLock()
	if err != nil {
		return err
	}
	defer release()
	state, err := s.load()
	if err != nil {
		return err
	}
	for i := range state.Collections {
		c := &state.Collections[i]
		if c.ID != id {
			continue
		}
		if c.Kind != Manual {
			return errors.New("smart collections have automatic membership")
		}
		known := map[string]bool{}
		for _, j := range jobs {
			known[j.ID] = true
		}
		wanted := map[string]bool{}
		for _, mid := range ids {
			if mid == "" || !cleanString(mid, 256) || include && !known[mid] {
				return errors.New("one or more selected downloads no longer exist")
			}
			wanted[mid] = true
		}
		members := make([]string, 0, len(c.JobIDs)+len(ids))
		seen := map[string]bool{}
		for _, mid := range c.JobIDs {
			if !include && wanted[mid] {
				continue
			}
			members = append(members, mid)
			seen[mid] = true
		}
		if include {
			for _, mid := range ids {
				if !seen[mid] {
					members = append(members, mid)
					seen[mid] = true
				}
			}
		}
		if len(members) == len(c.JobIDs) {
			return nil
		}
		c.JobIDs = members
		return s.save(state)
	}
	return errors.New("collection not found")
}

// Delete removes just the definition and membership references.
func (s Store) Delete(id string) error {
	storeMu.Lock()
	defer storeMu.Unlock()
	release, err := s.mutationLock()
	if err != nil {
		return err
	}
	defer release()
	state, err := s.load()
	if err != nil {
		return err
	}
	for i, c := range state.Collections {
		if c.ID == id {
			state.Collections = append(state.Collections[:i], state.Collections[i+1:]...)
			return s.save(state)
		}
	}
	return errors.New("collection not found")
}

// List evaluates collections against a supplied current snapshot. Deleted
// history is never represented as a live item; collections cannot create jobs.
func (s Store) List(jobs []Job) ([]Definition, error) {
	storeMu.Lock()
	state, err := s.load()
	storeMu.Unlock()
	if err != nil {
		return nil, err
	}
	out := make([]Definition, 0, len(state.Collections))
	if len(state.Collections) == 0 {
		return out, nil
	}
	// Index each stable job once instead of copying full records or allocating a
	// separate duplicate-tracker for every smart rule. Categories are computed
	// only if required by one of the definitions.
	type candidate struct {
		index    int
		fileType string
	}
	needType, needCandidates := false, false
	for _, c := range state.Collections {
		if c.Kind == Smart {
			needCandidates = true
			if len(c.Rule.FileTypes) > 0 {
				needType = true
			}
		}
	}
	known := make(map[string]struct{}, len(jobs))
	var candidates []candidate
	if needCandidates {
		candidates = make([]candidate, 0, len(jobs))
	}
	for i, j := range jobs {
		if j.ID == "" {
			continue
		}
		if _, duplicate := known[j.ID]; duplicate {
			continue
		}
		known[j.ID] = struct{}{}
		if needCandidates {
			item := candidate{index: i}
			if needType {
				item.fileType = FileType(j.FileName)
			}
			candidates = append(candidates, item)
		}
	}
	for _, c := range state.Collections {
		r, _ := normalizeRule(c.Rule)
		d := Definition{ID: c.ID, Name: c.Name, Kind: c.Kind, Rule: r, JobIDs: []string{}}
		if c.Kind == Manual {
			for _, id := range c.JobIDs {
				if _, ok := known[id]; ok {
					d.JobIDs = append(d.JobIDs, id)
				}
			}
		} else {
			query := strings.ToLower(r.Query)
			for _, item := range candidates {
				j := jobs[item.index]
				if matches(j, r, item.fileType, query) {
					d.JobIDs = append(d.JobIDs, j.ID)
				}
			}
		}
		d.Count = len(d.JobIDs)
		out = append(out, d)
	}
	return out, nil
}

func matches(j Job, r Rule, category, query string) bool {
	if len(r.Statuses) > 0 && !contains(r.Statuses, j.Status) && !(contains(r.Statuses, "waiting") && (j.Held || j.Status == "queued" || j.Status == "paused")) {
		return false
	}
	if len(r.FileTypes) > 0 && !contains(r.FileTypes, category) {
		return false
	}
	if query != "" && !strings.Contains(strings.ToLower(j.FileName+" "+j.Title+" "+j.URL), query) {
		return false
	}
	return true
}

// FileType deliberately mirrors the application's existing file-type filters.
func FileType(name string) string {
	switch strings.ToLower(filepath.Ext(strings.TrimSpace(name))) {
	case ".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz", ".zst", ".tgz", ".tbz2", ".txz":
		return "archives"
	case ".pdf", ".txt", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".csv", ".rtf", ".epub", ".odt", ".ods", ".md":
		return "documents"
	case ".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".avif", ".bmp", ".tif", ".tiff", ".ico", ".heic":
		return "images"
	case ".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".oga", ".opus", ".wma":
		return "music"
	case ".exe", ".msi", ".msix", ".appx", ".deb", ".rpm", ".appimage", ".dmg", ".pkg":
		return "programs"
	case ".mp4", ".m4v", ".mkv", ".avi", ".mov", ".webm", ".ogv", ".wmv", ".mpg", ".mpeg", ".ts":
		return "video"
	default:
		return "other"
	}
}
