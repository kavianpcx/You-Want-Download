package media

import (
	"context"
	"io"
	"net/http"
	"strconv"
	"strings"
	"testing"
)

type commonsTransport func(*http.Request) (*http.Response, error)

func (f commonsTransport) RoundTrip(req *http.Request) (*http.Response, error) { return f(req) }
func TestCommonsNativePageAdapter(t *testing.T) {
	for _, raw := range []string{"https://commons.wikimedia.org/wiki/File:Owned_clip.ogv", "https://commons.wikimedia.org/w/index.php?title=File%3AOwned_clip.ogv"} {
		queries, heads := 0, 0
		response := `{"query":{"pages":[{"ns":6,"pageid":123,"title":"File:Owned clip.ogv","videoinfo":[{"url":"https://upload.wikimedia.org/wikipedia/commons/a/a0/Owned_clip.ogv","size":1000,"derivatives":[{"src":"https://upload.wikimedia.org/wikipedia/commons/a/a0/Owned_clip.ogv","type":"video/ogg; codecs=\\"theora,vorbis\\"","height":128,"width":200},{"src":"https://evil.example/clip.webm","type":"video/webm; codecs=\\"vp9,opus\\"","transcodekey":"evil"},{"src":"https://upload.wikimedia.org/wikipedia/commons/a/a0/Owned_clip.m3u8","type":"application/vnd.apple.mpegurl","transcodekey":"manifest"},{"src":"https://upload.wikimedia.org/wikipedia/commons/a/a0/unknown.webm","type":"video/webm","transcodekey":"unknown"}]}]}]}}`
		response = strings.ReplaceAll(response, `\\"`, `\"`)
		client := &http.Client{Transport: commonsTransport(func(req *http.Request) (*http.Response, error) {
			h := http.Header{}
			body := ""
			switch req.Method {
			case "GET":
				queries++
				if req.URL.Hostname() != "commons.wikimedia.org" || req.URL.Query().Get("titles") != "File:Owned clip.ogv" {
					t.Fatal(req.URL)
				}
				h.Set("Content-Type", "application/json")
				body = response
			case "HEAD":
				heads++
				if req.URL.Hostname() != "upload.wikimedia.org" || !strings.HasSuffix(req.URL.Path, "Owned_clip.ogv") {
					t.Fatal(req.URL)
				}
				h.Set("Content-Type", "video/ogg")
				h.Set("Content-Length", strconv.Itoa(1000))
			default:
				t.Fatal(req.Method)
			}
			return &http.Response{StatusCode: 200, Header: h, Body: io.NopCloser(strings.NewReader(body)), Request: req}, nil
		})}
		r := NewResolver(Options{HTTPClient: client, DirectPlanSupported: true})
		res, e := r.Resolve(context.Background(), raw)
		if e != nil || res.Source != "wikimedia" || len(res.Formats) != 1 || queries != 1 || heads != 1 || !res.Formats[0].Downloadable {
			t.Fatalf("resolution %+v error=%v counts=%d/%d response=%s", res, e, queries, heads, response)
		}
		plan, e := res.Plan("original")
		if e != nil || plan.SizeBytes != 1000 || res.Formats[0].VideoCodec != "theora" || res.Formats[0].AudioCodec != "vorbis" {
			t.Fatalf("plan %+v err=%v", plan, e)
		}
	}
}

func TestCommonsExactPublisherAnalyticsCanonicalization(t *testing.T) {
	const raw = "https://upload.wikimedia.org/wikipedia/commons/c/c4/Big_buck_bunny_ecu.ogv"
	const q = "utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=original"
	for _, tc := range []struct {
		url   string
		valid bool
	}{
		{raw, true}, {raw + "?" + q, true}, {raw + "?utm_content=original&utm_source=commons.wikimedia.org&utm_campaign=imageinfo", true},
		{raw + "?" + q + "&token=secret", false}, {raw + "?" + q + "&utm_content=original", false},
		{raw + "?" + q + "&", false}, {raw + "?" + q + ";token=x", false}, {raw + "?utm_source=commons.wikimedia.org", false},
		{raw + "?%75tm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=original", false},
		{raw + "?utm_source=commons%2ewikimedia.org&utm_campaign=imageinfo&utm_content=original", false},
		{raw + "?utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=derivative", false},
		{raw + "?" + q + "#fragment", false}, {raw + "?", false},
		{strings.Replace(raw, "upload.wikimedia.org", "upload.wikimedia.org.evil.example", 1) + "?" + q, false},
		{strings.Replace(raw, "https:", "http:", 1) + "?" + q, false},
		{strings.Replace(raw, "upload.wikimedia.org", "user@upload.wikimedia.org", 1) + "?" + q, false},
	} {
		u, e := commonsOriginalURL(tc.url)
		if tc.valid {
			if e != nil || u.String() != raw {
				t.Fatalf("expected exact original %q: %v %v", tc.url, u, e)
			}
		} else if e == nil {
			t.Fatalf("unexpected query/host canonicalization %q -> %s", tc.url, u)
		}
	}
}

// Actual Commons API schema and source identity observed in 50995567609.
// This test verifies URL normalization and representation admission using
// controlled metadata responses, not live service downloads.
func TestCommonsObservedPublisherRepresentationSchema(t *testing.T) {
	const raw = "https://upload.wikimedia.org/wikipedia/commons/c/c4/Big_buck_bunny_ecu.ogv"
	const q = "utm_source=commons.wikimedia.org&utm_campaign=imageinfo&utm_content=original"
	const trans = "https://upload.wikimedia.org/wikipedia/commons/transcoded/c/c4/Big_buck_bunny_ecu.ogv/Big_buck_bunny_ecu.ogv."
	response := `{"query":{"pages":[{"ns":6,"pageid":10095188,"title":"File:Big buck bunny ecu.ogv","videoinfo":[{"url":"` + raw + "?" + q + `","size":285750,"mime":"application/ogg","width":854,"height":480,"duration":3.3333333333333335,"derivatives":[{"src":"` + trans + `240p.vp9.webm","type":"video/webm; codecs=\"vp9, opus\"","transcodekey":"240p.vp9.webm","width":426,"height":240,"bandwidth":264208},{"src":"` + trans + `360p.mpeg4.mov","type":"video/quicktime; codecs=\"mp4v\"","transcodekey":"360p.mpeg4.mov","width":640,"height":360,"bandwidth":904832},{"src":"` + trans + `480p.vp9.webm","type":"video/webm; codecs=\"vp9, opus\"","transcodekey":"480p.vp9.webm","width":854,"height":480,"bandwidth":562200},{"src":"` + trans + `240p.vp9.webm?token=untrusted","type":"video/webm; codecs=\"vp9, opus\"","transcodekey":"untrusted"}]}]}]}}`
	originalProbed := false
	transport := commonsTransport(func(req *http.Request) (*http.Response, error) {
		h := http.Header{}
		body := ""
		status := 200
		switch {
		case req.Method == "GET" && req.URL.Hostname() == "commons.wikimedia.org":
			h.Set("Content-Type", "application/json")
			body = response
		case req.Method == "GET" && req.URL.String() == raw:
			// A refused original metadata probe must not invent original codec
			// proof; derivative formats remain independently verifiable.
			originalProbed = true
			status = 403
		case req.Method == "HEAD" && (req.URL.String() == trans+"240p.vp9.webm" || req.URL.String() == trans+"480p.vp9.webm"):
			h.Set("Content-Type", "video/webm")
			h.Set("Content-Length", "1000")
		default:
			t.Errorf("unexpected request %s %s", req.Method, req.URL)
		}
		return &http.Response{StatusCode: status, Header: h, Body: io.NopCloser(strings.NewReader(body)), Request: req}, nil
	})
	res, e := NewResolver(Options{HTTPClient: &http.Client{Transport: transport}, DirectPlanSupported: true}).Resolve(context.Background(), "https://commons.wikimedia.org/wiki/File:Big_buck_bunny_ecu.ogv")
	if e != nil || !originalProbed || len(res.Formats) != 2 {
		t.Fatalf("observed schema not admitted: %+v %v", res, e)
	}
	for _, id := range []string{"240p.vp9.webm", "480p.vp9.webm"} {
		p, e := res.Plan(id)
		if e != nil || p.URL != trans+id || p.SizeBytes != 1000 {
			t.Fatalf("derivative %s not verified: %+v %v", id, p, e)
		}
	}
	if _, e := res.Plan("original"); e == nil {
		t.Fatal("unverified original admitted")
	}
	if _, e := res.Plan("untrusted"); e == nil {
		t.Fatal("arbitrary derivative query admitted")
	}
}

func TestPublisherOriginalRecommendationIsNotTranscode(t *testing.T) {
	res := Result{Formats: []Format{
		{ID: "original", Mode: "video-audio", Extension: "ogv", Height: 480, Width: 854, Downloadable: true},
		{ID: "1080p.vp9.webm", Mode: "video-audio", Extension: "webm", Height: 1080, Width: 1920, Downloadable: true},
		{ID: "audio", Mode: "audio-only", Extension: "m4a", Downloadable: true},
	}}
	computeRecommendations(&res)
	got := map[string]string{}
	for _, r := range res.Recommendations {
		got[r.Mode+"/"+r.Kind] = r.FormatID
	}
	if got["video-audio/original"] != "original" || got["video-audio/best-quality"] != "1080p.vp9.webm" || got["audio-only/original"] != "audio" {
		t.Fatalf("incorrect source recommendation: %+v", got)
	}
}
