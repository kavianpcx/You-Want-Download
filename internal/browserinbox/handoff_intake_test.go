package browserinbox

import (
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"testing"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/browsersetup"
)

func TestVerifiedDesktopIntakeProducesOneScopedObservation(t *testing.T) {
	isolateReceipts(t)
	now := time.Now().UTC()
	peer := browsersetup.NativeHandoffPeer{Browser: "chromium", PID: 12, Started: 24}
	actual := func(a browsersetup.NativeHandoffPeer) bool { return a == peer }
	packet := HandoffIntake{Code: strings.Repeat("da", 32), ProfileKey: strings.Repeat("aa", 32),
		Transaction: "e1287da7-1866-4174-90ed-ad4390b31606", DownloadID: 19, URL: "https://publisher.example/sample.bin"}
	if err := recordBrowserIntake(now, peer, packet); err != nil {
		t.Fatal(err)
	}
	if err := recordBrowserIntake(now, peer, packet); err != nil {
		t.Fatal("same authenticated intake replay failed", err)
	}
	wrong := packet
	wrong.DownloadID++
	if err := recordBrowserIntake(now, peer, wrong); err == nil {
		t.Fatal("changed download accepted for old code")
	}
	if _, err := lookupBrowserIntake(now, "edge", packet.Code, actual); err == nil {
		t.Fatal("wrong selected browser accepted")
	}
	if _, err := lookupBrowserIntake(now, peer.Browser, packet.Code, func(browsersetup.NativeHandoffPeer) bool { return false }); err == nil {
		t.Fatal("stale live process accepted")
	}
	intake, err := lookupBrowserIntake(now, peer.Browser, packet.Code, actual)
	if err != nil || intake.URL != packet.URL {
		t.Fatalf("lookup: %#v %v", intake, err)
	}
	if _, _, err := issueReviewedIntakeObservation(now, intake, strings.Repeat("0", 64), 1, actual); err == nil {
		t.Fatal("unverified pin accepted")
	}
	pin := "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
	nonce, fingerprint, err := issueReviewedIntakeObservation(now, intake, pin, 3, actual)
	if err != nil {
		t.Fatal(err)
	}
	claim := HandoffOfferClaim{Nonce: nonce, ProfileKey: packet.ProfileKey, Transaction: packet.Transaction, DownloadID: packet.DownloadID, ArtifactFingerprint: fingerprint}
	bad := claim
	bad.ProfileKey = strings.Repeat("fb", 32)
	if observeHandoffOffer(now, peer, bad) {
		t.Fatal("other profile claimed explicit review")
	}
	if !observeHandoffOffer(now, peer, claim) || !observeHandoffOffer(now.Add(time.Second), peer, claim) {
		t.Fatal("exact approved record not observed or replay falsely failed")
	}
	dir, err := offerDirectory(false)
	if err != nil {
		t.Fatal(err)
	}
	markers, err := filepath.Glob(filepath.Join(dir, "*.seen"))
	if err != nil || len(markers) != 1 {
		t.Fatalf("offer observation not stored exactly once: %v %v", markers, err)
	}
	if raw, err := os.ReadFile(markers[0]); err != nil || len(raw) != 0 {
		t.Fatal("scope secrets were unexpected in use marker")
	}
	if _, err := lookupBrowserIntake(now.Add(intakeTTL), peer.Browser, packet.Code, actual); err == nil {
		t.Fatal("expired intake accepted")
	}
	if links, err := Take(); err != nil || len(links) != 0 {
		t.Fatal("intake or approval queued a transfer", links, err)
	}
}

func TestBrowserArtifactRejectsUnsafeLiterals(t *testing.T) {
	for _, bad := range []string{"http://127.0.0.1/p", "https://127.0.0.1/f", "https://p.example/a?token=x",
		"https://u@p.example/a", "https://p.local/a", "https://p.example:8443/a", "https://p.example/a#private",
		"file:///a", "https://p.example/%2f"} {
		if BrowserArtifactURL(bad) {
			t.Fatalf("unsafe intake URL accepted: %s", bad)
		}
	}
	if !BrowserArtifactURL("https://publisher.example/release.zip") {
		t.Fatal("public exact URL rejected")
	}
}

func TestBrowserIntakeUsesFixedAtomicSlots(t *testing.T) {
	isolateReceipts(t)
	peer := browsersetup.NativeHandoffPeer{Browser: "chromium", PID: 12, Started: 24}
	now := time.Unix(1_800_000_100, 0).UTC()
	ok := 0
	for i := 0; i < 256; i++ {
		code := digestOfferField(strconv.Itoa(i))
		p := HandoffIntake{Code: code, ProfileKey: strings.Repeat("da", 32), Transaction: "e1287da7-1866-4174-90ed-ad4390b31606",
			DownloadID: int64(i), URL: "https://publisher.example/sample.zip"}
		if recordBrowserIntake(now, peer, p) == nil {
			ok++
		}
	}
	if ok == 0 || ok > intakeSlots {
		t.Fatalf("unbounded native browser intake: %d", ok)
	}
	dir, err := intakeDir(false)
	if err != nil {
		t.Fatal(err)
	}
	files, err := os.ReadDir(dir)
	if err != nil || len(files) != ok {
		t.Fatalf("unexpected fixed intake store: %d %v", len(files), err)
	}
}
