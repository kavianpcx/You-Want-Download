package browserhandoff

import (
	"encoding/hex"
	"net/http"
	"strconv"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/browserinbox"
)

// PreparePairedReplay converts only the native mediator's opaque authenticated
// record. It is not a generic JSON bridge or a HEAD on arbitrary user/website
// URLs. The collector supplies a minimized positive metadata attestation;
// no browser request header values represented the decision.
func IdentityForAuthenticatedReplay(verified browserinbox.AuthenticatedReplay) BrowserIdentity {
	in, _, _, _, ok := verified.Details()
	if !ok {
		return BrowserIdentity{}
	}
	return identityForPeerDigest(in.Peer, in.ProfileDigest)
}

func PreparePairedReplay(now time.Time, verified browserinbox.AuthenticatedReplay) (ReplayPlan, Result) {
	in, digest, size, metadata, ok := verified.Details()
	origin, safe := strictPublicURL(in.URL)
	if !ok || !safe {
		return ReplayPlan{}, Untrusted
	}
	artifact := TrustedArtifact{Origin: origin, URL: in.URL, Size: size}
	raw, err := hex.DecodeString(digest)
	if err != nil || len(raw) != len(artifact.SHA256) {
		return ReplayPlan{}, Untrusted
	}
	copy(artifact.SHA256[:], raw)
	identity := IdentityForAuthenticatedReplay(verified)
	return PrepareReplayPlan(now, Consent{Granted: true, Browser: identity, Origin: origin}, artifact,
		DownloadFact{Browser: identity, ID: in.DownloadID, Started: time.UnixMilli(metadata.DownloadAtMS), URL: in.URL,
			FinalURL: in.URL, State: metadata.BrowsingState, Danger: "safe"},
		RequestFact{Browser: identity, DownloadID: in.DownloadID, RequestID: in.Transaction, Time: time.UnixMilli(metadata.RequestAtMS),
			URL: in.URL, Method: http.MethodGet, AllHeaders: true, ExactBinding: true},
		ResponseFact{RequestID: in.Transaction, At: time.UnixMilli(metadata.ResponseAtMS), Status: http.StatusOK,
			Headers: http.Header{"ETag": {metadata.ETag}, "Content-Length": {strconv.FormatInt(metadata.Size, 10)}}})
}
