package browsersetup

import (
	"encoding/binary"
	"os"
	"path/filepath"
	"reflect"
	"testing"
)

// Hosted Windows may expose TEMP through an 8.3 alias or a junction.
// Test normal installed directories with the exact canonical spelling that
// the production path check expects. Do not feed real browser installations
// into the deterministic standard-location test or weaken path validation.
func canonicalBrowserFixtureDir(t *testing.T) string {
	t.Helper()
	raw := t.TempDir()
	path, err := filepath.EvalSymlinks(raw)
	if err != nil {
		t.Fatalf("canonical temporary directory: %v", err)
	}
	if !localWindowsPath(path) {
		t.Fatalf("temporary path is not a local Windows path: %q", path)
	}
	return path
}

func TestDiscoverChromiumFamilyAtSupportedWindowsPaths(t *testing.T) {
	program := canonicalBrowserFixtureDir(t)
	local := canonicalBrowserFixtureDir(t)
	t.Setenv("ProgramW6432", program)
	t.Setenv("ProgramFiles", "")
	t.Setenv("ProgramFiles(x86)", "")
	t.Setenv("LOCALAPPDATA", local)
	want := []struct{ id, name, directory, exe, page string }{
		{"chrome", "Google Chrome", filepath.Join("Google", "Chrome"), "chrome.exe", "chrome://extensions/"},
		{"edge", "Microsoft Edge", filepath.Join("Microsoft", "Edge"), "msedge.exe", "edge://extensions/"},
		{"brave", "Brave", filepath.Join("BraveSoftware", "Brave-Browser"), "brave.exe", "brave://extensions/"},
		{"vivaldi", "Vivaldi", "Vivaldi", "vivaldi.exe", "vivaldi://extensions/"},
		{"chromium", "Chromium", "Chromium", "chrome.exe", "chrome://extensions/"},
	}
	var choices []Browser
	for i, item := range want {
		base := program
		if i%2 == 1 {
			base = local
		}
		in := filepath.Join(base, item.directory, "Application", item.exe)
		if err := os.MkdirAll(filepath.Dir(in), 0700); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(in, fixturePE(), 0600); err != nil {
			t.Fatal(err)
		}
		physical, err := filepath.EvalSymlinks(in)
		if err != nil || !regularBrowserBinary(in) {
			t.Fatalf("browser fixture %s rejected: input %q, physical %q, %v", item.id, in, physical, err)
		}
		path, page, err := Locate(item.id)
		if err != nil || path != in || page != item.page {
			t.Fatalf("Locate(%s) = %q, %q, %v; expected %q", item.id, path, page, err, in)
		}
		b, ok := Info(item.id)
		if !ok || b.Name != item.name || b.SetupURL != item.page || b.InstallMode != GuidedLocal {
			t.Fatalf("unexpected adapter: %+v", b)
		}
		b.Installed = true
		choices = append(choices, b)
	}
	got := Browsers()
	for _, want := range choices {
		found := false
		for _, b := range got {
			if b == want {
				found = true
			}
		}
		if !found {
			t.Errorf("Browser choices = %#v; missing %#v", got, want)
		}
	}
	for _, unsupported := range []string{"unknown", "safari", ManualBrowserID} {
		if _, _, err := Locate(unsupported); err == nil {
			t.Fatalf("Locate(%s) accepted an unsupported launcher", unsupported)
		}
	}
}

func TestBrowserLaunchCommandDoesNotPassPrivilegedAddress(t *testing.T) {
	path := `C:\A Program Folder\Google\Chrome\Application\chrome.exe`
	cmd := browserLaunchCommand(path)
	if got, want := cmd.Args, []string{path}; cmd.Path != path || !reflect.DeepEqual(got, want) {
		t.Fatalf("browser command path %q args %#v, want %#v", cmd.Path, got, want)
	}
}

func fixturePE() []byte {
	p := make([]byte, 128)
	copy(p, "MZ")
	binary.LittleEndian.PutUint32(p[60:], 64)
	copy(p[64:], "PE\x00\x00")
	binary.LittleEndian.PutUint16(p[86:], 2)
	return p
}

func TestRegistryCommandNeverSuppliesArgumentsOrForeignPath(t *testing.T) {
	b, _ := findAdapter("chrome-beta")
	for command, expect := range map[string]string{
		`"D:\Space Folder\Google\Chrome Beta\Application\chrome.exe" --flag "%1"`: `D:\Space Folder\Google\Chrome Beta\Application\chrome.exe`,
		`D:\Space Folder\Google\Chrome Beta\Application\chrome.exe --flag`:        `D:\Space Folder\Google\Chrome Beta\Application\chrome.exe`,
		`"D:\foo.exe`: "",
	} {
		if got := executableFromRegisteredCommand(command); got != expect {
			t.Errorf("got %q, want %q", got, expect)
		}
	}
	for _, path := range []string{`D:\downloads\chrome.exe`, `D:\Google\Chrome\Application\chrome.exe`, `browser.exe`, `\\server\Share\Google\Chrome Beta\Application\chrome.exe`, `D:\Google\Chrome Beta\Application\chrome.exe:stream`} {
		if matchesBrowserLocation(path, b) {
			t.Errorf("accepted wrong Chromium channel/path %q", path)
		}
	}
	if !matchesBrowserLocation(`D:\Google\Chrome Beta\Application\CHROME.EXE`, b) {
		t.Fatal("known beta install layout was not recognized")
	}
}

func TestPortableBrowserValidation(t *testing.T) {
	base := canonicalBrowserFixtureDir(t)
	path := filepath.Join(base, "random.exe")
	if err := os.WriteFile(path, fixturePE(), 0600); err != nil {
		t.Fatal(err)
	}
	if _, err := IdentifyPortable(path); err == nil {
		t.Fatal("arbitrary executable accepted")
	}
	path = filepath.Join(base, "brave.exe")
	if err := os.WriteFile(path, fixturePE(), 0600); err != nil {
		t.Fatal(err)
	}
	// Brave's shared executable name is ambiguous among release channels.
	if _, err := IdentifyPortable(path); err == nil {
		t.Fatal("ambiguous channel accepted")
	}
	path = filepath.Join(base, "BraveSoftware", "Brave-Browser", "Application", "brave.exe")
	if err := os.MkdirAll(filepath.Dir(path), 0700); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(path, []byte("not executable"), 0600); err != nil {
		t.Fatal(err)
	}
	if _, err := IdentifyPortable(path); err == nil {
		t.Fatal("malformed file accepted")
	}
	if err := os.WriteFile(path, fixturePE(), 0600); err != nil {
		t.Fatal(err)
	}
	if got, err := IdentifyPortable(path); err != nil || got.ID != "brave" {
		t.Fatalf("got %+v, %v", got, err)
	}
}
