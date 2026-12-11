//go:build windows

package startup

import (
	"fmt"
	"os"
	"testing"

	"golang.org/x/sys/windows"
)

func TestSignalExistingWindowDoesNotCreateOrLaunch(t *testing.T) {
	name := fmt.Sprintf(`Local\KavianPCX.YouWantDownload.Test.%d`, os.Getpid())
	if signalExistingWindow(name) {
		t.Fatal("signaled a nonexistent event")
	}
	id, err := windows.UTF16PtrFromString(name)
	if err != nil {
		t.Fatal(err)
	}
	h, err := windows.CreateEvent(nil, 0, 0, id)
	if err != nil {
		t.Fatal(err)
	}
	defer windows.CloseHandle(h)
	if !signalExistingWindow(name) {
		t.Fatal("could not signal the existing app event")
	}
	result, err := windows.WaitForSingleObject(h, 300)
	if err != nil || result != windows.WAIT_OBJECT_0 {
		t.Fatalf("app event not signaled, result=%d err=%v", result, err)
	}
}
