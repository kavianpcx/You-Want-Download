package collections

import (
	"os"
	"path/filepath"
	"reflect"
	"testing"
	"time"
)

func saveRule(t *testing.T, s Store, r SmartRule) string {
	t.Helper()
	id, err := s.SaveSmartRule(r)
	if err != nil {
		t.Fatal(err)
	}
	return id
}
func preview(t *testing.T, s Store, c RuleContext, queues ...string) RuleDecision {
	t.Helper()
	d, err := s.PreviewSmartRules(c, queues, nil)
	if err != nil {
		t.Fatal(err)
	}
	return d
}
func i64(v int64) *int64 { return &v }
func TestSmartRuleOrderConditionsExplicitDestinationAndNoWrites(t *testing.T) {
	s := storeFixture(t)
	directory := t.TempDir()
	aFolder := filepath.Join(directory, "a")
	bFolder := filepath.Join(directory, "b")
	explicit := filepath.Join(directory, "explicit")
	c1 := addCollection(t, s, Input{Name: "Work", Kind: Manual})
	c2 := addCollection(t, s, Input{Name: "Music", Kind: Manual})
	one := saveRule(t, s, SmartRule{Name: "Specific", Enabled: true, Match: SmartRuleMatch{Extensions: []string{".MP4", "tar.gz"}, Domains: []string{"example.test"}, MinBytes: i64(100), MaxBytes: i64(200), MediaTypes: []string{"Video"}, Sources: []string{"browser"}, Statuses: []string{"new"}, FilenameContains: "Lecture", MetadataContains: "Teacher"}, Action: SmartRuleAction{Destination: aFolder, Category: "Education", TagNames: []string{"Course", "Video"}, CollectionIDs: []string{c1}, QueueID: "q1", Priority: "high"}})
	two := saveRule(t, s, SmartRule{Name: "Fallback", Enabled: true, Match: SmartRuleMatch{Domains: []string{"example.test"}}, Action: SmartRuleAction{Destination: bFolder, Category: "General", TagNames: []string{"course", "Review"}, CollectionIDs: []string{c1, c2}, QueueID: "q2", Priority: "low"}})
	saveRule(t, s, SmartRule{Name: "Disabled", Enabled: false, Match: SmartRuleMatch{Domains: []string{"example.test"}}, Action: SmartRuleAction{Priority: "normal"}})
	c := RuleContext{URL: "https://cdn.example.test/lecture.mp4", FileName: "Lecture.MP4", Size: i64(150), MediaType: "video", Source: "Browser", Metadata: "Creator: Teacher\nTitle: Lecture"}
	before, err := os.ReadFile(s.Path)
	if err != nil {
		t.Fatal(err)
	}
	d := preview(t, s, c, "q1", "q2")
	if !reflect.DeepEqual(d.MatchedRuleIDs, []string{one, two}) || d.Destination != aFolder || d.QueueID != "q1" || d.Priority != "high" || d.Category != "Education" || !reflect.DeepEqual(d.TagNames, []string{"Course", "Video", "Review"}) || !reflect.DeepEqual(d.CollectionIDs, []string{c1, c2}) {
		t.Fatalf("unexpected first decision %+v", d)
	}
	c.ExplicitDestination = explicit
	c.ExplicitQueue = true
	c.ExplicitPriority = true
	c.Priority = "normal"
	d = preview(t, s, c, "q1", "q2")
	if d.Destination != explicit || d.QueueID != "" || d.Priority != "normal" || d.AppliedFields["destination"] != "explicit" || d.AppliedFields["queueId"] != "explicit" {
		t.Fatalf("explicit choices overridden: %+v", d)
	}
	after, err := os.ReadFile(s.Path)
	if err != nil || !reflect.DeepEqual(before, after) {
		t.Fatalf("preview modified store: %v", err)
	}
	for _, folder := range []string{aFolder, bFolder, explicit} {
		if _, err := os.Stat(folder); !os.IsNotExist(err) {
			t.Fatal("preview created filesystem destination")
		}
	}
	c.ExplicitDestination = ""
	c.ExplicitQueue = false
	c.ExplicitPriority = false
	c.Priority = ""
	if err = s.MoveSmartRule(two, 0); err != nil {
		t.Fatal(err)
	}
	d = preview(t, s, c, "q1", "q2")
	if d.Destination != bFolder || d.QueueID != "q2" || d.Priority != "low" || d.MatchedRuleIDs[0] != two {
		t.Fatalf("move did not affect deterministic precedence: %+v", d)
	}
	c.Size = nil
	d = preview(t, s, c, "q1", "q2")
	if len(d.MatchedRuleIDs) != 1 || d.MatchedRuleIDs[0] != two {
		t.Fatalf("unknown size matched range: %+v", d)
	}
	c.URL = "https://badexample.test/lecture.mp4"
	d = preview(t, s, c, "q1", "q2")
	if len(d.MatchedRuleIDs) != 0 {
		t.Fatal("domain suffix without boundary matched", d)
	}
}
func TestRuleUnknownActionsAndValidation(t *testing.T) {
	s := storeFixture(t)
	saveRule(t, s, SmartRule{Name: "Unavailable", Enabled: true, Match: SmartRuleMatch{Extensions: []string{"zip"}}, Action: SmartRuleAction{QueueID: "gone", PresetID: "missing", TagNames: []string{"Relevant"}}})
	saveRule(t, s, SmartRule{Name: "Lower", Enabled: true, Match: SmartRuleMatch{Extensions: []string{"zip"}}, Action: SmartRuleAction{QueueID: "real"}})
	d := preview(t, s, RuleContext{URL: "https://example.test/x.zip"}, "real")
	if d.QueueID != "" || d.PresetID != "" || len(d.Warnings) != 2 || d.AppliedFields["queueId"] != "unavailable" {
		t.Fatalf("unavailable action silently resolved: %+v", d)
	}
	for _, r := range []SmartRule{{Name: "No match", Enabled: true, Action: SmartRuleAction{TagNames: []string{"valid"}}}, {Name: "No action", Enabled: true, Match: SmartRuleMatch{Domains: []string{"x.com"}}}, {Name: "Bad domain", Match: SmartRuleMatch{Domains: []string{"https://x.com/path"}}, Action: SmartRuleAction{Priority: "normal"}}, {Name: "Reversed size", Match: SmartRuleMatch{MinBytes: i64(9), MaxBytes: i64(1)}, Action: SmartRuleAction{Priority: "normal"}}, {Name: "Relative path", Match: SmartRuleMatch{Extensions: []string{"zip"}}, Action: SmartRuleAction{Destination: "relative"}}, {Name: "Invalid priority", Match: SmartRuleMatch{Extensions: []string{"zip"}}, Action: SmartRuleAction{Priority: "urgent"}}} {
		if _, err := s.SaveSmartRule(r); err == nil {
			t.Fatalf("accepted invalid rule %+v", r)
		}
	}
	if _, err := s.PreviewSmartRules(RuleContext{URL: "https://user:pw@example.test/file.zip"}, nil, nil); err == nil {
		t.Fatal("accepted URL with credentials")
	}
}
func TestRuleMetadataTransactionTagsCategoryAndMultipleCollections(t *testing.T) {
	s := storeFixture(t)
	a := addCollection(t, s, Input{Name: "Work", Kind: Manual})
	b := addCollection(t, s, Input{Name: "Research", Kind: Manual})
	jobs := []Job{{ID: "id", FileName: "data.zip", Status: "paused"}, {ID: "other", FileName: "x.mp3", Status: "completed"}}
	d := RuleDecision{CollectionIDs: []string{a, b}, TagNames: []string{"Team", "Priority"}, Category: "Projects"}
	if err := s.ApplyRuleMetadata("id", d, jobs); err != nil {
		t.Fatal(err)
	}
	if err := s.ApplyRuleMetadata("id", d, jobs); err != nil {
		t.Fatal(err)
	}
	defs := listCollections(t, s, jobs)
	idsEqual(t, defs[0], "id")
	idsEqual(t, defs[1], "id")
	tags, err := s.ListDownloadTags(jobs)
	if err != nil || len(tags) != 2 || tags[1].Name != "Team" {
		t.Fatalf("bad tags %+v %v", tags, err)
	}
	if err := s.SetDownloadTags([]string{"other"}, []string{"team"}, true, jobs); err != nil {
		t.Fatal(err)
	}
	tags, err = s.ListDownloadTags(jobs)
	if err != nil || tags[1].Count != 2 || tags[1].Name != "Team" {
		t.Fatalf("case-fold tag not merged %+v %v", tags, err)
	}
	if err := s.SetDownloadTags([]string{"id"}, []string{"TEAM"}, false, jobs); err != nil {
		t.Fatal(err)
	}
	tags, _ = s.ListDownloadTags(jobs)
	if tags[1].Count != 1 || tags[1].JobIDs[0] != "other" {
		t.Fatalf("removed wrong tag membership %+v", tags)
	}
	if err := s.SetDownloadCategory([]string{"id"}, "New", jobs); err != nil {
		t.Fatal(err)
	}
	categories, _ := s.ListDownloadCategories(jobs)
	if len(categories) != 1 || categories[0].Name != "New" {
		t.Fatalf("category not replaced %+v", categories)
	}
	if err := s.ApplyRuleMetadata("other", RuleDecision{CollectionIDs: []string{a, "missing"}, TagNames: []string{"Never"}}, jobs); err == nil {
		t.Fatal("stale collection metadata accepted")
	}
	defs = listCollections(t, s, jobs)
	idsEqual(t, defs[0], "id")
	tags, _ = s.ListDownloadTags(jobs)
	if len(tags) != 2 {
		t.Fatal("partial or stale rule transaction changed tags")
	}
}
func TestVirtualCollectionsUseRealTerminalTimestamps(t *testing.T) {
	local := time.FixedZone("local", 3*3600+1800)
	now := time.Date(2026, 12, 23, 12, 0, 0, 0, local)
	stamp := func(delta time.Duration) string { return now.Add(delta).UTC().Format(time.RFC3339) }
	jobs := []Job{{ID: "today", Status: "completed", CompletedAt: stamp(-time.Hour), FileName: "song.MP3", Total: i64(LargeFileBytes)}, {ID: "old-created", CreatedAt: stamp(-2 * time.Hour), Status: "completed"}, {ID: "recent", Status: "completed", CompletedAt: stamp(-2 * 24 * time.Hour)}, {ID: "old", Status: "completed", CompletedAt: stamp(-9 * 24 * time.Hour)}, {ID: "fail", Status: "error", FailedAt: stamp(-time.Hour)}, {ID: "old-fail", Status: "error", FailedAt: stamp(-4 * 24 * time.Hour)}, {ID: "unknown-fail", Status: "error", CreatedAt: stamp(-time.Hour)}}
	views := VirtualCollections(jobs, now)
	expected := [][]string{{"today"}, {"today"}, {"today", "recent"}, {"fail"}, {"today"}}
	for i, v := range views {
		if !reflect.DeepEqual(v.JobIDs, expected[i]) || v.Count != len(expected[i]) {
			t.Fatalf("%s: %v", v.ID, v.JobIDs)
		}
	}
	if views[1].UnknownDates != 1 || views[2].UnknownDates != 1 || views[3].UnknownDates != 1 || views[0].UnknownSizes != 6 {
		t.Fatalf("legacy unknowns not disclosed %+v", views)
	}
}
