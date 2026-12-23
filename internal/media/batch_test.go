package media

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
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

func TestBatchScaleSelectionAndOriginalPositions(t *testing.T) {
	for _, count := range []int{10, 100, 1000} {
		t.Run(fmt.Sprint(count), func(t *testing.T) {
			collection := Result{Kind: KindPlaylist, Title: "Fixture مجموعه", CollectionCount: count}
			for i := 1; i <= count; i++ {
				collection.Items = append(collection.Items, Item{ID: fmt.Sprint(i), URL: batchLink(fmt.Sprintf("item%d", i)), Availability: "public"})
			}
			links := []string{collection.Items[0].URL, collection.Items[count-1].URL}
			if e := ValidateBatchCollection(collection, links); e != nil {
				t.Fatal(e)
			}
			selected, e := NewBatch(links)
			if e != nil {
				t.Fatal(e)
			}
			selected.AttachCollection(collection)
			resolver := batchFixtureResolver(t)
			var calls atomic.Int32
			selected.Start(context.Background(), func(ctx context.Context, raw string) (Result, error) { calls.Add(1); return resolver.Resolve(ctx, raw) }, nil)
			selected.Wait()
			if calls.Load() != 2 {
				t.Fatalf("resolved unselected entries: %d", calls.Load())
			}
			s := selected.Snapshot()
			if s.CollectionCount != count || s.Items[1].Position != count || s.Items[0].Position != 1 {
				t.Fatal(s)
			}
			dir := t.TempDir()
			req := BatchRequest{Choices: []BatchChoice{{ID: "item-1"}, {ID: "item-2"}}, Preset: Preset{Mode: "video-audio", Preference: "compatible", OutputFormat: "mp4", MaxHeight: 1080}, Directory: dir, FolderMode: "collection", FolderName: "../CON", NumberItems: true}
			preview, e := selected.PreviewRequest(req)
			if e != nil {
				t.Fatal(e)
			}
			if len(preview) != 2 || !preview[0].Eligible || !preview[1].Eligible {
				t.Fatal(preview)
			}
			if !strings.HasPrefix(preview[1].FileName, fmt.Sprint(count)+" - ") || !strings.HasPrefix(preview[0].FinalPath, dir+string(filepath.Separator)) {
				t.Fatal(preview)
			}
			if _, e = os.Stat(filepath.Dir(preview[0].FinalPath)); !os.IsNotExist(e) {
				t.Fatal("preview created a directory", e)
			}
			var admitted []BatchAdmission
			receipts, e := selected.Confirm(req, func(adm BatchAdmission) (string, error) {
				admitted = append(admitted, adm)
				return fmt.Sprint(len(admitted)), nil
			})
			if e != nil || len(receipts) != 2 {
				t.Fatal(receipts, e)
			}
			for i, adm := range admitted {
				if adm.Plan.FileName != preview[i].FileName || adm.Directory != filepath.Dir(preview[i].FinalPath) || adm.GroupID != s.Token || adm.GroupName != collection.Title || adm.GroupTotal != 2 {
					t.Fatal(adm)
				}
			}
			if admitted[1].GroupIndex != count {
				t.Fatal(admitted[1])
			}
			fullLinks := make([]string, count)
			for i, it := range collection.Items {
				fullLinks[i] = it.URL
			}
			full, e := NewBatch(fullLinks)
			if e != nil {
				t.Fatal(e)
			}
			full.AttachCollection(collection)
			full.Start(context.Background(), resolver.Resolve, nil)
			full.Wait()
			all := full.Snapshot()
			if len(all.Items) != count || all.Items[count-1].Position != count || all.Items[count-1].Status != "ready" {
				t.Fatal("full fixture not enumerated/resolved", count)
			}
		})
	}
}

func TestBatchQualityCeilingUsesActualCompatibleFormats(t *testing.T) {
	fixture := Result{Title: "Fixture", MediaID: "item", Source: "youtube", Kind: KindVideo, Status: StatusVerified, expiresAt: time.Now().Add(time.Hour), plans: map[string]Plan{}}
	for _, height := range []int{720, 1080, 2160} {
		id := fmt.Sprint(height)
		fixture.Formats = append(fixture.Formats, Format{ID: id, Mode: "video-audio", Extension: "mp4", Height: height, VideoCodec: "avc1", AudioCodec: "mp4a", Downloadable: true})
		fixture.plans[id] = Plan{URL: "https://cdn.example/" + id, FormatID: id, FileName: "fixture.mp4", MediaID: "item", Source: "youtube"}
	}
	preset := Preset{Mode: "video-audio", Preference: "compatible", OutputFormat: "mp4", MaxHeight: 1080}
	if f, ok := SelectBatchFormat(fixture, preset); !ok || f.Height != 1080 {
		t.Fatal(f, ok)
	}
	fixture.Formats = append(fixture.Formats[:1], fixture.Formats[2:]...)
	if f, ok := SelectBatchFormat(fixture, preset); !ok || f.Height != 720 {
		t.Fatal(f, ok)
	}
	fixture.Formats = fixture.Formats[1:]
	if f, ok := SelectBatchFormat(fixture, preset); ok {
		t.Fatal("upscaled or exceeded limit", f)
	}
}

func TestBatchRetryOnlyFailedKeepsGroupPositionAndNewReviewToken(t *testing.T) {
	b := resolvedFixtureBatch(t, "completed", "conflict", "unselected")
	req := BatchRequest{Choices: []BatchChoice{{ID: "item-1", FormatID: "video"}, {ID: "item-2", FormatID: "video"}}}
	original := b.Snapshot().Token
	receipts, e := b.Confirm(req, func(adm BatchAdmission) (string, error) {
		if adm.GroupIndex == 2 {
			return "", errors.New("YWD_DUPLICATE:existing")
		}
		return "completed-job", nil
	})
	if e != nil || len(receipts) != 2 || receipts[1].Status != "duplicate" {
		t.Fatal(receipts, e)
	}
	next, e := b.Retry()
	if e != nil {
		t.Fatal(e)
	}
	s := next.Snapshot()
	if s.Token == original || len(s.Items) != 1 || s.Items[0].ID != "item-2" || s.Items[0].Position != 2 {
		t.Fatal(s)
	}
	next.Start(context.Background(), batchFixtureResolver(t).Resolve, nil)
	next.Wait()
	receipts, e = next.Confirm(BatchRequest{Choices: []BatchChoice{{ID: "item-2", FormatID: "video"}}, DuplicateAction: "keep"}, func(adm BatchAdmission) (string, error) {
		if adm.GroupID != original || adm.GroupIndex != 2 || adm.GroupTotal != 2 || adm.DuplicateAction != "keep" {
			t.Fatal(adm)
		}
		return "retry-job", nil
	})
	if e != nil || len(receipts) != 1 || receipts[0].JobID != "retry-job" {
		t.Fatal(receipts, e)
	}
	if _, e = next.Retry(); e == nil {
		t.Fatal("accepted jobs were eligible for reinspection")
	}
}
