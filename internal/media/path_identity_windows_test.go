package media

import (
	"golang.org/x/sys/windows"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
)

func TestWindowsComponentDirectoryAcceptsShortNameAlias(t *testing.T) {
	// This first check reproduces the hosted runner's actual temp spelling when
	// it uses RUNNER~1. Do not silently canonicalize this fixture before testing.
	root := t.TempDir()
	canonical, e := filepath.EvalSymlinks(root)
	if e != nil {
		t.Fatal(e)
	}
	t.Logf("native temp spelling differs from canonical: %v", !strings.EqualFold(filepath.Clean(root), filepath.Clean(canonical)))
	if !sameCleanPath(canonical, root) {
		t.Fatalf("ordinary temp directory rejected (reparse-free=%v)", noReparseDirectory(normalWinPrefix(filepath.Clean(root))))
	}
	// Test an actual short-path alias when the runner filesystem supplies one.
	long := filepath.Join(root, "Long Media Component Folder")
	if e = os.Mkdir(long, 0700); e != nil {
		t.Fatal(e)
	}
	canonical, e = filepath.EvalSymlinks(long)
	if e != nil {
		t.Fatal(e)
	}
	p, e := windows.UTF16PtrFromString(apiWindowsPath(normalWinPrefix(canonical)))
	if e != nil {
		t.Fatal(e)
	}
	buf := make([]uint16, 32768)
	n, e := windows.GetShortPathName(p, &buf[0], uint32(len(buf)))
	if e != nil || n == 0 || n >= uint32(len(buf)) {
		t.Skipf("volume did not supply an 8.3 alias: %v", e)
	}
	short := normalWinPrefix(filepath.Clean(windows.UTF16ToString(buf[:n])))
	if strings.EqualFold(short, normalWinPrefix(canonical)) {
		t.Skip("8.3 aliases disabled on this volume")
	}
	resolved, e := filepath.EvalSymlinks(short)
	if e != nil || !sameCleanPath(resolved, short) {
		t.Fatal("real short filename alias rejected", e)
	}
	lease, e := componentLock(short, true, true)
	if e != nil {
		t.Fatal("short alias component lock failed", e)
	}
	lease()
}

func TestWindowsComponentDirectoryRejectsActualJunction(t *testing.T) {
	root := t.TempDir()
	target := filepath.Join(root, "actual target")
	if e := os.Mkdir(target, 0700); e != nil {
		t.Fatal(e)
	}
	link := filepath.Join(root, "junction")
	// NTFS directory junctions can be made without symlink privileges. The
	// command receives only this test's generated local paths.
	cmd := exec.Command("cmd.exe", "/D", "/C", "mklink", "/J", link, target)
	if b, e := cmd.CombinedOutput(); e != nil {
		t.Fatalf("could not create actual junction fixture: %v %s", e, b)
	}
	defer os.Remove(link)
	p, e := windows.UTF16PtrFromString(apiWindowsPath(normalWinPrefix(link)))
	if e != nil {
		t.Fatal(e)
	}
	attrs, e := windows.GetFileAttributes(p)
	if e != nil || attrs&windows.FILE_ATTRIBUTE_REPARSE_POINT == 0 {
		t.Fatal("test fixture is not a real reparse point", e)
	}
	resolved, e := filepath.EvalSymlinks(link)
	if e != nil {
		t.Fatal(e)
	}
	if sameCleanPath(resolved, link) {
		t.Fatal("junction accepted as canonical directory")
	}
	if release, e := componentLock(link, false, true); e == nil {
		release()
		t.Fatal("junction-based managed component storage accepted")
	}
	if _, e = os.Stat(filepath.Join(target, "yt-dlp")); !os.IsNotExist(e) {
		t.Fatal("rejected junction caused target directory creation", e)
	}
	sub := filepath.Join(target, "nested")
	if e = os.Mkdir(sub, 0700); e != nil {
		t.Fatal(e)
	}
	via := filepath.Join(link, "nested")
	resolved, e = filepath.EvalSymlinks(via)
	if e == nil && sameCleanPath(resolved, via) {
		t.Fatal("intermediate directory junction accepted as canonical directory")
	}
	if e != nil {
		// Some real Windows junction/short-alias combinations fail to resolve
		// a nested path. The operation must still fail closed, not count OS
		// rejection as acceptance; check the actual component API below.
		t.Logf("nested junction resolution was rejected by the OS: %v", e)
	}
	if release, e := componentLock(via, false, true); e == nil {
		release()
		t.Fatal("intermediate junction created managed component storage")
	}
	if _, e = os.Stat(filepath.Join(sub, "yt-dlp")); !os.IsNotExist(e) {
		t.Fatal("rejected intermediate junction wrote to its real target", e)
	}
}
