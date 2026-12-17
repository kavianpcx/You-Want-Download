package main

import (
	"errors"
	"os"
	"path/filepath"
	"strings"

	"github.com/kavianpcx/You-Want-Download/internal/downloader"
)

var errFilePropertiesUnavailable = errors.New("Windows Properties is only available for an existing completed file")

// Resolve the target from a download record, never from a caller-supplied path.
// Do not hand devices, alternate streams, symlinks, directories, or out-of-job
// paths to Explorer. A legitimate redirected Downloads directory is supported.
func completedPropertiesTarget(j *downloader.Job) (string, error) {
	if j == nil || j.Status != "completed" || !filepath.IsAbs(j.Target) || !filepath.IsAbs(j.Directory) {
		return "", errFilePropertiesUnavailable
	}
	name := j.FileName
	if name == "" || name == "." || name == ".." || !filepath.IsLocal(name) || strings.ContainsAny(name, "/\\:\x00\r\n") || strings.TrimRight(name, " .") != name {
		return "", errFilePropertiesUnavailable
	}
	clean := filepath.Clean(j.Target)
	dir := filepath.Clean(j.Directory)
	for _, raw := range []string{j.Target, j.Directory} {
		slashed := strings.ReplaceAll(raw, "\\", "/")
		if strings.HasPrefix(slashed, "//?/") || strings.HasPrefix(slashed, "//./") || strings.ContainsAny(slashed, "\x00\r\n") || strings.Contains(raw[len(filepath.VolumeName(raw)):], ":") {
			return "", errFilePropertiesUnavailable
		}
	}
	if clean != filepath.Join(dir, name) || j.Target != clean {
		return "", errFilePropertiesUnavailable
	}
	info, err := os.Lstat(clean)
	if err != nil || !info.Mode().IsRegular() {
		return "", errFilePropertiesUnavailable
	}
	if j.Total != nil && info.Size() != *j.Total {
		return "", errFilePropertiesUnavailable
	}
	return clean, nil
}

type CompletedFileActionState struct {
	FileExists        bool `json:"fileExists"`
	WindowsProperties bool `json:"windowsProperties"`
}

func (a *App) completedFileForDesktop(id string) (string, error) {
	if !validPropertiesID(id) || a.forceQuit.Load() || a.waitForEngine() != nil {
		return "", errFilePropertiesUnavailable
	}
	j, err := a.engine.Get(id)
	if err != nil {
		return "", errFilePropertiesUnavailable
	}
	return completedPropertiesTarget(j)
}

// CompletedFileActions authorizes one contextual display. It must still be
// rechecked by the native action. No history/list request is involved.
func (a *App) CompletedFileActions(id string) CompletedFileActionState {
	_, err := a.completedFileForDesktop(id)
	exists := err == nil
	return CompletedFileActionState{FileExists: exists, WindowsProperties: exists && windowsFilePropertiesSupported}
}

func (a *App) ShowWindowsProperties(id string) error {
	if !windowsFilePropertiesSupported {
		return errFilePropertiesUnavailable
	}
	path, err := a.completedFileForDesktop(id)
	if err != nil {
		return err
	}
	return showPlatformFileProperties(path)
}
