//go:build ywd_playlist_qa

package media

// This provider exists only in a purpose-built, non-distributable Windows QA
// binary. It intercepts no production source URLs, makes no external request,
// serves only the byte-exact inert generated fixture files, and uses the real
// resolver Result, opaque representation plans and download engine. Merely
// setting an environment variable in an ordinary package cannot activate it.

import (
	"bytes"
	"context"
	_ "embed"
	"fmt"
	"net/http"
	"net/http/httptest"
	"net/url"
	"os"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
	"sync"
	"time"
)

//go:embed playlist_fixture/sample.mp4
var playlistFixtureMP4 []byte

//go:embed playlist_fixture/sample.webm
var playlistFixtureWebM []byte

const fixtureHost = "ywd-playlist-fixture.invalid"

var fixtureTrackID = regexp.MustCompile(`^YWDQA(\d{6})$`)
var fixtureListID = regexp.MustCompile(`^YWDQAPL(000010|000100|001000)$`)
var fixtureFile = regexp.MustCompile(`^/track/(\d{6})\.(mp4|webm)$`)

var fixtureState struct {
	sync.Mutex
	attempts map[string]int
}

func playlistFixtureEnabled() bool {
	return os.Getenv("GITHUB_ACTIONS") == "true" && os.Getenv("RUNNER_ENVIRONMENT") == "github-hosted" && os.Getenv("YWD_PLAYLIST_QA") == "deterministic-v1"
}

func playlistFixtureEvent(kind, value string, n int) {
	p := os.Getenv("YWD_PLAYLIST_QA_LOG")
	if !filepath.IsAbs(p) {
		return
	}
	fixtureState.Lock()
	defer fixtureState.Unlock()
	f, err := os.OpenFile(p, os.O_APPEND|os.O_CREATE|os.O_WRONLY, 0600)
	if err != nil {
		return
	}
	defer f.Close()
	fmt.Fprintf(f, "%s\t%s\t%d\n", kind, value, n)
}

func fixtureTrackURL(i int) string {
	return fmt.Sprintf("https://www.youtube.com/watch?v=YWDQA%06d", i)
}

func playlistFixtureResolve(ctx context.Context, result Result, wantCollection bool) (Result, bool) {
	if !playlistFixtureEnabled() || ctx.Err() != nil {
		return Result{}, false
	}
	u, err := url.Parse(result.URL)
	if err != nil || u.Scheme != "https" || u.Host != "www.youtube.com" || (u.Path != "/watch" && u.Path != "/playlist") || u.Fragment != "" {
		return Result{}, false
	}
	list := fixtureListID.FindStringSubmatch(u.Query().Get("list"))
	track := fixtureTrackID.FindStringSubmatch(u.Query().Get("v"))
	if (u.Path == "/playlist" || wantCollection) && list != nil {
		count, _ := strconv.Atoi(list[1])
		result.Kind = KindPlaylist
		result.Status = StatusVerified
		result.MediaID = "qa-" + list[1]
		result.Title = fmt.Sprintf("QA playlist %d", count)
		result.Source = "youtube"
		result.Creator = "Controlled fixture"
		result.Message = "Controlled playlist QA fixture; no real YouTube request."
		result.CanResolveCollection = false
		result.CollectionCount = count
		result.EnumeratedCount = count
		result.Items = make([]Item, 0, count)
		fixtureState.Lock()
		fixtureState.attempts = map[string]int{}
		fixtureState.Unlock()
		for i := 1; i <= count; i++ {
			ordinal := i
			// Large collections contain one repeated URL and one unavailable entry,
			// so deduplication and paging must retain the original ordinals.
			if count >= 100 && i == count-1 {
				ordinal = 1
			}
			item := Item{ID: fmt.Sprintf("qa-entry-%06d", i), URL: fixtureTrackURL(ordinal), Title: fmt.Sprintf("QA track %04d", i), DurationSeconds: 2, Creator: "Controlled fixture"}
			if count >= 100 && i == 4 {
				item.Availability = "unavailable"
				result.UnavailableCount++
			}
			result.Items = append(result.Items, item)
		}
		playlistFixtureEvent("enumeration", result.URL, len(result.Items))
		return result, true
	}
	if track == nil || u.Path != "/watch" {
		return Result{}, false
	}
	i, _ := strconv.Atoi(track[1])
	if i < 1 || i > 1000 {
		return Result{}, false
	}
	result.Kind = KindVideo
	result.Source = "youtube"
	result.Status = StatusVerified
	result.Title = fmt.Sprintf("QA track %04d", i)
	result.Creator = "Controlled fixture"
	result.DurationSeconds = 2
	result.Message = "Controlled media QA fixture; no real YouTube request."
	result.MediaID = track[0]
	result.CanResolveCollection = list != nil
	result.Items = []Item{}
	fixtureState.Lock()
	if fixtureState.attempts == nil {
		fixtureState.attempts = map[string]int{}
	}
	fixtureState.attempts[result.MediaID]++
	attempt := fixtureState.attempts[result.MediaID]
	fixtureState.Unlock()
	playlistFixtureEvent("metadata", result.URL, attempt)
	if i == 3 && attempt == 1 {
		result.Status = StatusUnavailable
		result.Message = "Controlled metadata temporarily unavailable. Retry."
		return result, true
	}
	// The P13 native race test may hold this exact retry until the operator
	// has physically filtered to another row. This is compiled solely into
	// the hosted tagged fixture; normal resolution never waits on files.
	if gate := os.Getenv("YWD_PLAYLIST_QA_RETRY_GATE"); i == 3 && attempt == 2 && filepath.IsAbs(gate) {
		playlistFixtureEvent("retry-begin", result.URL, attempt)
		deadline := time.NewTimer(45 * time.Second)
		ticker := time.NewTicker(50 * time.Millisecond)
		defer deadline.Stop()
		defer ticker.Stop()
		for {
			if _, err := os.Stat(gate); err == nil {
				playlistFixtureEvent("retry-end", result.URL, attempt)
				break
			}
			select {
			case <-ctx.Done():
				result.Status = StatusUnavailable
				result.Message = "Controlled retry was canceled."
				return result, true
			case <-deadline.C:
				result.Status = StatusUnavailable
				result.Message = "Controlled retry gate timed out."
				return result, true
			case <-ticker.C:
			}
		}
	}
	result.plans = map[string]Plan{}
	result.expiresAt = time.Now().Add(2 * time.Minute)
	for _, spec := range []struct {
		id, ext, video, audio string
		payload               []byte
		recommended           bool
	}{
		{"qa-mp4", "mp4", "h264", "aac", playlistFixtureMP4, true},
		{"qa-webm", "webm", "vp9", "opus", playlistFixtureWebM, false},
	} {
		result.Formats = append(result.Formats, Format{ID: spec.id, Extension: spec.ext, Mode: "video-audio", Width: 160, Height: 90, FPS: 15, VideoCodec: spec.video, AudioCodec: spec.audio, SizeBytes: int64(len(spec.payload)), Downloadable: true, Recommended: spec.recommended, Label: strings.ToUpper(spec.ext) + " 90p", QualityLabel: "90p"})
		result.plans[spec.id] = Plan{URL: fmt.Sprintf("https://%s/track/%06d.%s", fixtureHost, i, spec.ext), FileName: result.Title + "." + spec.ext, SizeBytes: int64(len(spec.payload)), SourceURL: result.URL, Source: result.Source, MediaID: result.MediaID, FormatID: spec.id}
	}
	result.RecommendedFormatID = "qa-mp4"
	return result, true
}

type fixtureRoundTripper struct{ base http.RoundTripper }

func playlistFixtureTransport(base http.RoundTripper) http.RoundTripper {
	if !playlistFixtureEnabled() {
		return base
	}
	return fixtureRoundTripper{base}
}
func (f fixtureRoundTripper) CloseIdleConnections() {
	if c, ok := f.base.(interface{ CloseIdleConnections() }); ok {
		c.CloseIdleConnections()
	}
}
func (f fixtureRoundTripper) RoundTrip(req *http.Request) (*http.Response, error) {
	if req.URL.Host != fixtureHost {
		return f.base.RoundTrip(req)
	}
	if err := req.Context().Err(); err != nil {
		return nil, err
	}
	if err := ValidatePublicMediaURL(req.URL.String()); err != nil {
		return nil, err
	}
	if req.Method != "HEAD" && req.Method != "GET" || req.Host != "" && req.Host != req.URL.Host || req.URL.RawQuery != "" || req.URL.Fragment != "" {
		return nil, errPublicOnly
	}
	for _, h := range []string{"Authorization", "Cookie", "Proxy-Authorization"} {
		if req.Header.Get(h) != "" {
			return nil, errPublicOnly
		}
	}
	m := fixtureFile.FindStringSubmatch(req.URL.Path)
	if m == nil {
		return nil, fmt.Errorf("unknown deterministic fixture representation")
	}
	i, _ := strconv.Atoi(m[1])
	if i < 1 || i > 1000 {
		return nil, fmt.Errorf("unknown fixture ordinal")
	}
	data := playlistFixtureMP4
	if m[2] == "webm" {
		data = playlistFixtureWebM
	}
	w := httptest.NewRecorder()
	w.Header().Set("Content-Type", "video/"+m[2])
	w.Header().Set("ETag", fmt.Sprintf("\"qa-v1-%s-%s\"", m[1], m[2]))
	http.ServeContent(w, req, "fixture."+m[2], time.Time{}, bytes.NewReader(data))
	res := w.Result()
	res.Request = req
	event := req.Method
	if req.Method == "GET" && req.Header.Get("Range") == "bytes=0-0" && w.Body.Len() == 1 {
		event = "GET-probe"
	}
	playlistFixtureEvent(event, req.URL.String(), w.Body.Len())
	return res, nil
}
