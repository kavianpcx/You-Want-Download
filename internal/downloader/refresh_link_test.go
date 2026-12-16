package downloader

import (
	"bytes"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

func TestExpiredLinkRefreshResumesExactBytesAndRejectsChangedSource(t *testing.T) {
	const tag = `"same-file-v1"`
	const prefix = 48 * 1024
	data := bytes.Repeat([]byte("original fixture data"), 6500)
	var expired, continued, redirected atomic.Bool
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/file.zip" {
			redirected.Store(true)
			http.Error(w, "wrong resource", http.StatusNotFound)
			return
		}
		token := r.URL.Query().Get("token")
		if token == "redirect" {
			http.Redirect(w, r, "/other.zip", http.StatusFound)
			return
		}
		if token == "expired" && expired.Load() {
			http.Error(w, "expired", http.StatusForbidden)
			return
		}
		var start, end int
		if _, err := fmt.Sscanf(r.Header.Get("Range"), "bytes=%d-%d", &start, &end); err != nil || start < 0 || end < start || end >= len(data) {
			t.Error("unexpected Range", r.Header.Get("Range"))
			w.WriteHeader(400)
			return
		}
		body := data[start : end+1]
		responseTag := tag
		if token == "changed-tag" {
			responseTag = `"new-file"`
		}
		if token == "changed-byte" {
			body = bytes.Repeat([]byte("x"), len(body))
		}
		w.Header().Set("ETag", responseTag)
		w.Header().Set("Content-Length", fmt.Sprint(len(body)))
		if token == "no-range" {
			w.Write(body)
			return
		}
		w.Header().Set("Content-Range", fmt.Sprintf("bytes %d-%d/%d", start, end, len(data)))
		w.WriteHeader(http.StatusPartialContent)
		if token == "expired" && end > 0 {
			expired.Store(true)
			w.Write(body[:prefix])
			return
		}
		if token == "fresh" && start == prefix && end == len(data)-1 {
			if r.Header.Get("If-Range") != tag {
				t.Error("resume did not send strong If-Range")
			}
			continued.Store(true)
		}
		if token == "fresh" && start > 0 && end == prefix-1 && r.Header.Get("If-Range") != tag {
			t.Error("verification did not send strong If-Range")
		}
		w.Write(body)
	}))
	defer srv.Close()
	dir := t.TempDir()
	e := newEngine(t, dir)
	original := srv.URL + "/file.zip?token=expired"
	testConnections(t, e, 1)
	id, err := e.Add(AddRequest{URL: original, FileName: "file.zip"})
	if err != nil {
		t.Fatal(err)
	}
	var j *Job
	for until := time.Now().Add(10 * time.Second); time.Now().Before(until); {
		j, _ = e.Get(id)
		if j.Status == "error" {
			break
		}
		time.Sleep(10 * time.Millisecond)
	}
	if j.Status != "error" || j.Downloaded != prefix || j.Validator != tag {
		t.Fatalf("expected expired transfer with saved bytes, got %+v", j)
	}
	part := e.partPath(j, 0)
	arg := DownloadEdit{URL: original, Directory: dir, FileName: j.FileName, KeepPartial: true}
	for _, target := range []string{srv.URL + "/other.zip?token=fresh", srv.URL + "/file.zip?token=redirect", srv.URL + "/file.zip?token=changed-tag", srv.URL + "/file.zip?token=changed-byte", srv.URL + "/file.zip?token=no-range"} {
		arg.URL = target
		if _, err := e.EditDownload(id, arg); err == nil {
			t.Fatalf("accepted unsafe link %s", target)
		}
		old, _ := e.Get(id)
		saved, err := os.ReadFile(part)
		if old.URL != original || old.Downloaded != prefix || !bytes.Equal(saved, data[:prefix]) || err != nil {
			t.Fatalf("changed job or saved data after refusal")
		}
	}
	if redirected.Load() {
		t.Fatal("followed the redirect to another resource")
	}
	arg.URL = srv.URL + "/file.zip?token=fresh"
	if fresh, err := e.EditDownload(id, arg); err != nil || fresh != id {
		t.Fatalf("refresh = %s, %v", fresh, err)
	}
	revised, _ := e.Get(id)
	if revised.URL != arg.URL || revised.Status != "paused" || revised.Downloaded != prefix || continued.Load() {
		t.Fatalf("unexpected edited job %+v", revised)
	}
	if err = e.Close(); err != nil {
		t.Fatal(err)
	}
	reopened := New(filepath.Join(dir, "state.json"), dir)
	if err = reopened.Init(); err != nil {
		t.Fatal(err)
	}
	defer reopened.Close()
	if err = reopened.Resume(id); err != nil {
		t.Fatal(err)
	}
	complete := await(t, reopened, id)
	got, err := os.ReadFile(complete.Target)
	if err != nil || !bytes.Equal(got, data) || !continued.Load() {
		t.Fatalf("download did not resume the exact file: %v", err)
	}
}

func TestRefreshResourceAndStrongTagScope(t *testing.T) {
	base := "https://example.net:443/test.zip?id=17&token=old"
	for _, unrelated := range []string{"https://example.net:443/other.zip?new", "http://example.net:443/test.zip?new", "https://example.net/test.zip?new", "https://another.example.net:443/test.zip?new", "https://example.net:443/test.zip?id=18&token=fresh", base} {
		if sameRefreshResource(base, unrelated) {
			t.Fatalf("accepted unrelated URL %q", unrelated)
		}
	}
	if !sameRefreshResource(base, "https://EXAMPLE.NET:443/test.zip?id=17&token=fresh") {
		t.Fatal("same resource was refused")
	}
	for _, weak := range []string{`W/"weak"`, http.TimeFormat, `"bad"quoted"`, `""` + strings.Repeat("x", 2)} {
		if validRefreshETag(weak) {
			t.Fatalf("accepted weak/non-tag %q", weak)
		}
	}
}
