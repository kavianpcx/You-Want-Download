package media_test

// Explicit external-network QA; never part of ordinary offline tests.
// Wikimedia Commons source (c) copyright Blender Foundation | www.bigbuckbunny.org,
// CC BY 3.0 https://creativecommons.org/licenses/by/3.0/ . The file description
// supplies the independent known size and SHA-1; no protected media or account.
// https://commons.wikimedia.org/wiki/File:Big_buck_bunny_ecu.ogv
import (
	"crypto/sha1" // Known publisher checksum is SHA-1, not used as a security signature.
	"crypto/sha256"
	"encoding/hex"
	"github.com/kavianpcx/You-Want-Download/internal/downloader"
	"os"
	"path/filepath"
	"testing"
	"time"
)

func TestIndependentLiveAuthorizedWikimediaTransfer(t *testing.T) {
	if os.Getenv("YWD_QA_LIVE_AUTHORIZED_MEDIA") != "1" {
		t.Skip("explicit authorized network opt-in required")
	}
	for _, name := range []string{"HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"} {
		if os.Getenv(name) != "" {
			t.Skip("configured proxy cannot be bypassed by guarded public media transfer")
		}
	}
	const raw = "https://upload.wikimedia.org/wikipedia/commons/c/c4/Big_buck_bunny_ecu.ogv"
	const bytesExpected = 285750
	const sha1Expected = "31d8175d99a5089cb4e42c26b216ea9888c30029"
	root := t.TempDir()
	dir := filepath.Join(root, "media")
	engine := downloader.New(filepath.Join(root, "downloads.json"), dir)
	if e := engine.Init(); e != nil {
		t.Fatal(e)
	}
	defer engine.Close()
	id, e := engine.Add(downloader.AddRequest{URL: raw, FileName: "Authorized-Blender-clip.ogv", Directory: dir, PublicMedia: true, ExpectedMediaBytes: bytesExpected})
	if e != nil {
		t.Fatalf("authorized guarded transfer could not be created: %v", e)
	}
	deadline := time.Now().Add(60 * time.Second)
	for time.Now().Before(deadline) {
		j, e := engine.Get(id)
		if e != nil {
			t.Fatal(e)
		}
		switch j.Status {
		case "error":
			t.Fatalf("authorized guarded source transfer unavailable: %s", j.Error)
		case "completed":
			b, e := os.ReadFile(j.Target)
			if e != nil {
				t.Fatal(e)
			}
			if len(b) != bytesExpected || j.Downloaded != bytesExpected {
				t.Fatal("source size differs from publisher")
			}
			known := sha1.Sum(b)
			if hex.EncodeToString(known[:]) != sha1Expected {
				t.Fatal("actual file does not match independent publisher SHA-1")
			}
			sum := sha256.Sum256(b)
			t.Logf("actual protected public-media transfer complete: bytes=%d publisher_sha1=%x actual_sha256=%x", len(b), known, sum)
			t.Log("Source: Wikimedia Commons File:Big buck bunny ecu.ogv; (c) copyright Blender Foundation | www.bigbuckbunny.org; CC BY 3.0; original clip, unmodified. No media file is uploaded as a QA artifact.")
			return
		}
		time.Sleep(100 * time.Millisecond)
	}
	t.Fatal("authorized source transfer timed out; no live service success asserted")
}
