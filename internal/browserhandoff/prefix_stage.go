package browserhandoff

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"io"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"time"
)

const maxHeldPrefix = 256 << 20
const maxPauseEvidenceAge = 8 * time.Second
const stagedBrowserName = "browser-source.bin"

var errPrefixUnsupported = errors.New("browser prefix reuse is unavailable; keep the transfer in the browser")
var errPrefixIntegrity = errors.New("the browser partial does not match the independently pinned prefix")

// PrefixLease is an application-owned directory identity, not a way to ask
// the desktop to read a browser-reported absolute path. Callers must create
// it only after the user deliberately chooses a destination for one file.
type PrefixLease struct {
	directory    string
	identity     os.FileInfo
	root         string
	rootIdentity os.FileInfo
}

// NewPrefixLease reserves a fresh, directly controlled directory inside
// the user's approved download folder. It only creates directories; it
// cannot start, pause, alter, remove, or adopt browser work.
func NewPrefixLease(approvedRoot string) (*PrefixLease, error) {
	if runtime.GOOS != "windows" {
		return nil, errPrefixUnsupported
	}
	return newPrefixLease(approvedRoot, lockPrefixParents)
}

type lockPrefixDirectories func(string) (func(), error)

func newPrefixLease(approvedRoot string, lock lockPrefixDirectories) (*PrefixLease, error) {
	if !filepath.IsAbs(approvedRoot) {
		return nil, errPrefixUnsupported
	}
	root := filepath.Clean(approvedRoot)
	unlock, err := lock(root)
	if err != nil {
		return nil, errPrefixUnsupported
	}
	defer unlock()
	identity, err := stableStageDirectory(root)
	if err != nil {
		return nil, errPrefixUnsupported
	}
	buf := make([]byte, 16)
	if _, err := rand.Read(buf); err != nil {
		return nil, errPrefixUnsupported
	}
	dir := filepath.Join(root, ".ywd-browser-stage-"+hex.EncodeToString(buf))
	// Do not accept an unrelated preexisting item even on a collision.
	if err := os.Mkdir(dir, 0700); err != nil {
		return nil, errPrefixUnsupported
	}
	info, err := stableStageDirectory(dir)
	if err != nil {
		return nil, errPrefixUnsupported
	}
	return &PrefixLease{directory: dir, identity: info, root: root, rootIdentity: identity}, nil
}

func stableStageDirectory(dir string) (os.FileInfo, error) {
	st, err := os.Lstat(dir)
	if err != nil || !st.IsDir() || st.Mode()&(os.ModeSymlink|os.ModeIrregular) != 0 {
		return nil, errPrefixUnsupported
	}
	return st, nil
}

// DownloadBoundary is the only destination this lease can observe. The
// native browser plan must use the exact relative path, or deliberate
// Save As to the exact app-owned path, preserving ordinary Chrome rules.
func (l *PrefixLease) DownloadBoundary() (relative, absolute string) {
	if l == nil || l.identity == nil {
		return "", ""
	}
	return filepath.ToSlash(filepath.Join(filepath.Base(l.directory), stagedBrowserName)), filepath.Join(l.directory, stagedBrowserName)
}

// HeldPrefixEvidence is exact synchronized browser ownership information.
// Filename is compared to the expected destination and never opened.
// Reporter must be an authenticated same-profile Chrome mediator. Windows
// Chrome progress bytes are deliberately not part of this proof.
type HeldPrefixEvidence struct {
	Browser          BrowserIdentity
	DownloadID       int64
	Filename         string
	VerifiedPausedAt time.Time
}

// IndependentPrefixPin comes from trusted independent publisher metadata,
// never from hashing the untrusted partial itself. A full-file checksum
// alone is not evidence that a partial prefix is correct.
type IndependentPrefixPin struct {
	FileSize, PrefixSize int64
	FullSHA256           [sha256.Size]byte
	PrefixSHA256         [sha256.Size]byte
}

// VerifiedHeldPrefix identifies only a private copy of verified prefix data.
// It is NOT proof that the browser's network sent no further bytes, and must
// never authorize cancellation, replay, or committing to the scheduler.
type VerifiedHeldPrefix struct {
	Size      int64
	SHA256    [sha256.Size]byte
	stageFile string
	scope     Candidate
	sealedPin IndependentPrefixPin
}

type openHeldPrefix func(string) (*os.File, error)

// CopyVerifiedHeldPrefix examines only the exact expected browser partial
// inside this lease. This operation never touches browser ownership.
func (l *PrefixLease) CopyVerifiedHeldPrefix(ctx context.Context, candidate Candidate,
	held HeldPrefixEvidence, pin IndependentPrefixPin) (VerifiedHeldPrefix, error) {
	const noAction = "browser source pin mismatch"
	if !candidate.PreparedFor(time.Now().UTC(), held.Browser, held.DownloadID) ||
		candidate.Size != pin.FileSize || candidate.SHA256 != pin.FullSHA256 {
		return VerifiedHeldPrefix{}, errors.New(noAction)
	}
	verified, err := l.copyHeldPrefix(ctx, time.Now().UTC(), held, pin, lockPrefixParents, openStableBrowserPrefix)
	if err == nil {
		verified.scope = candidate
		verified.sealedPin = pin
	}
	return verified, err
}

// HeldPrefixObservation is only the byte count on the exact browser partial
// under an exclusive read snapshot; it is not Chrome progress, trusted
// content, or a zero-duplicate network claim.
type HeldPrefixObservation struct {
	Size      int64
	Available bool
}

type lockedBrowserPrefix struct {
	file   *os.File
	path   string
	info   os.FileInfo
	unlock func()
}

func (s lockedBrowserPrefix) Close() {
	_ = s.file.Close()
	s.unlock()
}

func (s lockedBrowserPrefix) same() bool {
	after, err := os.Lstat(s.path)
	return err == nil && os.SameFile(s.info, after) && after.Size() == s.info.Size() &&
		after.ModTime().Equal(s.info.ModTime())
}

// ObserveHeldPrefix never reads any bytes. It measures the exact file length
// from one OS read-only snapshot, keeping Chrome's file untouched. A
// trusted controller must have verified the pause separately.
func (l *PrefixLease) ObserveHeldPrefix(held HeldPrefixEvidence) HeldPrefixObservation {
	return l.observeHeldPrefix(time.Now().UTC(), held, lockPrefixParents, openStableBrowserPrefix)
}

func (l *PrefixLease) observeHeldPrefix(now time.Time, held HeldPrefixEvidence, lock lockPrefixDirectories, open openHeldPrefix) HeldPrefixObservation {
	source, err := l.lockHeldPrefix(now, held, lock, open)
	if err != nil {
		return HeldPrefixObservation{}
	}
	defer source.Close()
	return HeldPrefixObservation{Size: source.info.Size(), Available: source.same()}
}

func (l *PrefixLease) lockHeldPrefix(now time.Time, held HeldPrefixEvidence,
	lock lockPrefixDirectories, open openHeldPrefix) (lockedBrowserPrefix, error) {
	var zero lockedBrowserPrefix
	_, expected := l.DownloadBoundary()
	age := now.Sub(held.VerifiedPausedAt)
	if expected == "" || held.Filename == "" || !filepath.IsAbs(held.Filename) ||
		!sameBrowserPrefixPath(expected, held.Filename) || held.Browser.Instance == "" || held.Browser.Profile == "" ||
		held.DownloadID < 0 || held.VerifiedPausedAt.IsZero() || age < 0 || age > maxPauseEvidenceAge {
		return zero, errPrefixUnsupported
	}
	unlock, err := lock(l.directory)
	if err != nil {
		return zero, errPrefixUnsupported
	}
	keep := false
	defer func() {
		if !keep {
			unlock()
		}
	}()
	root, err := stableStageDirectory(l.root)
	if err != nil || !os.SameFile(root, l.rootIdentity) {
		return zero, errPrefixUnsupported
	}
	dir, err := stableStageDirectory(l.directory)
	if err != nil || !os.SameFile(dir, l.identity) {
		return zero, errPrefixUnsupported
	}
	// Chrome doesn't attest this path for every version or safety state.
	// Only the documented fixture layout is considered, never a scan or
	// fallback to arbitrary Unconfirmed files.
	partial := expected + ".crdownload"
	before, err := os.Lstat(partial)
	if err != nil || !before.Mode().IsRegular() {
		return zero, errPrefixUnsupported
	}
	source, err := open(partial)
	if err != nil {
		return zero, errPrefixUnsupported
	}
	opened, err := source.Stat()
	if err != nil || !opened.Mode().IsRegular() || !os.SameFile(before, opened) ||
		opened.Size() != before.Size() || !opened.ModTime().Equal(before.ModTime()) {
		_ = source.Close()
		return zero, errPrefixUnsupported
	}
	keep = true
	return lockedBrowserPrefix{source, partial, opened, unlock}, nil
}

func (l *PrefixLease) copyHeldPrefix(ctx context.Context, now time.Time, held HeldPrefixEvidence,
	pin IndependentPrefixPin, lock lockPrefixDirectories, open openHeldPrefix) (VerifiedHeldPrefix, error) {
	var zero VerifiedHeldPrefix
	if pin.FileSize <= 0 || pin.PrefixSize <= 0 || pin.PrefixSize >= pin.FileSize || pin.PrefixSize > maxHeldPrefix ||
		pin.FullSHA256 == ([sha256.Size]byte{}) || pin.PrefixSHA256 == ([sha256.Size]byte{}) {
		return zero, errPrefixUnsupported
	}
	snapshot, err := l.lockHeldPrefix(now, held, lock, open)
	if err != nil {
		return zero, err
	}
	defer snapshot.Close()
	if snapshot.info.Size() != pin.PrefixSize {
		return zero, errPrefixUnsupported
	}

	temp, err := os.CreateTemp(l.directory, ".native-prefix-")
	if err != nil {
		return zero, errPrefixUnsupported
	}
	defer os.Remove(temp.Name())
	defer temp.Close()
	hash := sha256.New()
	count, err := io.CopyN(io.MultiWriter(temp, hash), boundedPrefixReader{ctx, snapshot.file}, pin.PrefixSize)
	if err != nil || count != pin.PrefixSize {
		return zero, errPrefixUnsupported
	}
	var checksum [sha256.Size]byte
	copy(checksum[:], hash.Sum(nil))
	if checksum != pin.PrefixSHA256 {
		return zero, errPrefixIntegrity
	}
	if !snapshot.same() || ctx.Err() != nil {
		return zero, errPrefixUnsupported
	}

	if err := temp.Sync(); err != nil {
		return zero, errPrefixUnsupported
	}
	if err := temp.Close(); err != nil {
		return zero, errPrefixUnsupported
	}
	target := filepath.Join(l.directory, "native-prefix.held")
	if err := os.Link(temp.Name(), target); err != nil {
		return zero, errPrefixUnsupported
	}
	return VerifiedHeldPrefix{Size: count, SHA256: checksum, stageFile: target}, nil
}

func sameBrowserPrefixPath(expected, observed string) bool {
	if filepath.Clean(observed) != observed {
		return false
	}
	if runtime.GOOS == "windows" {
		return strings.EqualFold(expected, observed)
	}
	return expected == observed
}

type boundedPrefixReader struct {
	ctx context.Context
	r   io.Reader
}

func (r boundedPrefixReader) Read(p []byte) (int, error) {
	if err := r.ctx.Err(); err != nil {
		return 0, err
	}
	return r.r.Read(p)
}
