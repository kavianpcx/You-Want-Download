package browserinbox

import (
	"encoding/hex"
	"encoding/json"
	"errors"
	"io"
	"mime"
	"net"
	"net/url"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strings"
	"time"
)

// Capture is a pre-navigation intention, never a browser-owned download.
// Only the registered extension may offer it. The immutable decision file
// arbitrates desktop admission versus cancellation/browser release across
// the independent native-host and desktop processes.
const captureTTL = 15 * time.Minute
const captureRetention = 24 * time.Hour
const captureLimit = 512

var ErrCapture = errors.New("browser capture expired, invalid, or conflicting")
var capturePathPattern = regexp.MustCompile(`(?i)\.(?:7z|apk|avi|avif|bin|bmp|bz2|deb|dmg|doc|docx|epub|exe|flac|gif|gz|heic|ico|iso|jpe?g|m4a|m4v|mkv|mov|mp3|mp4|msi|msix|odp|ods|odt|ogg|pdf|png|ppt|pptx|rar|rpm|srt|tar|tgz|tiff?|vtt|wav|webm|webp|xls|xlsx|xz|zip|zst|(?:7z|zip|rar)\.[0-9]{3})$`)

type CaptureReview struct {
	ID         string    `json:"id"`
	Mode       string    `json:"mode"`
	URL        string    `json:"url"`
	Length     int64     `json:"length"`
	ETag       string    `json:"etag,omitempty"`
	MIME       string    `json:"mime,omitempty"`
	Attachment bool      `json:"attachment,omitempty"`
	Created    time.Time `json:"created"`
}
type CaptureRequest struct {
	ID         string `json:"id"`
	Mode       string `json:"mode,omitempty"`
	URL        string `json:"url,omitempty"`
	Length     int64  `json:"length,omitempty"`
	ETag       string `json:"etag,omitempty"`
	MIME       string `json:"mime,omitempty"`
	Attachment bool   `json:"attachment,omitempty"`
	Action     string `json:"action,omitempty"`
}
type CaptureResult struct {
	Created bool   `json:"-"`
	ID      string `json:"id,omitempty"`
	State   string `json:"state"`
	JobID   string `json:"jobId,omitempty"`
}

func ValidCaptureID(id string) bool { return requestIDPattern.MatchString(id) }
func ValidCaptureURL(raw string) bool {
	safe, err := Validate([]string{raw})
	if err != nil || len(safe) != 1 || strings.ContainsAny(raw, "?#") {
		return false
	}
	u, err := url.Parse(raw)
	if err != nil || u.Port() != "" || u.User != nil || u.RawQuery != "" || u.ForceQuery || u.Fragment != "" {
		return false
	}
	h := strings.TrimSuffix(strings.ToLower(u.Hostname()), ".")
	if net.ParseIP(h) != nil || strings.Contains(h, ":") || !strings.Contains(h, ".") {
		return false
	}
	for _, suffix := range []string{"localhost", "local", "internal", "lan", "home", "localdomain", "test", "invalid", "onion", "home.arpa"} {
		if h == suffix || strings.HasSuffix(h, "."+suffix) {
			return false
		}
	}
	parts := strings.Split(h, ".")
	tld := parts[len(parts)-1]
	if tld == "" || tld[0] < 'a' || tld[0] > 'z' {
		return false
	}
	return capturePathPattern.MatchString(u.Path)
}
func StrongCaptureETag(tag string) bool {
	if len(tag) < 2 || len(tag) > 256 || tag[0] != '"' || tag[len(tag)-1] != '"' {
		return false
	}
	return !strings.ContainsFunc(tag[1:len(tag)-1], func(r rune) bool { return r < 0x21 || r == 0x22 || r == 0x7f })
}
func ValidCaptureMIME(value string) bool {
	if len(value) > 128 {
		return false
	}
	parsed, _, err := mime.ParseMediaType(value)
	return err == nil && parsed == value && !strings.Contains(value, ";")
}
func CaptureBinaryMIME(v string) bool {
	if strings.HasPrefix(v, "audio/") || strings.HasPrefix(v, "video/") || strings.HasPrefix(v, "image/") && v != "image/svg+xml" {
		return true
	}
	switch v {
	case "application/octet-stream", "application/pdf", "application/zip", "application/x-zip-compressed", "application/x-7z-compressed", "application/x-rar-compressed", "application/vnd.rar", "application/gzip", "application/x-gzip", "application/x-tar", "application/x-bzip2", "application/x-xz", "application/zstd", "application/x-msdownload", "application/x-msi", "application/vnd.android.package-archive", "application/x-apple-diskimage", "application/x-iso9660-image", "application/x-debian-package", "application/x-rpm", "application/msword", "application/vnd.ms-powerpoint", "application/vnd.ms-excel", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "application/vnd.openxmlformats-officedocument.presentationml.presentation", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "application/epub+zip":
		return true
	}
	return false
}
func CaptureUnsafeMIME(v string) bool {
	switch v {
	case "text/html", "application/xhtml+xml", "application/javascript", "text/javascript", "text/css", "image/svg+xml", "application/json", "application/xml", "text/xml":
		return true
	}
	return false
}
func validCapture(c CaptureReview) bool {
	return ValidCaptureID(c.ID) && (c.Mode == "ask" || c.Mode == "automatic") && ValidCaptureURL(c.URL) &&
		c.Length > 0 && c.Length <= 9007199254740991 && (c.ETag == "" || StrongCaptureETag(c.ETag)) &&
		(c.MIME == "" || ValidCaptureMIME(c.MIME)) && !CaptureUnsafeMIME(c.MIME) && (c.Attachment || CaptureBinaryMIME(c.MIME)) && !c.Created.IsZero()
}
func captureFolder(create bool) (string, error) {
	dir, err := folder(create)
	if err != nil {
		return "", err
	}
	dir = filepath.Join(dir, "captures")
	if create {
		if err = os.Mkdir(dir, 0700); err != nil && !errors.Is(err, os.ErrExist) {
			return "", err
		}
	}
	st, err := os.Lstat(dir)
	if err != nil {
		return "", err
	}
	if !st.IsDir() || st.Mode()&os.ModeSymlink != 0 {
		return "", ErrCapture
	}
	return dir, nil
}
func readCaptureJSON(path string, out any) error {
	st, err := os.Lstat(path)
	if err != nil {
		return err
	}
	if !st.Mode().IsRegular() || st.Size() > MaxBytes {
		return ErrCapture
	}
	f, err := os.Open(path)
	if err != nil {
		return err
	}
	defer f.Close()
	data, err := io.ReadAll(io.LimitReader(f, MaxBytes+1))
	if err != nil {
		return err
	}
	if len(data) > MaxBytes || json.Unmarshal(data, out) != nil {
		return ErrCapture
	}
	return nil
}
func publishCaptureJSON(path string, value any) error {
	tmp, err := os.CreateTemp(filepath.Dir(path), ".capture-")
	if err != nil {
		return err
	}
	name := tmp.Name()
	defer os.Remove(name)
	encoder := json.NewEncoder(tmp)
	encoder.SetEscapeHTML(false)
	if err = encoder.Encode(value); err == nil {
		err = tmp.Sync()
	}
	closeErr := tmp.Close()
	if err = errors.Join(err, closeErr); err != nil {
		return err
	}
	return os.Link(name, path)
}
func capturePath(id string, create bool) (string, error) {
	if !ValidCaptureID(id) {
		return "", ErrCapture
	}
	dir, err := captureFolder(create)
	if err != nil {
		return "", err
	}
	return filepath.Join(dir, id+".json"), nil
}
func readCapture(path string) (CaptureReview, error) {
	var c CaptureReview
	if err := readCaptureJSON(path, &c); err != nil {
		return c, err
	}
	if !validCapture(c) || filepath.Base(path) != c.ID+".json" || time.Until(c.Created) > time.Minute {
		return CaptureReview{}, ErrCapture
	}
	return c, nil
}
func liveCapture(c CaptureReview) bool { return time.Since(c.Created) <= captureTTL }
func CaptureIdentity(id string) (CaptureReview, error) {
	path, err := capturePath(id, false)
	if err != nil {
		return CaptureReview{}, err
	}
	return readCapture(path)
}
func LookupCapture(id string) (CaptureReview, error) {
	path, err := capturePath(id, false)
	if err != nil {
		return CaptureReview{}, err
	}
	c, err := readCapture(path)
	if err != nil || !liveCapture(c) {
		return CaptureReview{}, ErrCapture
	}
	return c, nil
}
func validFinal(r CaptureResult) bool {
	if r.State == "desktop" {
		decoded, err := hex.DecodeString(r.JobID)
		return err == nil && len(decoded) == 16
	}
	return (r.State == "cancelled" || r.State == "browser") && r.JobID == ""
}
func stateAt(path string) (CaptureResult, error) {
	var decision CaptureResult
	err := readCaptureJSON(path+".decision", &decision)
	if errors.Is(err, os.ErrNotExist) {
		return CaptureResult{State: "pending"}, nil
	}
	if err != nil {
		return CaptureResult{}, err
	}
	if decision.State == "browser" || decision.State == "cancelled" {
		if !validFinal(decision) {
			return CaptureResult{}, ErrCapture
		}
		return decision, nil
	}
	if decision.State != "accepting" || decision.JobID != "" {
		return CaptureResult{}, ErrCapture
	}
	var final CaptureResult
	err = readCaptureJSON(path+".final", &final)
	if errors.Is(err, os.ErrNotExist) {
		return decision, nil
	}
	if err != nil || !validFinal(final) {
		return CaptureResult{}, ErrCapture
	}
	return final, nil
}
func chooseCapture(path, state string) (CaptureResult, error) {
	if err := publishCaptureJSON(path+".decision", CaptureResult{State: state}); err != nil && !errors.Is(err, os.ErrExist) {
		return CaptureResult{}, err
	}
	return stateAt(path)
}
func CaptureStatus(id string) (CaptureResult, error) {
	path, err := capturePath(id, false)
	if err != nil {
		return CaptureResult{}, err
	}
	c, err := readCapture(path)
	if err != nil {
		return CaptureResult{}, err
	}
	state, err := stateAt(path)
	if err != nil {
		return state, err
	}
	if !liveCapture(c) && state.State == "pending" {
		return chooseCapture(path, "browser")
	}
	return state, nil
}
func CancelCaptureReview(id string) (CaptureResult, error)     { return declineCapture(id, "cancelled") }
func ReleaseCaptureToBrowser(id string) (CaptureResult, error) { return declineCapture(id, "browser") }
func declineCapture(id, state string) (CaptureResult, error) {
	path, err := capturePath(id, false)
	if err != nil {
		return CaptureResult{}, err
	}
	if _, err = readCapture(path); err != nil {
		return CaptureResult{}, err
	}
	return chooseCapture(path, state)
}
func ReserveCaptureReview(id string) (CaptureResult, error) {
	path, err := capturePath(id, false)
	if err != nil {
		return CaptureResult{}, err
	}
	c, err := readCapture(path)
	if err != nil {
		return CaptureResult{}, err
	}
	if !liveCapture(c) {
		return CaptureStatus(id)
	}
	return chooseCapture(path, "accepting")
}

// Called only by the single primary desktop under its admission lock.
func FinishCaptureReview(id string, final CaptureResult) (CaptureResult, error) {
	if !validFinal(final) {
		return CaptureResult{}, ErrCapture
	}
	path, err := capturePath(id, false)
	if err != nil {
		return CaptureResult{}, err
	}
	if _, err = readCapture(path); err != nil {
		return CaptureResult{}, err
	}
	state, err := stateAt(path)
	if err != nil {
		return state, err
	}
	if state.State != "accepting" {
		return state, nil
	}
	if err = publishCaptureJSON(path+".final", final); err != nil && !errors.Is(err, os.ErrExist) {
		return CaptureResult{}, err
	}
	return stateAt(path)
}
func HandleCaptureRequest(req CaptureRequest) (CaptureResult, error) {
	if req.Action != "" {
		if req.Mode != "" || req.URL != "" || req.Length != 0 || req.ETag != "" || req.MIME != "" || req.Attachment {
			return CaptureResult{}, ErrCapture
		}
		switch req.Action {
		case "status":
			return CaptureStatus(req.ID)
		case "cancel":
			return CancelCaptureReview(req.ID)
		case "release":
			return ReleaseCaptureToBrowser(req.ID)
		default:
			return CaptureResult{}, ErrCapture
		}
	}
	c := CaptureReview{ID: req.ID, Mode: req.Mode, URL: req.URL, Length: req.Length, ETag: req.ETag, MIME: req.MIME, Attachment: req.Attachment, Created: time.Now().UTC()}
	if !validCapture(c) {
		return CaptureResult{}, ErrCapture
	}
	path, err := capturePath(c.ID, true)
	if err != nil {
		return CaptureResult{}, err
	}
	lockPath := filepath.Join(filepath.Dir(path), ".offers.lock")
	lock, err := os.OpenFile(lockPath, os.O_CREATE|os.O_RDWR, 0600)
	if err != nil {
		return CaptureResult{}, err
	}
	defer lock.Close()
	opened, err := lock.Stat()
	if err != nil {
		return CaptureResult{}, err
	}
	named, err := os.Lstat(lockPath)
	if err != nil || !named.Mode().IsRegular() || !os.SameFile(opened, named) {
		return CaptureResult{}, ErrCapture
	}
	if err = lockCaptureFile(lock); err != nil {
		return CaptureResult{}, err
	}
	defer unlockCaptureFile(lock)
	matches := func(existing CaptureReview) (CaptureResult, error) {
		c.Created = existing.Created
		if c != existing {
			return CaptureResult{}, ErrCapture
		}
		return CaptureStatus(c.ID)
	}
	if existing, err := readCapture(path); err == nil {
		return matches(existing)
	} else if !errors.Is(err, os.ErrNotExist) {
		return CaptureResult{}, err
	}
	entries, err := os.ReadDir(filepath.Dir(path))
	if err != nil {
		return CaptureResult{}, err
	}
	count := 0
	for _, ent := range entries {
		if !ent.Type().IsRegular() || !strings.HasSuffix(ent.Name(), ".json") || !ValidCaptureID(strings.TrimSuffix(ent.Name(), ".json")) {
			continue
		}
		owned := filepath.Join(filepath.Dir(path), ent.Name())
		old, err := readCapture(owned)
		if err == nil && old.URL == c.URL {
			state, stateErr := CaptureStatus(old.ID)
			if stateErr == nil && (state.State == "pending" || state.State == "accepting") {
				state.ID = old.ID
				return state, nil
			}
		}
		if err == nil && time.Since(old.Created) > captureTTL {
			// A capture abandoned before the app was opened must not consume
			// capacity forever. Expiration can release only a pending
			// decision; accepting remains reserved until primary recovery.
			_, _ = CaptureStatus(old.ID)
		}
		if err == nil && time.Since(old.Created) > captureRetention {
			state, err := stateAt(owned)
			if err == nil && (state.State == "desktop" || state.State == "browser" || state.State == "cancelled") {
				// Remove the record first so leftover sidecars cannot grant a
				// new decision while cleanup is in progress.
				if os.Remove(owned) == nil {
					for _, suffix := range []string{".claim", ".decision", ".final"} {
						_ = os.Remove(owned + suffix)
					}
					continue
				}
			}
		}
		count++
	}
	if count >= captureLimit {
		return CaptureResult{}, errors.New("browser capture inbox is full")
	}
	if err = publishCaptureJSON(path, c); err != nil {
		if existing, readErr := readCapture(path); readErr == nil {
			return matches(existing)
		}
		return CaptureResult{}, err
	}
	result, err := CaptureStatus(c.ID)
	if err == nil && result.State == "pending" {
		result.Created = true
	}
	return result, err
}

// Claim a single pending envelope. Existing generic URL review packets stay
// in their existing inbox; this method never turns captures into unscoped URLs.
func TakeCaptureReview() (CaptureReview, error) {
	dir, err := captureFolder(false)
	if errors.Is(err, os.ErrNotExist) {
		return CaptureReview{}, nil
	}
	if err != nil {
		return CaptureReview{}, err
	}
	entries, err := os.ReadDir(dir)
	if err != nil {
		return CaptureReview{}, err
	}
	var pending []CaptureReview
	for _, ent := range entries {
		if !ent.Type().IsRegular() || !strings.HasSuffix(ent.Name(), ".json") {
			continue
		}
		path := filepath.Join(dir, ent.Name())
		c, err := readCapture(path)
		if err != nil || !liveCapture(c) {
			continue
		}
		if _, err = os.Lstat(path + ".claim"); !errors.Is(err, os.ErrNotExist) {
			continue
		}
		state, err := stateAt(path)
		if err == nil && state.State == "pending" {
			pending = append(pending, c)
		}
	}
	sort.SliceStable(pending, func(i, j int) bool { return pending[i].Created.Before(pending[j].Created) })
	for _, c := range pending {
		path := filepath.Join(dir, c.ID+".json")
		if err = publishCaptureJSON(path+".claim", CaptureResult{State: "pending"}); err != nil {
			if errors.Is(err, os.ErrExist) {
				continue
			}
			return CaptureReview{}, err
		}
		state, err := CaptureStatus(c.ID)
		if err == nil && state.State == "pending" {
			return c, nil
		}
	}
	return CaptureReview{}, nil
}
func ReleaseCaptureReview(id string) error {
	path, err := capturePath(id, false)
	if err != nil {
		return err
	}
	state, err := stateAt(path)
	if err != nil {
		return err
	}
	if state.State != "pending" {
		return nil
	}
	err = os.Remove(path + ".claim")
	if errors.Is(err, os.ErrNotExist) {
		return nil
	}
	return err
}

// Primary-instance startup reconciles the only uncertain gap, an immutable
// reservation with no final receipt. No new browser download is launched.
func RecoverCaptureReviews(receipt func(CaptureReview) (string, bool)) error {
	dir, err := captureFolder(false)
	if errors.Is(err, os.ErrNotExist) {
		return nil
	}
	if err != nil {
		return err
	}
	entries, err := os.ReadDir(dir)
	if err != nil {
		return err
	}
	for _, ent := range entries {
		if !ent.Type().IsRegular() || !strings.HasSuffix(ent.Name(), ".json") {
			continue
		}
		path := filepath.Join(dir, ent.Name())
		c, err := readCapture(path)
		if err != nil {
			continue
		}
		state, err := stateAt(path)
		if err != nil {
			continue
		}
		if state.State == "accepting" {
			result := CaptureResult{State: "browser"}
			if id, ok := receipt(c); ok {
				result = CaptureResult{State: "desktop", JobID: id}
			}
			if _, err = FinishCaptureReview(c.ID, result); err != nil {
				return err
			}
		} else if state.State == "pending" {
			if _, err = os.Lstat(path + ".claim"); err == nil {
				if _, err = CancelCaptureReview(c.ID); err != nil {
					return err
				}
			}
		}
	}
	return nil
}
