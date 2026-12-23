//go:build !windows

package media

import (
	"context"
	"errors"
	"os"
	"path/filepath"
	"testing"
	"time"
)

func TestActualTrustedHelperProcessMetadataAndCancellation(t *testing.T) {
	dir := t.TempDir()
	helper := filepath.Join(dir, "trusted-fixture")
	script := `#!/bin/sh
case "$HOME" in */ywd-media-resolve-*) ;; *) exit 5;; esac
[ -z "$FIXTURE_SECRET" ] || exit 6
for arg in "$@"; do last="$arg"; done
[ "$last" = 'https://youtube.com/watch?v=fixture' ] || exit 7
printf '%s' '{"title":"Controlled fixture","duration":5,"formats":[]}'`
	if e := os.WriteFile(helper, []byte(script), 0700); e != nil {
		t.Fatal(e)
	}
	t.Setenv("FIXTURE_SECRET", "must-not-inherit")
	r := NewResolver(Options{ExtractorPath: helper})
	res, e := r.Resolve(context.Background(), "https://youtube.com/watch?v=fixture")
	if e != nil || res.Title != "Controlled fixture" || res.Status != StatusMetadata {
		t.Fatalf("%+v %v", res, e)
	}
	// A user cancellation kills the actual child, not just ignoring its response.
	if e = os.WriteFile(helper, []byte("#!/bin/sh\nwhile :; do :; done\n"), 0700); e != nil {
		t.Fatal(e)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 50*time.Millisecond)
	defer cancel()
	start := time.Now()
	_, e = r.Resolve(ctx, "https://youtube.com/watch?v=fixture")
	if !errors.Is(e, context.DeadlineExceeded) || time.Since(start) > 2*time.Second {
		t.Fatalf("real helper did not cancel: %v after %v", e, time.Since(start))
	}
}
