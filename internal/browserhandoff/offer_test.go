package browserhandoff

import (
	"strings"
	"testing"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/browserinbox"
	"github.com/kavianpcx/You-Want-Download/internal/browsersetup"
)

func TestDesktopIssuesOnlySealedMatchingObservation(t *testing.T) {
	root := t.TempDir()
	t.Setenv("APPDATA", root)
	t.Setenv("XDG_CONFIG_HOME", root)
	t.Setenv("HOME", root)
	const tx = "e1287da7-1866-4174-90ed-ad4390b31606"
	peer := browsersetup.NativeHandoffPeer{Browser: "chromium", PID: 12, Started: 24}
	key := strings.Repeat("da", 32)
	e := knownArtifact()
	actual := time.Now().UTC()
	delta := actual.Sub(e.now)
	e.now = actual
	e.d.Started = e.d.Started.Add(delta)
	e.q.Time = e.q.Time.Add(delta)
	e.p.At = e.p.At.Add(delta)
	e.r.At = e.r.At.Add(delta)
	e.d.Browser = IdentityForPeer(peer, key)
	e.c.Browser, e.q.Browser = e.d.Browser, e.d.Browser
	c, status := AssessReplay(e.now, e.c, e.a, e.d, e.q, e.p, e.r)
	if status != MayPrepare {
		t.Fatal(status)
	}
	nonce, digest, err := IssueApprovedObservation(peer, key, tx, e.d.ID, c)
	if err != nil {
		t.Fatal(err)
	}
	claim := browserinbox.HandoffOfferClaim{Nonce: nonce, ProfileKey: key, Transaction: tx, ArtifactFingerprint: digest, DownloadID: e.d.ID}
	if !browserinbox.MatchHandoffOffer(peer, claim) {
		t.Fatal("sealed application offer did not match its exact IPC scope")
	}
	for _, bad := range []Candidate{{}, {URL: c.URL, ETag: c.ETag, Size: c.Size, SHA256: c.SHA256}} {
		if _, _, err := IssueApprovedObservation(peer, key, tx, e.d.ID, bad); err == nil {
			t.Fatal("unsealed candidate issued")
		}
	}
	c.Size++
	if _, _, err := IssueApprovedObservation(peer, key, tx, e.d.ID, c); err == nil {
		t.Fatal("mutated pin issued")
	}
}
