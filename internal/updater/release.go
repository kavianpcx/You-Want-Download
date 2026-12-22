package updater

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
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
const manifestName = "update-manifest.json"
const latestManifestURL = releaseURL + "/latest/download/" + manifestName

var errNoManifest = errors.New("the published release has no update manifest")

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

// Progress describes bytes written to the staging file and the subsequent
// verification step. Download progress is not permission to run the package.
type Progress struct {
	Phase      string `json:"phase"`
	Downloaded int64  `json:"downloaded"`
	Total      int64  `json:"total"`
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

func manifestClient() *http.Client {
	return &http.Client{Timeout: 15 * time.Second, CheckRedirect: func(req *http.Request, prior []*http.Request) error {
		if len(prior) <= 4 && allowedAssetHost(req.URL) {
			return nil
		}
		// GitHub first resolves /latest/download/ to the same repository's tagged asset.
		if len(prior) == 1 && prior[0].URL.String() == latestManifestURL && allowedURL(req.URL, "github.com") {
			tag, ok := strings.CutPrefix(req.URL.String(), releaseURL+"/download/")
			if ok {
				tag, ok = strings.CutSuffix(tag, "/"+manifestName)
				if _, valid := version(tag); ok && valid && strings.HasPrefix(tag, "v") {
					return nil
				}
			}
		}
		return errors.New("unexpected update manifest redirect")
	}}
}

func allowedAssetHost(u *url.URL) bool {
	return allowedURL(u, "release-assets.githubusercontent.com", "objects.githubusercontent.com", "github-releases.githubusercontent.com")
}

func downloadClient() *http.Client {
	return &http.Client{Timeout: 3 * time.Minute, CheckRedirect: func(r *http.Request, prior []*http.Request) error {
		if len(prior) > 4 || !allowedAssetHost(r.URL) {
			return errors.New("unexpected release asset redirect")
		}
		return nil
	}}
}
func latest(ctx context.Context, client *http.Client) (release, error) {
	return readManifest(ctx, client, "")
}

// The Windows helper independently rereads the offered tag, not the mutable latest
// pointer, and still verifies the locked installer before touching installed files.
func readManifest(ctx context.Context, client *http.Client, tag string) (release, error) {
	var r release
	endpoint := latestManifestURL
	if tag != "" {
		if _, ok := version(tag); !ok || !strings.HasPrefix(tag, "v") {
			return r, errors.New("invalid update version")
		}
		endpoint = releaseURL + "/download/" + tag + "/" + manifestName
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, endpoint, nil)
	if err != nil {
		return r, err
	}
	req.Header.Set("Accept", "application/json")
	req.Header.Set("User-Agent", "You-Want-Download updater")
	req.Header.Set("Cache-Control", "no-cache")
	res, err := client.Do(req)
	if err != nil {
		return r, err
	}
	defer res.Body.Close()
	if res.StatusCode == http.StatusNotFound {
		return r, errNoManifest
	}
	if res.StatusCode != http.StatusOK {
		return r, fmt.Errorf("update manifest returned HTTP %d", res.StatusCode)
	}
	const maxMetadata = 64 << 10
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
	if _, ok := version(r.Tag); !ok || !strings.HasPrefix(r.Tag, "v") || r.Prerelease || r.Draft || (tag != "" && r.Tag != tag) {
		return r, errors.New("update manifest did not contain the expected stable version")
	}
	return r, nil
}

type temporaryDownload struct{ error }

func downloadWithRetry(ctx context.Context, client *http.Client, dir string, a asset, notify func(Progress)) (string, error) {
	for attempt := 0; ; attempt++ {
		path, err := download(ctx, client, dir, a, notify)
		var transient temporaryDownload
		if attempt > 0 || !errors.As(err, &transient) || ctx.Err() != nil {
			return path, err
		}
	}
}

func download(ctx context.Context, client *http.Client, dir string, a asset, notify func(Progress)) (string, error) {
	url, err := url.Parse(a.URL)
	if err != nil || !allowedURL(url, "github.com") || !strings.HasPrefix(a.URL, releaseURL+"/download/") ||
		filepath.Base(a.Name) != a.Name || strings.ContainsAny(a.Name, `/\:`) || !digestPattern.MatchString(a.Digest) || a.Size <= 0 || a.Size > maxPackage {
		return "", errors.New("invalid package metadata")
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, a.URL, nil)
	if err != nil {
		return "", err
	}
	req.Header.Set("User-Agent", "You-Want-Download updater")
	req.Header.Set("Cache-Control", "no-cache")
	res, err := client.Do(req)
	if err != nil {
		if updateTransferInterrupted(err) {
			return "", temporaryDownload{errors.New("The update download timed out. Try again or use Open releases.")}
		}
		return "", errors.New("Couldn't connect to the update download server. Try again or use Open releases.")
	}
	defer res.Body.Close()
	if res.StatusCode != http.StatusOK {
		failure := fmt.Errorf("Couldn't download the update (HTTP %d). Try again or use Open releases.", res.StatusCode)
		switch res.StatusCode {
		case 502, 503, 504:
			return "", temporaryDownload{failure}
		default:
			return "", failure
		}
	}
	if res.ContentLength >= 0 && res.ContentLength != a.Size {
		return "", errors.New("The update download size didn't match. No update was installed.")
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
	if err = checkBytesWithProgress(res.Body, out, a, notify); err != nil {
		if updateTransferInterrupted(err) {
			return "", temporaryDownload{errors.New("The update download was interrupted. Try again or use Open releases.")}
		}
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

func updateTransferInterrupted(err error) bool {
	var network net.Error
	return errors.Is(err, io.ErrUnexpectedEOF) || (errors.As(err, &network) && network.Timeout())
}

func checkBytes(in io.Reader, out io.Writer, a asset) error {
	return checkBytesWithProgress(in, out, a, nil)
}

type updateWriter struct {
	out            io.Writer
	notify         func(Progress)
	total, written int64
	last           time.Time
}

func (w *updateWriter) Write(p []byte) (int, error) {
	n, err := w.out.Write(p)
	w.written += int64(n)
	now := time.Now()
	if err == nil && (w.written == w.total || now.Sub(w.last) >= 150*time.Millisecond) {
		w.notify(Progress{Phase: "downloading", Downloaded: min(w.written, w.total), Total: w.total})
		w.last = now
	}
	return n, err
}

func checkBytesWithProgress(in io.Reader, out io.Writer, a asset, notify func(Progress)) error {
	hash := sha256.New()
	var sink io.Writer = io.MultiWriter(out, hash)
	if notify != nil {
		notify(Progress{Phase: "downloading", Total: a.Size})
		sink = &updateWriter{out: sink, notify: notify, total: a.Size}
	}
	size, err := io.Copy(sink, io.LimitReader(in, a.Size+1))
	if err != nil {
		return err
	}
	if notify != nil && size == a.Size {
		notify(Progress{Phase: "verifying", Downloaded: size, Total: a.Size})
	}
	if size != a.Size || "sha256:"+hex.EncodeToString(hash.Sum(nil)) != a.Digest {
		return errors.New("release package failed SHA-256 or size verification")
	}
	return nil
}

// InstalledUpdateNotifications keeps the app-state field used by older
// frontends. All builds now check on launch; only eligible Windows builds
// actually offer in-app installation.
func InstalledUpdateNotifications() bool { return true }

func Check(ctx context.Context, current string) Info {
	return checkWithClient(ctx, current, manifestClient())
}

func checkWithClient(ctx context.Context, current string, client *http.Client) Info {
	var i Info
	i.URL = releaseURL
	i.Mode = installMode()
	r, err := latest(ctx, client)
	if err != nil {
		i.Status = "error"
		i.Message = "Couldn't read the update list. Try again or use Open releases."
		if errors.Is(err, errNoManifest) {
			i.Message = "No in-app update list is published yet. Use Open releases to check manually."
		}
		return i
	}
	i.Version = current
	if _, ok := version(current); !ok {
		i.Status = "error"
		i.Message = "Couldn't compare this app version with the latest release."
		return i
	}
	if newer(current, r.Tag) {
		i.Status = "newer"
		i.Message = "This build is newer than the latest published release."
		return i
	}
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
