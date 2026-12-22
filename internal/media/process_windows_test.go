//go:build windows

package media

import (
	"bytes"
	"context"
	"fmt"
	"golang.org/x/sys/windows"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"testing"
	"time"
)

// Native CI-only helper, never an externally chosen binary or network request.
func TestWindowsIsolatedHelper(t *testing.T) {
	switch os.Getenv("YWD_MEDIA_JOB_TEST_MODE") {
	case "start":
		fmt.Println("isolated helper started")
	case "child":
		for {
			time.Sleep(time.Second)
		}
	case "parent":
		exe, e := os.Executable()
		if e != nil {
			t.Fatal(e)
		}
		child := exec.Command(exe, "-test.run=^TestWindowsIsolatedHelper$")
		child.Env = append(os.Environ(), "YWD_MEDIA_JOB_TEST_MODE=child")
		if e = child.Start(); e != nil {
			t.Fatal(e)
		}
		if e = os.WriteFile(os.Getenv("YWD_MEDIA_JOB_PID"), []byte(strconv.Itoa(child.Process.Pid)), 0600); e != nil {
			t.Fatal(e)
		}
		_ = child.Wait()
	}
}
func TestWindowsConfiguredCommandStartsAndCancelsTree(t *testing.T) {
	exe, e := os.Executable()
	if e != nil {
		t.Fatal(e)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 8*time.Second)
	defer cancel()
	cmd := exec.CommandContext(ctx, exe, "-test.run=^TestWindowsIsolatedHelper$")
	cmd.Env = append(os.Environ(), "YWD_MEDIA_JOB_TEST_MODE=start")
	var out bytes.Buffer
	cmd.Stdout = &out
	configureCommand(cmd)
	if e = runConfigured(cmd); e != nil || !strings.Contains(out.String(), "isolated helper started") {
		t.Fatal(e, out.String())
	}
	pidfile := filepath.Join(t.TempDir(), "pid")
	ctx2, cancel2 := context.WithTimeout(context.Background(), 12*time.Second)
	defer cancel2()
	parent := exec.CommandContext(ctx2, exe, "-test.run=^TestWindowsIsolatedHelper$")
	parent.Env = append(os.Environ(), "YWD_MEDIA_JOB_TEST_MODE=parent", "YWD_MEDIA_JOB_PID="+pidfile)
	configureCommand(parent)
	done := make(chan error, 1)
	go func() { done <- runConfigured(parent) }()
	var childPID int
	deadline := time.Now().Add(5 * time.Second)
	for time.Now().Before(deadline) {
		if b, e := os.ReadFile(pidfile); e == nil {
			childPID, _ = strconv.Atoi(string(b))
			if childPID > 0 {
				break
			}
		}
		select {
		case e := <-done:
			t.Fatalf("isolated parent exited early: %v", e)
		default:
		}
		time.Sleep(20 * time.Millisecond)
	}
	if childPID == 0 {
		t.Fatal("isolated parent did not spawn fixture child")
	}
	child, e := windows.OpenProcess(windows.SYNCHRONIZE, false, uint32(childPID))
	if e != nil {
		t.Fatal(e)
	}
	defer windows.CloseHandle(child)
	cancel2()
	select {
	case <-done:
	case <-time.After(4 * time.Second):
		t.Fatal("cancelled media process remained active")
	}
	result, e := windows.WaitForSingleObject(child, 3000)
	if e != nil || result != windows.WAIT_OBJECT_0 {
		t.Fatalf("isolated child remained active after parent cancellation: %v %v", result, e)
	}
}
