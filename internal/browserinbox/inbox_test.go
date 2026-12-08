package browserinbox

import (
	"os"
	"path/filepath"
	"reflect"
	"runtime"
	"strings"
	"testing"
)

func isolatedConfig(t *testing.T) string {
	t.Helper()
	dir := t.TempDir()
	if runtime.GOOS == "windows" {
		t.Setenv("AppData", dir)
	} else {
		t.Setenv("XDG_CONFIG_HOME", dir)
		t.Setenv("HOME", dir)
	}
	config, err := os.UserConfigDir()
	if err != nil {
		t.Fatal(err)
	}
	return config
}

func TestInboxOneShotLatestAndValidation(t *testing.T) {
	isolatedConfig(t)
	test := []string{"https://example.test/a?token=redacted", "http://127.0.0.1:8080/a"}
	if got, err := Take(); err != nil || len(got) != 0 {
		t.Fatalf("initial inbox: %v %v", got, err)
	}
	if err := Put([]string{"https://example.test/obsolete"}); err != nil {
		t.Fatal(err)
	}
	if err := Put(append(test, test[0])); err != nil {
		t.Fatal(err)
	}
	for _, bad := range []string{"file:///tmp/x", "javascript:alert(1)", "https://u:p@example.test/", "https://example.test/\n", "https://example.test/\\foo", "http://", "https://example.test/" + strings.Repeat("a", 2048)} {
		if err := Put([]string{bad}); err == nil {
			t.Fatalf("accepted %q", bad)
		}
	}
	got, err := Take()
	if err != nil || !reflect.DeepEqual(got, test) {
		t.Fatalf("unexpected packet: %v %v", got, err)
	}
	if got, err := Take(); err != nil || len(got) != 0 {
		t.Fatalf("packet reused: %v %v", got, err)
	}
}

func TestRejectsSymLinkInbox(t *testing.T) {
	if runtime.GOOS == "windows" {
		t.Skip("symlink creation may need privileges on Windows")
	}
	root := isolatedConfig(t)
	if err := os.Symlink(t.TempDir(), filepath.Join(root, "YouWantDownload")); err != nil {
		t.Fatal(err)
	}
	if err := Put([]string{"https://example.test/"}); err == nil {
		t.Fatal("accepted symlink in app data path")
	}
}
