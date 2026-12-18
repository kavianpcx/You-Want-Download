package browserinbox

import (
	"crypto/rand"
	"crypto/sha256"
	"crypto/subtle"
	"encoding/hex"
	"encoding/json"
	"errors"
	"io"
	"os"
	"path/filepath"
	"strings"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/browsersetup"
)

const offerLifetime = 90 * time.Second
const offerLimit = 12
const offerMaxBytes = 2048

var errHandoffOffer = errors.New("browser handoff offer is not available")

// HandoffOfferClaim is the whole browser-facing schema. The claim contains
// neither an approval nor a browser lifecycle assertion. ProfileKey must be
// an extension-generated, per-profile session capability that is never
// accepted from web pages. Nonce is issued by the desktop and bound to that
// exact profile, browser process generation, download and artifact.
type HandoffOfferClaim struct {
	Nonce               string `json:"nonce"`
	ProfileKey          string `json:"profileKey"`
	Transaction         string `json:"transaction"`
	DownloadID          int64  `json:"downloadId"`
	ArtifactFingerprint string `json:"artifactFingerprint"`
}

type handoffOffer struct {
	Peer                browsersetup.NativeHandoffPeer
	ProfileDigest       string
	Transaction         string
	DownloadID          int64
	ArtifactFingerprint string
	Expires             time.Time
	DesktopPin          *reviewedArtifactPin `json:"desktopPin,omitempty"`
}

// IssueHandoffOffer is a desktop-owned entry point. The caller must pass a
// previously observed exact peer, explicit user-approved intent in the
// desktop and fingerprint of its independently pinned artifact. The issued
// token only authenticates observation, not a transfer decision. No native
// host/browser JSON is allowed to invoke this entry point.
func IssueHandoffOffer(peer browsersetup.NativeHandoffPeer, profileKey, transaction, artifactFingerprint string, id int64) (string, error) {
	return issueHandoffOffer(time.Now().UTC(), peer, profileKey, transaction, artifactFingerprint, id)
}

func digestOfferField(value string) string {
	x := sha256.Sum256([]byte(value))
	return hex.EncodeToString(x[:])
}

func offerDirectory(create bool) (string, error) {
	base, err := folder(create)
	if err != nil {
		return "", err
	}
	dir := filepath.Join(base, "handoff-offers")
	if create {
		if err := os.Mkdir(dir, 0700); err != nil && !errors.Is(err, os.ErrExist) {
			return "", err
		}
	}
	st, err := os.Lstat(dir)
	if err != nil || st.Mode()&os.ModeSymlink != 0 || !st.IsDir() {
		return "", errHandoffOffer
	}
	return dir, nil
}

func readHandoffOffer(path string) (handoffOffer, error) {
	var result handoffOffer
	st, err := os.Lstat(path)
	if err != nil || !st.Mode().IsRegular() || st.Size() > offerMaxBytes {
		return result, errHandoffOffer
	}
	f, err := os.Open(path)
	if err != nil {
		return result, errHandoffOffer
	}
	defer f.Close()
	data, err := io.ReadAll(io.LimitReader(f, offerMaxBytes+1))
	if err != nil || len(data) > offerMaxBytes || json.Unmarshal(data, &result) != nil {
		return handoffOffer{}, errHandoffOffer
	}
	return result, nil
}

func issueHandoffOffer(now time.Time, peer browsersetup.NativeHandoffPeer, profileKey, tx, artifactFingerprint string, id int64) (string, error) {
	if !fingerprintPattern.MatchString(profileKey) {
		return "", errHandoffOffer
	}
	return issueHandoffOfferFromDigest(now, peer, digestOfferField(profileKey), tx, artifactFingerprint, id)
}

func issueHandoffOfferFromDigest(now time.Time, peer browsersetup.NativeHandoffPeer, profileDigest, tx, artifactFingerprint string, id int64, desktopPin ...reviewedArtifactPin) (string, error) {

	if !peer.Valid() || !fingerprintPattern.MatchString(profileDigest) || !requestIDPattern.MatchString(tx) ||
		!fingerprintPattern.MatchString(artifactFingerprint) || id < 0 {
		return "", errHandoffOffer
	}
	dir, err := offerDirectory(true)
	if err != nil {
		return "", err
	}
	entries, err := os.ReadDir(dir)
	if err != nil {
		return "", err
	}
	n := 0
	for _, entry := range entries {
		name := entry.Name()
		if !entry.Type().IsRegular() || !strings.HasSuffix(name, ".json") ||
			!fingerprintPattern.MatchString(strings.TrimSuffix(name, ".json")) {
			continue
		}
		p := filepath.Join(dir, name)
		o, err := readHandoffOffer(p)
		if err == nil && !now.Before(o.Expires) && os.Remove(p) == nil {
			_ = os.Remove(p + ".seen")
			_ = os.Remove(p + ".replay")
			continue
		}
		n++
	}
	if n >= offerLimit {
		return "", errHandoffOffer
	}
	value := make([]byte, 32)
	if _, err := rand.Read(value); err != nil {
		return "", err
	}
	nonce := hex.EncodeToString(value)
	path := filepath.Join(dir, digestOfferField(nonce)+".json")
	record := handoffOffer{Peer: peer, ProfileDigest: profileDigest, Transaction: tx, DownloadID: id,
		ArtifactFingerprint: artifactFingerprint, Expires: now.Add(offerLifetime)}
	if len(desktopPin) == 1 {
		record.DesktopPin = &desktopPin[0]
	}
	if err := publishOfferRecord(dir, path, record, offerMaxBytes); err != nil {
		return "", err
	}
	return nonce, nil
}

func publishOfferRecord(dir, path string, record any, cap int) error {
	data, err := json.Marshal(record)
	if err != nil || len(data) > cap {
		return errHandoffOffer
	}
	tmp, err := os.CreateTemp(dir, ".offering-")
	if err != nil {
		return err
	}
	defer os.Remove(tmp.Name())
	_, err = tmp.Write(data)
	if err == nil {
		err = tmp.Sync()
	}
	if closeErr := tmp.Close(); err == nil {
		err = closeErr
	}
	if err != nil {
		return err
	}
	return os.Link(tmp.Name(), path)
}

// MatchHandoffOffer is read-only and idempotent. Positive result means only
// the recipient proved possession of the scoped observation token. It cannot
// reserve a job, mint desktop approval, cancel, or commit a download.
func MatchHandoffOffer(peer browsersetup.NativeHandoffPeer, req HandoffOfferClaim) bool {
	return matchHandoffOffer(time.Now().UTC(), peer, req)
}

func matchHandoffOffer(now time.Time, peer browsersetup.NativeHandoffPeer, req HandoffOfferClaim) bool {
	if !peer.Valid() || !fingerprintPattern.MatchString(req.Nonce) ||
		!fingerprintPattern.MatchString(req.ProfileKey) || !fingerprintPattern.MatchString(req.ArtifactFingerprint) ||
		!requestIDPattern.MatchString(req.Transaction) || req.DownloadID < 0 {
		return false
	}
	dir, err := offerDirectory(false)
	if err != nil {
		return false
	}
	record, err := readHandoffOffer(filepath.Join(dir, digestOfferField(req.Nonce)+".json"))
	if err != nil || !now.Before(record.Expires) || record.Expires.After(now.Add(offerLifetime)) || record.Peer != peer ||
		record.Transaction != req.Transaction || record.DownloadID != req.DownloadID ||
		record.ArtifactFingerprint != req.ArtifactFingerprint {
		return false
	}
	return subtle.ConstantTimeCompare([]byte(record.ProfileDigest), []byte(digestOfferField(req.ProfileKey))) == 1
}

// ObserveHandoffOffer records one bounded positive observation. That one
// durable effect is idempotent on a lost response: exact replays get the
// same result, never a new use or an approval/commit capability.
func ObserveHandoffOffer(peer browsersetup.NativeHandoffPeer, req HandoffOfferClaim) bool {
	return observeHandoffOffer(time.Now().UTC(), peer, req)
}

func observeHandoffOffer(now time.Time, peer browsersetup.NativeHandoffPeer, req HandoffOfferClaim) bool {
	if !matchHandoffOffer(now, peer, req) {
		return false
	}
	dir, err := offerDirectory(false)
	if err != nil {
		return false
	}
	path := filepath.Join(dir, digestOfferField(req.Nonce)+".json.seen")
	marker, err := os.OpenFile(path, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
	if err == nil {
		return marker.Close() == nil
	}
	if !errors.Is(err, os.ErrExist) {
		return false
	}
	stat, err := os.Lstat(path)
	return err == nil && stat.Mode().IsRegular() && stat.Size() == 0
}
