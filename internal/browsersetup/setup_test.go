package browsersetup

import (
	"bytes"
	"crypto/sha256"
	"encoding/base64"
	"encoding/json"
	"io/fs"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"testing/fstest"
)

func TestPrepareMatchesBundledExtensionAndTrustedOrigin(t *testing.T) {
	source := fstest.MapFS{}
	for _, name := range files {
		data, err := os.ReadFile(filepath.Join("..", "..", "browser-extension", name))
		if err != nil {
			t.Fatal(err)
		}
		source[name] = &fstest.MapFile{Data: data}
	}
	var ext struct{ Key string }
	if err := json.Unmarshal(source["manifest.json"].Data, &ext); err != nil {
		t.Fatal(err)
	}
	key, err := base64.StdEncoding.DecodeString(ext.Key)
	if err != nil {
		t.Fatal(err)
	}
	h := sha256.Sum256(key)
	var id strings.Builder
	for _, b := range h[:16] {
		id.WriteByte('a' + (b >> 4))
		id.WriteByte('a' + (b & 15))
	}
	if Origin != "chrome-extension://"+id.String()+"/" {
		t.Fatal("host origin does not match extension key")
	}

	root := t.TempDir()
	helper := []byte("MZ sample helper")
	dir, m, err := Prepare(root, source, helper)
	if err != nil {
		t.Fatal(err)
	}
	for name, want := range source {
		data, err := os.ReadFile(filepath.Join(dir, name))
		if err != nil || string(want.Data) != string(data) {
			t.Fatalf("bad bundled file %s: %v", name, err)
		}
	}
	data, err := os.ReadFile(m)
	if err != nil {
		t.Fatal(err)
	}
	var got hostManifest
	if err = json.Unmarshal(data, &got); err != nil {
		t.Fatal(err)
	}
	if got.Name != HostName || got.Type != "stdio" || len(got.Origins) != 1 || got.Origins[0] != Origin || filepath.Dir(got.Path) != filepath.Dir(m) {
		t.Fatalf("bad manifest: %+v", got)
	}
	if data, err = os.ReadFile(got.Path); err != nil || string(data) != string(helper) {
		t.Fatalf("bad helper: %v", err)
	}
	again, repeated, err := Prepare(root, source, helper)
	if err != nil || again != dir || repeated != m {
		t.Fatalf("paths not stable: %q, %q, %v", again, repeated, err)
	}
	if _, m, err = Prepare(root, source, nil); err != nil || m != "" {
		t.Fatalf("missing helper should permit clipboard-only setup: %q, %v", m, err)
	}
}

func TestPrepareRefreshProvenanceForScopedReviewAssets(t *testing.T) {
	// Source comes from checked-in runtime files, not from constructing
	// fixtures from the allowlist. This detects a page omitted by Prepare.
	source := os.DirFS(filepath.Join("..", "..", "browser-extension"))
	assets := []string{"handoff-pair.html", "handoff-pair.css", "handoff-pair.js", "anonymous-proof.js"}
	root := t.TempDir()
	dir, _, err := Prepare(root, source, nil)
	if err != nil {
		t.Fatal(err)
	}
	for _, asset := range assets {
		want, err := fs.ReadFile(source, asset)
		if err != nil {
			t.Fatal(err)
		}
		got, err := os.ReadFile(filepath.Join(dir, asset))
		if err != nil || !bytes.Equal(got, want) {
			t.Fatalf("prepared %s did not match packaged bytes: %v", asset, err)
		}
	}
	// A previously prepared release may be missing all new page resources.
	// Refresh still recognizes its app-owned identity and copies exact files.
	data, err := fs.ReadFile(source, "manifest.json")
	if err != nil {
		t.Fatal(err)
	}
	var manifest map[string]any
	if err := json.Unmarshal(data, &manifest); err != nil {
		t.Fatal(err)
	}
	manifest["version"] = "0.0.1"
	old, err := json.Marshal(manifest)
	if err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(dir, "manifest.json"), old, 0600); err != nil {
		t.Fatal(err)
	}
	for _, asset := range assets {
		if err := os.Remove(filepath.Join(dir, asset)); err != nil {
			t.Fatal(err)
		}
	}
	if ok, err := RefreshPrepared(root, source); err != nil || !ok {
		t.Fatalf("refresh existing bundled review: %v %v", ok, err)
	}
	for _, asset := range assets {
		want, err := fs.ReadFile(source, asset)
		if err != nil {
			t.Fatal(err)
		}
		got, err := os.ReadFile(filepath.Join(dir, asset))
		if err != nil || !bytes.Equal(got, want) {
			t.Fatalf("refreshed %s did not match packaged bytes: %v", asset, err)
		}
	}
}
func TestPrepareRefusesForeignDirectory(t *testing.T) {
	root := t.TempDir()
	base := filepath.Join(root, "YouWantDownload")
	if err := os.WriteFile(base, []byte("existing unrelated file"), 0600); err != nil {
		t.Fatal(err)
	}
	if _, _, err := Prepare(root, fstest.MapFS{}, nil); err == nil {
		t.Fatal("expected invalid directory to be rejected")
	}
}

func TestPrepareInvalidBundleDoesNotOverwriteExistingExtension(t *testing.T) {
	good := fstest.MapFS{}
	for _, name := range files {
		good[name] = &fstest.MapFile{Data: []byte("existing " + name)}
	}
	root := t.TempDir()
	dir, _, err := Prepare(root, good, nil)
	if err != nil {
		t.Fatal(err)
	}
	incomplete := fstest.MapFS{}
	for name := range good {
		if name != "worker.js" {
			incomplete[name] = &fstest.MapFile{Data: []byte("new " + name)}
		}
	}
	if _, _, err := Prepare(root, incomplete, nil); err == nil {
		t.Fatal("incomplete bundle was accepted")
	}
	for name, want := range good {
		got, err := os.ReadFile(filepath.Join(dir, name))
		if err != nil || string(got) != string(want.Data) {
			t.Errorf("%s changed after an incomplete setup", name)
		}
	}
}

func TestPreparedDirectoryAndPackageVersion(t *testing.T) {
	root := t.TempDir()
	if _, err := VerifyDirectory(root); err == nil {
		t.Fatal("folder reported prepared before package extraction")
	}
	source := fstest.MapFS{}
	for _, name := range files {
		source[name] = &fstest.MapFile{Data: []byte(name)}
	}
	source["manifest.json"] = &fstest.MapFile{Data: []byte(`{"version":"0.4.3"}`)}
	if got, err := PackageVersion(source); err != nil || got != "0.4.3" {
		t.Fatalf("unexpected package version %q, %v", got, err)
	}
	directory, _, err := Prepare(root, source, nil)
	if err != nil {
		t.Fatal(err)
	}
	if got, err := VerifyDirectory(root); err != nil || got != directory {
		t.Fatalf("unexpected package folder %q, %v", got, err)
	}
	source["manifest.json"].Data = []byte(`{"version":"0.4.3 beta"}`)
	if _, err := PackageVersion(source); err == nil {
		t.Fatal("invalid extension version accepted")
	}
}

func TestRefreshPreparedOnlyUpdatesKnownOlderBundle(t *testing.T) {
	makeSource := func(version, key string) fstest.MapFS {
		out := fstest.MapFS{}
		for _, name := range files {
			out[name] = &fstest.MapFile{Data: []byte("asset-" + version)}
		}
		out["manifest.json"].Data = []byte(`{"version":"` + version + `","name":"Send to You Want Download","key":"` + key + `"}`)
		return out
	}
	root := t.TempDir()
	newer := makeSource("0.4.6", "owned-id")
	if ok, err := RefreshPrepared(root, newer); ok || err != nil {
		t.Fatalf("created an unrequested extension: %v %v", ok, err)
	}
	directory, _, err := Prepare(root, makeSource("0.4.4", "owned-id"), nil)
	if err != nil {
		t.Fatal(err)
	}
	if ok, err := RefreshPrepared(root, makeSource("0.4.6", "foreign-id")); ok || err != nil {
		t.Fatalf("updated mismatched identity: %v %v", ok, err)
	}
	if ok, err := RefreshPrepared(root, newer); !ok || err != nil {
		t.Fatalf("did not update the existing folder: %v %v", ok, err)
	}
	if file, err := os.ReadFile(filepath.Join(directory, "review.js")); err != nil || string(file) != "asset-0.4.6" {
		t.Fatalf("legacy page script was not replaced: %s %v", file, err)
	}
	if _, err := os.Stat(filepath.Join(filepath.Dir(directory), HostName+".json")); !os.IsNotExist(err) {
		t.Fatalf("update installed a native host: %v", err)
	}
	// Automatic refresh must upgrade an already prepared native helper at
	// the same manifest path, or Chrome still rejects batches above 20.
	_, hostManifestPath, err := Prepare(root, newer, []byte("MZ old helper"))
	if err != nil {
		t.Fatal(err)
	}
	oldManifest, err := os.ReadFile(hostManifestPath)
	if err != nil {
		t.Fatal(err)
	}
	if ok, err := RefreshPrepared(root, makeSource("0.5.0", "owned-id"), []byte("MZ new helper")); !ok || err != nil {
		t.Fatalf("refresh existing native helper: %v %v", ok, err)
	}
	newManifest, err := os.ReadFile(hostManifestPath)
	if err != nil || string(oldManifest) == string(newManifest) {
		t.Fatalf("native host manifest did not move to the new helper: %v", err)
	}

	if ok, err := RefreshPrepared(root, makeSource("0.4.5", "owned-id")); ok || err != nil {
		t.Fatalf("downgraded the extension: %v %v", ok, err)
	}
}

func TestExtensionsPageOnlyCopiesKnownInternalAddresses(t *testing.T) {
	for id, expected := range map[string]string{
		"chrome": "chrome://extensions/", "chromium": "chrome://extensions/",
		"edge": "edge://extensions/", "brave": "brave://extensions/", "vivaldi": "vivaldi://extensions/",
	} {
		if page, err := ExtensionsPage(id); err != nil || page != expected {
			t.Fatalf("ExtensionsPage(%q) = %q, %v; want %q", id, page, err, expected)
		}
	}
	for _, id := range []string{"chrome://extensions/", "edge ", "manual", ""} {
		if page, err := ExtensionsPage(id); err == nil || page != "" {
			t.Fatalf("ExtensionsPage(%q) accepted arbitrary text", id)
		}
	}
}

func TestBundledChromiumIdentityCannotBeReplaced(t *testing.T) {
	bundle, err := os.ReadFile(filepath.Join("..", "..", "browser-extension", "manifest.json"))
	if err != nil {
		t.Fatal(err)
	}
	source := fstest.MapFS{"manifest.json": &fstest.MapFile{Data: bundle}}
	if err := VerifyBundledChromiumIdentity(source); err != nil {
		t.Fatal(err)
	}
	var m map[string]any
	if err := json.Unmarshal(bundle, &m); err != nil {
		t.Fatal(err)
	}
	m["key"] = base64.StdEncoding.EncodeToString(make([]byte, 64))
	tampered, err := json.Marshal(m)
	if err != nil {
		t.Fatal(err)
	}
	source["manifest.json"].Data = tampered
	if err := VerifyBundledChromiumIdentity(source); err == nil {
		t.Fatal("different extension identity accepted")
	}
}

func TestAdapterInstallationClaims(t *testing.T) {
	seen := map[string]bool{}
	for _, a := range supported {
		if a.ID == "" || seen[a.ID] || len(a.paths) == 0 || (a.SetupURL == "" && a.InstallMode != DetectionOnly) {
			t.Fatalf("invalid or duplicate browser descriptor: %+v", a)
		}
		seen[a.ID] = true
		if a.Engine == "gecko" && ((a.InstallMode != SignedXPIUnavailable && a.InstallMode != DetectionOnly) || a.hostKey != "") {
			t.Fatalf("unsigned Gecko adapter claims install availability: %+v", a)
		}
		if (a.InstallMode == GuidedLocal) != (a.hostKey != "") {
			t.Fatalf("guided installation and a native host key must come together: %+v", a)
		}
	}
	for _, id := range []string{"chrome-beta", "edge-dev", "firefox-esr", "librewolf", "opera-gx", "arc", "tor"} {
		if !seen[id] {
			t.Errorf("missing candidate %s", id)
		}
	}
}

func TestCatalogSeparatesRecognizedAndInstalled(t *testing.T) {
	edge, _ := Info("edge")
	edge.Installed = true
	choices := catalogWithDetected([]Browser{edge})
	if len(choices) != len(supported) || choices[0] != edge {
		t.Fatalf("installed Edge was not listed first: %+v", choices)
	}
	for _, b := range choices[1:] {
		if b.Installed || b.ID == "edge" {
			t.Fatalf("recognized catalog entry was misclassified: %+v", b)
		}
	}
}
