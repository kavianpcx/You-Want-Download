package updater

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
	"time"
)

const releaseURL = "https://github.com/kavianpcx/You-Want-Download/releases"
const apiURL = "https://api.github.com/repos/kavianpcx/You-Want-Download/releases/latest"
const maxPackage = 128 << 20

type Mode string

const (
	Manual   Mode = "manual"
	Portable Mode = "windows-portable"
	Setup    Mode = "windows-setup"
)

type Info struct {
	Status     string `json:"status"`
	Message    string `json:"message"`
	Version    string `json:"version,omitempty"`
	URL        string `json:"url"`
	Mode       Mode   `json:"mode"`
	CanInstall bool   `json:"canInstall"`
}
type asset struct {
	Name   string `json:"name"`
	URL    string `json:"browser_download_url"`
	Digest string `json:"digest"`
	Size   int64  `json:"size"`
	State  string `json:"state"`
}
type release struct {
	Tag        string  `json:"tag_name"`
	Draft      bool    `json:"draft"`
	Prerelease bool    `json:"prerelease"`
	Assets     []asset `json:"assets"`
}

var versionPattern = regexp.MustCompile(`^v?(0|[1-9][0-9]{0,8})[.](0|[1-9][0-9]{0,8})[.](0|[1-9][0-9]{0,8})$`)
var digestPattern = regexp.MustCompile(`^sha256:[0-9a-f]{64}$`)

func version(raw string) ([3]int, bool) {
	var out [3]int
	match := versionPattern.FindStringSubmatch(raw)
	if match == nil {
		return out, false
	}
	for i := range out {
		out[i], _ = strconv.Atoi(match[i+1])
	}
	return out, true
}
func newer(a, b string) bool {
	x, ok := version(a)
	y, valid := version(b)
	if !ok || !valid {
		return false
	}
	for i := range x {
		if x[i] != y[i] {
			return x[i] > y[i]
		}
	}
	return false
}
func (r release) packageFor(mode Mode) (asset, error) {
	var found asset
	if _, valid := version(r.Tag); !valid || !strings.HasPrefix(r.Tag, "v") || r.Draft || r.Prerelease {
		return found, errors.New("invalid stable release")
	}
	v := strings.TrimPrefix(r.Tag, "v")
	var suffix string
	switch mode {
	case Setup:
		suffix = "x64-Setup.exe"
	case Portable:
		suffix = "Portable.exe"
	default:
		return found, errors.New("automatic installation isn't supported for this build")
	}
	want := "You-Want-Download-" + v + "-" + suffix
	for _, a := range r.Assets {
		if a.Name != want {
			continue
		}
		if found.Name != "" {
			return asset{}, errors.New("duplicate update asset")
		}
		found = a
	}
	if found.Name == "" || found.State != "uploaded" || found.Size <= 0 || found.Size > maxPackage ||
		!digestPattern.MatchString(found.Digest) || found.URL != releaseURL+"/download/"+r.Tag+"/"+want {
		return asset{}, errors.New("GitHub did not provide a verified package for this installation")
	}
	return found, nil
}

func allowedURL(u *url.URL, hosts ...string) bool {
	if u == nil || u.Scheme != "https" || u.User != nil || u.Fragment != "" {
		return false
	}
	for _, h := range hosts {
		if u.Host == h {
			return true
		}
	}
	return false
}

func apiClient() *http.Client {
	return &http.Client{Timeout: 10 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return errors.New("GitHub API redirected unexpectedly") }}
}
func downloadClient() *http.Client {
	return &http.Client{Timeout: 3 * time.Minute, CheckRedirect: func(r *http.Request, prior []*http.Request) error {
		if len(prior) > 4 || !allowedURL(r.URL, "release-assets.githubusercontent.com", "objects.githubusercontent.com", "github-releases.githubusercontent.com") {
			return errors.New("unexpected release asset redirect")
		}
		return nil
	}}
}
func latest(ctx context.Context, client *http.Client) (release, error) {
	var r release
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, apiURL, nil)
	if err != nil {
		return r, err
	}
	req.Header.Set("Accept", "application/vnd.github+json")
	req.Header.Set("User-Agent", "You-Want-Download updater")
	res, err := client.Do(req)
	if err != nil {
		return r, err
	}
	defer res.Body.Close()
	if res.StatusCode != http.StatusOK {
		return r, fmt.Errorf("GitHub returned HTTP %d", res.StatusCode)
	}
	const maxMetadata = 1 << 20
	body, err := io.ReadAll(io.LimitReader(res.Body, maxMetadata+1))
	if err != nil {
		return r, err
	}
	if len(body) > maxMetadata {
		return r, errors.New("release metadata is too large")
	}
	if err = json.Unmarshal(body, &r); err != nil {
		return r, err
	}
	if _, ok := version(r.Tag); !ok || !strings.HasPrefix(r.Tag, "v") || r.Prerelease || r.Draft {
		return r, errors.New("GitHub did not return a valid stable version")
	}
	return r, nil
}

func download(ctx context.Context, client *http.Client, dir string, a asset) (string, error) {
	url, err := url.Parse(a.URL)
	if err != nil || !allowedURL(url, "github.com") || !strings.HasPrefix(a.URL, releaseURL+"/download/") ||
		filepath.Base(a.Name) != a.Name || strings.ContainsAny(a.Name, `/\:`) || !digestPattern.MatchString(a.Digest) || a.Size <= 0 || a.Size > maxPackage {
		return "", errors.New("invalid package metadata")
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, a.URL, nil)
	if err != nil {
		return "", err
	}
	res, err := client.Do(req)
	if err != nil {
		return "", err
	}
	defer res.Body.Close()
	if res.StatusCode != http.StatusOK || (res.ContentLength >= 0 && res.ContentLength != a.Size) {
		return "", errors.New("unexpected release download response")
	}
	path := filepath.Join(dir, a.Name)
	out, err := os.OpenFile(path, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
	if err != nil {
		return "", err
	}
	complete := false
	defer func() {
		out.Close()
		if !complete {
			_ = os.Remove(path)
		}
	}()
	if err = checkBytes(res.Body, out, a); err != nil {
		return "", err
	}
	if err = out.Sync(); err != nil {
		return "", err
	}
	if err = out.Close(); err != nil {
		return "", err
	}
	complete = true
	return path, nil
}

func checkBytes(in io.Reader, out io.Writer, a asset) error {
	hash := sha256.New()
	size, err := io.Copy(io.MultiWriter(out, hash), io.LimitReader(in, a.Size+1))
	if err != nil {
		return err
	}
	if size != a.Size || "sha256:"+hex.EncodeToString(hash.Sum(nil)) != a.Digest {
		return errors.New("release package failed SHA-256 or size verification")
	}
	return nil
}

// InstalledUpdateNotifications reports whether this executable is the supported
// Windows installer build. Portable and manual builds still support manual checks.
func InstalledUpdateNotifications() bool { return installMode() == Setup }

func Check(ctx context.Context, current string) Info {
	var i Info
	i.URL = releaseURL
	i.Mode = installMode()
	r, err := latest(ctx, apiClient())
	if err != nil {
		i.Status = "error"
		i.Message = "Couldn't check GitHub for updates."
		return i
	}
	i.Version = current
	if !newer(r.Tag, current) {
		i.Status = "current"
		i.Message = "You have the latest published version."
		return i
	}
	i.Status = "available"
	i.Version = r.Tag
	i.URL = releaseURL + "/tag/" + r.Tag
	if _, err = r.packageFor(i.Mode); err == nil {
		i.CanInstall = true
		i.Message = "A verified update is available to install."
	} else {
		i.Message = "A newer version is available. Open its release page for a manual update."
	}
	return i
}
