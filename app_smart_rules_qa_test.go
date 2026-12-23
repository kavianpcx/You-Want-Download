package main

// Independent integration acceptance of the proposed-download preview and
// confirmed Smart Rules application. Real HTTP fixture is reached only after
// an explicit Start now decision, never while previewing or held by a queue.
import (
	"bytes"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"sync/atomic"
	"testing"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/collections"
	"github.com/kavianpcx/You-Want-Download/internal/downloader"
)

func TestIndependentSmartRulesPreviewCommitSafety(t *testing.T) {
	root := t.TempDir()
	cfg := filepath.Join(root, "YouWantDownload")
	if err := os.MkdirAll(cfg, 0700); err != nil {
		t.Fatal(err)
	}
	var calls atomic.Int32
	payload := []byte("controlled smart rule fixture")
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		calls.Add(1)
		w.Header().Set("Content-Length", fmt.Sprint(len(payload)))
		if r.Method != http.MethodHead {
			_, _ = w.Write(payload)
		}
	}))
	defer srv.Close()
	engine := downloader.New(filepath.Join(cfg, "downloads.json"), root)
	if err := engine.Init(); err != nil {
		t.Fatal(err)
	}
	defer engine.Close()
	app := &App{engine: engine, startupConfig: root}
	queue, err := engine.CreateQueue("Review later", 1)
	if err != nil {
		t.Fatal(err)
	}
	manual, err := app.SaveCollection(collections.Input{Name: "Work", Kind: collections.Manual})
	if err != nil {
		t.Fatal(err)
	}
	destinationRule := filepath.Join(root, "rule destination")
	explicit := filepath.Join(root, "owner chosen destination")
	first, err := app.SaveSmartRule(collections.SmartRule{Name: "Documents first", Enabled: true, Match: collections.SmartRuleMatch{Extensions: []string{"zip"}}, Action: collections.SmartRuleAction{Destination: destinationRule, QueueID: queue, Priority: downloader.PriorityHigh, TagNames: []string{"QA"}, CollectionIDs: []string{manual}}})
	if err != nil {
		t.Fatal(err)
	}
	second, err := app.SaveSmartRule(collections.SmartRule{Name: "Secondary choice", Enabled: true, Match: collections.SmartRuleMatch{Extensions: []string{"zip"}}, Action: collections.SmartRuleAction{Priority: downloader.PriorityLow, TagNames: []string{"Secondary"}}})
	if err != nil {
		t.Fatal(err)
	}
	// Preview must never start network or create destination folders.
	ctx := collections.RuleContext{URL: srv.URL + "/held.zip", FileName: "held.zip", ExplicitDestination: explicit}
	proposal := downloader.AddRequest{URL: ctx.URL, FileName: ctx.FileName, Directory: explicit}
	decision, err := app.PreviewSmartRules(ctx)
	if err != nil {
		t.Fatal(err)
	}
	if decision.Destination != explicit || decision.QueueID != queue || decision.Priority != downloader.PriorityHigh || len(decision.MatchedRuleIDs) != 2 || decision.MatchedRuleIDs[0] != first || decision.MatchedRuleIDs[1] != second || decision.Fingerprint == "" {
		t.Fatalf("incorrect preview: %+v", decision)
	}
	if calls.Load() != 0 || len(engine.Snapshot().Items) != 0 {
		t.Fatal("preview mutated jobs or performed HTTP")
	}
	if _, err = os.Stat(destinationRule); !os.IsNotExist(err) {
		t.Fatal("preview created automatic destination")
	}
	// A rule reorder after preview invalidates its old consent token, no duplicate.
	if err = app.MoveSmartRule(second, 0); err != nil {
		t.Fatal(err)
	}
	if _, err = app.AddSmartDownload(SmartDownloadRequest{Download: proposal, Context: ctx, PreviewFingerprint: decision.Fingerprint}); err == nil {
		t.Fatal("obsolete preview committed")
	}
	if calls.Load() != 0 || len(engine.Snapshot().Items) != 0 {
		t.Fatal("stale preview mutated jobs or network")
	}
	fresh, err := app.PreviewSmartRules(ctx)
	if err != nil || fresh.Priority != downloader.PriorityLow {
		t.Fatalf("reordered priority incorrect: %+v %v", fresh, err)
	}
	accepted, err := app.AddSmartDownload(SmartDownloadRequest{Download: proposal, Context: ctx, PreviewFingerprint: fresh.Fingerprint})
	if err != nil {
		t.Fatal(err)
	}
	j, err := engine.Get(accepted.ID)
	if err != nil || !j.QueueHeld || j.QueueID != queue || j.Directory != explicit || j.Priority != downloader.PriorityLow {
		t.Fatalf("actual job did not preserve explicit destination or queue/priority: %+v %v", j, err)
	}
	if calls.Load() != 0 {
		t.Fatal("automatically assigned held queue made HTTP requests")
	}
	views, err := app.ListCollections()
	if err != nil || len(views) != 1 || views[0].Count != 1 || views[0].JobIDs[0] != accepted.ID {
		t.Fatalf("confirmed metadata not attached: %+v %v", views, err)
	}
	// Explicit Start now wins rule queue assignment and produces a real download.
	ctx = collections.RuleContext{URL: srv.URL + "/now.zip", FileName: "now.zip", ExplicitDestination: explicit, ExplicitQueue: true}
	proposal = downloader.AddRequest{URL: ctx.URL, FileName: ctx.FileName, Directory: explicit}
	decision, err = app.PreviewSmartRules(ctx)
	if err != nil || decision.QueueID != "" || decision.AppliedFields["queueId"] != "explicit" {
		t.Fatalf("explicit start-now was overridden: %+v %v", decision, err)
	}
	accepted, err = app.AddSmartDownload(SmartDownloadRequest{Download: proposal, Context: ctx, PreviewFingerprint: decision.Fingerprint})
	if err != nil {
		t.Fatal(err)
	}
	deadline := time.Now().Add(10 * time.Second)
	for time.Now().Before(deadline) {
		j, err = engine.Get(accepted.ID)
		if err != nil {
			t.Fatal(err)
		}
		if j.Status == "completed" {
			break
		}
		if j.Status == "error" {
			t.Fatal(j.Error)
		}
		time.Sleep(15 * time.Millisecond)
	}
	if j.Status != "completed" || j.QueueHeld || j.QueueID != "" {
		t.Fatalf("explicit start-now did not complete as ordinary job: %+v", j)
	}
	got, err := os.ReadFile(j.Target)
	if err != nil || !bytes.Equal(got, payload) || calls.Load() == 0 {
		t.Fatal("actual start-now payload mismatched", err)
	}
	t.Log("preview no I/O; rule reorder invalidated consent; held queue stayed held; explicit owner destination/start-now preserved; actual fixture bytes verified")
}
