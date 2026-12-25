package media

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"image"
	"image/png"
	"io"
	"net"
	"net/http"
	"net/netip"
	"net/url"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

func TestClassifyNoNetwork(t *testing.T) {
	cases := []struct{ url, kind, source string }{
		{"https://example.com/archive.zip?x=3", KindDirect, "web"},
		{"https://example.com/f.m4a", KindDirect, "web"},
		{"https://example.com/f.oga", KindDirect, "web"},
		{"https://commons.wikimedia.org/wiki/File:Phrase_de_Neil_Armstrong.oga", KindWeb, "wikimedia"},
		{"https://archive.org/download/own/own.mp4", KindDirect, "internet-archive"},
		{"https://commons.wikimedia.org/wiki/File:Big_buck_bunny_ecu.ogv", KindWeb, "wikimedia"},
		{"https://archive.org/details/something.mp4", KindCollection, "internet-archive"},
		{"https://www.youtube.com/watch?v=abc", KindVideo, "youtube"},
		{"https://music.youtube.com/watch?v=abc", KindVideo, "youtube-music"},
		{"https://www.youtube.com/playlist?list=abc", KindPlaylist, "youtube"},
		{"https://www.youtube.com.evil.example/watch?v=abc", KindWeb, "web"},
		{"https://open.spotify.com/album/xyz", KindAlbum, "spotify"},
		{"https://soundcloud.com/creator/sets/hello", KindPlaylist, "soundcloud"},
		{"https://author.bandcamp.com/track/hello", KindAudio, "bandcamp"},
		{"https://vimeo.com/123", KindVideo, "vimeo"},
		{"https://dai.ly/123", KindVideo, "dailymotion"},
		{"https://www.twitch.tv/videos/12", KindVideo, "twitch"},
		{"https://www.twitch.tv/public", KindLive, "twitch"},
		{"https://archive.org/details/item", KindCollection, "internet-archive"},
		{"https://example.com/file.m3u8", KindLive, "web"},
		{"file:///etc/passwd", KindInvalid, "web"},
		{"https://user:pass@youtube.com/watch?v=a", KindInvalid, "web"},
	}
	for _, c := range cases {
		r := Classify(c.url)
		if r.Kind != c.kind || r.Source != c.source {
			t.Errorf("%q got %s/%s wanted %s/%s", c.url, r.Kind, r.Source, c.kind, c.source)
		}
	}
	if !Classify("https://youtube.com/watch?v=x&list=y").CanResolveCollection {
		t.Fatal("playlist choice lost")
	}
}

type roundTripFunc func(*http.Request) (*http.Response, error)

func (f roundTripFunc) RoundTrip(r *http.Request) (*http.Response, error) { return f(r) }
func response(r *http.Request, code int, t, length string) *http.Response {
	return &http.Response{StatusCode: code, Header: http.Header{"Content-Type": []string{t}, "Content-Length": []string{length}}, Body: io.NopCloser(strings.NewReader("")), Request: r}
}
func TestDirectAndSpotifyBypassResolver(t *testing.T) {
	r := NewResolver(Options{ExtractorPath: "fixture", HTTPClient: &http.Client{Transport: roundTripFunc(func(*http.Request) (*http.Response, error) { t.Fatal("unexpected network"); return nil, nil })}})
	r.run = func(context.Context, string, bool) ([]byte, error) { t.Fatal("unexpected extractor"); return nil, nil }
	for _, s := range []string{"https://host.example/music.mp3", "https://host.example/file.zip", "https://open.spotify.com/track/x"} {
		res, e := r.Resolve(context.Background(), s)
		if e != nil || len(res.Formats) != 0 {
			t.Fatal(res, e)
		}
		if res.Source == "spotify" && res.Status != StatusMetadata {
			t.Fatal(res)
		}
	}
}
func TestContentMetadataWithoutExtension(t *testing.T) {
	for _, c := range []struct {
		mime, kind string
		code       int
	}{{"application/zip", KindDirect, 200}, {"video/mp4", KindDirect, 200}, {"text/html", KindWeb, 200}, {"application/vnd.apple.mpegurl", KindLive, 200}, {"text/html", KindRestricted, 401}} {
		r := NewResolver(Options{HTTPClient: &http.Client{Transport: roundTripFunc(func(req *http.Request) (*http.Response, error) {
			if req.Method != "HEAD" {
				t.Fatal(req.Method)
			}
			return response(req, c.code, c.mime, "123"), nil
		})}})
		info, e := r.Resolve(context.Background(), "https://media.example/download?id=123")
		if e != nil || info.Kind != c.kind {
			t.Errorf("kind=%s wanted=%s err=%v", info.Kind, c.kind, e)
		}
	}
}
func TestPublicDestinations(t *testing.T) {
	for _, raw := range []string{"https://127.0.0.1/x", "https://10.1.1.1/x", "https://[::1]/x", "https://[::ffff:192.168.1.2]/x", "https://169.254.169.254/x", "https://100.64.0.1/x", "https://172.16.0.1/x", "https://host.local/x", "https://localhost/x", "https://example.com:8443/x", "http://example.com/x", "https://admin:x@example.com/x", "file:///etc/passwd"} {
		if ValidatePublicMediaURL(raw) == nil {
			t.Errorf("allowed %q", raw)
		}
		req, _ := http.NewRequest("GET", raw, nil)
		if req != nil {
			client := NewPublicMediaClient()
			_, e := client.Transport.RoundTrip(req)
			if e == nil {
				t.Errorf("client allowed %q", raw)
			}
		}
	}
	for _, raw := range []string{"https://1.1.1.1/x", "https://example.com:443/x", "https://media.example/a"} {
		if e := ValidatePublicMediaURL(raw); e != nil {
			t.Errorf("unexpected rejection %s: %v", raw, e)
		}
	}
	for _, ip := range []string{"::", "fc00::1", "fe80::1", "198.18.0.1", "64:ff9b::a9fe:a9fe", "2002:a9fe:a9fe::", "192.0.2.1"} {
		if publicIP(netip.MustParseAddr(ip)) {
			t.Errorf("publicIP accepted %s", ip)
		}
	}
	client := NewPublicMediaClient()
	start, _ := http.NewRequest("GET", "https://media.example/a", nil)
	for _, target := range []string{"http://media.example/a", "https://127.0.0.1/a"} {
		next, _ := http.NewRequest("GET", target, nil)
		if client.CheckRedirect(next, []*http.Request{start}) == nil {
			t.Errorf("redirect allowed %s", target)
		}
	}
	next, _ := http.NewRequest("GET", "https://cdn.example/a", nil)
	next.Header.Set("Referer", "https://media.example/signed?never-leak")
	next.Header.Set("Authorization", "x")
	if e := client.CheckRedirect(next, []*http.Request{start}); e != nil || next.Header.Get("Referer") != "" || next.Header.Get("Authorization") != "" {
		t.Fatal(e, next.Header)
	}
}
func TestProgressivePlanAndRestrictions(t *testing.T) {
	const metadata = `{"title":"A safe test: /clip","channel":"Fixture creator","duration":43,"formats":[{"format_id":"combined","ext":"mp4","url":"https://cdn.example/combined?secret=123","protocol":"https","vcodec":"h264","acodec":"aac","height":720,"width":1280,"filesize":123,"http_headers":{"User-Agent":"fixture","Accept":"*/*"}},{"format_id":"audio","ext":"m4a","url":"https://cdn.example/audio","protocol":"https","vcodec":"none","acodec":"aac","abr":128},{"format_id":"manifest","ext":"mp4","url":"https://cdn.example/hls","protocol":"m3u8_native","vcodec":"h264","acodec":"aac"},{"format_id":"protected","ext":"mp4","url":"https://cdn.example/drm","protocol":"https","vcodec":"h264","acodec":"aac","has_drm":true},{"format_id":"credential","ext":"mp4","url":"https://cdn.example/auth","protocol":"https","vcodec":"h264","acodec":"aac","http_headers":{"Authorization":"secret"}},{"format_id":"local","ext":"mp4","url":"https://127.0.0.1/private","protocol":"https","vcodec":"h264","acodec":"aac"},{"format_id":"badmime","ext":"mp4","url":"https://cdn.example/not-media","protocol":"https","vcodec":"h264","acodec":"aac"}]}`
	var calls atomic.Int32
	client := &http.Client{Transport: roundTripFunc(func(req *http.Request) (*http.Response, error) {
		calls.Add(1)
		if req.Method != "HEAD" {
			t.Errorf("unexpected method %s", req.Method)
		}
		switch req.URL.Path {
		case "/combined":
			return response(req, 200, "video/mp4", "123"), nil
		case "/audio":
			return response(req, 200, "audio/mp4", "45"), nil
		case "/not-media":
			return response(req, 200, "text/html", "50"), nil
		default:
			t.Errorf("unsafe probe requested: %s", req.URL.Path)
			return nil, errors.New("unexpected")
		}
	})}
	for _, enabled := range []bool{false, true} {
		r := NewResolver(Options{ExtractorPath: "fixture", HTTPClient: client, DirectPlanSupported: enabled})
		r.run = func(context.Context, string, bool) ([]byte, error) { return []byte(metadata), nil }
		res, e := r.Resolve(context.Background(), "https://youtube.com/watch?v=abc")
		if e != nil || res.Kind != KindVideo || len(res.Formats) != 7 || res.Status != StatusPartial {
			t.Fatalf("unexpected metadata: %#v %v", res, e)
		}
		p, e := res.Plan("combined")
		if enabled {
			if e != nil || p.URL != "https://cdn.example/combined?secret=123" || p.SizeBytes != 123 || strings.ContainsAny(p.FileName, `:/`) {
				t.Fatal(p, e)
			}
		} else if e == nil {
			t.Fatal("unguarded plan")
		}
		if enabled && (!res.Formats[0].Downloadable || !res.Formats[1].Downloadable) {
			t.Fatalf("missing valid formats %#v", res.Formats)
		}
		for _, id := range []string{"manifest", "protected", "credential", "local", "badmime", "invented"} {
			if _, e = res.Plan(id); e == nil {
				t.Errorf("allowed %s", id)
			}
		}
		j, _ := json.Marshal(res)
		if strings.Contains(string(j), "secret=123") || strings.Contains(string(j), "https://cdn.example") || strings.Contains(string(j), "127.0.0.1") {
			t.Fatal("direct URLs escaped to renderer", string(j))
		}
		var roundtrip Result
		_ = json.Unmarshal(j, &roundtrip)
		if _, e = roundtrip.Plan("combined"); e == nil {
			t.Fatal("deserialized result yielded plan")
		}
		res.expiresAt = time.Now().Add(-1 * time.Second)
		if _, e = res.Plan("combined"); e == nil {
			t.Fatal("expired plan accepted")
		}
	}
	if calls.Load() != 3 {
		t.Fatalf("unguarded or unsafe network probes: %d", calls.Load())
	}
}
func TestCollectionMetadataAndCancellation(t *testing.T) {
	r := NewResolver(Options{ExtractorPath: "fixture"})
	r.run = func(ctx context.Context, raw string, collection bool) ([]byte, error) {
		if !collection {
			t.Fatal("collection not explicit")
		}
		return []byte(`{"_type":"playlist","title":"Public collection","playlist_count":1002,"entries":[{"id":"123456789ab","title":"One","url":"123456789ab"},{"id":"b","title":"Two","url":"https://127.0.0.1/"},{"id":"c","title":"Three","url":"https://evil.example/"},{"id":"d","title":"Private","url":"https://youtube.com/watch?v=private","availability":"private"}]}`), nil
	}
	res, e := r.ResolveCollection(context.Background(), "https://youtube.com/watch?v=abc&list=xyz")
	if e != nil || !res.CollectionTruncated || len(res.Items) != 1 || res.Items[0].URL != "https://www.youtube.com/watch?v=123456789ab" || len(res.Formats) != 0 {
		t.Fatalf("bad collection %+v %v", res, e)
	}
	r.run = func(ctx context.Context, raw string, collection bool) ([]byte, error) {
		<-ctx.Done()
		return nil, ctx.Err()
	}
	ctx, cancel := context.WithCancel(context.Background())
	go func() { time.Sleep(10 * time.Millisecond); cancel() }()
	_, e = r.Resolve(ctx, "https://youtube.com/watch?v=abc")
	if !errors.Is(e, context.Canceled) {
		t.Fatalf("cancel %v", e)
	}
}
func TestHelperArgumentsAndNoAuthEnvironment(t *testing.T) {
	raw := "https://youtube.com/watch?v=a&play=--exec%3Dfoo"
	args := extractorArgs(raw, "http://localhost:5000", false)
	for _, arg := range []string{"--ignore-config", "--no-plugin-dirs", "--no-cookies", "--no-cookies-from-browser", "--no-js-runtimes", "--no-remote-components", "--simulate", "--skip-download", "--no-playlist", "--proxy"} {
		if !contains(args, arg) {
			t.Errorf("missing %s", arg)
		}
	}
	if args[len(args)-1] != raw || args[len(args)-2] != "--" {
		t.Fatal("URL not passed as single terminal argument")
	}
	t.Setenv("SECRET_API_KEY", "not-for-media-helper")
	t.Setenv("PYTHONPATH", "/danger")
	env := extractorEnvironment("fixture-home")
	if strings.Contains(strings.Join(env, "\n"), "SECRET_API_KEY") || strings.Contains(strings.Join(env, "\n"), "/danger") {
		t.Fatal(env)
	}
	if u, e := url.Parse("https://media.example/a"); e != nil || !publicURL(u) {
		t.Fatal(u, e)
	}
}
func contains(list []string, s string) bool {
	for _, v := range list {
		if v == s {
			return true
		}
	}
	return false
}

func TestDialPinsDNSAndRejectsRebind(t *testing.T) {
	var lookups, dials int
	lookup := func(_ context.Context, network, host string) ([]netip.Addr, error) {
		lookups++
		if network != "ip" || host != "source.example" {
			t.Fatal(network, host)
		}
		switch lookups {
		case 1:
			return []netip.Addr{netip.MustParseAddr("1.1.1.1")}, nil
		case 2:
			return []netip.Addr{netip.MustParseAddr("127.0.0.1")}, nil
		default:
			return []netip.Addr{netip.MustParseAddr("1.1.1.1"), netip.MustParseAddr("10.0.0.1")}, nil
		}
	}
	fakeDial := func(_ context.Context, network, addr string) (net.Conn, error) {
		dials++
		if network != "tcp" || addr != "1.1.1.1:443" {
			t.Fatal("hostname not pinned", network, addr)
		}
		return nil, errors.New("fixture stop")
	}
	for i := 0; i < 3; i++ {
		_, e := publicDialWith(context.Background(), "tcp", "source.example:443", lookup, fakeDial)
		if i > 0 && !errors.Is(e, errPublicOnly) {
			t.Fatal("private or mixed DNS accepted", e)
		}
	}
	if lookups != 3 || dials != 1 {
		t.Fatal("DNS guard bypass", lookups, dials)
	}
}

func TestThumbnailSanitizedAndBounded(t *testing.T) {
	var pngBytes bytes.Buffer
	_ = png.Encode(&pngBytes, image.NewRGBA(image.Rect(0, 0, 2, 2)))
	var count atomic.Int32
	c := &http.Client{Transport: roundTripFunc(func(req *http.Request) (*http.Response, error) {
		count.Add(1)
		body := pngBytes.Bytes()
		if req.URL.Path == "/svg" {
			body = []byte(`<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"></svg>`)
		}
		if req.URL.Path == "/huge" {
			body = make([]byte, (1<<20)+1)
		}
		return &http.Response{StatusCode: 200, Body: io.NopCloser(bytes.NewReader(body)), ContentLength: int64(len(body)), Request: req}, nil
	})}
	if v := imageData(context.Background(), c, "https://cdn.example/actual"); !strings.HasPrefix(v, "data:image/png;base64,") {
		t.Fatalf("actual image rejected: %s", v)
	}
	for _, raw := range []string{"https://cdn.example/svg", "https://cdn.example/huge", "http://127.0.0.1/private", "file:///etc/passwd"} {
		if v := imageData(context.Background(), c, raw); v != "" {
			t.Errorf("unsafe thumbnail %s", raw)
		}
	}
	if count.Load() != 3 {
		t.Fatal("unexpected private/non-web request", count.Load())
	}
	for _, s := range Catalog() {
		if s.Status == StatusVerified {
			t.Fatalf("unverified source %s advertised verified", s.ID)
		}
	}
}

// OGA is the audio-only Ogg container already admitted by the Commons resolver.
// A verified source must permit its normal guarded local conversion, not be
// hidden simply because the extension was missing from the demuxer table.
func TestVerifiedOgaProcessingPlan(t *testing.T) {
	const id = "original"
	format := Format{ID: id, Mode: "audio-only", Extension: "oga", AudioCodec: "vorbis", VideoCodec: "none", SizeBytes: 135547, Downloadable: true}
	plan := Plan{URL: "https://example.com/public-domain-speech.oga", FileName: "speech.oga", SizeBytes: format.SizeBytes, FormatID: id, Source: "wikimedia"}
	res := Result{Title: "Public domain speech", Formats: []Format{format}, plans: map[string]Plan{id: plan}, expiresAt: time.Now().Add(time.Minute)}
	got, second, name, err := res.ProcessingPlan(id, "", "audio-only", "mp3", "")
	if err != nil || second != nil || got.URL != plan.URL || !strings.HasSuffix(name, ".mp3") || demuxers[".oga"] != "ogg" {
		t.Fatalf("verified OGA should admit only the known local Ogg route: %+v %v %q %v", got, second, name, err)
	}
	if _, _, _, err := res.ProcessingPlan(id, "", "video-only", "mp4", ""); err == nil {
		t.Fatal("audio-only OGA was offered as video")
	}
	res.Formats[0].SizeEstimated = true
	if _, _, _, err := res.ProcessingPlan(id, "", "audio-only", "mp3", ""); err == nil {
		t.Fatal("unverified size admitted to local conversion")
	}
}
