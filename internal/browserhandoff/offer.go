package browserhandoff

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/browserinbox"
	"github.com/kavianpcx/You-Want-Download/internal/browsersetup"
)

// IdentityForPeer constructs the exact scoped identity for eligibility
// evaluation. ProfileKey must be a secret known to one extension profile's
// private session, not data accepted from a web page.
func IdentityForPeer(peer browsersetup.NativeHandoffPeer, privateProfileKey string) BrowserIdentity {
	hash := sha256.Sum256([]byte(privateProfileKey))
	return identityForPeerDigest(peer, hex.EncodeToString(hash[:]))
}
func identityForPeerDigest(peer browsersetup.NativeHandoffPeer, digest string) BrowserIdentity {
	return BrowserIdentity{Instance: fmt.Sprintf("%s:%d:%d", peer.Browser, peer.PID, peer.Started), Profile: digest}
}

// IssueApprovedObservation is an in-process desktop-only operation. Frontend
// and browser IPC cannot call it. A trusted controller calls it after an
// explicit user action, using the sealed candidate from actual observations.
// Its nonce only acknowledges an exact observation; not approval to cancel.
func IssueApprovedObservation(peer browsersetup.NativeHandoffPeer, privateProfileKey, transaction string,
	id int64, source Candidate) (nonce, fingerprint string, err error) {
	if !peer.Valid() || !source.PreparedFor(time.Now().UTC(), IdentityForPeer(peer, privateProfileKey), id) {
		return "", "", errors.New("no bindable browser candidate")
	}
	// The receipt binds the entire approved representation, not a bare URL
	// that might be echoed for a different version or another download.
	exact, err := json.Marshal([]any{source.URL, source.ETag, source.Size, source.Digest()})
	if err != nil {
		return "", "", err
	}
	digest := sha256.Sum256(exact)
	fingerprint = hex.EncodeToString(digest[:])
	nonce, err = browserinbox.IssueHandoffOffer(peer, privateProfileKey, transaction, fingerprint, id)
	if err != nil {
		return "", "", err
	}
	return nonce, fingerprint, nil
}
