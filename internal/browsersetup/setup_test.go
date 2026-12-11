package browsersetup

import (
	"crypto/sha256"
	"encoding/base64"
	"encoding/json"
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
