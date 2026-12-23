package downloader

import (
	"context"
	"crypto/sha1"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestHeldMediaPlanRetainsStableSourceAndRejectsChangedSelection(t *testing.T) {
	for _, key := range []string{"HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"} {
		t.Setenv(key, "")
	}
	root := t.TempDir()
	state := filepath.Join(root, "state.json")
	e := New(state, root)
	if err := e.Init(); err != nil {
		t.Fatal(err)
	}
	intent := DeferredMediaIntent{PublisherSHA1: strings.Repeat("d", 40), PublisherURL: "https://upload.wikimedia.org/wikipedia/commons/a/a0/fixture.ogv", SourceURL: "https://commons.wikimedia.org/wiki/File:fixture.ogv", Source: "wikimedia", MediaID: "fixture", FormatID: "original", Identity: strings.Repeat("a", 64), FormatFingerprint: strings.Repeat("b", 64)}
	id, err := e.Add(AddRequest{URL: intent.SourceURL, FileName: "fixture.ogv", Directory: root, Hold: true, PublicMedia: true, MediaIdentity: intent.Identity, ExpectedMediaBytes: 200, DeferredMedia: &intent})
	if err != nil {
		t.Fatal(err)
	}
	if err = e.StartDownloadFirst(id, false); err == nil {
		t.Fatal("unresolved hold started")
	}
	e.Close()
	e = New(state, root)
	if err = e.Init(); err != nil {
		t.Fatal(err)
	}
	defer e.Close()
	j, err := e.Get(id)
	if err != nil || j.URL != intent.SourceURL || j.DeferredMedia == nil || *j.DeferredMedia != intent || j.Status != "held" || j.Downloaded != 0 {
		t.Fatal(j, err)
	}
	changed := intent
	changed.PublisherSHA1 = strings.Repeat("c", 40)
	if err = e.StartHeldResolvedMedia(id, changed, intent.PublisherURL, 200); err == nil {
		t.Fatal("changed representation accepted")
	}
	if err = e.MarkHeldMediaReview(id, intent, "Needs review: representation changed"); err != nil {
		t.Fatal(err)
	}
	j, err = e.Get(id)
	if err != nil || !j.QueueHeld || j.Status != "held" || !strings.HasPrefix(j.Error, "Needs review") {
		t.Fatal(j, err)
	}
}

func TestPublisherDigestGuardRejectsSameLengthReuploadBeforePublishing(t *testing.T) {
	for _, payload := range []string{"original", "reupload"} {
		t.Run(payload, func(t *testing.T) {
			root := t.TempDir()
			e := New(filepath.Join(root, "state.json"), root)
			expected := fmt.Sprintf("%x", sha1.Sum([]byte("original")))
			n := int64(len(payload))
			j := &Job{ID: "test-job", Directory: root, FileName: "clip.ogv", Target: filepath.Join(root, "clip.ogv"), Status: "downloading", Total: &n, Parts: []Part{{Start: 0, End: n - 1}}, ExpectedPublisherSHA1: expected}
			part := e.partPath(j, 0)
			if err := os.WriteFile(part, []byte(payload), 0600); err != nil {
				t.Fatal(err)
			}
			err := e.assemble(context.Background(), j)
			if payload == "reupload" {
				if err == nil || !strings.Contains(err.Error(), "publisher content digest changed") || j.Status == "completed" {
					t.Fatal(err, j.Status)
				}
				if _, err = os.Stat(j.Target); !os.IsNotExist(err) {
					t.Fatal("changed output was published")
				}
				if _, err = os.Stat(part); err != nil {
					t.Fatal("partial data not retained", err)
				}
				return
			}
			if err != nil {
				t.Fatal(err)
			}
			got, err := os.ReadFile(j.Target)
			if err != nil || string(got) != payload || j.Status != "completed" {
				t.Fatal(err, string(got), j.Status)
			}
		})
	}
}
