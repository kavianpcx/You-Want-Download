package collections

import (
	"fmt"
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"sync"
	"testing"
)

func storeFixture(t *testing.T) Store {
	t.Helper()
	return Store{Path: filepath.Join(t.TempDir(), "config", "collections.json")}
}
func addCollection(t *testing.T, s Store, in Input) string {
	t.Helper()
	id, err := s.Save(in)
	if err != nil {
		t.Fatal(err)
	}
	if id == "" {
		t.Fatal("empty ID")
	}
	return id
}
func listCollections(t *testing.T, s Store, jobs []Job) []Definition {
	t.Helper()
	d, err := s.List(jobs)
	if err != nil {
		t.Fatal(err)
	}
	return d
}
func idsEqual(t *testing.T, d Definition, expected ...string) {
	t.Helper()
	if len(d.JobIDs) != len(expected) || d.Count != len(expected) {
		t.Fatalf("IDs/count = %#v/%d, expected %#v", d.JobIDs, d.Count, expected)
	}
	for i, id := range d.JobIDs {
		if id != expected[i] {
			t.Fatalf("IDs = %#v, expected %#v", d.JobIDs, expected)
		}
	}
}

func TestManualCollectionLifecycleAndIsolation(t *testing.T) {
	s := storeFixture(t)
	if list := listCollections(t, s, nil); list == nil || len(list) != 0 {
		t.Fatalf("unexpected first launch data: %#v", list)
	}
	if _, err := os.Stat(s.Path); !os.IsNotExist(err) {
		t.Fatal("empty List must not create data")
	}
	jobs := []Job{{ID: "id-1", FileName: "work.pdf", Status: "completed"}, {ID: "id-2", FileName: "archive.zip", Status: "queued"}}
	before := append([]Job(nil), jobs...)
	a := addCollection(t, s, Input{Name: "  دانشگاه  ", Kind: Manual})
	b := addCollection(t, s, Input{Name: "Personal", Kind: Manual})
	if a == b {
		t.Fatal("IDs collided")
	}
	if err := s.SetItems(a, []string{"id-1", "id-1", "id-2"}, true, jobs); err != nil {
		t.Fatal(err)
	}
	if err := s.SetItems(b, []string{"id-2"}, true, jobs); err != nil {
		t.Fatal(err)
	}
	defs := listCollections(t, Store{Path: s.Path}, jobs)
	if defs[0].Name != "دانشگاه" || defs[0].ID != a {
		t.Fatal("unicode name/ID lost")
	}
	idsEqual(t, defs[0], "id-1", "id-2")
	idsEqual(t, defs[1], "id-2")
	if _, err := s.Save(Input{ID: a, Name: "New name", Kind: Manual}); err != nil {
		t.Fatal(err)
	}
	if err := s.SetItems(a, []string{"id-2"}, false, jobs); err != nil {
		t.Fatal(err)
	}
	defs = listCollections(t, s, jobs)
	if defs[0].Name != "New name" {
		t.Fatal("rename not retained")
	}
	idsEqual(t, defs[0], "id-1")
	idsEqual(t, defs[1], "id-2")
	idsEqual(t, listCollections(t, s, jobs[1:])[0]) // removed history never appears as a ghost item
	if err := s.Delete(b); err != nil {
		t.Fatal(err)
	}
	defs = listCollections(t, s, jobs)
	if len(defs) != 1 {
		t.Fatal("delete affected wrong collection")
	}
	idsEqual(t, defs[0], "id-1")
	if !reflect.DeepEqual(before, jobs) {
		t.Fatal("collection operations changed real jobs")
	}
	raw, err := os.ReadFile(s.Path)
	if err != nil {
		t.Fatal(err)
	}
	if strings.Contains(string(raw), "work.pdf") || strings.Contains(string(raw), "archive.zip") {
		t.Fatal("copied job details into collection storage")
	}
}

func TestSmartMatchRealStateAndRuleComposition(t *testing.T) {
	s := storeFixture(t)
	id := addCollection(t, s, Input{Name: "Ready media", Kind: Smart, Rule: Rule{Statuses: []string{"COMPLETED", "failed", "completed"}, FileTypes: []string{"video", "music"}, Query: "lectures"}})
	jobs := []Job{{ID: "1", FileName: "lecture.mp4", URL: "https://example.test/lectures/a", Status: "completed"}, {ID: "2", FileName: "lecture.MP3", URL: "https://example.test/lectures/b", Status: "error"}, {ID: "3", FileName: "lecture.pdf", URL: "https://example.test/lectures/c", Status: "completed"}, {ID: "4", FileName: "lectures.MKV", Status: "downloading"}, {ID: "5", FileName: "unrelated.mp4", Status: "completed"}}
	d := listCollections(t, s, jobs)[0]
	idsEqual(t, d, "1", "2")
	if !reflect.DeepEqual(d.Rule.Statuses, []string{"completed", "error"}) {
		t.Fatalf("normalized rule: %+v", d.Rule)
	}
	if err := s.SetItems(id, []string{"5"}, true, jobs); err == nil {
		t.Fatal("smart collections accepted manual membership")
	}
	jobs[3].Status = "completed"
	jobs[0].Status = "paused"
	idsEqual(t, listCollections(t, s, jobs)[0], "2", "4")
	waiting := addCollection(t, s, Input{Name: "Waiting", Kind: Smart, Rule: Rule{Statuses: []string{"waiting"}}})
	jobs = append(jobs, Job{ID: "6", Status: "queued", Held: true})
	defs := listCollections(t, s, jobs)
	if defs[1].ID != waiting {
		t.Fatal("wrong collection")
	}
	idsEqual(t, defs[1], "1", "6")
}

func TestValidationAndAtomicBatchRejection(t *testing.T) {
	s := storeFixture(t)
	id := addCollection(t, s, Input{Name: "Example", Kind: Manual})
	original, err := os.ReadFile(s.Path)
	if err != nil {
		t.Fatal(err)
	}
	bad := []Input{{Name: " ", Kind: Manual}, {Name: "EXAMPLE", Kind: Manual}, {Name: "invalid\nname", Kind: Manual}, {Name: "invalid", Kind: "invalid"}, {Name: "smart all", Kind: Smart}, {Name: "smart bad", Kind: Smart, Rule: Rule{FileTypes: []string{"invalid"}}}, {Name: "manual rules", Kind: Manual, Rule: Rule{Query: "x"}}, {ID: "absent", Name: "Doesn't exist", Kind: Manual}, {ID: id, Name: "Example", Kind: Smart, Rule: Rule{Query: "abc"}}}
	for _, in := range bad {
		if _, err := s.Save(in); err == nil {
			t.Fatalf("accepted invalid input: %+v", in)
		}
	}
	if err := s.SetItems(id, []string{"actual", "missing"}, true, []Job{{ID: "actual"}}); err == nil {
		t.Fatal("accepted stale selection")
	}
	after, err := os.ReadFile(s.Path)
	if err != nil {
		t.Fatal(err)
	}
	if string(after) != string(original) {
		t.Fatal("rejected operation modified store")
	}
	idsEqual(t, listCollections(t, s, []Job{{ID: "actual"}})[0])
}

func TestCorruptOrUnknownStorageIsNeverOverwritten(t *testing.T) {
	s := storeFixture(t)
	if err := os.MkdirAll(filepath.Dir(s.Path), 0700); err != nil {
		t.Fatal(err)
	}
	for _, raw := range []string{`{`, `{}`, `null`, `{"version":2,"collections":[]}`, `{"version":1}`, `{"version":1,"collections":[{"id":"1","name":"x","kind":"manual","jobIds":["1","1"]}]}`} {
		if err := os.WriteFile(s.Path, []byte(raw), 0600); err != nil {
			t.Fatal(err)
		}
		if _, err := s.Save(Input{Name: "Attempt", Kind: Manual}); err == nil {
			t.Fatalf("invalid data accepted: %s", raw)
		}
		file, err := os.ReadFile(s.Path)
		if err != nil {
			t.Fatal(err)
		}
		if string(file) != raw {
			t.Fatalf("invalid data overwritten: %q", file)
		}
	}
}

func TestConcurrentMembershipChanges(t *testing.T) {
	s := storeFixture(t)
	id := addCollection(t, s, Input{Name: "Concurrent", Kind: Manual})
	jobs := []Job{{ID: "1"}, {ID: "2"}, {ID: "3"}, {ID: "4"}, {ID: "5"}, {ID: "6"}}
	var wg sync.WaitGroup
	errc := make(chan error, len(jobs))
	for _, j := range jobs {
		wg.Add(1)
		go func(mid string) { defer wg.Done(); errc <- Store{Path: s.Path}.SetItems(id, []string{mid}, true, jobs) }(j.ID)
	}
	wg.Wait()
	close(errc)
	for err := range errc {
		if err != nil {
			t.Fatal(err)
		}
	}
	defs := listCollections(t, s, jobs)
	if defs[0].Count != len(jobs) {
		t.Fatalf("lost update: %+v", defs[0])
	}
}

func TestExistingFileTypeFilterParity(t *testing.T) {
	for name, want := range map[string]string{"Archive.TAR.GZ": "archives", "presentation.PPTX": "documents", "photo.JPEG": "images", "track.OPUS": "music", "speech.OGA": "music", "clip.OGV": "video", "installer.MSIX": "programs", "movie.webm": "video", "README": "other", "archive.zip.part": "other"} {
		if got := FileType(name); got != want {
			t.Errorf("%q: got %q want %q", name, got, want)
		}
	}
}

// A controlled CPU/storage fixture, not a native UI or transfer-engine benchmark.
func BenchmarkListTenThousandJobs(b *testing.B) {
	s := Store{Path: filepath.Join(b.TempDir(), "collections.json")}
	for i, name := range []string{"Video", "Music", "Programs", "Document", "Archive", "Image", "Other"} {
		_, err := s.Save(Input{Name: name, Kind: Smart, Rule: Rule{FileTypes: []string{[]string{"video", "music", "programs", "documents", "archives", "images", "other"}[i]}}})
		if err != nil {
			b.Fatal(err)
		}
	}
	jobs := make([]Job, 10000)
	for i := range jobs {
		jobs[i] = Job{ID: fmt.Sprintf("id-%d", i), FileName: fmt.Sprintf("fixture-%d%s", i, []string{".mp4", ".mp3", ".exe", ".pdf", ".zip", ".jpg", ".data"}[i%7]), Status: "completed"}
	}
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		result, err := s.List(jobs)
		if err != nil || len(result) != 7 {
			b.Fatal(err)
		}
	}
	b.StopTimer()
}
