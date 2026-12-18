package browserinbox

import (
	"encoding/json"
	"errors"
	"io"
	"net/url"
	"os"
	"path/filepath"
	"strings"
	"time"
)

const MaxBytes = 524288
const MaxLinks = 200

var errPacket = errors.New("invalid or oversized browser links")

const packetName = "review.json"

type packet struct {
	Links   []string  `json:"links"`
	Created time.Time `json:"created"`
}

// Validate never resolves, fetches, or opens a submitted URL.
func Validate(links []string) ([]string, error) {
	if len(links) == 0 || len(links) > MaxLinks {
		return nil, errPacket
	}
	result := make([]string, 0, len(links))
	seen := make(map[string]bool)
	for _, raw := range links {
		if len(raw) > 2048 || strings.ContainsAny(raw, "\\") || strings.ContainsFunc(raw, func(r rune) bool { return r <= 32 || r == 127 }) {
			return nil, errPacket
		}
		u, err := url.Parse(raw)
		if err != nil || (u.Scheme != "https" && u.Scheme != "http") || u.Hostname() == "" || u.User != nil {
			return nil, errPacket
		}
		if !seen[raw] {
			seen[raw] = true
			result = append(result, raw)
		}
	}
	return result, nil
}

func folder(create bool) (string, error) {
	root, err := os.UserConfigDir()
	if err != nil {
		return "", err
	}
	if create {
		if err := os.MkdirAll(root, 0700); err != nil {
			return "", err
		}
	}
	dir := filepath.Join(root, "YouWantDownload", "browser-inbox")
	// Validate each application-owned path component before going deeper.
	for _, path := range []string{filepath.Dir(dir), dir} {
		if create {
			if err := os.Mkdir(path, 0700); err != nil && !errors.Is(err, os.ErrExist) {
				return "", err
			}
		}
		info, err := os.Lstat(path)
		if err != nil {
			return "", err
		}
		if !info.IsDir() || info.Mode()&os.ModeSymlink != 0 {
			return "", errors.New("invalid browser inbox directory")
		}
	}
	return dir, nil
}

func Put(links []string) error {
	safe, err := Validate(links)
	if err != nil {
		return err
	}
	dir, err := folder(true)
	if err != nil {
		return err
	}
	f, err := os.CreateTemp(dir, ".writing-")
	if err != nil {
		return err
	}
	defer os.Remove(f.Name())
	encoder := json.NewEncoder(f)
	encoder.SetEscapeHTML(false)
	if err := encoder.Encode(packet{safe, time.Now().UTC()}); err != nil {
		f.Close()
		return err
	}
	if err := f.Close(); err != nil {
		return err
	}
	// Atomically expose a complete packet; newer unreviewed submissions replace the old one.
	return os.Rename(f.Name(), filepath.Join(dir, packetName))
}

func Take() ([]string, error) {
	if links, err := takeRequest(); len(links) > 0 || err != nil {
		return links, err
	}
	return takeLegacy()
}

func takeLegacy() ([]string, error) {
	dir, err := folder(false)
	if errors.Is(err, os.ErrNotExist) {
		return nil, nil
	}
	if err != nil {
		return nil, err
	}
	src := filepath.Join(dir, packetName)
	// Claim the packet before opening it so concurrent app instances don't duplicate review.
	if _, err := os.Lstat(src); errors.Is(err, os.ErrNotExist) {
		return nil, nil
	} else if err != nil {
		return nil, err
	}
	claim, err := os.CreateTemp(dir, ".claimed-")
	if err != nil {
		return nil, err
	}
	target := claim.Name()
	defer os.Remove(target)
	if err := claim.Close(); err != nil {
		return nil, err
	}
	if err := os.Rename(src, target); errors.Is(err, os.ErrNotExist) {
		return nil, nil
	} else if err != nil {
		return nil, err
	}
	info, err := os.Lstat(target)
	if err != nil {
		return nil, err
	}
	if !info.Mode().IsRegular() || info.Size() > MaxBytes {
		return nil, errPacket
	}
	f, err := os.Open(target)
	if err != nil {
		return nil, err
	}
	defer f.Close()
	data, err := io.ReadAll(io.LimitReader(f, MaxBytes+1))
	if err != nil {
		return nil, err
	}
	var p packet
	if len(data) > MaxBytes || json.Unmarshal(data, &p) != nil {
		return nil, errPacket
	}
	age := time.Since(p.Created)
	if age > 15*time.Minute || age < -time.Minute {
		return nil, nil
	}
	return Validate(p.Links)
}
