//go:build windows

package updater

import (
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"golang.org/x/sys/windows"
)

func TestMain(m *testing.M) {
	if mode := os.Getenv("YWD_WINDOWS_TEST_PROCESS"); mode != "" {
		if mode == "fail" {
			os.Exit(9)
		}
		_ = os.WriteFile(os.Getenv("YWD_WINDOWS_TEST_STARTED"), []byte(os.Args[0]), 0600)
		until := time.Now().Add(20 * time.Second)
		for time.Now().Before(until) {
			if _, err := os.Stat(os.Getenv("YWD_WINDOWS_TEST_QUIT")); err == nil {
				os.Exit(0)
			}
			time.Sleep(40 * time.Millisecond)
		}
		os.Exit(1)
	}
	os.Exit(m.Run())
}

func waitForFixtureFile(t *testing.T, path string) {
	t.Helper()
	until := time.Now().Add(10 * time.Second)
	for time.Now().Before(until) {
		if _, err := os.Stat(path); err == nil {
			return
		}
		time.Sleep(40 * time.Millisecond)
	}
	t.Fatalf("fixture didn't create %s", path)
}

func TestWindowsWaitReplaceRelaunchAndRestore(t *testing.T) {
	dir := t.TempDir()
	target := filepath.Join(dir, "You-Want-Download-0.4.3-Portable.exe")
	candidate := filepath.Join(dir, "replacement.exe")
	backup := filepath.Join(dir, "previous.exe")
	running := filepath.Join(dir, "running")
	quit := filepath.Join(dir, "quit")
	t.Setenv("YWD_WINDOWS_TEST_PROCESS", "wait")
	t.Setenv("YWD_WINDOWS_TEST_STARTED", running)
	t.Setenv("YWD_WINDOWS_TEST_QUIT", quit)
	current, err := os.Executable()
	if err != nil {
		t.Fatal(err)
	}
	for _, path := range []string{target, backup, candidate} {
		if err = copyFile(path, current); err != nil {
			t.Fatal(err)
		}
	}
	f, err := os.OpenFile(candidate, os.O_APPEND|os.O_WRONLY, 0600)
	if err != nil {
		t.Fatal(err)
	}
	if _, err = f.WriteString("fixture candidate overlay"); err != nil {
		t.Fatal(err)
	}
	if err = f.Close(); err != nil {
		t.Fatal(err)
	}
	oldDigest, err := fileDigest(target)
	if err != nil {
		t.Fatal(err)
	}
	newDigest, err := fileDigest(candidate)
	if err != nil || newDigest == oldDigest {
		t.Fatal("fixture binary hashes must differ", err)
	}
	old := exec.Command(target)
	if err = old.Start(); err != nil {
		t.Fatal(err)
	}
	defer old.Process.Kill()
	waitForFixtureFile(t, running)
	handle, err := windows.OpenProcess(windows.SYNCHRONIZE, false, uint32(old.Process.Pid))
	if err != nil {
		t.Fatal(err)
	}
	defer windows.CloseHandle(handle)
	if state, err := windows.WaitForSingleObject(handle, 0); err != nil || state != uint32(windows.WAIT_TIMEOUT) {
		t.Fatalf("fixture not running: %v %v", state, err)
	}
	if err = os.WriteFile(quit, nil, 0600); err != nil {
		t.Fatal(err)
	}
	if state, err := windows.WaitForSingleObject(handle, 10000); err != nil || state != windows.WAIT_OBJECT_0 {
		t.Fatalf("didn't wait for fixture exit: %v %v", state, err)
	}
	if err = old.Wait(); err != nil {
		t.Fatal(err)
	}
	if err = replaceFile(candidate, target); err != nil {
		t.Fatal(err)
	}
	if got, err := fileDigest(target); err != nil || got != newDigest {
		t.Fatal("replacement bytes did not reach running path", err)
	}
	t.Setenv("YWD_WINDOWS_TEST_PROCESS", "fail")
	if err = launchAndObserve(target); err == nil {
		t.Fatal("failing new process was incorrectly considered relaunched")
	}
	if err = replaceFile(backup, target); err != nil {
		t.Fatal(err)
	}
	if got, err := fileDigest(target); err != nil || got != oldDigest {
		t.Fatal("original bytes were not restored", err)
	}
	for _, path := range []string{running, quit} {
		if err = os.Remove(path); err != nil {
			t.Fatal(err)
		}
	}
	t.Setenv("YWD_WINDOWS_TEST_PROCESS", "wait")
	if err = launchAndObserve(target); err != nil {
		t.Fatal("original could not relaunch", err)
	}
	waitForFixtureFile(t, running)
	if err = os.WriteFile(quit, nil, 0600); err != nil {
		t.Fatal(err)
	}
	// Wait for the child to release the Temporary Directory on Windows.
	for deadline := time.Now().Add(3 * time.Second); time.Now().Before(deadline); time.Sleep(40 * time.Millisecond) {
		if err = os.Remove(target); err == nil {
			return
		}
	}
	t.Fatalf("restored fixture didn't exit in time: %v", err)
}

func TestSetupCommandUsesOfficialInstallerSemantics(t *testing.T) {
	const staged = `C:\Users\Test User\AppData\Local\YouWantDownload\updates\update-1\You-Want-Download-0.4.4-x64-Setup.exe`
	const target = `C:\Users\Test User\AppData\Local\Programs\You Want Download\You-Want-Download.exe`
	cmd := installerCommand(staged, target)
	if cmd.Path != staged || !strings.HasPrefix(cmd.SysProcAttr.CmdLine, `"`+staged+`" /S /D=`) ||
		!strings.HasSuffix(cmd.SysProcAttr.CmdLine, `/D=C:\Users\Test User\AppData\Local\Programs\You Want Download`) {
		t.Fatalf("installed update didn't target the original NSIS path: %q", cmd.SysProcAttr.CmdLine)
	}
}

func TestWindowsPortableReplaceRetriesTemporaryLock(t *testing.T) {
	dir := t.TempDir()
	dst, src := filepath.Join(dir, "installed.exe"), filepath.Join(dir, "candidate.exe")
	if err := os.WriteFile(dst, []byte("previous bytes"), 0600); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(src, []byte("verified candidate"), 0600); err != nil {
		t.Fatal(err)
	}
	path, err := windows.UTF16PtrFromString(dst)
	if err != nil {
		t.Fatal(err)
	}
	held, err := windows.CreateFile(path, windows.GENERIC_READ, windows.FILE_SHARE_READ,
		nil, windows.OPEN_EXISTING, windows.FILE_ATTRIBUTE_NORMAL, 0)
	if err != nil {
		t.Fatal(err)
	}
	release := make(chan error, 1)
	defer func() {
		if err := <-release; err != nil {
			t.Error(err)
		}
	}()
	time.AfterFunc(250*time.Millisecond, func() { release <- windows.CloseHandle(held) })
	started := time.Now()
	if err := replaceFile(src, dst); err != nil {
		t.Fatal(err)
	}
	if time.Since(started) < 225*time.Millisecond {
		t.Fatal("replacement reported success before Windows released the lock")
	}
	if got, err := os.ReadFile(dst); err != nil || string(got) != "verified candidate" {
		t.Fatalf("wrong replacement bytes: %q, %v", got, err)
	}
	if _, err := os.Lstat(src); !os.IsNotExist(err) {
		t.Fatalf("expected atomic rename to consume staged original: %v", err)
	}
}
