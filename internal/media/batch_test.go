package media

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"image"
	"image/png"
	"io"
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

func TestMixedBatchMetadataOnlyAndPerItemAdmission(t *testing.T) {
	directOne := "https://files.example/fixture.zip?sig=Case%2B1"
	directTwo := "https://files.example/fixture.zip?sig=Case%2B2"
	links := []string{directOne, batchLink("video"), batchLink("audio"), batchLink("unavailable"), directTwo}
	b, e := NewMixedBatch(links)
	if e != nil {
		t.Fatal(e)
	}
	resolver := batchFixtureResolver(t)
	var inspect atomic.Int32
	b.Start(context.Background(), func(ctx context.Context, raw string) (Result, error) {
		inspect.Add(1)
		if raw == directOne || raw == directTwo {
			t.Fatal("direct file inspected by media resolver")
		}
		if raw == links[3] {
			return Result{}, errors.New("fixture resolver unavailable")
		}
		return resolver.Resolve(ctx, raw)
	}, nil)
	b.Wait()
	s := b.Snapshot()
	if !s.Mixed || s.State != "review" || len(s.Items) != 5 || inspect.Load() != 3 || !s.Items[0].Direct || !s.Items[4].Direct || s.Items[3].Status != "unavailable" {
		t.Fatal(s, inspect.Load())
	}
	for i, item := range s.Items {
		if item.URL != links[i] || item.Position != i+1 {
			t.Fatal(item)
		}
	}
	opts := BatchRequest{Choices: []BatchChoice{{ID: "item-1"}, {ID: "item-2", FormatID: "video"}, {ID: "item-3", FormatID: "audio"}, {ID: "item-5"}}, Directory: t.TempDir(), Priority: "high", DuplicateAction: "keep"}
	var admissions []BatchAdmission
	admit := func(a BatchAdmission) (string, error) {
		admissions = append(admissions, a)
		if strings.Contains(a.Plan.URL, "/audio-audio") {
			return "", errors.New("fixture admission rejected")
		}
		return fmt.Sprintf("job-%d", len(admissions)), nil
	}
	prev, e := b.PreviewRequest(opts)
	if e != nil || len(prev) != 4 || len(admissions) != 0 || !prev[0].Eligible || !prev[1].Eligible || !prev[2].Eligible || !prev[3].Eligible {
		t.Fatal(prev, e)
	}
	queued := opts
	queued.QueueID = "manual"
	qprev, e := b.PreviewRequest(queued)
	if e != nil || !qprev[0].Eligible || qprev[1].Eligible || qprev[2].Eligible || !qprev[3].Eligible {
		t.Fatal(qprev, e)
	}
	if _, e = b.Confirm(queued, admit); e == nil || len(admissions) != 0 {
		t.Fatal("unsupported deferred media was admitted", e, admissions)
	}
	first, e := b.Confirm(opts, admit)
	if e != nil || len(admissions) != 4 || first[2].Status != "failed" || first[3].Status != "accepted" {
		t.Fatal(first, e, admissions)
	}
	if !admissions[0].Direct || admissions[0].Plan.URL != directOne || admissions[0].Identity != "" || admissions[1].Direct || admissions[1].Identity == "" || admissions[3].Plan.URL != directTwo {
		t.Fatal(admissions)
	}
	for _, a := range admissions {
		if a.Directory != opts.Directory || a.Priority != "high" || a.GroupID != "" {
			t.Fatal(a)
		}
	}
	second, e := b.Confirm(opts, admit)
	if e != nil || !reflect.DeepEqual(first, second) || len(admissions) != 4 {
		t.Fatal(second, e, admissions)
	}
	retry, e := b.Retry()
	if e != nil || len(retry.items) != 2 || retry.items[0].ID != "item-3" || retry.items[1].ID != "item-4" {
		t.Fatal(retry, e)
	}

	canceled, e := NewMixedBatch(links)
	if e != nil {
		t.Fatal(e)
	}
	canceled.Start(context.Background(), resolver.Resolve, nil)
	canceled.Wait()
	if e = canceled.Cancel(); e != nil {
		t.Fatal(e)
	}
	if _, e = canceled.Confirm(opts, admit); e == nil || len(admissions) != 4 {
		t.Fatal("canceled review launched jobs", e)
	}
}

func TestBatchStrict1080DoesNotFallbackSilently(t *testing.T) {
	b := resolvedFixtureBatch(t, "one")
	req := BatchRequest{Preset: Preset{Mode: "video-audio", Preference: "compatible", OutputFormat: "original"}, Choices: []BatchChoice{{ID: "item-1"}}, ExactHeight: 720}
	rows, e := b.PreviewRequest(req)
	if e != nil || len(rows) != 1 || rows[0].Eligible {
		t.Fatal(rows, e)
	}
	req.ExactHeight = 1080
	rows, e = b.PreviewRequest(req)
	if e != nil || !rows[0].Eligible {
		t.Fatal(rows, e)
	}
}

func TestMixedBatchPromotesOnlySuccessfulExactDirectMetadata(t *testing.T) {
	links := []string{"https://example.test/download?sig=Case%2B1", "https://example.test/webpage", "https://example.test/protected", "https://example.test/manifest", "https://example.test/offline", "https://example.test/wrong"}
	r := NewResolver(Options{HTTPClient: &http.Client{Transport: roundTripFunc(func(req *http.Request) (*http.Response, error) {
		if req.Method != "HEAD" {
			t.Errorf("unexpected payload request: %s", req.Method)
		}
		switch req.URL.Path {
		case "/download":
			return response(req, 200, "application/zip", "123"), nil
		case "/webpage":
			return response(req, 200, "text/html", "123"), nil
		case "/protected":
			return response(req, 401, "text/html", "123"), nil
		case "/manifest":
			return response(req, 200, "application/vnd.apple.mpegurl", "123"), nil
		default:
			return nil, errors.New("fixture unavailable")
		}
	})}})
	batch, e := NewMixedBatch(links)
	if e != nil {
		t.Fatal(e)
	}
	batch.Start(context.Background(), func(ctx context.Context, raw string) (Result, error) {
		if raw == links[5] {
			return Result{Kind: KindDirect, Status: StatusDirect, URL: links[0]}, nil
		}
		return r.Resolve(ctx, raw)
	}, nil)
	batch.Wait()
	s := batch.Snapshot()
	if !s.Items[0].Direct || s.Items[0].Status != "ready" || s.Items[0].URL != links[0] {
		t.Fatal(s.Items[0])
	}
	for _, it := range s.Items[1:] {
		if it.Direct || it.Status == "ready" {
			t.Fatal("unconfirmed direct response admitted", it)
		}
	}
	req := BatchRequest{Choices: []BatchChoice{{ID: "item-1"}}}
	receipts, e := batch.Confirm(req, func(adm BatchAdmission) (string, error) {
		if !adm.Direct || adm.Plan.URL != links[0] || adm.Identity != "" {
			t.Fatal(adm)
		}
		return "fixture-job", nil
	})
	if e != nil || len(receipts) != 1 || receipts[0].JobID != "fixture-job" {
		t.Fatal(receipts, e)
	}
}

func TestBatchOriginalPreferenceHonorsPublisherRepresentation(t *testing.T) {
	fixture := Result{Title: "Publisher source", MediaID: "fixture", Source: "wikimedia", Kind: KindVideo, Status: StatusVerified, expiresAt: time.Now().Add(time.Hour), plans: map[string]Plan{}, Formats: []Format{
		{ID: "original", Mode: "video-audio", Extension: "ogv", Height: 480, Width: 854, Downloadable: true},
		{ID: "1080p.vp9.webm", Mode: "video-audio", Extension: "webm", Height: 1080, Width: 1920, Downloadable: true},
		{ID: "audio", Mode: "audio-only", Extension: "m4a", Downloadable: true},
	}}
	for _, f := range fixture.Formats {
		fixture.plans[f.ID] = Plan{URL: "https://cdn.example/" + f.ID, Source: fixture.Source, MediaID: fixture.MediaID, FormatID: f.ID, FileName: "fixture." + f.Extension}
	}
	computeRecommendations(&fixture)
	p := Preset{Mode: "video-audio", Preference: "original", OutputFormat: "original"}
	if f, ok := SelectBatchFormat(fixture, p); !ok || f.ID != "original" || f.Extension != "ogv" {
		t.Fatal("did not preserve publisher original", f, ok)
	}
	p.Preference = "best-quality"
	if f, ok := SelectBatchFormat(fixture, p); !ok || f.ID != "1080p.vp9.webm" {
		t.Fatal("best-quality was changed", f, ok)
	}
	p.Preference = "original"
	p.OutputFormat = "webm"
	if f, ok := SelectBatchFormat(fixture, p); ok {
		t.Fatal("original silently replaced by higher derivative to match container", f)
	}
	p.OutputFormat = "original"
	p.MaxHeight = 360
	if f, ok := SelectBatchFormat(fixture, p); ok {
		t.Fatal("original exceeds strict cap", f)
	}
	p.MaxHeight = 0
	fixture.Formats[0].ProcessingRequired = true
	if f, ok := SelectBatchFormat(fixture, p); ok {
		t.Fatal("unavailable original silently replaced", f)
	}
	fixture.Formats[0].ProcessingRequired = false
	delete(fixture.plans, "original")
	if f, ok := SelectBatchFormat(fixture, p); ok {
		t.Fatal("original plan absent; no silent substitute", f)
	}
	// The actual preview also exposes a usable recovery explanation.
	batch, e := NewBatch([]string{"https://commons.wikimedia.org/wiki/File:fixture.ogv"})
	if e != nil {
		t.Fatal(e)
	}
	batch.Start(context.Background(), func(context.Context, string) (Result, error) { return fixture, nil }, nil)
	batch.Wait()
	rows, e := batch.PreviewRequest(BatchRequest{Preset: p, Choices: []BatchChoice{{ID: "item-1"}}})
	if e != nil || len(rows) != 1 || rows[0].Eligible || !strings.Contains(rows[0].Message, "original representation is unavailable") {
		t.Fatal(rows, e)
	}
	p.Mode = "audio-only"
	if f, ok := SelectBatchFormat(fixture, p); ok {
		t.Fatal("publisher original unavailable for audio mode", f)
	}
	fixture.Source = "other"
	if f, ok := SelectBatchFormat(fixture, p); !ok || f.ID != "audio" {
		t.Fatal("native audio original unavailable despite verified plan", f)
	}
}

func TestCommonsDerivedOnlyNeverAliasesPublisherOriginal(t *testing.T) {
	derivative := Format{ID: "1080p.vp9.webm", Mode: "video-audio", Extension: "webm", Height: 1080, Width: 1920, Downloadable: true}
	original := Format{ID: "original", Mode: "video-audio", Extension: "ogv", Height: 480, Width: 854, Downloadable: true}
	fixture := Result{Title: "Publisher source", MediaID: "fixture", Source: "wikimedia", Kind: KindVideo, Status: StatusVerified, expiresAt: time.Now().Add(time.Hour), plans: map[string]Plan{}, Formats: []Format{derivative}}
	fixture.plans[derivative.ID] = Plan{URL: "https://cdn.example/" + derivative.ID, Source: fixture.Source, MediaID: fixture.MediaID, FormatID: derivative.ID, FileName: "fixture.webm"}
	computeRecommendations(&fixture)
	for _, rec := range fixture.Recommendations {
		if rec.Kind == "original" {
			t.Fatal("derived-only recommendation falsely aliases original", rec)
		}
	}
	p := Preset{Mode: "video-audio", Preference: "original", OutputFormat: "original"}
	for _, selector := range []func(Result, Preset) (Format, bool){SelectPresetFormat, SelectBatchFormat} {
		if f, ok := selector(fixture, p); ok {
			t.Fatal("missing original silently substituted", f)
		}
	}
	// Previously generated/stale alias must not override publisher identity.
	fixture.Recommendations = append(fixture.Recommendations, Recommendation{Mode: "video-audio", Kind: "original", FormatID: derivative.ID})
	if f, ok := SelectBatchFormat(fixture, p); ok {
		t.Fatal("stale alias accepted", f)
	}
	p.Preference = "best-quality"
	if f, ok := SelectBatchFormat(fixture, p); !ok || f.ID != derivative.ID {
		t.Fatal("actual derivative no longer selectable", f, ok)
	}
	p.Preference = "original"
	batch, err := NewBatch([]string{"https://commons.wikimedia.org/wiki/File:fixture.ogv"})
	if err != nil {
		t.Fatal(err)
	}
	batch.Start(context.Background(), func(context.Context, string) (Result, error) { return fixture, nil }, nil)
	batch.Wait()
	rows, err := batch.PreviewRequest(BatchRequest{Preset: p, Choices: []BatchChoice{{ID: "item-1", FormatID: derivative.ID}}})
	if err != nil || len(rows) != 1 || !rows[0].Eligible {
		t.Fatal("explicit derivative should remain selectable", rows, err)
	}
	fixture.Formats = append(fixture.Formats, original)
	fixture.plans[original.ID] = Plan{URL: "https://cdn.example/original", Source: fixture.Source, MediaID: fixture.MediaID, FormatID: original.ID, FileName: "fixture.ogv"}
	fixture.Recommendations = nil
	computeRecommendations(&fixture)
	found := false
	for _, rec := range fixture.Recommendations {
		if rec.Kind == "original" {
			found = true
			if rec.FormatID != original.ID {
				t.Fatal(rec)
			}
		}
	}
	if !found {
		t.Fatal("verified original not recommended")
	}
	for _, selector := range []func(Result, Preset) (Format, bool){SelectPresetFormat, SelectBatchFormat} {
		if f, ok := selector(fixture, p); !ok || f.ID != original.ID {
			t.Fatal("verified original not selected", f, ok)
		}
	}
}

func TestBatchTimingVerifiedPublisherOnlyAndStableEntryOperation(t *testing.T) {
	source := "https://commons.wikimedia.org/wiki/File:fixture.ogv"
	original := Format{ID: "original", Mode: "video-audio", Extension: "ogv", Downloadable: true, CanHold: true, SizeBytes: 64}
	derivative := Format{ID: "derived", Mode: "video-audio", Extension: "webm", Downloadable: true, SizeBytes: 32}
	r := Result{Source: "wikimedia", Title: "Original fixture", MediaID: "fixture", Kind: KindVideo, Status: StatusVerified, expiresAt: time.Now().Add(time.Hour), Formats: []Format{original, derivative}, plans: map[string]Plan{}}
	r.plans["original"] = Plan{URL: "https://upload.wikimedia.org/wikipedia/commons/a/a0/fixture.ogv", SourceURL: source, Source: "wikimedia", MediaID: "fixture", FormatID: "original", FileName: "fixture.ogv", SizeBytes: 64, PublisherSHA1: strings.Repeat("a", 40)}
	r.plans["derived"] = Plan{URL: "https://upload.wikimedia.org/wikipedia/commons/transcoded/a/a0/fixture.ogv/fixture.ogv.webm", SourceURL: source, Source: "wikimedia", MediaID: "fixture", FormatID: "derived", FileName: "fixture.webm", SizeBytes: 32}
	computeRecommendations(&r)
	b, e := NewMixedBatch([]string{"https://example.test/one.zip", source})
	if e != nil {
		t.Fatal(e)
	}
	b.Start(context.Background(), func(context.Context, string) (Result, error) { return r, nil }, nil)
	b.Wait()
	req := BatchRequest{Hold: true, Choices: []BatchChoice{{ID: "item-1"}, {ID: "item-2", FormatID: "derived"}}}
	p, e := b.PreviewRequest(req)
	if e != nil || !p[0].Eligible || p[1].Eligible {
		t.Fatal(p, e)
	}
	if _, e = b.Confirm(req, func(BatchAdmission) (string, error) { t.Fatal("ineligible subset admitted"); return "", nil }); e == nil {
		t.Fatal("derivative hold accepted")
	}
	req.Choices[1].FormatID = "original"
	p, e = b.PreviewRequest(req)
	if e != nil || !p[0].Eligible || !p[1].Eligible {
		t.Fatal(p, e)
	}
	req.QueueID = "fake"
	if _, e = b.PreviewRequest(req); e == nil {
		t.Fatal("hold + queue accepted")
	}
	req.QueueID = ""
	var admitted []BatchAdmission
	receipt, e := b.Confirm(req, func(a BatchAdmission) (string, error) { admitted = append(admitted, a); return a.OperationID, nil })
	if e != nil || len(receipt) != 2 || len(admitted) != 2 || !admitted[0].Hold || !admitted[1].Hold || admitted[0].OperationID == admitted[1].OperationID || admitted[1].Format.ID != "original" || !admitted[1].Format.CanHold {
		t.Fatal(receipt, admitted, e)
	}
	second, e := b.Confirm(req, func(BatchAdmission) (string, error) { t.Fatal("repeat submitted"); return "", nil })
	if e != nil || !reflect.DeepEqual(receipt, second) {
		t.Fatal(second, e)
	}
}

func TestBatchPlanTokenRejectsChangedSelectionAndReplay(t *testing.T) {
	b := resolvedFixtureBatch(t, "one", "two")
	req := BatchRequest{Choices: []BatchChoice{{ID: "item-1", FormatID: "video"}, {ID: "item-2", FormatID: "video"}}, Directory: t.TempDir()}
	rows, err := b.PreviewRequest(req)
	if err != nil || len(rows) != 2 || rows[0].PlanToken == "" || rows[0].PlanToken != rows[1].PlanToken {
		t.Fatal(rows, err)
	}
	req.PlanToken = rows[0].PlanToken
	calls := 0
	accept := func(a BatchAdmission) (string, error) { calls++; return fmt.Sprintf("job-%d", calls), nil }
	changed := req
	changed.Choices = changed.Choices[:1]
	if _, err = b.Confirm(changed, accept); err == nil || calls != 0 {
		t.Fatal("stale selection was admitted", calls, err)
	}
	changed = req
	changed.Hold = true
	if _, err = b.Confirm(changed, accept); err == nil || calls != 0 {
		t.Fatal("stale timing was admitted", calls, err)
	}
	changed = req
	changed.Priority = "high"
	if _, err = b.Confirm(changed, accept); err == nil || calls != 0 {
		t.Fatal("stale policy was admitted", calls, err)
	}
	receipts, err := b.Confirm(req, accept)
	if err != nil || calls != 2 || len(receipts) != 2 {
		t.Fatal(receipts, err, calls)
	}
	same, err := b.Confirm(req, accept)
	if err != nil || calls != 2 || !reflect.DeepEqual(same, receipts) {
		t.Fatal(same, err, calls)
	}
	if _, err = b.Confirm(changed, accept); err == nil || calls != 2 {
		t.Fatal("different request replayed old receipt", err, calls)
	}
}
func TestBatchRetryBeforeSubmissionRetainsReadySiblingAndID(t *testing.T) {
	links := []string{batchLink("ready"), batchLink("failed")}
	batch, err := NewBatch(links)
	if err != nil {
		t.Fatal(err)
	}
	resolver := batchFixtureResolver(t)
	batch.Start(context.Background(), func(ctx context.Context, raw string) (Result, error) {
		if raw == links[1] {
			return Result{}, errors.New("fixture offline")
		}
		return resolver.Resolve(ctx, raw)
	}, nil)
	batch.Wait()
	retry, err := batch.Retry()
	if err != nil {
		t.Fatal(err)
	}
	calls := 0
	retry.Start(context.Background(), func(ctx context.Context, raw string) (Result, error) {
		calls++
		if raw != links[1] {
			t.Fatal("already ready sibling reinspected")
		}
		return resolver.Resolve(ctx, raw)
	}, nil)
	retry.Wait()
	snap := retry.Snapshot()
	if calls != 1 || len(snap.Items) != 2 || snap.Items[0].ID != "item-1" || snap.Items[1].ID != "item-2" || snap.Items[0].Status != "ready" || snap.Items[1].Status != "ready" {
		t.Fatal(calls, snap)
	}
}

func TestBatchLazyArtworkPrivateBoundedAndCancelled(t *testing.T) {
	r := batchFixtureResolver(t)
	r.options.DeferThumbnail = true
	run := r.run
	r.run = func(ctx context.Context, raw string, wantCollection bool) ([]byte, error) {
		data, e := run(ctx, raw, wantCollection)
		if e != nil {
			return nil, e
		}
		return []byte(strings.TrimSuffix(string(data), "}") + `,"thumbnail":"https://cdn.example/cover.png?private-art-token=secret"}`), nil
	}
	links := []string{batchLink("a"), batchLink("b"), batchLink("c"), batchLink("d"), batchLink("e")}
	batch, e := NewBatch(links)
	if e != nil {
		t.Fatal(e)
	}
	batch.Start(context.Background(), r.Resolve, nil)
	batch.Wait()
	snap := batch.Snapshot()
	raw, _ := json.Marshal(snap)
	if strings.Contains(string(raw), "private-art-token") || len(snap.Items) != 5 || !snap.Items[0].Artwork || snap.Items[0].Result.Thumbnail != "" {
		t.Fatal("source leaked or eager thumbnail fetched")
	}
	var pngBytes bytes.Buffer
	_ = png.Encode(&pngBytes, image.NewRGBA(image.Rect(0, 0, 2, 2)))
	var calls, active, peak atomic.Int32
	gate := make(chan struct{})
	ready := make(chan struct{}, 5)
	client := &http.Client{Transport: roundTripFunc(func(req *http.Request) (*http.Response, error) {
		if req.URL.Path != "/cover.png" || req.URL.Query().Get("private-art-token") != "secret" {
			t.Error("unexpected artwork request")
		}
		calls.Add(1)
		now := active.Add(1)
		for old := peak.Load(); now > old && !peak.CompareAndSwap(old, now); old = peak.Load() {
		}
		defer active.Add(-1)
		ready <- struct{}{}
		select {
		case <-gate:
		case <-req.Context().Done():
			return nil, req.Context().Err()
		}
		return &http.Response{StatusCode: 200, Body: io.NopCloser(bytes.NewReader(pngBytes.Bytes())), ContentLength: int64(pngBytes.Len()), Request: req}, nil
	})}
	if v := batch.thumbnailWithClient("unknown-id", client); v != "" || calls.Load() != 0 {
		t.Fatal("arbitrary id requested artwork")
	}
	done := make(chan string, 5)
	for _, item := range snap.Items {
		go func(id string) { done <- batch.thumbnailWithClient(id, client) }(item.ID)
	}
	for i := 0; i < 3; i++ {
		select {
		case <-ready:
		case <-time.After(time.Second):
			t.Fatal("bounded request did not start")
		}
	}
	if calls.Load() != 3 || peak.Load() != 3 {
		t.Fatal(calls.Load(), peak.Load())
	}
	if e = batch.Cancel(); e != nil {
		t.Fatal(e)
	}
	close(gate)
	for i := 0; i < 5; i++ {
		select {
		case <-done:
		case <-time.After(time.Second):
			t.Fatal("cancelled request remained blocked")
		}
	}
	if calls.Load() != 3 || batch.thumbnailWithClient(snap.Items[0].ID, client) != "" {
		t.Fatal("cancelled review fetched another image", calls.Load())
	}
	t.Log("five metadata entries retained only private artwork references; 3 active maximum; cancelled pending and active; unknown identity makes no request")
}

func TestMixedBatchAutomaticRecommendationAllowsAudioOnlySource(t *testing.T) {
	links := []string{"https://files.example/archive.zip", batchLink("video"), batchLink("audio")}
	b, e := NewMixedBatch(links)
	if e != nil {
		t.Fatal(e)
	}
	r := batchFixtureResolver(t)
	b.Start(context.Background(), func(ctx context.Context, raw string) (Result, error) {
		res, err := r.Resolve(ctx, raw)
		if raw == links[2] {
			res.Kind = KindAudio
			filtered := []Format{}
			for _, f := range res.Formats {
				if f.Mode == "audio-only" {
					filtered = append(filtered, f)
				}
			}
			res.Formats = filtered
			res.RecommendedFormatID = "audio"
		}
		return res, err
	}, nil)
	b.Wait()
	req := BatchRequest{Choices: []BatchChoice{{ID: "item-1"}, {ID: "item-2"}, {ID: "item-3"}}, Preset: Preset{Name: "Batch preference", NamingTemplate: "{title}.{ext}"}, Directory: t.TempDir()}
	p, e := b.PreviewRequest(req)
	if e != nil || len(p) != 3 || !p[0].Eligible || !p[1].Eligible || p[1].FormatID != "video" || !p[2].Eligible || p[2].FormatID != "audio" {
		t.Fatal(p, e)
	}
	req.Preset.Mode = "video-audio"
	req.Preset.Preference = "recommended"
	req.Preset.OutputFormat = "original"
	p, e = b.PreviewRequest(req)
	if e != nil || !p[1].Eligible || p[2].Eligible {
		t.Fatal("explicit shared type silently substituted", p, e)
	}
}

func TestBatchRetryItemRetainsStableUnavailableSiblingAndSelectionIDs(t *testing.T) {
	links := []string{batchLink("ready"), batchLink("failure-a"), batchLink("failure-b")}
	batch, err := NewBatch(links)
	if err != nil {
		t.Fatal(err)
	}
	resolver := batchFixtureResolver(t)
	batch.Start(context.Background(), func(ctx context.Context, raw string) (Result, error) {
		if raw != links[0] {
			return Result{}, errors.New("fixture unavailable")
		}
		return resolver.Resolve(ctx, raw)
	}, nil)
	batch.Wait()
	before := batch.Snapshot()
	retry, err := batch.RetryItem(before.Items[1].ID)
	if err != nil {
		t.Fatal(err)
	}
	calls := 0
	retry.Start(context.Background(), func(ctx context.Context, raw string) (Result, error) {
		calls++
		if raw != links[1] {
			t.Errorf("wrong item retried: %s", raw)
		}
		return resolver.Resolve(ctx, raw)
	}, nil)
	retry.Wait()
	after := retry.Snapshot()
	if calls != 1 || len(after.Items) != 3 || after.Token == before.Token {
		t.Fatalf("wrong retry snapshot: %#v calls %d", after, calls)
	}
	for i, row := range after.Items {
		if row.ID != before.Items[i].ID || row.Position != before.Items[i].Position {
			t.Fatal("unstable ID or ordinal", row)
		}
	}
	if after.Items[0].Status != "ready" || after.Items[1].Status != "ready" || after.Items[2].Status != "unavailable" {
		t.Fatal(after)
	}
}
func TestBatchPerItemDestinationOverrideBoundToPlan(t *testing.T) {
	batch, err := NewMixedBatch([]string{"https://example.test/one.zip", "https://example.test/two.zip"})
	if err != nil {
		t.Fatal(err)
	}
	batch.Start(context.Background(), nil, nil)
	batch.Wait()
	items := batch.Snapshot().Items
	base, other := t.TempDir(), t.TempDir()
	req := BatchRequest{Choices: []BatchChoice{{ID: items[0].ID, Directory: other}, {ID: items[1].ID}}, Directory: base}
	rows, err := batch.PreviewRequest(req)
	if err != nil || len(rows) != 2 || rows[0].FinalPath != filepath.Join(other, "one.zip") || rows[1].FinalPath != filepath.Join(base, "two.zip") {
		t.Fatal(rows, err)
	}
	req.PlanToken = rows[0].PlanToken
	stale := req
	stale.Choices = append([]BatchChoice(nil), req.Choices...)
	stale.Choices[0].Directory = base
	calls := 0
	admit := func(a BatchAdmission) (string, error) {
		calls++
		if calls == 1 && a.Directory != other || calls == 2 && a.Directory != base {
			t.Fatal("wrong directory", a)
		}
		return fmt.Sprintf("job-%d", calls), nil
	}
	if _, err := batch.Confirm(stale, admit); err == nil || calls != 0 {
		t.Fatal("stale override unexpectedly admitted", err, calls)
	}
	bad := req
	bad.Choices = append([]BatchChoice(nil), req.Choices...)
	bad.Choices[0].Directory = "relative"
	if _, err := batch.Confirm(bad, admit); err == nil || calls != 0 {
		t.Fatal("relative override unexpectedly admitted", err, calls)
	}
	first, err := batch.Confirm(req, admit)
	if err != nil || calls != 2 {
		t.Fatal(first, err, calls)
	}
	repeat, err := batch.Confirm(req, admit)
	if err != nil || calls != 2 || repeat[0].JobID != first[0].JobID {
		t.Fatal(repeat, err, calls)
	}
}
