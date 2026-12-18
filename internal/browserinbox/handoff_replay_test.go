package browserinbox

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/browsersetup"
)

func TestPairedReplayBoundToIndependentlyApprovedActiveArtifact(t *testing.T) {
	isolateReceipts(t)
	now := time.Now().UTC()
	peer := browsersetup.NativeHandoffPeer{Browser: "chromium", PID: 12, Started: 24}
	actual := func(a browsersetup.NativeHandoffPeer) bool { return a == peer }
	packet := HandoffIntake{Code: strings.Repeat("da", 32), ProfileKey: strings.Repeat("aa", 32),
		Transaction: "e1287da7-1866-4174-90ed-ad4390b31606", DownloadID: 19, URL: "https://publisher.example/sample.bin"}
	if err := recordBrowserIntake(now, peer, packet); err != nil {
		t.Fatal(err)
	}
	in, err := lookupBrowserIntake(now, peer.Browser, packet.Code, actual)
	if err != nil {
		t.Fatal(err)
	}
	digest := "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
	nonce, fingerprint, err := issueReviewedIntakeObservation(now, in, digest, 3, actual)
	if err != nil {
		t.Fatal(err)
	}
	claim := HandoffOfferClaim{Nonce: nonce, ProfileKey: packet.ProfileKey, Transaction: packet.Transaction,
		ArtifactFingerprint: fingerprint, DownloadID: packet.DownloadID}
	m := BrowserReplayMetadata{ETag: `"pinned"`, Size: 3, RequestAtMS: now.Add(-4 * time.Second).UnixMilli(),
		DownloadAtMS: now.Add(-3 * time.Second).UnixMilli(), ResponseAtMS: now.Add(-2 * time.Second).UnixMilli(),
		ObservedAtMS: now.Add(-time.Second).UnixMilli(), BrowsingState: "in_progress"}
	req := BrowserReplayMessage{claim, m}
	if err := recordBrowserReplay(now, peer, req); err == nil {
		t.Fatal("unobserved claim recorded")
	}
	if !observeHandoffOffer(now, peer, claim) {
		t.Fatal("exact browser did not observe approved offer")
	}
	for _, alter := range []func(*BrowserReplayMessage){
		func(a *BrowserReplayMessage) { a.Claim.ProfileKey = strings.Repeat("ff", 32) },
		func(a *BrowserReplayMessage) { a.Claim.DownloadID++ },
		func(a *BrowserReplayMessage) { a.Metadata.BrowsingState = "complete" },
		func(a *BrowserReplayMessage) { a.Metadata.ObservedAtMS = now.Add(time.Hour).UnixMilli() },
		func(a *BrowserReplayMessage) { a.Metadata.RequestAtMS = now.Add(-time.Hour).UnixMilli() },
		func(a *BrowserReplayMessage) { a.Metadata.RequestAtMS = a.Metadata.ResponseAtMS + 1 },
		func(a *BrowserReplayMessage) { a.Metadata.Size++ },
		func(a *BrowserReplayMessage) { a.Metadata.ETag = `W/"weak"` },
	} {
		bad := req
		alter(&bad)
		if err := recordBrowserReplay(now, peer, bad); err == nil {
			t.Fatalf("invalid proof accepted: %v", bad.Metadata)
		}
	}
	if err := recordBrowserReplay(now, peer, req); err != nil {
		t.Fatal(err)
	}
	if err := recordBrowserReplay(now.Add(time.Second), peer, req); err != nil {
		t.Fatal("lost response replay:", err)
	}
	bad := req
	bad.Metadata.ETag = `"changed"`
	if err := recordBrowserReplay(now.Add(time.Second), peer, bad); err == nil {
		t.Fatal("different proof overwrote durable observation")
	}
	for _, badCode := range []string{"unrelated", strings.Repeat("d1", 32)} {
		if _, err := readApprovedReplay(now, peer.Browser, badCode, nonce, fingerprint, actual); err == nil {
			t.Fatal("unpaired desktop request loaded proof")
		}
	}
	if _, err := readApprovedReplay(now, "chrome", packet.Code, nonce, fingerprint, actual); err == nil {
		t.Fatal("different browser selected")
	}
	if _, err := readApprovedReplay(now, peer.Browser, packet.Code, nonce, fingerprint, func(browsersetup.NativeHandoffPeer) bool { return false }); err == nil {
		t.Fatal("stale process accepted")
	}
	got, err := readApprovedReplay(now, peer.Browser, packet.Code, nonce, fingerprint, actual)
	intake, sha, size, plain, ok := got.Details()
	if err != nil || !ok || intake != in || sha != digest || size != 3 || plain != m {
		t.Fatalf("scope/pin mismatch: %+v %v", got, err)
	}
	if _, err := readApprovedReplay(now.Add(time.Minute), peer.Browser, packet.Code, nonce, fingerprint, actual); err == nil {
		t.Fatal("stale browser proof usable")
	}
	dir, err := offerDirectory(false)
	if err != nil {
		t.Fatal(err)
	}
	raw, err := os.ReadFile(filepath.Join(dir, digestOfferField(nonce)+".json.replay"))
	if err != nil || strings.Contains(string(raw), packet.ProfileKey) || strings.Contains(string(raw), packet.URL) {
		t.Fatal("minimized record stored unnecessary data")
	}
	if links, err := Take(); err != nil || len(links) != 0 {
		t.Fatal("browser evidence created runnable work")
	}
}
