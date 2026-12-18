//go:build windows

package updater

import (
	"context"
	"crypto/sha256"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"syscall"
	"time"
	"unsafe"

	"golang.org/x/sys/windows"
	"golang.org/x/sys/windows/registry"
)

const helperFlag = "--ywd-private-update-helper"
const registryPath = `Software\Microsoft\Windows\CurrentVersion\Uninstall\YouWantDownload`

type handoff struct {
	PID uint32
	Tag string
}

func samePath(a, b string) bool { return strings.EqualFold(filepath.Clean(a), filepath.Clean(b)) }
func localPath(path string) bool {
	volume := filepath.VolumeName(path)
	return filepath.IsAbs(path) && len(volume) == 2 && volume[1] == ':' && !strings.ContainsAny(path, `"`) && !strings.ContainsAny(path, "\r\n")
}
func resolveLocal(path string) (string, error) {
	if !localPath(path) {
		return "", errors.New("only a regular local Windows drive supports in-app updates")
	}
	resolved, err := filepath.EvalSymlinks(path)
	if err != nil {
		return "", err
	}
	if !localPath(resolved) {
		return "", errors.New("only a regular local Windows drive supports in-app updates")
	}
	return resolved, nil
}
func executableMode(exe string) Mode {
	if runtime.GOARCH != "amd64" || !localPath(exe) {
		return Manual
	}
	key, err := registry.OpenKey(registry.CURRENT_USER, registryPath, registry.QUERY_VALUE)
	if err == nil {
		defer key.Close()
		dir, _, err := key.GetStringValue("InstallLocation")
		if err == nil {
			if resolved, e := resolveLocal(dir); e == nil && samePath(exe, filepath.Join(resolved, "You-Want-Download.exe")) {
				if info, e := os.Lstat(filepath.Join(resolved, "Uninstall.exe")); e == nil && info.Mode().IsRegular() {
					return Setup
				}
				return Manual
			}
		}
	}
	if strings.EqualFold(filepath.Base(exe), "You-Want-Download.exe") {
		return Manual
	}
	if strings.HasPrefix(strings.ToLower(filepath.Base(exe)), "you-want-download-") &&
		strings.HasSuffix(strings.ToLower(filepath.Base(exe)), "-portable.exe") {
		return Portable
	}
	return Manual
}
func installMode() Mode {
	exe, err := os.Executable()
	if err != nil {
		return Manual
	}
	exe, err = resolveLocal(exe)
	if err != nil {
		return Manual
	}
	return executableMode(exe)
}
func installCache() (string, error) {
	path, err := os.UserCacheDir()
	if err != nil {
		return "", err
	}
	path = filepath.Join(path, "YouWantDownload", "updates")
	if err = os.MkdirAll(path, 0700); err != nil {
		return "", err
	}
	return resolveLocal(path)
}

// A running helper cannot delete its own image on Windows. The next update
// removes old staging directories, never a recovery directory.
func cleanOldStages(root string) {
	entries, _ := os.ReadDir(root)
	for _, entry := range entries {
		if info, err := entry.Info(); err == nil && entry.IsDir() && strings.HasPrefix(entry.Name(), "update-") && time.Since(info.ModTime()) > 48*time.Hour {
			_ = os.RemoveAll(filepath.Join(root, entry.Name()))
		}
	}
}
func copyExclusive(path string, src io.Reader) error {
	out, err := os.OpenFile(path, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
	if err != nil {
		return err
	}
	_, copyErr := io.Copy(out, src)
	if copyErr == nil {
		copyErr = out.Sync()
	}
	closeErr := out.Close()
	if copyErr != nil || closeErr != nil {
		os.Remove(path)
		return errors.Join(copyErr, closeErr)
	}
	return nil
}
func copyFile(dst, src string) error {
	in, err := os.Open(src)
	if err != nil {
		return err
	}
	defer in.Close()
	return copyExclusive(dst, in)
}

func Prepare(ctx context.Context, current, expected string, beforeArm func() error, notify func(Progress)) (string, error) {
	mode := installMode()
	if mode == Manual {
		return "", errors.New("use the release page for this installation")
	}
	r, err := latest(ctx, manifestClient())
	if err != nil {
		return "", errors.New("Couldn't refresh the update list. Try again or use Open releases.")
	}
	if !newer(r.Tag, current) || r.Tag != expected {
		return "", errors.New("the offered version changed; check for updates again")
	}
	a, err := r.packageFor(mode)
	if err != nil {
		return "", err
	}
	root, err := installCache()
	if err != nil {
		return "", err
	}
	cleanOldStages(root)
	dir, err := os.MkdirTemp(root, "update-")
	if err != nil {
		return "", err
	}
	keep := false
	defer func() {
		if !keep {
			_ = os.RemoveAll(dir)
		}
	}()
	if _, err = downloadWithRetry(ctx, downloadClient(), dir, a, notify); err != nil {
		return "", err
	}
	exe, err := os.Executable()
	if err != nil {
		return "", err
	}
	worker := filepath.Join(dir, "update-helper.exe")
	if err = copyFile(worker, exe); err != nil {
		return "", err
	}
	data, _ := json.Marshal(handoff{PID: uint32(os.Getpid()), Tag: r.Tag})
	if err = os.WriteFile(filepath.Join(dir, "handoff.json"), data, 0600); err != nil {
		return "", err
	}
	if err = beforeArm(); err != nil {
		return "", err
	}
	cmd := exec.Command(worker, helperFlag)
	cmd.Dir = dir
	if err = cmd.Start(); err != nil {
		return "", err
	}
	waitCtx, cancel := context.WithTimeout(ctx, 23*time.Second)
	defer cancel()
	exited := make(chan error, 1)
	go func() { exited <- cmd.Wait() }()
	tick := time.NewTicker(60 * time.Millisecond)
	defer tick.Stop()
	for {
		select {
		case <-waitCtx.Done():
			_ = cmd.Process.Kill()
			<-exited
			return "", errors.New("the updater couldn't prepare in time; the installed app was not changed")
		case <-exited:
			if failure, e := os.ReadFile(filepath.Join(dir, "error")); e == nil && len(failure) < 4096 {
				return "", errors.New(string(failure))
			}
			return "", errors.New("the updater couldn't verify or prepare the package; the installed app was not changed")
		case <-tick.C:
			if _, err = os.Stat(filepath.Join(dir, "ready")); err == nil {
				keep = true
				return r.Tag, nil
			}
		}
	}
}
func RunHelper(current string) bool {
	if len(os.Args) != 2 || os.Args[1] != helperFlag {
		return false
	}
	if err := runHelper(current); err != nil {
		if stage, e := helperStage(); e == nil {
			if _, e = os.Stat(filepath.Join(stage, "ready")); os.IsNotExist(e) {
				_ = os.WriteFile(filepath.Join(stage, "error"), []byte(err.Error()), 0600)
				os.Exit(1)
			}
		}
		message, _ := windows.UTF16PtrFromString("The update could not be completed. " + err.Error() + "\n\nYou can retry or install the update from the official release page.")
		title, _ := windows.UTF16PtrFromString("You Want Download update")
		if message != nil && title != nil {
			proc := windows.NewLazySystemDLL("user32.dll").NewProc("MessageBoxW")
			_, _, _ = proc.Call(0, uintptr(unsafe.Pointer(message)), uintptr(unsafe.Pointer(title)), 0x00000010|0x00040000)
		}
		os.Exit(1)
	}
	return true
}
func lockedPackage(path string) (*os.File, error) {
	name, err := windows.UTF16PtrFromString(path)
	if err != nil {
		return nil, err
	}
	h, err := windows.CreateFile(name, windows.GENERIC_READ, windows.FILE_SHARE_READ, nil, windows.OPEN_EXISTING, windows.FILE_ATTRIBUTE_NORMAL|windows.FILE_FLAG_OPEN_REPARSE_POINT, 0)
	if err != nil {
		return nil, err
	}
	f := os.NewFile(uintptr(h), path)
	info, err := os.Lstat(path)
	if err != nil || !info.Mode().IsRegular() {
		f.Close()
		return nil, errors.New("invalid staged package file")
	}
	return f, nil
}

func helperStage() (string, error) {
	self, err := os.Executable()
	if err != nil {
		return "", err
	}
	self, err = resolveLocal(self)
	if err != nil {
		return "", err
	}
	dir := filepath.Dir(self)
	cache, err := installCache()
	if err != nil || !samePath(filepath.Dir(dir), cache) || !strings.HasPrefix(filepath.Base(dir), "update-") || filepath.Base(self) != "update-helper.exe" {
		return "", errors.New("invalid update staging directory")
	}
	return dir, nil
}

func fileDigest(path string) ([32]byte, error) {
	var digest [32]byte
	f, err := os.Open(path)
	if err != nil {
		return digest, err
	}
	defer f.Close()
	h := sha256.New()
	if _, err = io.Copy(h, io.LimitReader(f, maxPackage+1)); err != nil {
		return digest, err
	}
	copy(digest[:], h.Sum(nil))
	return digest, nil
}
func runHelper(current string) error {
	dir, err := helperStage()
	if err != nil {
		return err
	}

	b, err := os.ReadFile(filepath.Join(dir, "handoff.json"))
	if err != nil || len(b) > 1024 {
		return errors.New("invalid updater handoff")
	}
	var x handoff
	if json.Unmarshal(b, &x) != nil || x.PID == 0 || x.PID == uint32(os.Getpid()) || !newer(x.Tag, current) {
		return errors.New("invalid updater handoff")
	}
	// The destination is derived from the live parent process identity, never from command text.
	parent, err := windows.OpenProcess(windows.PROCESS_QUERY_LIMITED_INFORMATION|windows.SYNCHRONIZE, false, x.PID)
	if err != nil {
		return err
	}
	defer windows.CloseHandle(parent)
	buf := make([]uint16, 32768)
	size := uint32(len(buf))
	if err = windows.QueryFullProcessImageName(parent, 0, &buf[0], &size); err != nil {
		return err
	}
	target, err := resolveLocal(windows.UTF16ToString(buf[:size]))
	if err != nil {
		return err
	}
	sourceDigest, err := fileDigest(target)
	workerDigest, e := fileDigest(filepath.Join(dir, "update-helper.exe"))
	if err != nil || e != nil || sourceDigest != workerDigest {
		return errors.New("the running app did not match the update helper")
	}

	mode := executableMode(target)
	if mode == Manual {
		return errors.New("cannot identify the running installation")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 12*time.Second)
	defer cancel()
	r, err := readManifest(ctx, manifestClient(), x.Tag)
	if err != nil || r.Tag != x.Tag {
		return errors.New("Could not verify the selected update list. The installed app was not changed.")
	}
	a, err := r.packageFor(mode)
	if err != nil {
		return err
	}
	staged := filepath.Join(dir, a.Name)
	pack, err := lockedPackage(staged)
	if err != nil {
		return err
	}
	defer pack.Close()
	if err = checkBytes(pack, io.Discard, a); err != nil {
		return err
	}
	// Back up before reporting ready. If the destination cannot be written (managed folder /
	// elevation needed), nothing closes or changes; the user can use the manual installer.
	scratch, err := os.MkdirTemp(filepath.Dir(target), ".ywd-update-")
	if err != nil {
		return errors.New("the installation folder isn't writable; use the standard installer")
	}
	cleanupScratch := true
	defer func() {
		if cleanupScratch {
			_ = os.RemoveAll(scratch)
		}
	}()
	backup := filepath.Join(scratch, "previous.exe")
	if err = copyFile(backup, target); err != nil {
		return err
	}
	var oldVersion string
	var uninstaller string
	var uninstallerBackup string
	if mode == Setup {
		key, e := registry.OpenKey(registry.CURRENT_USER, registryPath, registry.QUERY_VALUE|registry.SET_VALUE)
		if e != nil {
			return errors.New("the installed app's registry entry isn't writable; use the standard installer")
		}
		defer key.Close()
		if oldVersion, _, e = key.GetStringValue("DisplayVersion"); e != nil {
			return e
		}
		uninstaller = filepath.Join(filepath.Dir(target), "Uninstall.exe")
		uninstallerBackup = filepath.Join(scratch, "previous-uninstaller.exe")
		if e = copyFile(uninstallerBackup, uninstaller); e != nil {
			return e
		}
	}
	restorePrevious := func() error {
		var uninstallErr, regErr error
		if mode == Setup {
			uninstallErr = replaceFile(uninstallerBackup, uninstaller)
			key, e := registry.OpenKey(registry.CURRENT_USER, registryPath, registry.SET_VALUE)
			if e != nil {
				regErr = e
			} else {
				regErr = key.SetStringValue("DisplayVersion", oldVersion)
				key.Close()
			}
		}
		return errors.Join(replaceFile(backup, target), uninstallErr, regErr)
	}
	candidate := filepath.Join(scratch, "replacement.exe")
	if mode == Portable {
		if _, err = pack.Seek(0, io.SeekStart); err != nil {
			return err
		}
		if err = copyExclusive(candidate, pack); err != nil {
			return err
		}
	}
	if err = os.WriteFile(filepath.Join(dir, "ready"), nil, 0600); err != nil {
		return err
	}
	ret, err := windows.WaitForSingleObject(parent, 90_000)
	if err != nil || ret != windows.WAIT_OBJECT_0 {
		return errors.New("the original app did not exit; it was not replaced")
	}
	if after, e := fileDigest(target); e != nil || after != sourceDigest {
		return errors.New("the original executable changed while the update was being staged; no files were replaced")
	}
	if mode == Portable {
		if err = replaceFile(candidate, target); err != nil {
			_ = launch(target)
			return fmt.Errorf("the original app was not replaced: %w", err)
		}
	} else {
		cmd := installerCommand(staged, target)
		if err = cmd.Run(); err != nil {
			if restore := restorePrevious(); restore != nil {
				// Preserve the actual backup on disk for recovery.
				cleanupScratch = false
				return fmt.Errorf("automatic rollback failed; recovery files were retained in %s: %w", scratch, restore)
			}
			_ = launch(target)
			return fmt.Errorf("setup did not complete: %w", err)
		}
		if installed, e := fileDigest(target); e != nil || installed == sourceDigest {
			if restore := restorePrevious(); restore != nil {
				cleanupScratch = false
				return fmt.Errorf("automatic rollback failed; recovery files were retained in %s: %w", scratch, restore)
			}
			_ = launch(target)
			return errors.New("setup did not leave the expected installed executable")
		}
	}
	if err = launchAndObserve(target); err != nil {
		if restore := restorePrevious(); restore != nil {
			cleanupScratch = false
			return fmt.Errorf("automatic rollback failed; recovery files were retained in %s: %w", scratch, restore)
		}
		_ = launch(target)
		return fmt.Errorf("the new app could not start; the previous app was restored: %w", err)
	}
	_ = pack.Close()
	_ = os.Remove(staged)
	_ = os.Remove(filepath.Join(dir, "ready"))
	_ = os.Remove(filepath.Join(dir, "handoff.json"))
	return nil
}

func replaceFile(src, dst string) error {
	from, err := windows.UTF16PtrFromString(src)
	if err != nil {
		return err
	}
	to, err := windows.UTF16PtrFromString(dst)
	if err != nil {
		return err
	}
	// A recently exited image can retain a short-lived Windows file lock
	// (for example during an executable scan). Retry without changing the
	// atomic same-volume replace semantics or treating denial as success.
	original, inspectErr := os.Lstat(dst)
	if inspectErr == nil && !original.Mode().IsRegular() {
		return errors.New("the updater destination is not a regular file")
	}
	attempt := func() error {
		return windows.MoveFileEx(from, to, windows.MOVEFILE_REPLACE_EXISTING|windows.MOVEFILE_WRITE_THROUGH)
	}
	err = attempt()
	if inspectErr != nil || !retryableReplaceError(err) {
		return err
	}
	for _, delay := range []time.Duration{50, 100, 200, 400, 800} {
		time.Sleep(delay * time.Millisecond)
		current, e := os.Lstat(dst)
		if e != nil || !current.Mode().IsRegular() || !os.SameFile(original, current) ||
			current.Size() != original.Size() || !current.ModTime().Equal(original.ModTime()) {
			return errors.New("the updater destination changed while waiting for Windows to release it")
		}
		if err = attempt(); !retryableReplaceError(err) {
			return err
		}
	}
	return err
}

func retryableReplaceError(err error) bool {
	return errors.Is(err, windows.ERROR_SHARING_VIOLATION) ||
		errors.Is(err, windows.ERROR_LOCK_VIOLATION) || errors.Is(err, windows.ERROR_ACCESS_DENIED)
}

func installerCommand(staged, target string) *exec.Cmd {
	cmd := exec.Command(staged)
	// NSIS requires /D= as the final raw argument, without quoting the path itself.
	cmd.SysProcAttr = &syscall.SysProcAttr{CmdLine: windows.ComposeCommandLine([]string{staged, "/S"}) + " /D=" + filepath.Dir(target)}
	return cmd
}
func launchAndObserve(path string) error {
	cmd := exec.Command(path)
	cmd.Dir = filepath.Dir(path)
	if err := cmd.Start(); err != nil {
		return err
	}
	done := make(chan error, 1)
	go func() { done <- cmd.Wait() }()
	select {
	case err := <-done:
		if err == nil {
			err = errors.New("the new app closed before startup completed")
		}
		return err
	case <-time.After(4 * time.Second):
		return nil
	}
}

func launch(path string) error {
	cmd := exec.Command(path)
	cmd.Dir = filepath.Dir(path)
	if err := cmd.Start(); err != nil {
		return err
	}
	return cmd.Process.Release()
}
