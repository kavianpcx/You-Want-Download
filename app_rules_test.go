package main

import (
	"os"
	"path/filepath"
	"reflect"
	"testing"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/collections"
	"github.com/kavianpcx/You-Want-Download/internal/downloader"
)

func ruleTestApp(t *testing.T) *App {
	t.Helper()
	root := t.TempDir()
	engine := downloader.New(filepath.Join(root, "YouWantDownload", "downloads.json"), filepath.Join(root, "Downloads"))
	if err := engine.Init(); err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = engine.Close() })
	return &App{engine: engine, startupConfig: root}
}
func TestSmartRuleBridgeCreatesHeldJobWithActualPriorityAndExplicitDestination(t *testing.T) {
	a := ruleTestApp(t)
	queue, err := a.CreateQueue("Held", 1)
	if err != nil {
		t.Fatal(err)
	}
	collection, err := a.SaveCollection(collections.Input{Name: "Work", Kind: collections.Manual})
	if err != nil {
		t.Fatal(err)
	}
	rulefolder := filepath.Join(t.TempDir(), "rule")
	chosen := filepath.Join(t.TempDir(), "explicit")
	minBytes := int64(100*1024*1024 + 1)
	size := int64(120 * 1024 * 1024)
	rule, err := a.SaveSmartRule(collections.SmartRule{Name: "ZIP", Enabled: true, Match: collections.SmartRuleMatch{Extensions: []string{"zip"}, MinBytes: &minBytes}, Action: collections.SmartRuleAction{Destination: rulefolder, QueueID: queue, Priority: "high", TagNames: []string{"Work"}, Category: "Projects", CollectionIDs: []string{collection}}})
	if err != nil {
		t.Fatal(err)
	}
	c := collections.RuleContext{URL: "https://example.test/fixture.zip", FileName: "fixture.zip", ExplicitDestination: chosen, Source: "direct", Size: &size}
	d, err := a.PreviewSmartRules(c)
	if err != nil {
		t.Fatal(err)
	}
	if d.Destination != chosen || d.QueueID != queue || d.Priority != "high" || len(d.MatchedRuleIDs) != 1 || d.MatchedRuleIDs[0] != rule || d.Fingerprint == "" {
		t.Fatalf("unexpected preview %+v", d)
	}
	if len(a.engine.Snapshot().Items) != 0 {
		t.Fatal("preview added a job")
	}
	if _, err := os.Stat(chosen); !os.IsNotExist(err) {
		t.Fatal("preview created folder")
	}
	if _, err := os.Stat(rulefolder); !os.IsNotExist(err) {
		t.Fatal("preview created rule folder")
	}
	result, err := a.AddSmartDownload(SmartDownloadRequest{Download: downloader.AddRequest{URL: c.URL, FileName: c.FileName, Directory: chosen}, Context: c, PreviewFingerprint: d.Fingerprint})
	if err != nil {
		t.Fatal(err)
	}
	if len(result.Warnings) != 0 {
		t.Fatalf("unexpected warning %+v", result.Warnings)
	}
	if len(a.engine.Snapshot().Items) != 1 {
		t.Fatal("expected exactly one download record")
	}
	j, err := a.engine.Get(result.ID)
	if err != nil || j.Directory != chosen || j.Priority != "high" || j.QueueID != queue || !j.QueueHeld || j.Status != "held" {
		t.Fatalf("committed wrong job %+v %v", j, err)
	}
	defs, err := a.ListCollections()
	if err != nil || len(defs) != 1 || !reflect.DeepEqual(defs[0].JobIDs, []string{j.ID}) {
		t.Fatalf("missing actual collection metadata %+v %v", defs, err)
	}
	tags, err := a.ListDownloadTags()
	if err != nil || len(tags) != 1 || tags[0].Name != "Work" || !reflect.DeepEqual(tags[0].JobIDs, []string{j.ID}) {
		t.Fatalf("missing actual tags %+v %v", tags, err)
	}
	categories, err := a.ListDownloadCategories()
	if err != nil || len(categories) != 1 || categories[0].Name != "Projects" {
		t.Fatalf("missing category %+v %v", categories, err)
	}
	if _, err := os.Stat(rulefolder); !os.IsNotExist(err) {
		t.Fatal("explicit path was not exclusive")
	}
}
func TestSmartRuleBridgeRejectsChangedPreviewAndScheduledQueueWithoutMutation(t *testing.T) {
	a := ruleTestApp(t)
	q, err := a.CreateQueue("Private schedule", 1)
	if err != nil {
		t.Fatal(err)
	}
	input := collections.SmartRule{Name: "Rule", Enabled: true, Match: collections.SmartRuleMatch{Extensions: []string{"zip"}}, Action: collections.SmartRuleAction{QueueID: q, Priority: "normal"}}
	id, err := a.SaveSmartRule(input)
	if err != nil {
		t.Fatal(err)
	}
	c := collections.RuleContext{URL: "https://example.test/fixture.zip"}
	d, err := a.PreviewSmartRules(c)
	if err != nil {
		t.Fatal(err)
	}
	input.ID = id
	input.Action.Priority = "high"
	if _, err = a.SaveSmartRule(input); err != nil {
		t.Fatal(err)
	}
	req := SmartDownloadRequest{Download: downloader.AddRequest{URL: c.URL}, Context: c, PreviewFingerprint: d.Fingerprint}
	if _, err = a.AddSmartDownload(req); err == nil {
		t.Fatal("changed rule accepted old preview")
	}
	if len(a.engine.Snapshot().Items) != 0 {
		t.Fatal("changed preview added job")
	}
	if _, err = a.Add(downloader.AddRequest{URL: "https://example.test/existing.zip", QueueID: q}); err != nil {
		t.Fatal(err)
	}
	scheduled := time.Now().UTC().Add(48 * time.Hour).Format(time.RFC3339)
	if err := a.ScheduleQueue(q, scheduled); err != nil {
		t.Fatal(err)
	}
	d, err = a.PreviewSmartRules(c)
	if err != nil || d.BlockingReason == "" {
		t.Fatalf("scheduled action not blocked %+v %v", d, err)
	}
	req.PreviewFingerprint = d.Fingerprint
	if _, err = a.AddSmartDownload(req); err == nil {
		t.Fatal("accepted scheduled queue without explicit schedule modification")
	}
	state := a.engine.Snapshot()
	if len(state.Items) != 1 || len(state.Queues) != 1 || state.Queues[0].ScheduledAt != scheduled {
		t.Fatalf("blocked rule changed schedule or jobs %+v", state)
	}
	// An explicit per-download queue selection is different from automatic
	// rule insertion; it may join the saved queue without enabling it.
	c.ExplicitQueue, c.QueueID = true, q
	d, err = a.PreviewSmartRules(c)
	if err != nil || d.BlockingReason != "" {
		t.Fatal(d, err)
	}
	req.Context, req.Download.QueueID, req.PreviewFingerprint = c, q, d.Fingerprint
	result, err := a.AddSmartDownload(req)
	if err != nil {
		t.Fatal(err)
	}
	job, err := a.engine.Get(result.ID)
	if err != nil || job.QueueID != q || !job.QueueHeld || job.Status != "held" {
		t.Fatal(job, err)
	}
	state = a.engine.Snapshot()
	if len(state.Items) != 2 || state.Queues[0].ScheduledAt != scheduled {
		t.Fatal("explicit membership changed schedule", state)
	}
}
