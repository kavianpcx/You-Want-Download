package downloader

import (
	"fmt"
	"io"
	"net/http"
	"path/filepath"
	"strings"
	"testing"
)

type boundedMediaTestTransport func(*http.Request) (*http.Response, error)

func (f boundedMediaTestTransport) RoundTrip(r *http.Request) (*http.Response, error) { return f(r) }

type observedMediaBody struct {
	io.Reader
	closed bool
}

func (b *observedMediaBody) Close() error { b.closed = true; return nil }
func TestExpectedMediaBytesRejectUnknownOrOversizedBeforeRead(t *testing.T) {
	cases := []struct {
		status     int
		length     int64
		rangeValue string
		encoding   string
		allowed    bool
	}{
		{200, 100, "", "", true}, {200, 101, "", "", false}, {200, -1, "", "", false}, {200, 100, "bytes 0-99/100", "", false},
		{206, 10, "bytes 0-9/100", "", true}, {206, 10, "bytes 0-9/101", "", false}, {206, 11, "bytes 0-9/100", "", false},
		{206, -1, "bytes 0-9/100", "", false}, {200, 100, "", "gzip", false}, {429, 0, "", "", true},
	}
	for i, tc := range cases {
		t.Run(fmt.Sprint(i), func(t *testing.T) {
			body := &observedMediaBody{Reader: strings.NewReader("fixture")}
			tr := &mediaBoundedTransport{expected: 100, base: boundedMediaTestTransport(func(*http.Request) (*http.Response, error) {
				h := http.Header{}
				if tc.rangeValue != "" {
					h.Set("Content-Range", tc.rangeValue)
				}
				if tc.encoding != "" {
					h.Set("Content-Encoding", tc.encoding)
				}
				return &http.Response{StatusCode: tc.status, ContentLength: tc.length, Header: h, Body: body}, nil
			})}
			req, _ := http.NewRequest(http.MethodGet, "https://example.com/media", nil)
			res, err := tr.RoundTrip(req)
			if tc.allowed {
				if err != nil || res == nil || body.closed {
					t.Fatal("valid response rejected", err)
				}
			} else if err == nil || res != nil || !body.closed {
				t.Fatal("unadmitted payload exposed", err)
			}
		})
	}
}
func TestExpectedMediaBytesPersistOnlyOnGuardedJobs(t *testing.T) {
	clearMediaProxyEnv(t)
	dir := t.TempDir()
	state := filepath.Join(dir, "state.json")
	e := New(state, dir)
	for _, arg := range []AddRequest{
		{URL: "https://example.com/item", ExpectedMediaBytes: 100},
		{URL: "https://example.com/item", PublicMedia: true, ExpectedMediaBytes: -1},
		{URL: "https://example.com/item", PublicMedia: true, ExpectedMediaBytes: maxExpectedMediaBytes + 1},
	} {
		if _, err := e.Add(arg); err == nil {
			t.Fatal("invalid expected size accepted")
		}
	}
	id, err := e.Add(AddRequest{URL: "https://example.com/media", PublicMedia: true, ExpectedMediaBytes: 100})
	if err != nil {
		t.Fatal(err)
	}
	if err = e.Pause(id); err != nil {
		t.Fatal(err)
	}
	next := New(state, dir)
	if err = next.Init(); err != nil {
		t.Fatal(err)
	}
	defer next.Close()
	got, err := next.Get(id)
	if err != nil || got.ExpectedMediaBytes != 100 || got.Total == nil || *got.Total != 100 || !got.PublicMedia {
		t.Fatalf("expected size did not persist: %+v %v", got, err)
	}
}
