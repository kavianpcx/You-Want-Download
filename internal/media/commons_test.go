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
