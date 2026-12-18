package browsersetup

import (
	"crypto/sha256"
	"encoding/json"
	"errors"
	"fmt"
	"io/fs"
	"os"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
)

const HostName = "com.you_want_download.browser"
const Origin = "chrome-extension://bbgoclldighafaailfbnaobahnoagabm/"

var files = []string{"manifest.json", "appicon.png", "appicon-16.png", "appicon-32.png", "appicon-48.png", "appicon-128.png", "links.js", "review.css", "review.html", "review.js", "selection-button.js", "worker.js"}

type Browser struct {
	ID   string `json:"id"`
	Name string `json:"name"`
}

const ManualBrowserID = "manual"

// ManualChoice extracts the bundle without opening a browser or adding a
// native messaging registration. It is also available on non-Windows systems.
var ManualChoice = Browser{ID: ManualBrowserID, Name: "Other or portable browser (manual)"}

type chromium struct {
	Browser
	family, exe, page string
}

// Known Windows install and native-host families. Chromium-based browsers
// use the same permissioned extension and fixed chrome-extension:// origin.
var supported = []chromium{
	{Browser{"chrome", "Google Chrome"}, `Google\Chrome`, "chrome.exe", "chrome://extensions/"},
	{Browser{"edge", "Microsoft Edge"}, `Microsoft\Edge`, "msedge.exe", "edge://extensions/"},
	{Browser{"brave", "Brave"}, `BraveSoftware\Brave-Browser`, "brave.exe", "brave://extensions/"},
	{Browser{"vivaldi", "Vivaldi"}, `Vivaldi`, "vivaldi.exe", "vivaldi://extensions/"},
	{Browser{"chromium", "Chromium"}, `Chromium`, "chrome.exe", "chrome://extensions/"},
}

// ExtensionsPage returns a browser-specific, app-owned management URL.
func ExtensionsPage(id string) (string, error) {
	for _, b := range supported {
		if b.ID == id {
			return b.page, nil
		}
	}
	return "", errors.New("unsupported browser")
}

type Prepared struct {
	Directory     string `json:"directory"`
	Version       string `json:"version"`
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

var extensionVersionPattern = regexp.MustCompile(`^[0-9]+(\.[0-9]+){0,3}$`)

func PackageVersion(source fs.FS) (string, error) {
	data, err := fs.ReadFile(source, "manifest.json")
	if err != nil {
		return "", err
	}
	var manifest struct{ Version string }
	if json.Unmarshal(data, &manifest) != nil || len(manifest.Version) > 24 ||
		!extensionVersionPattern.MatchString(manifest.Version) {
		return "", errors.New("invalid extension package version")
	}
	return manifest.Version, nil
}

// Refresh only a previously prepared app-owned copy. Never register the
// host, open a browser, alter profiles, or overwrite a newer unpacked build.
func RefreshPrepared(root string, source fs.FS, bundledHelper ...[]byte) (bool, error) {
	directory, err := VerifyDirectory(root)
	if err != nil {
		return false, nil
	}
	oldData, err := os.ReadFile(filepath.Join(directory, "manifest.json"))
	if err != nil {
		return false, err
	}
	newData, err := fs.ReadFile(source, "manifest.json")
	if err != nil {
		return false, err
	}
	var old, next struct{ Version, Name, Key string }
	if json.Unmarshal(oldData, &old) != nil || json.Unmarshal(newData, &next) != nil ||
		old.Key == "" || old.Key != next.Key || old.Name != next.Name {
		return false, nil
	}
	if !isLaterExtensionVersion(next.Version, old.Version) {
		return false, nil
	}
	// Update the helper only when the user has already prepared the native
	// messaging manifest here. Existing browser registrations point to this
	// stable manifest. Do not write a new Chrome registry entry.
	var helper []byte
	if len(bundledHelper) > 0 {
		manifest := filepath.Join(filepath.Dir(directory), HostName+".json")
		if info, e := os.Lstat(manifest); e == nil && info.Mode().IsRegular() {
			helper = bundledHelper[0]
		}
	}
	_, _, err = Prepare(root, source, helper)
	return err == nil, err
}

func isLaterExtensionVersion(newVersion, currentVersion string) bool {
	if !extensionVersionPattern.MatchString(newVersion) || !extensionVersionPattern.MatchString(currentVersion) {
		return false
	}
	a, b := strings.Split(newVersion, "."), strings.Split(currentVersion, ".")
	for i := 0; i < 4; i++ {
		var x, y int
		if i < len(a) {
			var err error
			x, err = strconv.Atoi(a[i])
			if err != nil {
				return false
			}
		}
		if i < len(b) {
			var err error
			y, err = strconv.Atoi(b[i])
			if err != nil {
				return false
			}
		}
		if x != y {
			return x > y
		}
	}
	return false
}

func ExtensionDirectory(root string) string {
	return filepath.Join(root, "YouWantDownload", "browser-setup", "browser-extension")
}

// VerifyDirectory checks the fixed app-owned location before opening it.
func VerifyDirectory(root string) (string, error) {
	directory := ExtensionDirectory(root)
	for _, dir := range []string{filepath.Dir(filepath.Dir(directory)), filepath.Dir(directory), directory} {
		st, err := os.Lstat(dir)
		if err != nil || !st.IsDir() || st.Mode()&(os.ModeSymlink|os.ModeIrregular) != 0 {
			return "", errors.New("prepare the extension folder first")
		}
	}
	st, err := os.Lstat(filepath.Join(directory, "manifest.json"))
	if err != nil || !st.Mode().IsRegular() {
		return "", errors.New("prepare the extension folder first")
	}
	return directory, nil
}

// Prepare writes only embedded resources into a stable, app-owned folder.
func Prepare(root string, source fs.FS, helper []byte) (directory, manifest string, err error) {
	directory = ExtensionDirectory(root)
	base := filepath.Dir(directory)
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
	bundled := make(map[string][]byte, len(files))
	for _, name := range files {
		data, e := fs.ReadFile(source, name)
		if e != nil {
			return "", "", e
		}
		bundled[name] = data
	}

	if len(helper) != 0 {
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
	}
	// The manifest version is the upgrade marker, written only after both the
	// helper and all other extension files are in place.
	for _, name := range files {
		if name == "manifest.json" {
			continue
		}
		if e := replace(filepath.Join(directory, name), bundled[name], 0600); e != nil {
			return "", "", fmt.Errorf("write extension file %s: %w", name, e)
		}
	}
	if err = replace(filepath.Join(directory, "manifest.json"), bundled["manifest.json"], 0600); err != nil {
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
