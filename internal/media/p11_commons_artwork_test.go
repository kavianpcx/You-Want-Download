package media

import (
	"bytes"
	"context"
	"encoding/json"
	"image"
	"image/jpeg"
	"io"
	"net/http"
	"strings"
	"testing"
)

// Live metadata observed through the official API: viurlwidth=384, exact
// item-linked thumb.wikimedia.org path, two analytics fields and JPEG MIME.
// This test is deliberately offline; the real provider QA is separately labeled.
func TestP11CommonsPublisherArtwork(t *testing.T) {
	const raw = "https://upload.wikimedia.org/wikipedia/commons/c/c4/Big_buck_bunny_ecu.ogv"
	const poster = "https://thumb.wikimedia.org/wikipedia/commons/thumb/c/c4/Big_buck_bunny_ecu.ogv/500px-Big_buck_bunny_ecu.ogv.jpg"
	const tuple = "?utm_source=commons.wikimedia.org&utm_campaign=imageinfo"
	original, e := commonsOriginalURL(raw)
	if e != nil {
		t.Fatal(e)
	}
	for _, tc := range []struct {
		name, url, mime string
		w, h            int
		want            string
	}{
		{"actual", poster + tuple, "image/jpeg", 384, 216, poster},
		{"reordered", poster + "?utm_campaign=imageinfo&utm_source=commons.wikimedia.org", "image/jpeg", 384, 216, poster},
		{"upload origin", strings.Replace(poster, "thumb.wikimedia.org", "upload.wikimedia.org", 1), "image/jpeg", 384, 216, strings.Replace(poster, "thumb.wikimedia.org", "upload.wikimedia.org", 1)},
		{"other media", strings.Replace(poster, "/c/c4/", "/a/a0/", 1), "image/jpeg", 384, 216, ""},
		{"nested", poster + "/another.jpg", "image/jpeg", 384, 216, ""},
		{"outside", strings.Replace(poster, "thumb.wikimedia.org", "thumb.wikimedia.org.evil.example", 1), "image/jpeg", 384, 216, ""},
		{"credentials", strings.Replace(poster, "https://", "https://user@", 1), "image/jpeg", 384, 216, ""},
		{"query", poster + tuple + "&key=secret", "image/jpeg", 384, 216, ""},
		{"duplicate", poster + tuple + "&utm_campaign=imageinfo", "image/jpeg", 384, 216, ""},
		{"invalid mime", poster, "image/svg+xml", 384, 216, ""},
		{"oversized", poster, "image/jpeg", 3000, 216, ""},
		{"missing dimensions", poster, "image/jpeg", 384, 0, ""},
		{"missing url", "", "image/jpeg", 384, 216, ""},
		{"port", strings.Replace(poster, "thumb.wikimedia.org", "thumb.wikimedia.org:443", 1), "image/jpeg", 384, 216, ""},
		{"insecure", strings.Replace(poster, "https:", "http:", 1), "image/jpeg", 384, 216, ""},
		{"fragment", poster + "#frag", "image/jpeg", 384, 216, ""},
		{"suffix mime", poster, "image/png", 384, 216, ""},
	} {
		t.Run(tc.name, func(t *testing.T) {
			if got := commonsThumbnailURL(original, tc.url, tc.mime, tc.w, tc.h); got != tc.want {
				t.Fatalf("got %q want %q", got, tc.want)
			}
		})
	}

	var jpg bytes.Buffer
	if e := jpeg.Encode(&jpg, image.NewRGBA(image.Rect(0, 0, 8, 4)), nil); e != nil {
		t.Fatal(e)
	}
	for _, tc := range []struct {
		name, thumbnail              string
		body                         []byte
		wantGET, wantImage, deferArt bool
	}{
		{"received", poster + tuple, jpg.Bytes(), true, true, false},
		{"bad image", poster + tuple, []byte("not an image"), true, false, false},
		{"unrelated origin", strings.Replace(poster, "thumb.wikimedia.org", "example.org", 1), jpg.Bytes(), false, false, false},
		{"absent", "", nil, false, false, false},
		{"lazy", poster + tuple, jpg.Bytes(), false, false, true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			payload := map[string]any{"query": map[string]any{"pages": []any{map[string]any{
				"ns": 6, "pageid": 10095188, "title": "File:Big buck bunny ecu.ogv", "videoinfo": []any{map[string]any{
					"url": raw, "size": 285750, "thumburl": tc.thumbnail, "thumbmime": "image/jpeg", "thumbwidth": 384, "thumbheight": 216,
					"derivatives": []any{map[string]any{"src": raw, "type": `video/ogg; codecs="theora,vorbis"`, "height": 480, "width": 854}}}}}}}}
			response, _ := json.Marshal(payload)
			query, head, art := 0, 0, 0
			client := &http.Client{Transport: commonsTransport(func(req *http.Request) (*http.Response, error) {
				h := http.Header{}
				var b []byte
				switch {
				case req.Method == "GET" && req.URL.Hostname() == "commons.wikimedia.org":
					query++
					if req.URL.Query().Get("viurlwidth") != "384" || !strings.Contains(req.URL.Query().Get("viprop"), "thumbmime") {
						t.Fatal("missing official API art request")
					}
					h.Set("Content-Type", "application/json")
					b = response
				case req.Method == "HEAD" && req.URL.String() == raw:
					head++
					h.Set("Content-Type", "video/ogg")
					h.Set("Content-Length", "285750")
				case req.Method == "GET" && req.URL.String() == poster:
					if req.Header.Get("User-Agent") != "YouWantDownload/0.6.2 (https://github.com/kavianpcx/You-Want-Download)" {
						t.Fatalf("Official thumbnail request did not identify this app: %q", req.Header.Get("User-Agent"))
					}
					art++
					h.Set("Content-Type", "image/jpeg")
					b = tc.body
				default:
					t.Fatalf("unexpected request %s %s", req.Method, req.URL)
				}
				return &http.Response{StatusCode: 200, Header: h, Body: io.NopCloser(bytes.NewReader(b)), Request: req}, nil
			})}
			res, e := NewResolver(Options{HTTPClient: client, DirectPlanSupported: true, DeferThumbnail: tc.deferArt}).Resolve(context.Background(), "https://commons.wikimedia.org/wiki/File:Big_buck_bunny_ecu.ogv")
			if e != nil || len(res.Formats) != 1 || query != 1 || head != 1 || ((art == 1) != tc.wantGET) || ((strings.HasPrefix(res.Thumbnail, "data:image/jpeg;base64,")) != tc.wantImage) {
				t.Fatalf("res=%+v err=%v counts %d/%d/%d", res, e, query, head, art)
			}
			if tc.deferArt && res.thumbnailSource != poster {
				t.Fatal("lazy artwork lost exact publisher source")
			}
			if p, e := res.Plan("original"); e != nil || p.URL != raw || p.SizeBytes != 285750 {
				t.Fatalf("art altered download plan: %+v %v", p, e)
			}
		})
	}
}
