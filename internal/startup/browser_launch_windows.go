//go:build windows

package startup

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"strings"

	"golang.org/x/sys/windows"
)

const browserLaunchReceipt = "browser-launch.json"
const maxBrowserExecutableSize = 512 << 20

var browserVersionPattern = regexp.MustCompile(`^[0-9]+\.[0-9]+\.[0-9]+(?:[-+][A-Za-z0-9.-]{1,60})?$`)
var browserDigestPattern = regexp.MustCompile(`^[a-f0-9]{64}$`)

type browserLaunchRecord struct {
	Path    string `json:"path"`
	Version string `json:"version"`
	SHA256  string `json:"sha256"`
	Size    int64  `json:"size"`
}

func browserLaunchRoot() (string, error) {
	root, err := os.UserConfigDir()
	if err != nil {
		return "", err
	}
	if !filepath.IsAbs(root) {
		return "", errors.New("browser launch user configuration is not an absolute path")
	}
	return filepath.Join(root, "YouWantDownload"), nil
}

// Refuse reparse points (including junctions), UNC/network paths and nonlocal
// drive forms. Browser payloads never supply these paths.
func browserLocalPath(path string, directory bool) error {
	if !filepath.IsAbs(path) || len(filepath.VolumeName(path)) != 2 || path != filepath.Clean(path) || strings.ContainsAny(path, "\x00\r\n") {
		return errors.New("browser launch path is not a local absolute path")
	}
	drive, _ := windows.UTF16PtrFromString(filepath.VolumeName(path) + `\`)
	kind := windows.GetDriveType(drive)
	if kind != windows.DRIVE_FIXED && kind != windows.DRIVE_REMOVABLE {
		return errors.New("browser launch requires a local disk")
	}
	for p, first := path, true; ; p, first = filepath.Dir(p), false {
		name, err := windows.UTF16PtrFromString(p)
		if err != nil {
			return err
		}
		attrs, err := windows.GetFileAttributes(name)
		if err != nil {
			return err
		}
		if attrs&windows.FILE_ATTRIBUTE_REPARSE_POINT != 0 {
			return errors.New("browser launch does not follow reparse points")
		}
		wantDirectory := directory || !first
		if wantDirectory != (attrs&windows.FILE_ATTRIBUTE_DIRECTORY != 0) {
			return errors.New("browser launch path type changed")
		}
		if filepath.Dir(p) == p {
			break
		}
	}
	return nil
}

// Hold a Windows read handle which denies concurrent write/delete sharing
// from SHA verification through CreateProcess. This closes a simple
// replace-the-file-after-hash race. No browser data is involved in this path.
func openBrowserLaunchExecutable(path string) (*os.File, error) {
	if _, err := commandFor(path); err != nil {
		return nil, err
	}
	if err := browserLocalPath(path, false); err != nil {
		return nil, err
	}
	name, err := windows.UTF16PtrFromString(path)
	if err != nil {
		return nil, err
	}
	h, err := windows.CreateFile(name, windows.GENERIC_READ, windows.FILE_SHARE_READ, nil, windows.OPEN_EXISTING, windows.FILE_ATTRIBUTE_NORMAL|windows.FILE_FLAG_OPEN_REPARSE_POINT, 0)
	if err != nil {
		return nil, err
	}
	var native windows.ByHandleFileInformation
	if err := windows.GetFileInformationByHandle(h, &native); err != nil || native.FileAttributes&(windows.FILE_ATTRIBUTE_REPARSE_POINT|windows.FILE_ATTRIBUTE_DIRECTORY) != 0 {
		windows.CloseHandle(h)
		return nil, errors.New("browser launch opened an invalid file")
	}
	f := os.NewFile(uintptr(h), path)
	info, err := f.Stat()
	if err != nil || !info.Mode().IsRegular() || info.Size() < 1 || info.Size() > maxBrowserExecutableSize {
		f.Close()
		return nil, errors.New("browser launch executable is not a bounded regular file")
	}
	return f, nil
}
func browserExecutableDigest(f *os.File) (string, int64, error) {
	h := sha256.New()
	n, err := io.Copy(h, io.LimitReader(f, maxBrowserExecutableSize+1))
	if err != nil {
		return "", 0, err
	}
	if n < 1 || n > maxBrowserExecutableSize {
		return "", 0, errors.New("invalid browser launch executable size")
	}
	return hex.EncodeToString(h.Sum(nil)), n, nil
}

// RecordBrowserLaunch is called ONLY by the actual primary app after explicit
// native messaging registration, or verified preparation on primary startup.
// A fresh portable launch without integration does not create this record.
func RecordBrowserLaunch(version string) error {
	if !browserVersionPattern.MatchString(version) {
		return errors.New("invalid application version")
	}
	path, err := os.Executable()
	if err != nil {
		return err
	}
	path, err = filepath.Abs(path)
	if err != nil {
		return err
	}
	f, err := openBrowserLaunchExecutable(path)
	if err != nil {
		return err
	}
	hash, size, err := browserExecutableDigest(f)
	f.Close()
	if err != nil {
		return err
	}
	dir, err := browserLaunchRoot()
	if err != nil {
		return err
	}
	if err = os.MkdirAll(dir, 0700); err != nil {
		return err
	}
	if err = browserLocalPath(dir, true); err != nil {
		return err
	}
	temp, err := os.CreateTemp(dir, ".browser-launch-*")
	if err != nil {
		return err
	}
	name := temp.Name()
	defer os.Remove(name)
	err = json.NewEncoder(temp).Encode(browserLaunchRecord{Path: path, Version: version, SHA256: hash, Size: size})
	if closeErr := temp.Close(); err == nil {
		err = closeErr
	}
	if err != nil {
		return err
	}
	return os.Rename(name, filepath.Join(dir, browserLaunchReceipt))
}
func readBrowserLaunchRecord() (browserLaunchRecord, error) {
	var r browserLaunchRecord
	dir, err := browserLaunchRoot()
	if err != nil {
		return r, err
	}
	path := filepath.Join(dir, browserLaunchReceipt)
	if err = browserLocalPath(path, false); err != nil {
		return r, err
	}
	file, err := os.Open(path)
	if err != nil {
		return r, err
	}
	defer file.Close()
	raw, err := io.ReadAll(io.LimitReader(file, 8193))
	if err != nil || len(raw) > 8192 {
		return r, errors.New("invalid browser launch receipt")
	}
	decoder := json.NewDecoder(bytes.NewReader(raw))
	decoder.DisallowUnknownFields()
	if decoder.Decode(&r) != nil || decoder.Decode(new(any)) != io.EOF ||
		!browserVersionPattern.MatchString(r.Version) || !browserDigestPattern.MatchString(r.SHA256) || r.Size < 1 || r.Size > maxBrowserExecutableSize {
		return browserLaunchRecord{}, errors.New("invalid browser launch receipt")
	}
	return r, nil
}

// WakeOrLaunchBrowserReview first uses the existing primary instance's local
// named event. If the app is fully closed, only its last recorded exact local
// executable is eligible, never a path/URL/argument supplied by the browser.
// The ordinary primary-instance guard runs before the app creates an engine,
// including if two helpers race to start a closed app.
// true means event signaled or process creation accepted, not UI/transfer proof.
func WakeOrLaunchBrowserReview() bool {
	if signalExistingWindow(windowEventName) {
		return true
	}
	r, err := readBrowserLaunchRecord()
	if err != nil {
		return false
	}
	f, err := openBrowserLaunchExecutable(r.Path)
	if err != nil {
		return false
	}
	defer f.Close()
	got, size, err := browserExecutableDigest(f)
	if err != nil || got != r.SHA256 || size != r.Size {
		return false
	}
	// A primary may have started while hashing. Prefer its event rather than
	// creating another process unnecessarily.
	if signalExistingWindow(windowEventName) {
		return true
	}
	cmd := exec.Command(r.Path)
	cmd.Dir = filepath.Dir(r.Path)
	if cmd.Start() != nil {
		return false
	}
	_ = cmd.Process.Release()
	return true
}
