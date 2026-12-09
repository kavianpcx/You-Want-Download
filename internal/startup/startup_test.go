package startup

import (
	"strings"
	"testing"
)

func TestStartupCommandOwnsOneQuotedExecutable(t *testing.T) {
	exe := `C:\Users\Kavian PCX\You Want Download.exe`
	command, err := commandFor(exe)
	if err != nil || command != `"C:\Users\Kavian PCX\You Want Download.exe" --windows-sign-in` {
		t.Fatalf("unexpected command %q: %v", command, err)
	}
	if got, ok := ownedPath(command); !ok || got != exe {
		t.Fatalf("owned entry not identified: %q, %t", got, ok)
	}
	for _, bad := range []string{
		`\\remote\drop\file.exe`, `C:relative.exe`, `C:\file.cmd`, `C:\%USERPROFILE%\file.exe`,
		`C:\broken".exe`, `C:\file.exe" --extra "`, `C:\` + strings.Repeat("x", 280) + ".exe",
	} {
		if _, err := commandFor(bad); err == nil {
			t.Errorf("allowed unexpected path %q", bad)
		}
	}
	for _, bad := range []string{exe + " --windows-sign-in", command + " --extra", `"C:\run.exe" --another-app`} {
		if _, ok := ownedPath(bad); ok {
			t.Errorf("claimed another entry: %q", bad)
		}
	}
	if SignInLaunch(nil) || SignInLaunch([]string{LaunchArgument, "other"}) {
		t.Fatal("unrelated invocation should not start minimized")
	}
	if SignInLaunch([]string{LaunchArgument}) != Supported() {
		t.Fatal("sign-in launch and OS support disagree")
	}
}
