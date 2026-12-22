package media

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"net/url"
	"reflect"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

// Uses genuine resolver output parsing and HEAD fixture verification, not
// external source data or a live transfer. No arbitrary renderer stream URL.
func batchFixtureResolver(t *testing.T) *Resolver {
	t.Helper()
	client := &http.Client{Transport: roundTripFunc(func(r *http.Request) (*http.Response, error) {
		if r.Method != "HEAD" {
			t.Errorf("metadata inspection attempted a body request: %s", r.Method)
		}
		return response(r, 200, "video/mp4", "123"), nil
	})}
	r := NewResolver(Options{ExtractorPath: "fixture", HTTPClient: client, DirectPlanSupported: true})
	r.run = func(_ context.Context, raw string, _ bool) ([]byte, error) {
		u, _ := url.Parse(raw)
		id := u.Query().Get("v")
		if strings.HasPrefix(id, "alias") {
			id = "same"
		}
		if id == "protected" {
			return []byte(`{"id":"protected","title":"Protected","availability":"needs_auth"}`), nil
		}
		return []byte(fmt.Sprintf(`{"id":%q,"title":%q,"formats":[{"format_id":"video","ext":"mp4","url":"https://cdn.example/%s?private-token=opaque","protocol":"https","vcodec":"avc1.4d","acodec":"mp4a.40.2","height":1080,"filesize":123},{"format_id":"audio","ext":"m4a","url":"https://cdn.example/audio-%s?private-token=opaque","protocol":"https","vcodec":"none","acodec":"mp4a.40.2","filesize":123}]}`, id, "Title "+id, id, id)), nil
	}
	return r
}
func batchLink(id string) string { return "https://youtube.com/watch?v=" + id }
func resolvedFixtureBatch(t *testing.T, ids ...string) *Batch {
	t.Helper()
	links := []string{}
	for _, id := range ids {
		links = append(links, batchLink(id))
	}
	b, e := NewBatch(links)
	if e != nil {
		t.Fatal(e)
	}
	b.Start(context.Background(), batchFixtureResolver(t).Resolve, nil)
	b.Wait()
	return b
}
func TestBatchExplicitSelectionAndIdempotentPartialAdmission(t *testing.T) {
	b := resolvedFixtureBatch(t, "one", "two", "protected", "unused")
	s := b.Snapshot()
	if s.State != "review" || s.Items[0].Status != "ready" || s.Items[1].Status != "ready" || s.Items[2].Status != "unavailable" || s.Items[3].Status != "ready" {
		t.Fatalf("%+v", s)
	}
	serialized, _ := json.Marshal(s)
	if strings.Contains(string(serialized), "private-token") || strings.Contains(string(serialized), "cdn.example") {
		t.Fatal("private representation leaked to renderer")
	}
	if _, e := s.Items[0].Result.Plan("video"); e == nil {
		t.Fatal("snapshot retained private plan")
	}
	p := Preset{Mode: "audio-only", Preference: "original", OutputFormat: "original", NamingTemplate: "{title}.{ext}"}
	choices := []BatchChoice{{ID: "item-1"}, {ID: "item-2", FormatID: "video"}}
	rows, e := b.Preview(p, choices)
	if e != nil || len(rows) != 2 || !rows[0].Eligible || !rows[1].Eligible || rows[0].FormatID != "audio" || rows[1].FormatID != "video" || rows[0].SizeBytes != 123 || !strings.HasSuffix(rows[0].FileName, ".m4a") || !strings.HasSuffix(rows[1].FileName, ".mp4") {
		t.Fatal(rows, e)
	}
	calls := 0
	add := func(adm BatchAdmission) (string, error) {
		calls++
		if !strings.HasPrefix(adm.Plan.URL, "https://cdn.example/") || adm.Plan.SizeBytes != 123 || len(adm.Identity) != 64 || adm.Priority != "high" || adm.Directory == "" {
			t.Fatalf("invalid admitted plan: %+v", adm)
		}
		if calls == 2 {
			return "", errors.New("fixture failure")
		}
		return "job-1", nil
	}
	if _, e = b.Confirm(BatchRequest{Choices: append(append([]BatchChoice{}, choices...), BatchChoice{ID: "item-3"}), Preset: p}, add); e == nil || calls != 0 {
		t.Fatal("protected selection caused partial unapproved admission", calls, e)
	}
	if _, e = b.Confirm(BatchRequest{Choices: []BatchChoice{{ID: "item-1", FormatID: "https://evil.example/stream"}}, Preset: p}, add); e == nil || calls != 0 {
		t.Fatal("renderer supplied unknown format admitted")
	}
	req := BatchRequest{Choices: choices, Preset: p, Directory: t.TempDir(), Priority: "high"}
	receipts, e := b.Confirm(req, add)
	if e != nil || calls != 2 || len(receipts) != 2 || receipts[0].Status != "accepted" || receipts[0].JobID != "job-1" || receipts[1].Status != "failed" || receipts[1].JobID != "" {
		t.Fatal(receipts, e, calls)
	}
	again, e := b.Confirm(req, add)
	if e != nil || !reflect.DeepEqual(again, receipts) || calls != 2 {
		t.Fatal("retry admitted again", again, e, calls)
	}
	snap := b.Snapshot()
	if snap.State != "submitted" || snap.Items[3].Status != "not-selected" || snap.Items[0].JobID != "job-1" {
		t.Fatal(snap)
	}
}
func TestBatchRejectDuplicateIdentityAndExpiredPlan(t *testing.T) {
	b := resolvedFixtureBatch(t, "alias1", "alias2")
	choices := []BatchChoice{{ID: "item-1", FormatID: "video"}, {ID: "item-2", FormatID: "video"}}
	rows, e := b.Preview(Preset{}, choices)
	if e != nil || !rows[0].Eligible || rows[1].Eligible || !strings.Contains(rows[1].Message, "same media") {
		t.Fatal(rows, e)
	}
	add := func(BatchAdmission) (string, error) { t.Fatal("invalid batch submitted"); return "", nil }
	if _, e = b.Confirm(BatchRequest{Choices: choices}, add); e == nil {
		t.Fatal("duplicate accepted")
	}
	b.mu.Lock()
	b.items[0].Result.expiresAt = time.Now().Add(-time.Second)
	b.mu.Unlock()
	if _, e = b.Confirm(BatchRequest{Choices: choices[:1]}, add); e == nil {
		t.Fatal("expired accepted")
	}
}
func TestBatchLimitsCancelAndBoundedWorkers(t *testing.T) {
	links := []string{}
	for i := 0; i < BatchLimit; i++ {
		links = append(links, batchLink(fmt.Sprintf("item%d", i)))
	}
	if _, e := NewBatch(append(append([]string{}, links...), batchLink("extra"))); e == nil {
		t.Fatal("unbounded batch")
	}
	if _, e := NewBatch([]string{links[0], links[0]}); e == nil {
		t.Fatal("duplicate input")
	}
	b, e := NewBatch(links)
	if e != nil {
		t.Fatal(e)
	}
	var active, peak, calls atomic.Int32
	started := make(chan struct{}, BatchLimit)
	b.Start(context.Background(), func(ctx context.Context, _ string) (Result, error) {
		n := active.Add(1)
		calls.Add(1)
		defer active.Add(-1)
		for old := peak.Load(); n > old; old = peak.Load() {
			if peak.CompareAndSwap(old, n) {
				break
			}
		}
		started <- struct{}{}
		<-ctx.Done()
		return Result{}, ctx.Err()
	}, nil)
	for i := 0; i < batchWorkers; i++ {
		select {
		case <-started:
		case <-time.After(5 * time.Second):
			t.Fatal("worker never started")
		}
	}
	if e = b.Cancel(); e != nil {
		t.Fatal(e)
	}
	b.Wait()
	s := b.Snapshot()
	if active.Load() != 0 || peak.Load() != batchWorkers || calls.Load() != batchWorkers || s.State != "cancelled" {
		t.Fatal(active.Load(), peak.Load(), calls.Load(), s.State)
	}
	for _, item := range s.Items {
		if item.Status != "cancelled" {
			t.Fatal(item.Status)
		}
	}
}
func TestBatchCollectionMembership(t *testing.T) {
	collection := Result{Kind: KindPlaylist, Items: []Item{{URL: batchLink("one"), Availability: "public"}, {URL: batchLink("protected"), Availability: "needs_auth"}}}
	if e := ValidateBatchCollection(collection, []string{batchLink("one")}); e != nil {
		t.Fatal(e)
	}
	for _, link := range []string{batchLink("protected"), batchLink("foreign")} {
		if e := ValidateBatchCollection(collection, []string{link}); e == nil {
			t.Fatal("invalid item allowed")
		}
	}
}
