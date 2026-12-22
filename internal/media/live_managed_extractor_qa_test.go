package media_test

// Explicit opt-in authorized QA. Uses the real publisher pinned managed install
// and the production resolver only; no proxy bypass, TLS override, CDN mirrors,
// account credentials, or protected service content. No ordinary test invokes
// external network traffic.
import (
	"context"
	"fmt"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"testing"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/media"
)

func TestIndependentLiveManagedExtractor(t *testing.T) {
	if os.Getenv("YWD_QA_LIVE_MANAGED_EXTRACTOR") != "1" {
		t.Skip("explicit network opt-in required")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 90*time.Second)
	defer cancel()
	for _, name := range []string{"HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"} {
		if os.Getenv(name) != "" {
			t.Logf("proxy variable %s is configured; do not bypass or alter it", name)
			t.Skip("managed direct HTTPS route is unavailable while an environment proxy is configured")
		}
	}
	root := filepath.Join(t.TempDir(), "components")
	pin, err := media.CheckExtractorUpdate(ctx)
	t.Logf("publisher check verified pin=%s latest=%s status=%s error=%v", pin.Version, pin.LatestVersion, pin.Status, err)
	size, err := media.InspectPinnedExtractorDownload(ctx)
	t.Logf("official asset information bytes=%d rounded=%s error=%v", size.DownloadBytes, size.DownloadSizeLabel, err)
	last := ""
	info, err := media.InstallPinnedExtractor(ctx, root, func(progress media.DependencyProgress) {
		if progress.State != last {
			last = progress.State
			t.Logf("actual installer state %s bytes=%d total=%d", last, progress.ReceivedBytes, progress.TotalBytes)
		}
	})
	if err != nil {
		t.Fatalf("actual pinned component install unavailable: %v", err)
	}
	expected := map[string]string{"linux/amd64": "57fb976d662123be366065e364f0f4a8924007c2988c7b1ca3b309201333cc7a", "linux/arm64": "13bfe554bc33a4c476a57f95484ddc3003a67d57381002ce2193005b84cbb81a", "windows/amd64": "4ecf269cf8d492df9a1e5c8b52658a2b531bb18cb7739045229707fa3d8c76b6", "windows/arm64": "3d672ebda85418e572033f6239c9f93f1c93b0db4f85460a84e62333e3e2a229"}[runtime.GOOS+"/"+runtime.GOARCH]
	if expected == "" || info.Status != "verified-file" || info.DownloadBytes <= 0 || info.SHA256 != expected {
		t.Fatalf("unexpected publisher pin or installed receipt: %+v", info)
	}
	actual := qaDigest(t, info.Path)
	if actual != info.SHA256 {
		t.Fatal("independent file hash differs from publisher")
	}
	runtimeInfo, err := media.InspectLocalTool(ctx, "yt-dlp", info.Path)
	t.Logf("actual runtime compatibility status=%s version=%s error=%v", runtimeInfo.Status, runtimeInfo.Version, err)
	if err != nil {
		t.Fatal(err)
	}
	t.Logf("actual managed executable SHA-256=%s bytes=%d", actual, info.DownloadBytes)
	// Wikimedia Commons explicitly licenses the clip CC BY 3.0, copyrighted
	// Blender Foundation | www.bigbuckbunny.org. See source attribution in QA report.
	// Generic resolver is opt-in here. Never infer that generic source support is
	// exposed by the app unless its actual routing opts in too.
	resolver := media.NewResolver(media.Options{ExtractorPath: info.Path, EnableGeneric: true, DirectPlanSupported: true})
	result, err := resolver.Resolve(ctx, "https://commons.wikimedia.org/w/index.php?title=File%3ABig_buck_bunny_ecu.ogv")
	if err != nil {
		t.Fatalf("public licensed source resolver unavailable: %v", err)
	}
	t.Logf("actual source=%s kind=%s status=%s formats=%d message=%s", result.Source, result.Kind, result.Status, len(result.Formats), result.Message)
	// Wikimedia filename suffix is a known direct hint in this candidate, so
	// its page may deliberately stay in normal file workflow. Do not claim a
	// verified service when no progressive guarded plan is provided.
	foundProgressive := false
	for _, f := range result.Formats {
		if f.Downloadable {
			plan, e := result.Plan(f.ID)
			if e != nil {
				t.Fatal(e)
			}
			if !strings.HasPrefix(plan.URL, "https://upload.wikimedia.org/") {
				t.Fatalf("unexpected progressive fixture origin")
			}
			if plan.SizeBytes > 2<<20 {
				t.Fatalf("unexpectedly large test payload %d", plan.SizeBytes)
			}
			foundProgressive = true
			t.Log(fmt.Sprintf("actual legal progressive plan mode=%s size=%d", f.Mode, plan.SizeBytes))
			break
		}
	}
	if !foundProgressive {
		t.Log("No authorized progressive plan returned; live source support remains UNVERIFIED")
	} else {
		t.Log("Progressive plan verified, transfer not attempted by this component test")
	}
	if e := media.RemovePinnedExtractor(root); e != nil {
		t.Fatal(e)
	}
	if _, e := os.Stat(info.Path); !os.IsNotExist(e) {
		t.Fatal("explicit removal did not remove verified managed dependency")
	}
}
