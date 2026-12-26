package media

import (
	"context"
	"io"
	"net/http"
	"strings"
	"testing"
)

type archiveTestTransport func(*http.Request) (*http.Response, error)

func (f archiveTestTransport) RoundTrip(req *http.Request) (*http.Response, error) { return f(req) }

func TestArchivePublicNASAFileSelection(t *testing.T) {
	const fixture = `{"metadata":{"identifier":"test","title":"Mission","creator":"NASA","licenseurl":"https://creativecommons.org/publicdomain/mark/1.0/","collection":["nasaaudiocollection"]},"files":[{"name":"Reel 1.mp3","format":"VBR MP3","size":"1234"},{"name":"private.mp3","format":"MP3","size":"5","private":"true"},{"name":"../escape.mp3","format":"MP3","size":"8"},{"name":"voice.mp3","format":"MP3","size":"16"}]}`
	probes := 0
	client := &http.Client{Transport: archiveTestTransport(func(req *http.Request) (*http.Response, error) {
		header := http.Header{"Content-Type": {"application/json"}}
		body := fixture
		switch req.URL.String() {
		case "https://archive.org/metadata/test":
			if req.Method != http.MethodGet {
				t.Error("expected metadata GET")
			}
		case "https://archive.org/download/test/Reel%201.mp3":
			probes++
			if req.Method != http.MethodHead {
				t.Error("expected metadata HEAD only")
			}
			header.Set("Content-Type", "audio/mpeg")
			header.Set("Content-Length", "1234")
			body = ""
		default:
			t.Errorf("unexpected network route: %s", req.URL)
		}
		return &http.Response{StatusCode: 200, Header: header, Body: io.NopCloser(strings.NewReader(body)), Request: req}, nil
	})}
	r := NewResolver(Options{HTTPClient: client, DirectPlanSupported: true})
	root, err := r.ResolveCollection(context.Background(), "https://archive.org/details/test")
	if err != nil || len(root.Items) != 2 || len(root.Formats) != 0 || probes != 0 {
		t.Fatalf("unexpected collection: %+v, %v", root, err)
	}
	result, err := r.Resolve(context.Background(), root.Items[0].URL)
	plan, planErr := result.Plan("original")
	if err != nil || planErr != nil || probes != 1 || len(result.Formats) != 1 || plan.SizeBytes != 1234 {
		t.Fatalf("unexpected selection: %+v %+v, %v %v", result, plan, err, planErr)
	}
	result, err = r.Resolve(context.Background(), "https://archive.org/details/test/private.mp3")
	if err != nil || len(result.Formats) != 0 || probes != 1 {
		t.Fatalf("private file reached a download: %+v %v", result, err)
	}
}
