package browsersetup

import (
	"os"
	"path/filepath"
	"reflect"
	"testing"
)

func TestDiscoverChromiumFamilyAtSupportedWindowsPaths(t *testing.T) {
	program := t.TempDir()
	local := t.TempDir()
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
		if _, _, err := Locate(item.id); err == nil {
			t.Fatalf("%s unexpectedly found before installation", item.id)
		}
		base := program
		if i%2 == 1 {
			base = local
		}
		in := filepath.Join(base, item.directory, "Application", item.exe)
		if err := os.MkdirAll(filepath.Dir(in), 0700); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(in, []byte("not executed"), 0600); err != nil {
			t.Fatal(err)
		}
		path, page, err := Locate(item.id)
		if err != nil || path != in || page != item.page {
			t.Fatalf("Locate(%s) = %q, %q, %v", item.id, path, page, err)
		}
		choices = append(choices, Browser{ID: item.id, Name: item.name})
	}
	if got := Browsers(); !reflect.DeepEqual(got, choices) {
		t.Fatalf("Browser choices = %#v; want %#v", got, choices)
	}
	for _, unsupported := range []string{"unknown", "firefox", "safari", ManualBrowserID} {
		if _, _, err := Locate(unsupported); err == nil {
			t.Fatalf("Locate(%s) accepted an unsupported launcher", unsupported)
		}
	}
}

func TestBrowserExtensionPageCommandHasExplicitSeparateArgs(t *testing.T) {
	path := `C:\A Program Folder\Google\Chrome\Application\chrome.exe`
	cmd := browserExtensionsCommand(path, "chrome://extensions/")
	if got, want := cmd.Args, []string{path, "--new-window", "chrome://extensions/"}; cmd.Path != path || !reflect.DeepEqual(got, want) {
		t.Fatalf("browser command path %q args %#v, want %#v", cmd.Path, got, want)
	}
}
