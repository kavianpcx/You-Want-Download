package browserinbox

import (
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"net/url"
	"os"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
	"sync"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/browsersetup"
)

const intakeTTL = 5 * time.Minute
const intakeSlots = 32

var errHandoffIntake = errors.New("browser artifact could not be verified")
var intakeMu sync.Mutex
var intakeSlotName = regexp.MustCompile(`^(\d+)-(0[0-9a-f]|1[0-9a-f])\.json$`)
var publicHostLabel = regexp.MustCompile(`^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$`)

// BrowserArtifactURL validates syntax only; no DNS, replay, or anonymity
// claim follows from accepting this literal URL. This gate intentionally
// does not accept a session parameter or a URL that might contain credentials.
func BrowserArtifactURL(raw string) bool {
	if len(raw) > 1024 || strings.ContainsAny(raw, "?#\\") ||
		strings.ContainsFunc(raw, func(r rune) bool { return r <= 32 || r >= 127 }) {
		return false
	}
	u, err := url.Parse(raw)
	if err != nil || u.Scheme != "https" || u.User != nil || u.Opaque != "" || u.Path == "" || u.Path == "/" ||
		u.Port() != "" || !strings.Contains(u.Host, ".") || net.ParseIP(u.Host) != nil || u.RawPath != "" ||
		strings.HasSuffix(u.Host, ".localhost") || strings.HasSuffix(u.Host, ".local") || strings.HasSuffix(u.Host, ".internal") ||
		u.String() != raw {
		return false
	}
	for _, label := range strings.Split(u.Host, ".") {
		if !publicHostLabel.MatchString(label) {
			return false
		}
	}
	return true
}

// HandoffIntake is browser observation data, not a desktop approval,
// replayability assurance, or authorization to interrupt a browser transfer.
type HandoffIntake struct {
	Code        string `json:"code"`
	ProfileKey  string `json:"profileKey"`
	Transaction string `json:"transaction"`
	DownloadID  int64  `json:"downloadId"`
	URL         string `json:"url"`
}

type BrowserIntake struct {
	CodeDigest    string
	Peer          browsersetup.NativeHandoffPeer
	ProfileDigest string
	Transaction   string
	DownloadID    int64
	URL           string
	Expires       time.Time
}

func intakeDir(create bool) (string, error) {
	base, err := folder(create)
	if err != nil {
		return "", err
	}
	dir := filepath.Join(base, "handoff-intake")
	if create {
		if err := os.Mkdir(dir, 0700); err != nil && !errors.Is(err, os.ErrExist) {
			return "", err
		}
	}
	st, err := os.Lstat(dir)
	if err != nil || !st.IsDir() || st.Mode()&os.ModeSymlink != 0 {
		return "", errHandoffIntake
	}
	return dir, nil
}

func readIntake(dir, name string) (BrowserIntake, error) {
	var rec BrowserIntake
	path := filepath.Join(dir, name)
	st, err := os.Lstat(path)
	if err != nil {
		return rec, err
	}
	if !st.Mode().IsRegular() || st.Size() > offerMaxBytes {
		return rec, errHandoffIntake
	}
	f, err := os.Open(path)
	if err != nil {
		return rec, err
	}
	defer f.Close()
	data, err := io.ReadAll(io.LimitReader(f, offerMaxBytes+1))
	if err != nil || len(data) > offerMaxBytes || json.Unmarshal(data, &rec) != nil {
		return BrowserIntake{}, errHandoffIntake
	}
	return rec, nil
}

func intakeBucket(t time.Time) int64 { return t.Unix() / int64(intakeTTL/time.Second) }

func intakeSlot(bucket int64, digest string) string {
	raw, _ := hex.DecodeString(digest[:2])
	return fmt.Sprintf("%d-%02x.json", bucket, int(raw[0])%intakeSlots)
}

// RecordBrowserIntake is callable only after trusted native host OS
// attribution. The sender's private profile key and UI pairing code remain
// hashed at rest. The offer is queued for explicit review, not for download.
func RecordBrowserIntake(peer browsersetup.NativeHandoffPeer, req HandoffIntake) error {
	return recordBrowserIntake(time.Now().UTC(), peer, req)
}

func recordBrowserIntake(now time.Time, peer browsersetup.NativeHandoffPeer, req HandoffIntake) error {
	if !peer.Valid() || !fingerprintPattern.MatchString(req.Code) || !fingerprintPattern.MatchString(req.ProfileKey) ||
		req.Code == req.ProfileKey || !requestIDPattern.MatchString(req.Transaction) || req.DownloadID < 0 || !BrowserArtifactURL(req.URL) {
		return errHandoffIntake
	}
	intakeMu.Lock()
	defer intakeMu.Unlock()
	dir, err := intakeDir(true)
	if err != nil {
		return err
	}
	codeDigest := digestOfferField(req.Code)
	bucket := intakeBucket(now)
	name := intakeSlot(bucket, codeDigest)
	rec := BrowserIntake{codeDigest, peer, digestOfferField(req.ProfileKey), req.Transaction, req.DownloadID, req.URL, now.Add(intakeTTL)}
	matches := func(old BrowserIntake) bool {
		return now.Before(old.Expires) && old == BrowserIntake{codeDigest, rec.Peer, rec.ProfileDigest, rec.Transaction, rec.DownloadID, rec.URL, old.Expires}
	}
	// A fixed slot per bucket is an atomic hard count across native host
	// processes. On collision, fail closed; an older active record is never
	// overwritten. Retain the prior bucket so its full TTL stays usable.
	if old, err := readIntake(dir, name); err == nil {
		if matches(old) {
			return nil
		}
		return errHandoffIntake
	} else if !errors.Is(err, os.ErrNotExist) {
		return errHandoffIntake
	}
	entries, err := os.ReadDir(dir)
	if err != nil {
		return err
	}
	for _, entry := range entries {
		if !entry.Type().IsRegular() {
			continue
		}
		parts := intakeSlotName.FindStringSubmatch(entry.Name())
		if len(parts) != 3 {
			continue
		}
		age, err := strconv.ParseInt(parts[1], 10, 64)
		if err == nil && age < bucket-1 {
			_ = os.Remove(filepath.Join(dir, entry.Name()))
		}
	}
	path := filepath.Join(dir, name)
	if err := publishOfferRecord(dir, path, rec, offerMaxBytes); err != nil {
		if old, readErr := readIntake(dir, name); readErr == nil && matches(old) {
			return nil
		}
		return err
	}
	return nil
}

// LookupBrowserIntake requires explicit paired code entry in the desktop
// and verifies the user-selected browser still owns this process generation.
func LookupBrowserIntake(browser, code string) (BrowserIntake, error) {
	return lookupBrowserIntake(time.Now().UTC(), browser, code, browsersetup.IsLiveNativeHandoffPeer)
}

func lookupBrowserIntake(now time.Time, browser, code string, live func(browsersetup.NativeHandoffPeer) bool) (BrowserIntake, error) {
	if !fingerprintPattern.MatchString(code) || browser == "" {
		return BrowserIntake{}, errHandoffIntake
	}
	dir, err := intakeDir(false)
	if err != nil {
		return BrowserIntake{}, errHandoffIntake
	}
	codeDigest := digestOfferField(code)
	bucket := intakeBucket(now)
	for _, period := range []int64{bucket, bucket - 1} {
		rec, err := readIntake(dir, intakeSlot(period, codeDigest))
		if err != nil || rec.CodeDigest != codeDigest || rec.Peer.Browser != browser || !rec.Peer.Valid() || !now.Before(rec.Expires) ||
			rec.Expires.After(now.Add(intakeTTL)) || !requestIDPattern.MatchString(rec.Transaction) ||
			!fingerprintPattern.MatchString(rec.ProfileDigest) || rec.DownloadID < 0 || !BrowserArtifactURL(rec.URL) || !live(rec.Peer) {
			continue
		}
		return rec, nil
	}
	return BrowserIntake{}, errHandoffIntake
}

// IssueReviewedIntakeObservation is for the desktop's explicit confirmation
// handler only. The user manually inputs an independently verified digest and
// size; the browser is not allowed to assert them. Even a match grants no
// right to cancel: this slice has no browser GET/replay observation yet.
func IssueReviewedIntakeObservation(intake BrowserIntake, expectedSHA string, size int64) (string, string, error) {
	return issueReviewedIntakeObservation(time.Now().UTC(), intake, expectedSHA, size, browsersetup.IsLiveNativeHandoffPeer)
}

func issueReviewedIntakeObservation(now time.Time, intake BrowserIntake, expectedSHA string, size int64, live func(browsersetup.NativeHandoffPeer) bool) (string, string, error) {
	if !intake.Peer.Valid() || !live(intake.Peer) || !now.Before(intake.Expires) || intake.Expires.After(now.Add(intakeTTL)) ||
		!BrowserArtifactURL(intake.URL) || !fingerprintPattern.MatchString(expectedSHA) || expectedSHA == strings.Repeat("0", 64) || size < 1 {
		return "", "", errHandoffIntake
	}
	// Distinct namespace from sealed replay eligibility: this is only an
	// independently entered artifact pin pending full HTTP evidence.
	fingerprint := digestOfferField("desktop-reviewed-observation-v1\n" + intake.URL + "\n" + expectedSHA + "\n" + strconv.FormatInt(size, 10))
	nonce, err := issueHandoffOfferFromDigest(now, intake.Peer, intake.ProfileDigest,
		intake.Transaction, fingerprint, intake.DownloadID, reviewedArtifactPin{URL: intake.URL, SHA256: expectedSHA, Size: size})
	if err != nil {
		return "", "", err
	}
	return nonce, fingerprint, nil
}
