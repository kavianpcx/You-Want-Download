package media

import (
	"context"
	"fmt"
	"io"
	"math/big"
	"net/http"
	"strings"
	"testing"
)

func TestCommonsPublisherHoldIdentity(t *testing.T) {
	const original = "https://upload.wikimedia.org/wikipedia/commons/a/a0/Owned_clip.ogv"
	digestOne := strings.Repeat("a", 40)
	digestTwo := strings.Repeat("b", 40)
	base, _ := new(big.Int).SetString(digestOne, 16)
	base36 := fmt.Sprintf("%031s", base.Text(36))
	for _, tc := range []struct {
		name, digest, imgURL string
		size                 int
		eligible             bool
		expected             string
	}{
		{"exact revision", digestOne, original, 1000, true, digestOne},
		{"same size reupload", digestTwo, original, 1000, true, digestTwo},
		{"base36", base36, original, 1000, true, digestOne},
		{"missing", "", original, 1000, false, ""},
		{"zero", strings.Repeat("0", 40), original, 1000, false, ""},
		{"invalid", "invalid", original, 1000, false, ""},
		{"overflow", strings.Repeat("z", 31), original, 1000, false, ""},
		{"different file", digestOne, original + "-other", 1000, false, ""},
		{"same URL different size", digestOne, original, 1001, false, ""},
	} {
		t.Run(tc.name, func(t *testing.T) {
			response := fmt.Sprintf(`{"query":{"pages":[{"ns":6,"pageid":123,"title":"File:Owned clip.ogv","imageinfo":[{"url":%q,"size":%d,"sha1":%q}],"videoinfo":[{"url":%q,"size":1000,"derivatives":[{"src":%q,"type":"video/ogg; codecs=\\"theora,vorbis\\"","height":128,"width":200}]}]}]}}`, tc.imgURL, tc.size, tc.digest, original, original)
			response = strings.ReplaceAll(response, `\\"`, `\"`)
			requests := 0
			client := &http.Client{Transport: commonsTransport(func(req *http.Request) (*http.Response, error) {
				requests++
				h := http.Header{}
				body := ""
				switch req.Method {
				case "GET":
					if req.URL.Hostname() != "commons.wikimedia.org" || req.URL.Query().Get("prop") != "videoinfo|imageinfo" || req.URL.Query().Get("iiprop") != "url|size|sha1" {
						t.Fatal(req.URL)
					}
					h.Set("Content-Type", "application/json")
					body = response
				case "HEAD":
					if req.URL.String() != original {
						t.Fatal(req.URL)
					}
					h.Set("Content-Type", "video/ogg")
					h.Set("Content-Length", "1000")
				default:
					t.Fatal(req.Method)
				}
				return &http.Response{StatusCode: 200, Header: h, Body: io.NopCloser(strings.NewReader(body)), Request: req}, nil
			})}
			res, err := NewResolver(Options{HTTPClient: client, DirectPlanSupported: true}).Resolve(context.Background(), "https://commons.wikimedia.org/wiki/File:Owned_clip.ogv")
			p, planErr := res.Plan("original")
			if err != nil || planErr != nil || requests != 2 || len(res.Formats) != 1 || !res.Formats[0].Downloadable || res.Formats[0].CanHold != tc.eligible || p.PublisherSHA1 != tc.expected {
				t.Fatalf("immediate eligibility or revision identity changed: %+v %+v %v %v", res, p, err, planErr)
			}
		})
	}
}
