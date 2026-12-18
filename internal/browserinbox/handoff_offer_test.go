package browserinbox

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/browsersetup"
)

func TestOfferObservationScopeAndExpiry(t *testing.T) {
	isolateReceipts(t)
	now := time.Now().UTC()
	peer := browsersetup.NativeHandoffPeer{Browser: "real", PID: 2, Started: 3}
	profile := strings.Repeat("ab", 32)
	req := HandoffOfferClaim{ProfileKey: profile, Transaction: "e1287da7-1866-4174-90ed-ad4390b31606",
		ArtifactFingerprint: strings.Repeat("da", 32), DownloadID: 19}
	var err error
	req.Nonce, err = issueHandoffOffer(now, peer, profile, req.Transaction, req.ArtifactFingerprint, req.DownloadID)
	if err != nil {
		t.Fatal(err)
	}
	if !matchHandoffOffer(now, peer, req) || !matchHandoffOffer(now.Add(time.Second), peer, req) {
		t.Fatal("exact live scope failed on first observation or read-only replay")
	}
	for name, modify := range map[string]func(*HandoffOfferClaim){
		"profile":     func(r *HandoffOfferClaim) { r.ProfileKey = strings.Repeat("dd", 32) },
		"nonce":       func(r *HandoffOfferClaim) { r.Nonce = strings.Repeat("dd", 32) },
		"id":          func(r *HandoffOfferClaim) { r.DownloadID++ },
		"artifact":    func(r *HandoffOfferClaim) { r.ArtifactFingerprint = strings.Repeat("dd", 32) },
		"transaction": func(r *HandoffOfferClaim) { r.Transaction = "e1287da7-1866-4174-90ed-ad4390b31607" },
	} {
		mismatch := req
		modify(&mismatch)
		if matchHandoffOffer(now, peer, mismatch) {
			t.Fatalf("bad %s matched", name)
		}
	}
	for _, impostor := range []browsersetup.NativeHandoffPeer{
		{}, {Browser: peer.Browser, PID: peer.PID, Started: peer.Started + 1}, {Browser: "foreign", PID: peer.PID, Started: peer.Started},
	} {
		if matchHandoffOffer(now, impostor, req) {
			t.Fatalf("foreign live peer matched: %#v", impostor)
		}
	}
	if matchHandoffOffer(now.Add(offerLifetime), peer, req) {
		t.Fatal("expired nonce matched")
	}
	dir, err := offerDirectory(false)
	if err != nil {
		t.Fatal(err)
	}
	data, err := os.ReadFile(filepath.Join(dir, digestOfferField(req.Nonce)+".json"))
	if err != nil || strings.Contains(string(data), req.Nonce) || strings.Contains(string(data), profile) {
		t.Fatalf("plain capability appeared in disk receipt: %v", err)
	}
	if links, err := Take(); err != nil || len(links) != 0 {
		t.Fatalf("observing an offer cannot queue a legacy link: %q, %v", links, err)
	}
}

func TestOfferStorageIsBoundedAndExpiryPruned(t *testing.T) {
	isolateReceipts(t)
	now := time.Now().UTC()
	peer := browsersetup.NativeHandoffPeer{Browser: "real", PID: 2, Started: 3}
	profile, digest := strings.Repeat("ca", 32), strings.Repeat("da", 32)
	for i := 0; i < offerLimit; i++ {
		if _, err := issueHandoffOffer(now, peer, profile, handoffRequest(i).ID, digest, int64(i)); err != nil {
			t.Fatal(err)
		}
	}
	if _, err := issueHandoffOffer(now, peer, profile, handoffRequest(offerLimit).ID, digest, 50); err == nil {
		t.Fatal("full offer store did not fail closed")
	}
	if _, err := issueHandoffOffer(now.Add(offerLifetime), peer, profile, handoffRequest(offerLimit).ID, digest, 50); err != nil {
		t.Fatalf("expired offer store was not reclaimed: %v", err)
	}
}
