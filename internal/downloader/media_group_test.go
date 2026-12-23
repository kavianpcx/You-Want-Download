package downloader

import (
	"path/filepath"
	"testing"
)

func TestMediaGroupAdmissionPersistence(t *testing.T) {
	clearMediaProxyEnv(t)
	dir := t.TempDir()
	e := New(filepath.Join(dir, "state.json"), dir)
	id := "0123456789abcdef0123456789abcdef"
	req := AddRequest{PublicMedia: true, URL: "https://example.test/a.mp4", FileName: "a.mp4", MediaGroupID: id, MediaGroupName: "My collection", MediaGroupIndex: 5, MediaGroupTotal: 2}
	a, err := e.Add(req)
	if err != nil {
		t.Fatal(err)
	}
	bReq := req
	bReq.URL = "https://example.test/b.mp4"
	bReq.FileName = "b.mp4"
	bReq.MediaGroupIndex = 9
	b, err := e.Add(bReq)
	if err != nil {
		t.Fatal(err)
	}
	for _, bad := range []AddRequest{req, bReq, {PublicMedia: false, URL: "https://example.test/c", MediaGroupID: id, MediaGroupName: "My collection", MediaGroupIndex: 3, MediaGroupTotal: 2}, {PublicMedia: true, URL: "https://example.test/c", MediaGroupID: id, MediaGroupName: "My collection", MediaGroupIndex: 3, MediaGroupTotal: 2}} {
		if _, err = e.Add(bad); err == nil {
			t.Fatal("invalid group accepted")
		}
	}
	for _, member := range []string{a, b} {
		if err = e.Pause(member); err != nil {
			t.Fatal(err)
		}
	}
	next := New(filepath.Join(dir, "state.json"), dir)
	if err = next.Init(); err != nil {
		t.Fatal(err)
	}
	defer next.Close()
	for i, member := range []string{a, b} {
		j, err := next.Get(member)
		if err != nil || j.MediaGroupID != id || j.MediaGroupName != "My collection" || j.MediaGroupIndex != []int{5, 9}[i] || j.MediaGroupTotal != 2 {
			t.Fatalf("bad persisted member %+v %v", j, err)
		}
	}
}

func TestMediaGroupValidationFailSafe(t *testing.T) {
	id := "0123456789abcdef0123456789abcdef"
	good := &Job{PublicMedia: true, MediaGroupID: id, MediaGroupName: "Fixture", MediaGroupIndex: 99, MediaGroupTotal: 2}
	if !validStoredMediaGroup(good, nil) {
		t.Fatal("valid position > selected rejected")
	}
	if validStoredMediaGroup(good, []*Job{good}) {
		t.Fatal("duplicate accepted")
	}
	for _, bad := range []*Job{{MediaGroupID: id, MediaGroupName: "Fixture", MediaGroupIndex: 1, MediaGroupTotal: 2}, {PublicMedia: true, MediaGroupID: id, MediaGroupName: "bad\nname", MediaGroupIndex: 1, MediaGroupTotal: 2}, {PublicMedia: true, MediaGroupID: "x", MediaGroupName: "Fixture", MediaGroupIndex: 1, MediaGroupTotal: 2}} {
		if validStoredMediaGroup(bad, nil) {
			t.Fatal("invalid persisted group accepted")
		}
	}
}
