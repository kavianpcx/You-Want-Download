package media

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"runtime"
	"strings"
	"time"
)

const extractorVersion = "2026.12.12"
const extractorRelease = "https://github.com/yt-dlp/yt-dlp/releases/tag/" + extractorVersion
const extractorAssets = "https://github.com/yt-dlp/yt-dlp/releases/expanded_assets/" + extractorVersion
const maxToolSize int64 = 64 << 20

type DependencyInfo struct {
	Kind              string `json:"kind"`
	Name              string `json:"name"`
	Version           string `json:"version,omitempty"`
	LatestVersion     string `json:"latestVersion,omitempty"`
	LastChecked       string `json:"lastChecked,omitempty"`
	Path              string `json:"path,omitempty"`
	Source            string `json:"source"`
	AssetURL          string `json:"assetUrl,omitempty"`
	SHA256            string `json:"sha256,omitempty"`
	DownloadBytes     int64  `json:"downloadBytes,omitempty"`
	DownloadSizeLabel string `json:"downloadSizeLabel,omitempty"`
	License           string `json:"license"`
	LicenseURL        string `json:"licenseUrl"`
	Status            string `json:"status"`
	Message           string `json:"message"`
	Managed           bool   `json:"managed"`
}
type DependencyProgress struct {
	State         string `json:"state"`
	ReceivedBytes int64  `json:"receivedBytes"`
	TotalBytes    int64  `json:"totalBytes,omitempty"`
}

type dependencyPin struct{ asset, filename, digest, sizeLabel string }

func extractorPin(goos, arch string) (dependencyPin, bool) {
	// The immutable upstream release page and asset digest list were inspected
	// 2026-12-22. No dynamic unpinned asset is ever executed by the managed path.
	// Source: https://github.com/yt-dlp/yt-dlp/releases/expanded_assets/2026.12.12
	switch goos + "/" + arch {
	case "windows/amd64":
		return dependencyPin{"yt-dlp.exe", "yt-dlp.exe", "4ecf269cf8d492df9a1e5c8b52658a2b531bb18cb7739045229707fa3d8c76b6", "22.6 MB (publisher rounded)"}, true
	case "windows/arm64":
		return dependencyPin{"yt-dlp_arm64.exe", "yt-dlp.exe", "3d672ebda85418e572033f6239c9f93f1c93b0db4f85460a84e62333e3e2a229", "21.8 MB (publisher rounded)"}, true
	case "linux/amd64":
		return dependencyPin{"yt-dlp_linux", "yt-dlp", "57fb976d662123be366065e364f0f4a8924007c2988c7b1ca3b309201333cc7a", "39.5 MB (publisher rounded)"}, true
	case "linux/arm64":
		return dependencyPin{"yt-dlp_linux_aarch64", "yt-dlp", "13bfe554bc33a4c476a57f95484ddc3003a67d57381002ce2193005b84cbb81a", "39 MB (publisher rounded)"}, true
	}
	return dependencyPin{}, false
}
func pinInfo(pin dependencyPin) DependencyInfo {
	return DependencyInfo{Kind: "yt-dlp", Name: "yt-dlp", Version: extractorVersion, Source: extractorAssets, AssetURL: "https://github.com/yt-dlp/yt-dlp/releases/download/" + extractorVersion + "/" + pin.asset, SHA256: pin.digest, DownloadSizeLabel: pin.sizeLabel, License: "Unlicense project; bundled executable includes ISC, MIT and other third-party licenses", LicenseURL: "https://github.com/yt-dlp/yt-dlp/blob/" + extractorVersion + "/THIRD_PARTY_LICENSES.txt", Status: "available", Managed: true, Message: "Optional verified-version download. SHA-256 pin comes from the immutable publisher release; no installation or update occurs until explicitly requested."}
}
func DependencyCatalog() []DependencyInfo {
	p, ok := extractorPin(runtime.GOOS, runtime.GOARCH)
	extractor := pinInfo(p)
	if !ok {
		extractor.Managed = false
		extractor.Status = "unsupported"
		extractor.AssetURL = ""
		extractor.Message = "No verified managed executable for this platform; use an installed compatible standalone executable."
	}
	return []DependencyInfo{extractor,
		{Kind: "ffmpeg", Name: "FFmpeg", Source: "https://ffmpeg.org/download.html", License: "LGPL-2.1-or-later / GPL depending on build", LicenseURL: "https://ffmpeg.org/legal.html", Status: "manual", Message: "Optional existing local executable for merging/conversion. FFmpeg publishes source; Windows binary builds are separately maintained. No unverified binary is downloaded or bundled."},
		{Kind: "ffprobe", Name: "ffprobe", Source: "https://ffmpeg.org/download.html", License: "LGPL-2.1-or-later / GPL depending on build", LicenseURL: "https://ffmpeg.org/legal.html", Status: "manual", Message: "Optional existing local companion used to inspect and verify actual media output."},
		{Kind: "deno", Name: "Deno (optional JS runtime)", Source: "https://github.com/yt-dlp/yt-dlp/wiki/EJS", License: "MIT (Deno project)", LicenseURL: "https://github.com/denoland/deno/blob/main/LICENSE", Status: "unsupported", Message: "Full current YouTube extraction requires an optional external JS runtime (Deno 2.3+ recommended by upstream). This candidate deliberately disables challenge scripts and remote code until an authorized workflow is verified."},
	}
}

// CheckExtractorUpdate is an explicit, read-only request to GitHub's official
// release API. A newer tag is notice only; it is not promoted to a trusted pin.
func CheckExtractorUpdate(ctx context.Context) (DependencyInfo, error) {
	p, ok := extractorPin(runtime.GOOS, runtime.GOARCH)
	if !ok {
		return DependencyInfo{}, errors.New("managed extractor is unavailable on this platform")
	}
	info := pinInfo(p)
	client := NewPublicMediaClient()
	defer client.CloseIdleConnections()
	ctx, cancel := context.WithTimeout(ctx, 10*time.Second)
	defer cancel()
	req, e := http.NewRequestWithContext(ctx, "GET", "https://api.github.com/repos/yt-dlp/yt-dlp/releases/latest", nil)
	if e != nil {
		return info, e
	}
	req.Header.Set("Accept", "application/vnd.github+json")
	req.Header.Set("User-Agent", "YouWantDownload dependency check")
	rsp, e := client.Do(req)
	if e != nil {
		return info, errors.New("official latest version check unavailable")
	}
	defer rsp.Body.Close()
	if rsp.StatusCode != http.StatusOK {
		return info, errors.New("official latest version check unavailable")
	}
	var latest struct {
		Tag        string `json:"tag_name"`
		Draft      bool   `json:"draft"`
		Prerelease bool   `json:"prerelease"`
	}
	data, e := io.ReadAll(io.LimitReader(rsp.Body, (2<<20)+1))
	if e != nil || len(data) > 2<<20 || json.Unmarshal(data, &latest) != nil || latest.Draft || latest.Prerelease || !validVersion(latest.Tag) {
		return info, errors.New("official release response could not be verified")
	}
	info.LastChecked = time.Now().UTC().Format(time.RFC3339)
	info.LatestVersion = latest.Tag
	if latest.Tag != extractorVersion {
		info.Message = "Publisher reports a different version. The current managed pin is unchanged; a newer asset requires a reviewed integrity pin before installation."
	}
	return info, nil
}

var versionShape = regexp.MustCompile(`^\d{4}\.\d{2}\.\d{2}$`)

func validVersion(v string) bool {
	if !versionShape.MatchString(v) {
		return false
	}
	_, e := time.Parse("2006.01.02", v)
	return e == nil
}

// InspectPinnedExtractorDownload retrieves the exact Content-Length only if
// provided by the official asset endpoint. It never writes or executes a file.
func InspectPinnedExtractorDownload(ctx context.Context) (DependencyInfo, error) {
	p, ok := extractorPin(runtime.GOOS, runtime.GOARCH)
	if !ok {
		return DependencyInfo{}, errors.New("managed extractor unavailable")
	}
	info := pinInfo(p)
	client := dependencyHTTPClient()
	defer client.CloseIdleConnections()
	ctx, cancel := context.WithTimeout(ctx, 12*time.Second)
	defer cancel()
	req, e := http.NewRequestWithContext(ctx, "HEAD", info.AssetURL, nil)
	if e != nil {
		return info, e
	}
	rsp, e := client.Do(req)
	if e != nil {
		return info, errors.New("official asset information unavailable")
	}
	defer rsp.Body.Close()
	if rsp.StatusCode < 200 || rsp.StatusCode >= 300 {
		return info, errors.New("official asset information unavailable")
	}
	if rsp.ContentLength > 0 && rsp.ContentLength <= maxToolSize {
		info.DownloadBytes = rsp.ContentLength
	}
	info.LastChecked = time.Now().UTC().Format(time.RFC3339)
	return info, nil
}
func dependencyHTTPClient() *http.Client {
	c := NewPublicMediaClient()
	prev := c.CheckRedirect
	c.CheckRedirect = func(r *http.Request, via []*http.Request) error {
		if e := prev(r, via); e != nil {
			return e
		}
		h := strings.ToLower(r.URL.Hostname())
		if h != "github.com" && h != "release-assets.githubusercontent.com" && h != "objects.githubusercontent.com" {
			return errors.New("unrecognized publisher asset redirect")
		}
		return nil
	}
	return c
}
func toolRoot(root string) (string, error) {
	if !filepath.IsAbs(root) {
		return "", errors.New("component storage must be an absolute app-owned directory")
	}
	return filepath.Clean(root), nil
}
func toolDir(root string) (string, error) {
	root, e := toolRoot(root)
	if e != nil {
		return "", e
	}
	return filepath.Join(root, "yt-dlp", extractorVersion), nil
}
func verifyPinned(path string, p dependencyPin) (int64, error) {
	st, e := os.Lstat(path)
	if e != nil {
		return 0, e
	}
	if !st.Mode().IsRegular() || st.Size() < 1 || st.Size() > maxToolSize {
		return 0, errors.New("component file is not a valid regular executable")
	}
	f, e := os.Open(path)
	if e != nil {
		return 0, e
	}
	defer f.Close()
	opened, e := f.Stat()
	if e != nil || !os.SameFile(st, opened) {
		return 0, errors.New("component changed during verification")
	}
	h := sha256.New()
	n, e := io.Copy(h, io.LimitReader(f, maxToolSize+1))
	if e != nil || n != st.Size() || hex.EncodeToString(h.Sum(nil)) != p.digest {
		return 0, errors.New("component integrity check failed")
	}
	return n, nil
}
func PinnedExtractor(root string) (DependencyInfo, error) {
	p, ok := extractorPin(runtime.GOOS, runtime.GOARCH)
	if !ok {
		return DependencyInfo{}, errors.New("managed extractor unavailable")
	}
	info := pinInfo(p)
	dir, e := toolDir(root)
	if e != nil {
		return info, e
	}
	canonical, ce := filepath.EvalSymlinks(dir)
	if ce != nil {
		return info, ce
	}
	if !sameCleanPath(canonical, dir) {
		return info, errors.New("component path traverses a symbolic link")
	}
	file := filepath.Join(dir, p.filename)
	n, e := verifyPinned(file, p)
	if e != nil {
		return info, e
	}
	info.Path = file
	info.Status = "verified-file"
	info.DownloadBytes = n
	info.Message = "Pinned file checksum matches publisher release. Runtime compatibility must be checked separately."
	return info, nil
}
func InstallPinnedExtractor(ctx context.Context, root string, progress func(DependencyProgress)) (DependencyInfo, error) {
	p, ok := extractorPin(runtime.GOOS, runtime.GOARCH)
	if !ok {
		return DependencyInfo{}, errors.New("managed extractor unavailable")
	}
	release, e := componentLock(root, false, true)
	if e != nil {
		return DependencyInfo{}, e
	}
	defer release()
	client := dependencyHTTPClient()
	defer client.CloseIdleConnections()
	return installWithClient(ctx, root, p, client, progress)
}
func installWithClient(parent context.Context, root string, p dependencyPin, c *http.Client, progress func(DependencyProgress)) (DependencyInfo, error) {
	ctx, cancel := context.WithTimeout(parent, 3*time.Minute)
	defer cancel()
	info := pinInfo(p)
	dir, e := toolDir(root)
	if e != nil {
		return info, e
	}
	if canonical, ce := filepath.EvalSymlinks(dir); ce == nil && !sameCleanPath(canonical, dir) {
		return info, errors.New("component path traverses a symbolic link")
	}
	if n, e := verifyPinned(filepath.Join(dir, p.filename), p); e == nil {
		info.Status = "verified-file"
		info.Path = filepath.Join(dir, p.filename)
		info.DownloadBytes = n
		return info, nil
	}
	if _, e = os.Lstat(dir); e == nil {
		return info, errors.New("component version directory already exists but is not verified; no existing files were replaced")
	}
	base := filepath.Dir(dir)
	if e = makeNoReparseDir(base); e != nil {
		return info, e
	}
	stage, e := os.MkdirTemp(base, ".install-")
	if e != nil {
		return info, e
	}
	defer os.RemoveAll(stage)
	report := func(state string, n, total int64) {
		if progress != nil {
			progress(DependencyProgress{State: state, ReceivedBytes: n, TotalBytes: total})
		}
	}
	report("downloading", 0, 0)
	req, e := http.NewRequestWithContext(ctx, http.MethodGet, info.AssetURL, nil)
	if e != nil {
		return info, e
	}
	rsp, e := c.Do(req)
	if e != nil {
		return info, errors.New("official component download unavailable")
	}
	defer rsp.Body.Close()
	if rsp.StatusCode != http.StatusOK || rsp.ContentLength > maxToolSize {
		return info, errors.New("official component size or response invalid")
	}
	file := filepath.Join(stage, p.filename)
	f, e := os.OpenFile(file, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0700)
	if e != nil {
		return info, e
	}
	h := sha256.New()
	w := io.MultiWriter(f, h)
	buf := make([]byte, 128<<10)
	var n int64
	lastReport := time.Now()
	for {
		if e = ctx.Err(); e != nil {
			break
		}
		k, re := rsp.Body.Read(buf)
		if k > 0 {
			n += int64(k)
			if n > maxToolSize {
				e = errors.New("component exceeded maximum size")
				break
			}
			if _, e = w.Write(buf[:k]); e != nil {
				break
			}
			if time.Since(lastReport) >= 100*time.Millisecond {
				report("downloading", n, max(0, rsp.ContentLength))
				lastReport = time.Now()
			}
		}
		if re == io.EOF {
			break
		}
		if re != nil {
			e = re
			break
		}
	}
	if e == nil {
		e = f.Sync()
	}
	closeErr := f.Close()
	if e == nil {
		e = closeErr
	}
	if e != nil {
		return info, e
	}
	report("verifying", n, max(0, rsp.ContentLength))
	if n < 1 || rsp.ContentLength >= 0 && n != rsp.ContentLength || hex.EncodeToString(h.Sum(nil)) != p.digest {
		return info, errors.New("component download failed pinned SHA-256 verification; no executable installed")
	}
	if e = ctx.Err(); e != nil {
		return info, e
	}
	if _, e = verifyPinned(file, p); e != nil {
		return info, e
	}
	report("installing", n, n)
	// Rename the private staging directory atomically. Never overwrite an
	// existing known or unknown component directory. Version upgrades use new
	// version directories and leave known-good old ones untouched.
	if _, e = os.Lstat(dir); !os.IsNotExist(e) {
		return info, errors.New("component directory appeared during installation; no file was replaced")
	}
	if e = commitOutput(stage, dir); e != nil {
		return info, e
	}
	info.Status = "verified-file"
	info.Path = filepath.Join(dir, p.filename)
	info.DownloadBytes = n
	info.Message = "Pinned executable installed and verified. No process has been started."
	report("completed", n, n)
	return info, nil
}
func RemovePinnedExtractor(root string) error {
	release, e := componentLock(root, false, false)
	if os.IsNotExist(e) {
		return nil
	}
	if e != nil {
		return e
	}
	defer release()
	info, e := PinnedExtractor(root)
	if os.IsNotExist(e) {
		return nil
	}
	if e != nil {
		return errors.New("unknown or damaged component not removed automatically")
	}
	dir := filepath.Dir(info.Path)
	entries, e := os.ReadDir(dir)
	if e != nil {
		return e
	}
	if len(entries) != 1 || entries[0].Name() != filepath.Base(info.Path) {
		return errors.New("component directory contains additional files; nothing removed")
	}
	if e = os.Remove(info.Path); e != nil {
		return e
	}
	return os.Remove(dir)
}

// InspectLocalTool performs a real version command only for an explicitly
// chosen trusted local executable. It is not a signature verification of an
// arbitrary user-managed binary, and does not install or update anything.
func InspectLocalTool(parent context.Context, kind, path string) (DependencyInfo, error) {
	expected := map[string]string{"yt-dlp": "--version", "ffmpeg": "-version", "ffprobe": "-version", "deno": "--version"}
	flag, ok := expected[kind]
	if !ok || !filepath.IsAbs(path) {
		return DependencyInfo{}, errors.New("choose a supported absolute local executable path")
	}
	base := strings.ToLower(filepath.Base(path))
	if base != kind && base != kind+".exe" && !(kind == "yt-dlp" && (base == "yt-dlp_linux" || base == "yt-dlp_linux_aarch64")) {
		return DependencyInfo{}, errors.New("executable name does not match the selected component")
	}
	st, e := os.Stat(path)
	if e != nil || !st.Mode().IsRegular() {
		return DependencyInfo{}, errors.New("local executable is unavailable")
	}
	ctx, cancel := context.WithTimeout(parent, 8*time.Second)
	defer cancel()
	dir, e := os.MkdirTemp("", "ywd-tool-check-")
	if e != nil {
		return DependencyInfo{}, e
	}
	defer os.RemoveAll(dir)
	cmd := exec.CommandContext(ctx, path, flag)
	configureCommand(cmd)
	cmd.Dir = dir
	cmd.Env = extractorEnvironment(dir)
	out := outputBuffer{limit: 64 << 10}
	cmd.Stdout = &out
	cmd.Stderr = &out
	if e = runConfigured(cmd); e != nil {
		return DependencyInfo{}, errors.New("local executable version check failed")
	}
	first := strings.SplitN(strings.TrimSpace(out.String()), "\n", 2)[0]
	fields := strings.Fields(first)
	version := ""
	switch kind {
	case "yt-dlp":
		if len(fields) == 1 && validVersion(fields[0]) {
			version = fields[0]
		}
	case "ffmpeg", "ffprobe":
		if len(fields) >= 3 && fields[0] == kind && fields[1] == "version" {
			version = fields[2]
		}
	case "deno":
		if len(fields) >= 2 && fields[0] == "deno" {
			version = fields[1]
		}
	}
	if version == "" {
		return DependencyInfo{}, errors.New("component did not report an expected version")
	}
	var info DependencyInfo
	for _, d := range DependencyCatalog() {
		if d.Kind == kind {
			info = d
			break
		}
	}
	info.Version = display(version, 80)
	info.Path = path
	info.Managed = false
	info.Status = "version-checked"
	info.Message = "The selected local tool reported its version; its publisher signature was not checked."
	info.LastChecked = time.Now().UTC().Format(time.RFC3339)
	return info, nil
}

// AcquirePinnedExtractor holds a cross-process shared lease for the complete
// resolver operation. The caller must defer release until the child and its
// subprocesses have stopped. Removal and installation acquire exclusive locks.
// A missing component is not installed or created by this read path.
func AcquirePinnedExtractor(root string) (DependencyInfo, func(), error) {
	release, e := componentLock(root, true, false)
	if e != nil {
		return DependencyInfo{}, nil, e
	}
	info, e := PinnedExtractor(root)
	if e != nil {
		release()
		return info, nil, e
	}
	return info, release, nil
}
func componentLock(root string, shared, create bool) (func(), error) {
	root, e := toolRoot(root)
	if e != nil {
		return nil, e
	}
	base := filepath.Join(root, "yt-dlp")
	if create {
		if e = makeNoReparseDir(base); e != nil {
			return nil, e
		}
	}
	canonical, e := filepath.EvalSymlinks(base)
	if e != nil {
		return nil, e
	}
	if !sameCleanPath(canonical, base) {
		return nil, errors.New("component storage traverses a symbolic link")
	}
	lockPath := filepath.Join(base, ".component.lock")
	if st, e := os.Lstat(lockPath); e == nil && !st.Mode().IsRegular() {
		return nil, errors.New("component lock is not a regular file")
	}
	f, e := os.OpenFile(lockPath, os.O_CREATE|os.O_RDWR, 0600)
	if e != nil {
		return nil, e
	}
	st, e := os.Lstat(lockPath)
	opened, ferr := f.Stat()
	if e != nil || ferr != nil || !st.Mode().IsRegular() || !os.SameFile(st, opened) {
		f.Close()
		return nil, errors.New("component lock changed while opening")
	}
	if e = lockComponentFile(f, shared); e != nil {
		f.Close()
		return nil, e
	}
	return func() { f.Close() }, nil
}

// Check the closest existing ancestor BEFORE mkdir so a pre-existing
// junction/symlink cannot cause component installation to create folders on
// its target. Verify the resulting directory again before using it. This
// does not claim isolation against a hostile concurrent local filesystem
// actor; component paths remain app-owned and version directories immutable.
func makeNoReparseDir(dir string) error {
	for existing := dir; ; existing = filepath.Dir(existing) {
		st, e := os.Lstat(existing)
		if e == nil {
			canonical, ce := filepath.EvalSymlinks(existing)
			if !st.IsDir() || ce != nil || !sameCleanPath(canonical, existing) {
				return errors.New("component directory cannot traverse a symbolic link or reparse point")
			}
			break
		}
		if !os.IsNotExist(e) {
			return e
		}
		if filepath.Dir(existing) == existing {
			return e
		}
	}
	if e := os.MkdirAll(dir, 0700); e != nil {
		return e
	}
	canonical, e := filepath.EvalSymlinks(dir)
	if e != nil || !sameCleanPath(canonical, dir) {
		return errors.New("component directory cannot traverse a symbolic link or reparse point")
	}
	return nil
}
