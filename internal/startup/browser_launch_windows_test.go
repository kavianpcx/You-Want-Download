//go:build windows

package startup

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestBrowserLaunchReceiptRecordsOnlyCurrentExecutable(t *testing.T) {
	t.Setenv("APPDATA", t.TempDir())
	if err := RecordBrowserLaunch("0.6.0"); err != nil {
		t.Fatal(err)
	}
	r, err := readBrowserLaunchRecord()
	if err != nil {
		t.Fatal(err)
	}
	own, err := os.Executable()
	if err != nil {
		t.Fatal(err)
	}
	if !strings.EqualFold(r.Path, own) || r.Version != "0.6.0" {
		t.Fatalf("wrong launch record %v", r)
	}
	f, err := openBrowserLaunchExecutable(r.Path)
	if err != nil {
		t.Fatal(err)
	}
	got, size, err := browserExecutableDigest(f)
	f.Close()
	if err != nil || size != r.Size || got != r.SHA256 {
		t.Fatal("verified executable differs from current primary receipt")
	}
	for _, p := range []string{`\\server\share\app.exe`, "relative.exe", filepath.Join(filepath.Dir(own), "missing.exe")} {
		if f, e := openBrowserLaunchExecutable(p); e == nil {
			f.Close()
			t.Fatalf("unsafe launch path %q", p)
		}
	}
	dir, err := browserLaunchRoot()
	if err != nil {
		t.Fatal(err)
	}
	bad := filepath.Join(dir, browserLaunchReceipt)
	if err = os.WriteFile(bad, []byte(`{"path":"arbitrary","size":1,"version":"0.6.0","sha256":"not-a-pin"}`), 0600); err != nil {
		t.Fatal(err)
	}
	if _, err = readBrowserLaunchRecord(); err == nil {
		t.Fatal("malformed receipt accepted")
	}
	// The test intentionally never invokes WakeOrLaunch (which would launch
	// this test binary or affect a real running primary). Full packaged launch
	// and single-instance behavior belong to the isolated Windows QA.
}
