package browsersetup

import (
	"crypto/sha256"
	"encoding/base64"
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

// Production setup copies only the reviewed embedded Chromium bundle.
var files = []string{
	"manifest.json", "appicon.png", "appicon-16.png", "appicon-32.png", "appicon-48.png", "appicon-128.png",
	"links.js", "review.css", "review.html", "review.js", "selection-button.js", "worker.js",
	"handoff-pair.html", "handoff-pair.css", "handoff-pair.js", "anonymous-proof.js",
}

type Browser struct {
	ID                   string `json:"id"`
	Name                 string `json:"name"`
	Engine               string `json:"engine"`
	Channel              string `json:"channel,omitempty"`
	Installed            bool   `json:"installed"`
	DetectionUnavailable bool   `json:"detectionUnavailable,omitempty"`
	Preferred            bool   `json:"preferred,omitempty"`
	SetupURL             string `json:"setupURL,omitempty"`
	InstallMode          string `json:"installMode"`
}

const (
	ManualBrowserID      = "manual"
	GuidedLocal          = "guided-local"
	SignedXPIUnavailable = "signed-xpi-unavailable"
	DetectionOnly        = "detection-only"
)

// ManualChoice extracts the bundle without opening a browser or adding a
// native messaging registration. It is also available on non-Windows systems.
var ManualChoice = Browser{ID: ManualBrowserID, Name: "Other / Portable browser", InstallMode: "manual"}

type Prepared struct {
	Directory     string `json:"directory"`
	Version       string `json:"version"`
	Page          string `json:"page"`
	Opened        bool   `json:"opened"`
	NativeHandoff bool   `json:"nativeHandoff"`
	State         string `json:"state,omitempty"`
	Message       string `json:"message,omitempty"`
}

type Status struct {
	Connected  bool   `json:"connected"`
	Registered bool   `json:"registered"`
	State      string `json:"state"`
	Message    string `json:"message,omitempty"`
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

// VerifyBundledChromiumIdentity binds the packaged extension key to the exact
// native-messaging allowlist before extracting an embedded package.
func VerifyBundledChromiumIdentity(source fs.FS) error {
	data, err := fs.ReadFile(source, "manifest.json")
	if err != nil {
		return err
	}
	var manifest struct {
		Version int    `json:"manifest_version"`
		Key     string `json:"key"`
	}
	if json.Unmarshal(data, &manifest) != nil || manifest.Version != 3 || len(manifest.Key) > 4096 {
		return errors.New("invalid Chromium extension manifest")
	}
	key, err := base64.StdEncoding.DecodeString(manifest.Key)
	if err != nil || len(key) < 32 {
		return errors.New("invalid Chromium extension key")
	}
	h := sha256.Sum256(key)
	var id [32]byte
	for i, b := range h[:16] {
		id[i*2] = 'a' + (b >> 4)
		id[i*2+1] = 'a' + (b & 15)
	}
	if "chrome-extension://"+string(id[:])+"/" != Origin {
		return errors.New("unexpected Chromium extension identity")
	}
	return nil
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

// HostManifestPath is the stable app-owned native host manifest location.
func HostManifestPath(root string) string {
	return filepath.Join(filepath.Dir(ExtensionDirectory(root)), HostName+".json")
}

// FirefoxHostManifestPath is separate: Firefox expects allowed_extensions
// rather than Chromium's allowed_origins.
func FirefoxHostManifestPath(root string) string {
	return filepath.Join(filepath.Dir(ExtensionDirectory(root)), HostName+"-firefox.json")
}

func VerifyChromiumHost(root string) (string, error) {
	if _, err := VerifyDirectory(root); err != nil {
		return "", err
	}
	manifest := HostManifestPath(root)
	st, err := os.Lstat(manifest)
	if err != nil || !st.Mode().IsRegular() || st.Size() > 8192 {
		return "", errors.New("native host manifest missing or invalid")
	}
	data, err := os.ReadFile(manifest)
	if err != nil {
		return "", err
	}
	var h hostManifest
	if json.Unmarshal(data, &h) != nil || h.Name != HostName || h.Type != "stdio" || len(h.Origins) != 1 || h.Origins[0] != Origin ||
		filepath.Dir(h.Path) != filepath.Dir(manifest) || !helperNamePattern.MatchString(filepath.Base(h.Path)) {
		return "", errors.New("invalid native host manifest")
	}
	if st, err := os.Lstat(h.Path); err != nil || !st.Mode().IsRegular() || st.Size() < 2 {
		return "", errors.New("native host executable missing or invalid")
	}
	return manifest, nil
}

var helperNamePattern = regexp.MustCompile(`^ywd-browser-host-[0-9a-f]{24}\.exe$`)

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

	var hostDefinition []byte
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
		manifest = HostManifestPath(root)
		hostDefinition, err = json.Marshal(hostManifest{HostName, "You Want Download browser handoff", host, "stdio", []string{Origin}})
		if err != nil {
			return "", "", err
		}
	}
	// The package version is written after all its files and helper are in
	// place. Existing native registrations still point to the existing host
	// definition until the new package has been prepared successfully.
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
	if manifest != "" {
		if err = replace(manifest, append(hostDefinition, '\n'), 0600); err != nil {
			return "", "", err
		}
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
