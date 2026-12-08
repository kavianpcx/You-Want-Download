package downloader

import (
	"bytes"
	"context"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func TestUnavailableAdapterAndProxyDoNotSilentlyUseDefault(t *testing.T) {
	e := New(filepath.Join(t.TempDir(), "state.json"), "")
	for _, settings := range []Settings{
		{NetworkMode: "combine", Interfaces: []string{"missing-unique-958465-network-adapter"}},
		{NetworkMode: "combine", ProxyURL: "http://127.0.0.1:39111"},
	} {
		if routes, _, err := e.clientsFor(settings); err == nil || len(routes) != 0 {
			t.Fatalf("unexpected fallback routes %v, error %v", routes, err)
		}
	}
	if routes, clean, err := e.clientsFor(Settings{NetworkMode: "system"}); err != nil || len(routes) != 1 || routes[0].label != "System default" {
		t.Fatalf("default route handling: %v %v", routes, err)
	} else {
		clean()
	}
}

func TestCombineExcludesConflictingFileVersions(t *testing.T) {
	v1 := bytes.Repeat([]byte("alpha"), 600000)
	v2 := bytes.Repeat([]byte("bravo"), 600000)
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		tag := r.Header.Get("X-Test-Route")
		data := v1
		if tag == "b" {
			data = v2
		}
		w.Header().Set("ETag", `"`+tag+`"`)
		http.ServeContent(w, r, "file", time.Time{}, bytes.NewReader(data))
	}))
	defer server.Close()
	routes := []downloadRoute{
		{label: "a", client: &http.Client{Transport: taggedRoundTripper{base: http.DefaultTransport, tag: "a"}}},
		{label: "b", client: &http.Client{Transport: taggedRoundTripper{base: http.DefaultTransport, tag: "b"}}},
	}
	dir := t.TempDir()
	e := New(filepath.Join(dir, "state.json"), dir)
	job := &Job{ID: "versions", Status: "downloading", URL: server.URL, Target: filepath.Join(dir, "data"), Directory: dir, Connections: 4}
	if err := e.downloadWithRoutes(context.Background(), job, Settings{}, routes); err != nil {
		t.Fatal(err)
	}
	f, err := os.Open(job.Target)
	if err != nil {
		t.Fatal(err)
	}
	defer f.Close()
	got, err := io.ReadAll(f)
	if err != nil || len(job.Routes) != 1 || !(bytes.Equal(got, v1) || bytes.Equal(got, v2)) {
		t.Fatalf("server versions were mixed, routes=%v, error=%v", job.Routes, err)
	}
	if strings.Trim(job.Validator, `"`) != job.Routes[0].Label {
		t.Fatalf("version %s doesn't match the contributing route %v", job.Validator, job.Routes)
	}
}
