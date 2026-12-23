package collections

import (
	"os"
	"path/filepath"
	"testing"
)

func TestInspectDestinationDoesNotCreateAnything(t *testing.T) {
	root := t.TempDir()
	path := filepath.Join(root, "future", "folder")
	result, err := InspectDestination(path)
	if err != nil || result.Exists || result.Parent != root || result.Path != path {
		t.Fatalf("%+v %v", result, err)
	}
	if _, err := os.Stat(filepath.Join(root, "future")); !os.IsNotExist(err) {
		t.Fatal("inspection created directory")
	}
	if result, err := InspectDestination(root); err != nil || !result.Exists {
		t.Fatalf("existing directory: %+v %v", result, err)
	}
	file := filepath.Join(root, "file.txt")
	if err = os.WriteFile(file, []byte("sentinel"), 0600); err != nil {
		t.Fatal(err)
	}
	for _, invalid := range []string{"relative", file, filepath.Join(file, "child")} {
		if _, err := InspectDestination(invalid); err == nil {
			t.Fatalf("invalid destination accepted: %s", invalid)
		}
	}
	if body, err := os.ReadFile(file); err != nil || string(body) != "sentinel" {
		t.Fatal("inspection modified existing file")
	}
}
