package media

import (
	"context"
	"io"
	"net/http"
	"strings"
	"testing"
)

type youtubePreviewTransport func(*http.Request) (*http.Response, error)

func (f youtubePreviewTransport) RoundTrip(req *http.Request) (*http.Response, error) {
	return f(req)
}

func TestYouTubeOfficialPreviewDoesNotAdmitDownloads(t *testing.T) {
	for _, tc := range []struct {
		name, input, provider, title string
		requests int
	}{
		{"public video", "https://youtu.be/abcdefghijk?si=discard", "YouTube", "Public preview", 1},
		{"wrong provider", "https://www.youtube.com/watch?v=abcdefghijk", "Other", "", 1},
		{"playlist", "https://www.youtube.com/playlist?list=PL123", "YouTube", "", 0},
	} {
		t.Run(tc.name, func(t *testing.T) {
			count := 0
			client := &http.Client{Transport: youtubePreviewTransport(func(req *http.Request) (*http.Response, error) {
				count++
				if req.Method != http.MethodGet || req.URL.Scheme != "https" || req.URL.Host != "www.youtube.com" ||
					req.URL.Path != "/oembed" || req.URL.Query().Get("url") != "https://www.youtube.com/watch?v=abcdefghijk" ||
					req.Header.Get("Cookie") != "" || req.Header.Get("Authorization") != "" {
					t.Fatalf("unexpected preview request: %s %s", req.Method, req.URL)
				}
				body := `{"provider_name":"` + tc.provider + `","title":"Public preview","author_name":"Publisher","thumbnail_url":"https://unrelated.example/image","html":"<iframe>ignored</iframe>"}`
				return &http.Response{StatusCode: 200, Header: http.Header{"Content-Type": {"application/json"}}, Body: io.NopCloser(strings.NewReader(body)), Request: req}, nil
			})}
			res, err := NewResolver(Options{HTTPClient: client}).Resolve(context.Background(), tc.input)
			if err != nil || res.Title != tc.title || count != tc.requests {
				t.Fatalf("unexpected preview result: title %q, requests %d, error %v", res.Title, count, err)
			}
			if res.Diagnostic != "missing" || len(res.Formats) != 0 || len(res.Items) != 0 || len(res.plans) != 0 || res.Thumbnail != "" {
				t.Fatalf("preview offered unexpected access: %+v", res)
			}
		})
	}
}

func TestYouTubePreviewRetainsRestrictedInspection(t *testing.T) {
	const link = "https://youtu.be/abcdefghijk"
	requests := 0
	client := &http.Client{Transport: youtubePreviewTransport(func(req *http.Request) (*http.Response, error) {
		requests++
		if req.URL.Host != "www.youtube.com" || req.URL.Path != "/oembed" {
			t.Fatalf("unexpected request: %s", req.URL)
		}
		body := `{"provider_name":"YouTube","title":"Public title","author_name":"NASA"}`
		return &http.Response{StatusCode: 200, Header: http.Header{"Content-Type": {"application/json"}}, Body: io.NopCloser(strings.NewReader(body)), Request: req}, nil
	})}
	r := NewResolver(Options{HTTPClient: client, ExtractorPath: "verified-helper", DirectPlanSupported: true})
	r.run = func(context.Context, string, bool) ([]byte, error) { return nil, errAccess }
	got, err := r.Resolve(context.Background(), link)
	want := inspectionError(Classify(link), errAccess)
	if err != nil || requests != 1 || got.Title != "Public title" || got.Creator != "NASA" ||
		got.Diagnostic != want.Diagnostic || got.Kind != want.Kind || got.Status != want.Status || got.Message != want.Message ||
		len(got.Formats) != 0 || len(got.plans) != 0 {
		t.Fatalf("public fallback altered the inspection outcome: %+v, %v", got, err)
	}
}
