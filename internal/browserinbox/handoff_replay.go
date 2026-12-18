package browserinbox

import (
	"encoding/json"
	"errors"
	"io"
	"os"
	"path/filepath"
	"strings"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/browsersetup"
)

const replayEvidenceAge = 30 * time.Second

var errHandoffReplay = errors.New("no fresh protected browser evidence; the browser remains in control")

type reviewedArtifactPin struct {
	URL    string
	SHA256 string
	Size   int64
}

// BrowserReplayMetadata is the minimized exact response attestation from
// the sealed Chromium collector. It never contains an arbitrary URL,
// request/response headers, cookies, approval, or a request to cancel.
type BrowserReplayMetadata struct {
	ETag          string `json:"etag"`
	Size          int64  `json:"size"`
	RequestAtMS   int64  `json:"requestAtMs"`
	ResponseAtMS  int64  `json:"responseAtMs"`
	DownloadAtMS  int64  `json:"downloadAtMs"`
	ObservedAtMS  int64  `json:"observedAtMs"`
	BrowsingState string `json:"state"`
}

type BrowserReplayMessage struct {
	Claim    HandoffOfferClaim     `json:"claim"`
	Metadata BrowserReplayMetadata `json:"metadata"`
}

type AuthenticatedReplay struct {
	intake   BrowserIntake
	digest   string
	size     int64
	metadata BrowserReplayMetadata
	received time.Time
}

// Details discloses a copy of the exact native scope, not a way to mint
// authenticated facts. Only a matched on-disk mediator receipt constructs it.
func (a AuthenticatedReplay) Details() (BrowserIntake, string, int64, BrowserReplayMetadata, bool) {
	return a.intake, a.digest, a.size, a.metadata, !a.received.IsZero()
}

type replayEvidenceRecord struct {
	Metadata BrowserReplayMetadata
	Received time.Time
}

func (m BrowserReplayMetadata) valid(now time.Time, size int64) bool {
	if m.Size != size || size < 1 || m.BrowsingState != "in_progress" || len(m.ETag) < 3 || len(m.ETag) > 256 ||
		m.ETag[0] != '"' || m.ETag[len(m.ETag)-1] != '"' || strings.ContainsFunc(m.ETag[1:len(m.ETag)-1], func(r rune) bool { return r <= 32 || r >= 127 || r == '"' }) {
		return false
	}
	for _, stamp := range []int64{m.RequestAtMS, m.ResponseAtMS, m.DownloadAtMS, m.ObservedAtMS} {
		age := now.Sub(time.UnixMilli(stamp))
		if stamp <= 0 || age < 0 || age > replayEvidenceAge {
			return false
		}
	}
	return m.RequestAtMS <= m.ResponseAtMS && m.ResponseAtMS <= m.ObservedAtMS && m.DownloadAtMS <= m.ObservedAtMS
}

func evidenceFile(path string, value any) error {
	file, err := os.Open(path)
	if err != nil {
		return err
	}
	defer file.Close()
	st, err := file.Stat()
	if err != nil || !st.Mode().IsRegular() || st.Size() > offerMaxBytes {
		return errHandoffReplay
	}
	data, err := io.ReadAll(io.LimitReader(file, offerMaxBytes+1))
	if err != nil || len(data) > offerMaxBytes || json.Unmarshal(data, value) != nil {
		return errHandoffReplay
	}
	return nil
}

func readReplayEvidence(path string) (replayEvidenceRecord, error) {
	var r replayEvidenceRecord
	st, err := os.Lstat(path)
	if err != nil || !st.Mode().IsRegular() {
		return r, errHandoffReplay
	}
	err = evidenceFile(path, &r)
	return r, err
}

func observedOfferPath(path string) bool {
	marker, err := os.Lstat(path + ".seen")
	return err == nil && marker.Mode().IsRegular() && marker.Size() == 0
}

func recordBrowserReplay(now time.Time, peer browsersetup.NativeHandoffPeer, req BrowserReplayMessage) error {
	if !matchHandoffOffer(now, peer, req.Claim) {
		return errHandoffReplay
	}
	dir, err := offerDirectory(false)
	if err != nil {
		return errHandoffReplay
	}
	path := filepath.Join(dir, digestOfferField(req.Claim.Nonce)+".json")
	record, err := readHandoffOffer(path)
	if err != nil || record.DesktopPin == nil || !observedOfferPath(path) ||
		!req.Metadata.valid(now, record.DesktopPin.Size) {
		return errHandoffReplay
	}
	path += ".replay"
	value := replayEvidenceRecord{req.Metadata, now}
	if err := publishOfferRecord(dir, path, value, offerMaxBytes); err != nil {
		if old, readErr := readReplayEvidence(path); readErr == nil && old.Metadata == req.Metadata {
			return nil
		}
		return errHandoffReplay
	}
	return nil
}

// RecordBrowserReplay expects live OS attribution from the native host.
// The received fact cannot create a desktop consent or authorize network.
func RecordBrowserReplay(peer browsersetup.NativeHandoffPeer, req BrowserReplayMessage) error {
	return recordBrowserReplay(time.Now().UTC(), peer, req)
}

// ReadApprovedReplay ties the UI's exact stored offer to the same live
// browser item, independently entered pin, and one unexpired native fact.
func ReadApprovedReplay(browser, code, nonce, fingerprint string) (AuthenticatedReplay, error) {
	return readApprovedReplay(time.Now().UTC(), browser, code, nonce, fingerprint, browsersetup.IsLiveNativeHandoffPeer)
}

func readApprovedReplay(now time.Time, browser, code, nonce, fingerprint string, live func(browsersetup.NativeHandoffPeer) bool) (AuthenticatedReplay, error) {
	var zero AuthenticatedReplay
	if !fingerprintPattern.MatchString(nonce) || !fingerprintPattern.MatchString(fingerprint) {
		return zero, errHandoffReplay
	}
	intake, err := lookupBrowserIntake(now, browser, code, live)
	if err != nil {
		return zero, errHandoffReplay
	}
	dir, err := offerDirectory(false)
	if err != nil {
		return zero, errHandoffReplay
	}
	path := filepath.Join(dir, digestOfferField(nonce)+".json")
	offer, err := readHandoffOffer(path)
	if err != nil || offer.DesktopPin == nil || offer.Peer != intake.Peer || offer.ProfileDigest != intake.ProfileDigest ||
		offer.Transaction != intake.Transaction || offer.DownloadID != intake.DownloadID ||
		offer.ArtifactFingerprint != fingerprint || offer.DesktopPin.URL != intake.URL || !now.Before(offer.Expires) ||
		offer.Expires.After(now.Add(offerLifetime)) || !observedOfferPath(path) {
		return zero, errHandoffReplay
	}
	replay, err := readReplayEvidence(path + ".replay")
	if err != nil || replay.Received.IsZero() || replay.Received.After(now) || now.Sub(replay.Received) > replayEvidenceAge ||
		!replay.Metadata.valid(now, offer.DesktopPin.Size) {
		return zero, errHandoffReplay
	}
	return AuthenticatedReplay{intake, offer.DesktopPin.SHA256, offer.DesktopPin.Size, replay.Metadata, replay.Received}, nil
}
