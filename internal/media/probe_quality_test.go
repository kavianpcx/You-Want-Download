package media

import (
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"testing"
)

func TestBoundedProbeRetainsBestAndModes(t *testing.T) {
	var info extractorInfo
	for n := 1; n <= 30; n++ {
		info.Formats = append(info.Formats, extractorFormat{ID: fmt.Sprint(n), URL: fmt.Sprintf("https://cdn.example/%d", n), Protocol: "https", Extension: "mp4", Vcodec: "h264", Acodec: "aac", Height: n * 72})
	}
	info.Formats = append(info.Formats, extractorFormat{ID: "audio", URL: "https://cdn.example/audio", Protocol: "https", Extension: "m4a", Vcodec: "none", Acodec: "aac", AudioBitrate: 128})
	info.Formats = append(info.Formats, extractorFormat{ID: "video", URL: "https://cdn.example/video", Protocol: "https", Extension: "mp4", Vcodec: "h264", Acodec: "none", Height: 2160})
	data, _ := json.Marshal(info)
	client := &http.Client{Transport: roundTripFunc(func(req *http.Request) (*http.Response, error) {
		if req.URL.Path == "/audio" {
			return response(req, 200, "audio/mp4", "123"), nil
		}
		return response(req, 200, "video/mp4", "123"), nil
	})}
	r := NewResolver(Options{ExtractorPath: "fixture", HTTPClient: client, DirectPlanSupported: true})
	r.run = func(context.Context, string, bool) ([]byte, error) { return data, nil }
	res, err := r.Resolve(context.Background(), "https://vimeo.com/123")
	if err != nil || len(res.plans) != 18 {
		t.Fatalf("plan count=%d, error %v", len(res.plans), err)
	}
	for _, id := range []string{"30", "audio", "video"} {
		if _, err = res.Plan(id); err != nil {
			t.Errorf("missing candidate %s: %v", id, err)
		}
	}
	if res.RecommendedFormatID != "30" {
		t.Fatalf("recommended %s", res.RecommendedFormatID)
	}
}

func TestResolverErrorStatesDoNotRetryRestrictions(t *testing.T) {
	for _, c := range []struct {
		err    error
		status string
	}{{errAccess, StatusRestricted}, {errRateLimited, StatusUnavailable}, {errUnsupportedSource, StatusUnsupported}, {context.DeadlineExceeded, StatusUnavailable}} {
		r := NewResolver(Options{ExtractorPath: "fixture"})
		calls := 0
		r.run = func(context.Context, string, bool) ([]byte, error) { calls++; return nil, c.err }
		res, err := r.Resolve(context.Background(), "https://vimeo.com/123")
		if err != nil || calls != 1 || res.Status != c.status || len(res.Formats) != 0 {
			t.Fatalf("%v: calls %d, status %s, error %v", c.err, calls, res.Status, err)
		}
	}
}

func TestExplicitLargeCollectionIsBounded(t *testing.T) {
	var info extractorInfo
	info.Type = "playlist"
	info.PlaylistCount = 1002
	for i := 0; i < 1001; i++ {
		id := fmt.Sprintf("%011d", i)
		info.Entries = append(info.Entries, extractorEntry{ID: id, URL: "https://www.youtube.com/watch?v=" + id, Title: id})
	}
	data, _ := json.Marshal(info)
	r := NewResolver(Options{ExtractorPath: "fixture"})
	r.run = func(_ context.Context, _ string, collection bool) ([]byte, error) {
		if !collection {
			t.Fatal("collection not requested")
		}
		return data, nil
	}
	res, err := r.ResolveCollection(context.Background(), "https://www.youtube.com/playlist?list=fixture")
	if err != nil || len(res.Items) != 1000 || res.EnumeratedCount != 1000 || res.CollectionCount != 1002 || !res.CollectionTruncated {
		t.Fatalf("items=%d enum=%d total=%d truncated=%v err=%v", len(res.Items), res.EnumeratedCount, res.CollectionCount, res.CollectionTruncated, err)
	}
	if res.Items[999].ID != "00000000999" {
		t.Fatal("collection source order lost")
	}
}
