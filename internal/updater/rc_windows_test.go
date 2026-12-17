//go:build windows

package updater

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"golang.org/x/sys/windows/registry"
)

const rcOld = "0.5.36"
const rcBaselineSetupSHA = "be49f8e65080e5fcfbdb7fc69bf0184b1e7dc020371d189a160114af15c1858b"
const rcBaselineBinarySHA = "4e06b1e6fc5659dd6124d28649dfb3e50225e8d81598c8ebb38e9a038f289dc9"

func rcTransport(tampered bool) error {
	installer := os.Getenv("YWD_RC_UPDATER_INSTALLER")
	digest, err := fileDigest(installer)
	if err != nil {
		return err
	}
	st, err := os.Stat(installer)
	if err != nil {
		return err
	}
	if tampered {
		digest[0] ^= 0xff
	}
	tag := os.Getenv("YWD_RC_UPDATER_VERSION")
	name := "You-Want-Download-" + strings.TrimPrefix(tag, "v") + "-x64-Setup.exe"
	pkgURL := releaseURL + "/download/" + tag + "/" + name
	finalURL := "https://release-assets.githubusercontent.com/ywd-isolated-rc-setup.exe"
	h, err := json.Marshal(release{Tag: tag, Assets: []asset{{Name: name, URL: pkgURL, Digest: fmt.Sprintf("sha256:%x", digest), Size: st.Size(), State: "uploaded"}}})
	if err != nil {
		return err
	}
	http.DefaultTransport = roundTripFunc(func(r *http.Request) (*http.Response, error) {
		if r.Method != "GET" {
			return nil, fmt.Errorf("non-GET request %v", r.URL)
		}
		switch r.URL.String() {
		case latestManifestURL:
			out := response(r, 302, "")
			out.Header = make(http.Header)
			out.Header.Set("Location", releaseURL+"/download/"+tag+"/"+manifestName)
			return out, nil
		case releaseURL + "/download/" + tag + "/" + manifestName:
			return response(r, 200, string(h)), nil
		case pkgURL:
			out := response(r, 302, "")
			out.Header = make(http.Header)
			out.Header.Set("Location", finalURL)
			return out, nil
		case finalURL:
			f, err := os.Open(installer)
			if err != nil {
				return nil, err
			}
			out := response(r, 200, "")
			out.Body = f
			out.ContentLength = st.Size()
			return out, nil
		default:
			return nil, fmt.Errorf("unexpected isolated updater URL: %v", r.URL)
		}
	})
	return nil
}

// TestMain calls this branch only in a fixture-spawned child; ordinary updater
// binaries never see the transport override or the synthetic installed version.
func rcUpdaterProcess() (bool, error) {
	switch os.Getenv("YWD_RC_UPDATER_CHILD") {
	case "tampered", "install":
	default:
		return false, nil
	}
	recoverTest := os.Getenv("YWD_RC_UPDATER_CHILD") == "tampered"
	if err := rcTransport(recoverTest); err != nil {
		return true, err
	}
	if len(os.Args) == 2 && os.Args[1] == helperFlag {
		// Execute the same implementation as RunHelper. Capture errors instead
		// of making a headless test runner wait for a modal error acknowledgement.
		err := runHelper(rcOld)
		if err != nil {
			if dir, e := helperStage(); e == nil {
				_ = os.WriteFile(filepath.Join(dir, "error"), []byte(err.Error()), 0600)
			}
			_ = os.WriteFile(os.Getenv("YWD_RC_UPDATER_LOG")+".helper-error", []byte(err.Error()), 0600)
		}
		return true, err
	}
	ctx, cancel := context.WithTimeout(context.Background(), 45*time.Second)
	defer cancel()
	offered := Check(ctx, rcOld)
	expect := os.Getenv("YWD_RC_UPDATER_VERSION")
	if offered.Mode != Setup || offered.Status != "available" || !offered.CanInstall || offered.Version != expect {
		return true, fmt.Errorf("unexpected discovery: %+v", offered)
	}
	armed, verified := false, false
	tag, err := Prepare(ctx, rcOld, expect, func() error { armed = true; return nil }, func(p Progress) {
		if p.Phase == "verifying" {
			verified = true
		}
	})
	if recoverTest {
		if err == nil || armed || !strings.Contains(strings.ToLower(err.Error()), "sha") {
			return true, fmt.Errorf("tampered package did not fail before arming: %v %v", err, armed)
		}
		return true, nil
	}
	if err != nil || !armed || !verified || tag != expect {
		return true, fmt.Errorf("prepare failed: %v %v %v %s", err, armed, verified, tag)
	}
	return true, os.WriteFile(os.Getenv("YWD_RC_UPDATER_LOG"), []byte(tag), 0600)
}

func TestWindowsRCSetupUpdate(t *testing.T) {
	installer, newExe, tag := os.Getenv("YWD_RC_UPDATER_INSTALLER"), os.Getenv("YWD_RC_UPDATER_EXE"), os.Getenv("YWD_RC_UPDATER_VERSION")
	baseline := os.Getenv("YWD_RC_UPDATER_BASELINE")
	if installer == "" && newExe == "" && tag == "" && baseline == "" {
		t.Skip("requires explicit RC artifacts on a disposable Windows runner")
	}
	if installer == "" || newExe == "" || tag == "" || baseline == "" || !filepath.IsAbs(baseline) {
		t.Fatal("require exact candidate setup/portable/version and baseline setup paths")
	}
	if digest, err := fileDigest(baseline); err != nil || fmt.Sprintf("%x", digest) != rcBaselineSetupSHA {
		t.Fatalf("public baseline Setup SHA mismatch: %v", err)
	}
	if os.Getenv("GITHUB_ACTIONS") != "true" || !strings.HasPrefix(tag, "v") || !newer(tag, rcOld) || !filepath.IsAbs(installer) || !filepath.IsAbs(newExe) {
		t.Fatal("requires absolute local RC paths and a newer tag on disposable Windows CI")
	}
	if key, err := registry.OpenKey(registry.CURRENT_USER, registryPath, registry.QUERY_VALUE); err == nil {
		key.Close()
		t.Fatal("refusing to alter existing registered YWD install")
	} else if err != registry.ErrNotExist {
		t.Fatal(err)
	}
	wanted, err := fileDigest(newExe)
	if err != nil {
		t.Fatal(err)
	}
	root := t.TempDir()
	dest := filepath.Join(root, "installed version fixture")
	local := filepath.Join(root, "Local")
	roam := filepath.Join(root, "Roaming")
	t.Setenv("LOCALAPPDATA", local)
	t.Setenv("APPDATA", roam)
	if err = os.MkdirAll(local, 0700); err != nil {
		t.Fatal(err)
	}
	if err = os.MkdirAll(roam, 0700); err != nil {
		t.Fatal(err)
	}
	// Install the exact public baseline, then temporarily use the test
	// runner in its binary slot to give the unmodified updater package an
	// isolated in-process release transport. This is not a public-channel test.
	if log, err := installerCommand(baseline, filepath.Join(dest, "You-Want-Download.exe")).CombinedOutput(); err != nil {
		t.Fatalf("public baseline initial setup: %v %s", err, log)
	}
	target := filepath.Join(dest, "You-Want-Download.exe")
	t.Cleanup(func() {
		_ = exec.Command("taskkill.exe", "/IM", "You-Want-Download.exe", "/F").Run()
		uninstall := filepath.Join(dest, "Uninstall.exe")
		if _, e := os.Stat(uninstall); e == nil {
			_ = exec.Command(uninstall, "/S", "_?="+dest).Run()
		}
		_ = registry.DeleteKey(registry.CURRENT_USER, registryPath)
	})
	if installed, err := fileDigest(target); err != nil || fmt.Sprintf("%x", installed) != rcBaselineBinarySHA || installed == wanted {
		t.Fatalf("public installed baseline does not match the official binary or differs improperly from candidate: %v", err)
	}
	if err = os.Remove(target); err != nil {
		t.Fatal(err)
	}
	self, err := os.Executable()
	if err != nil {
		t.Fatal(err)
	}
	if err = copyFile(target, self); err != nil {
		t.Fatal(err)
	}
	old, err := fileDigest(target)
	if err != nil {
		t.Fatal(err)
	}
	key, err := registry.OpenKey(registry.CURRENT_USER, registryPath, registry.QUERY_VALUE)
	if err != nil {
		t.Fatal(err)
	}
	version, _, err := key.GetStringValue("DisplayVersion")
	key.Close()
	if err != nil || version != rcOld {
		t.Fatalf("expected genuine baseline installation registration, got %q: %v", version, err)
	}
	logPath := filepath.Join(root, "armed")
	t.Setenv("YWD_RC_UPDATER_LOG", logPath)
	for _, phase := range []string{"tampered", "install"} {
		t.Setenv("YWD_RC_UPDATER_CHILD", phase)
		cmd := exec.Command(target)
		cmd.Stdout = io.Discard
		cmd.Stderr = os.Stderr
		if err = cmd.Run(); err != nil {
			t.Fatalf("%s child: %v", phase, err)
		}
		if phase == "tampered" {
			if after, e := fileDigest(target); e != nil || after != old {
				t.Fatalf("hash rejection changed target: %v", e)
			}
			t.Log("verified discovery and SHA-256 rejection before install handoff")
		}
	}
	if b, e := os.ReadFile(logPath); e != nil || string(b) != tag {
		t.Fatalf("handoff not armed: %q %v", b, e)
	}
	var installed bool
	for until := time.Now().Add(60 * time.Second); time.Now().Before(until); time.Sleep(100 * time.Millisecond) {
		if problem, e := os.ReadFile(logPath + ".helper-error"); e == nil {
			t.Fatalf("helper failed: %s", problem)
		}
		// Cleaned handoff is a success marker generated only after launchAndObserve.
		ready, _ := filepath.Glob(filepath.Join(local, "YouWantDownload", "updates", "update-*", "handoff.json"))
		if after, e := fileDigest(target); e == nil && after == wanted && len(ready) == 0 {
			installed = true
			break
		}
	}
	if !installed {
		t.Fatal("installer/relaunch never completed")
	}
	key, err = registry.OpenKey(registry.CURRENT_USER, registryPath, registry.QUERY_VALUE)
	if err != nil {
		t.Fatal(err)
	}
	seen, _, err := key.GetStringValue("DisplayVersion")
	key.Close()
	if err != nil || seen != strings.TrimPrefix(tag, "v") {
		t.Fatalf("installer version: %q %v", seen, err)
	}
	t.Log("verified genuine NSIS discovery, hash, installation, new executable digest, and observed relaunch")
}
