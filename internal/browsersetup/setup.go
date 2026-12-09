package browsersetup

import (
	"crypto/sha256"
	"encoding/json"
	"errors"
	"fmt"
	"io/fs"
	"os"
	"path/filepath"
)

const HostName = "com.you_want_download.browser"
const Origin = "chrome-extension://bbgoclldighafaailfbnaobahnoagabm/"

var files = []string{"manifest.json", "links.js", "review.css", "review.html", "review.js", "selection-button.js", "worker.js"}

type Browser struct {
	ID   string `json:"id"`
	Name string `json:"name"`
}
type Prepared struct {
	Directory     string `json:"directory"`
	Page          string `json:"page"`
	Opened        bool   `json:"opened"`
	NativeHandoff bool   `json:"nativeHandoff"`
}
type hostManifest struct {
	Name        string   `json:"name"`
	Description string   `json:"description"`
	Path        string   `json:"path"`
	Type        string   `json:"type"`
	Origins     []string `json:"allowed_origins"`
}

// Prepare writes only embedded resources into a stable, app-owned folder.
func Prepare(root string, source fs.FS, helper []byte) (directory, manifest string, err error) {
	base := filepath.Join(root, "YouWantDownload", "browser-setup")
	directory = filepath.Join(base, "browser-extension")
	if err = os.MkdirAll(root, 0700); err != nil {
		return "", "", err
	}
	for _, dir := range []string{filepath.Dir(base), base, directory} {
		if err = os.Mkdir(dir, 0700); err != nil && !errors.Is(err, os.ErrExist) {
			return "", "", err
		}
		st, e := os.Lstat(dir)
		if e != nil {
			return "", "", e
		}
		// Reject symlinks, including directory junctions on supported Go versions.
		if !st.IsDir() || st.Mode()&(os.ModeSymlink|os.ModeIrregular) != 0 {
			return "", "", errors.New("invalid browser setup directory")
		}
	}
	for _, name := range files {
		data, e := fs.ReadFile(source, name)
		if e != nil {
			return "", "", e
		}
		if e = replace(filepath.Join(directory, name), data, 0600); e != nil {
			return "", "", e
		}
	}
	if len(helper) == 0 {
		return directory, "", nil
	}
	if len(helper) < 2 || string(helper[:2]) != "MZ" {
		return "", "", errors.New("invalid bundled native helper")
	}
	// Use a content-addressed helper so a running previous helper need not be overwritten.
	digest := sha256.Sum256(helper)
	host := filepath.Join(base, fmt.Sprintf("ywd-browser-host-%x.exe", digest[:12]))
	if err = replace(host, helper, 0700); err != nil {
		return "", "", err
	}
	manifest = filepath.Join(base, HostName+".json")
	data, err := json.Marshal(hostManifest{HostName, "You Want Download browser handoff", host, "stdio", []string{Origin}})
	if err != nil {
		return "", "", err
	}
	if err = replace(manifest, append(data, '\n'), 0600); err != nil {
		return "", "", err
	}
	return directory, manifest, nil
}

func replace(path string, data []byte, mode os.FileMode) error {
	existing, err := os.Lstat(path)
	if err != nil && !errors.Is(err, os.ErrNotExist) {
		return err
	}
	if existing != nil {
		if !existing.Mode().IsRegular() {
			return errors.New("invalid browser setup file")
		}
		// Avoid reloading an unpacked extension or replacing an in-use helper if already current.
		if existing.Size() == int64(len(data)) {
			onDisk, e := os.ReadFile(path)
			if e != nil {
				return e
			}
			if sha256.Sum256(onDisk) == sha256.Sum256(data) {
				return nil
			}
		}
	}
	f, err := os.CreateTemp(filepath.Dir(path), ".setup-*")
	if err != nil {
		return err
	}
	defer os.Remove(f.Name())
	if err = f.Chmod(mode); err == nil {
		_, err = f.Write(data)
	}
	if end := f.Close(); err == nil {
		err = end
	}
	if err != nil {
		return err
	}
	return os.Rename(f.Name(), path)
}
