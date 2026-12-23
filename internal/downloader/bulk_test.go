package downloader

import (
	"bufio"
	"context"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"net/netip"
	"net/url"
	"os"
	"path/filepath"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

func TestPastedLinksBoundariesAndDuplicateReview(t *testing.T) {
	input := "File one: https://EXAMPLE.net:443/a.zip#top, 中文。\n" +
		"[installer](https://example.net/v(2).exe) <> \"https://example.net/a.zip\" " +
		"https://example.net/go?url=https://other.net/secret\n" +
		"<https://example.net/with-a-terminal;> https://example.net/a,b;https://example.net/c " +
		"https://user:pass@example.net/leak file:///bad https://"
	rows, err := ReviewPastedLinks(input)
	if err != nil {
		t.Fatal(err)
	}
	want := []PastedLinkRow{
		{URL: "https://EXAMPLE.net:443/a.zip#top", Status: "valid"},
		{URL: "https://example.net/v(2).exe", Status: "valid"},
		{URL: "https://example.net/a.zip", Status: "duplicate"},
		{URL: "https://example.net/go?url=https://other.net/secret", Status: "valid"},
		{URL: "https://example.net/with-a-terminal;", Status: "valid"},
		{URL: "https://example.net/a,b", Status: "valid"},
		{URL: "https://example.net/c", Status: "valid"},
		{URL: "https://example.net/leak", Status: "invalid"},
		{URL: "file:///bad", Status: "invalid"},
		{URL: "https://", Status: "invalid"},
	}
	if len(rows) != len(want) {
		t.Fatalf("rows=%+v", rows)
	}
	for i, row := range rows {
		row.Reason = ""
		if row != want[i] {
			t.Errorf("row %d: %+v want %+v", i, row, want[i])
		}
	}
	if _, err = ReviewPastedLinks(strings.Repeat("http://example.net ", 201)); err == nil {
		t.Fatal("too many URL rows accepted")
	}
	if _, err = ReviewPastedLinks(strings.Repeat(" ", maxPastedBytes+1)); err == nil {
		t.Fatal("oversized paste accepted")
	}
	empty, err := ReviewPastedLinks("just words, no links")
	if err != nil || empty == nil || len(empty) != 0 {
		t.Fatalf("empty review: %v %v", empty, err)
	}
}

func TestPastedLinksKeepExplicitSignedURLs(t *testing.T) {
	want := []string{
		"https://example.net/A%2Fb?sig=Case,a%2Cb;",
		"https://example.net/file?next=https://other.net/x,https://third.net/Path",
		"https://example.net/object!",
	}
	rows, err := ReviewPastedLinks("  " + strings.Join(want, "\r\n") + "  \nfile:///bad")
	if err != nil || len(rows) != len(want)+1 {
		t.Fatalf("rows=%+v err=%v", rows, err)
	}
	for i, row := range rows[:len(want)] {
		if row.URL != want[i] || row.Status != "valid" {
			t.Errorf("row %d: %+v", i, row)
		}
	}
	if rows[len(want)].Status != "invalid" {
		t.Errorf("invalid row not retained: %+v", rows[len(want)])
	}
}

func TestPastedLinksAcceptTwoHundredDirectURLsWithoutFileTypeFilter(t *testing.T) {
	var input strings.Builder
	for i := range maxBatchLinks {
		fmt.Fprintf(&input, "file %d <https://example.net/%03d.unrecognized?from=clipboard>\n", i, i)
	}
	rows, err := ReviewPastedLinks(input.String())
	if err != nil || len(rows) != 200 {
		t.Fatalf("batch: %d rows: %v", len(rows), err)
	}
	for i, row := range rows {
		want := fmt.Sprintf("https://example.net/%03d.unrecognized?from=clipboard", i)
		if row.Status != "valid" || row.URL != want {
			t.Fatalf("row %d: %+v, want %s", i, row, want)
		}
	}
}

func TestAvailabilityUsesOnlyValidatedPublicAddressesAndConservativeStatuses(t *testing.T) {
	good := netip.MustParseAddr("93.184.216.34")
	private := netip.MustParseAddr("10.2.3.4")
	var headCalls atomic.Int32
	resolve := func(_ context.Context, host string) ([]netip.Addr, error) {
		switch host {
		case "good.example.net", "redir.example.net":
			return []netip.Addr{good}, nil
		case "mixed.example.net":
			return []netip.Addr{good, private}, nil
		default:
			t.Errorf("unexpected lookup of %s", host)
			return nil, fmt.Errorf("unexpected lookup")
		}
	}
	head := func(_ context.Context, u *url.URL, pinned netip.Addr, port string) (int, string, error) {
		headCalls.Add(1)
		if pinned != good || port != "443" {
			t.Errorf("unexpected pin/port: %s %s", pinned, port)
		}
		switch u.Path {
		case "/present":
			return 200, "", nil
		case "/missing":
			return 404, "", nil
		case "/denied":
			return 403, "", nil
		case "/head-unsupported":
			return 405, "", nil
		case "/temporary":
			return 503, "", nil
		case "/public-redirect":
			return 302, "https://redir.example.net/present", nil
		case "/private-redirect":
			return 302, "https://169.254.169.254/", nil
		case "/mixed-redirect":
			return 307, "https://mixed.example.net/present", nil
		case "/credentials-redirect":
			return 302, "https://u:p@redir.example.net/present", nil
		case "/loop":
			return 302, "/loop", nil
		default:
			t.Errorf("unexpected HEAD path %s", u.Path)
			return 0, "", fmt.Errorf("unexpected HEAD")
		}
	}
	links := []string{
		"https://good.example.net/present", "https://good.example.net/missing", "https://good.example.net/denied",
		"https://good.example.net/head-unsupported", "https://good.example.net/temporary",
		"https://good.example.net/public-redirect", "https://good.example.net/private-redirect", "https://good.example.net/mixed-redirect",
		"https://good.example.net/credentials-redirect", "https://good.example.net/loop",
		"http://127.0.0.1/x", "http://[::ffff:127.0.0.1]/x", "http://169.254.169.254/x", "https://good.example.net:8443/present",
		"http://metadata/x", "http://x.local/x", "http://0.0.0.0/x", "https://mixed.example.net/present", "https://good.example.net/present#repeat", "file:///tmp/x",
	}
	var progress atomic.Int32
	rows, err := checkPastedLinks(context.Background(), links, resolve, head, func(event PastedLinkProgress) {
		if event.Row.URL != links[event.Index] || event.Row.Status == "valid" {
			t.Errorf("invalid progress event: %+v", event)
		}
		progress.Add(1)
	})
	if err != nil {
		t.Fatal(err)
	}
	want := []string{"available", "unavailable", "unknown", "unknown", "unknown", "available", "unknown", "unknown", "unknown", "unknown",
		"unknown", "unknown", "unknown", "unknown", "unknown", "unknown", "unknown", "unknown", "duplicate", "invalid"}
	for i, row := range rows {
		if row.Status != want[i] || row.Reason == "" {
			t.Errorf("%s: %+v want %s", links[i], row, want[i])
		}
	}
	if progress.Load() != 18 {
		t.Fatalf("expected 18 progressive statuses, got %d", progress.Load())
	}
	if got := headCalls.Load(); got != 14 {
		t.Fatalf("unexpected HEAD count %d", got)
	}
	if _, err = checkPastedLinks(context.Background(), make([]string, 31), resolve, head, nil); err == nil {
		t.Fatal("check accepted too many rows")
	}
}

func TestAvailabilityTransportPinsAndSendsOnlyHeadWithoutCredentials(t *testing.T) {
	ip := netip.MustParseAddr("93.184.216.34")
	u, _ := url.Parse("http://download.example.net/file.zip")
	t.Setenv("HTTP_PROXY", "http://proxy.invalid:9955")
	sink := make(chan error, 1)
	dial := func(_ context.Context, network, addr string) (net.Conn, error) {
		if network != "tcp" || addr != "93.184.216.34:80" {
			return nil, fmt.Errorf("unexpected destination %s %s", network, addr)
		}
		peer, client := net.Pipe()
		go func() {
			defer peer.Close()
			request, err := http.ReadRequest(bufio.NewReader(peer))
			if err == nil && (request.Method != "HEAD" || request.Host != "download.example.net" || request.URL.Path != "/file.zip" ||
				request.Header.Get("Authorization") != "" || request.Header.Get("Cookie") != "" || request.Header.Get("Referer") != "") {
				err = fmt.Errorf("unexpected request %v", request)
			}
			if err == nil {
				_, err = io.WriteString(peer, "HTTP/1.1 200 OK\r\nContent-Length: 3000\r\nConnection: close\r\n\r\n")
			}
			sink <- err
		}()
		return client, nil
	}
	ctx, cancel := context.WithTimeout(context.Background(), 2*time.Second)
	defer cancel()
	code, _, err := pinnedHeadWithDial(ctx, u, ip, "80", dial)
	if err != nil || code != 200 {
		t.Fatalf("HEAD result %d %v", code, err)
	}
	if err = <-sink; err != nil {
		t.Fatal(err)
	}
}

func TestAddReviewedDownloadsPersistsAtomicallyBeforeStarting(t *testing.T) {
	var calls atomic.Int32
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		calls.Add(1)
		w.Header().Set("Content-Length", "5")
		if r.Method != "HEAD" {
			_, _ = io.WriteString(w, "ready")
		}
	}))
	defer srv.Close()
	root := t.TempDir()
	dest := filepath.Join(root, "selection")
	state := filepath.Join(root, "state.json")
	e := New(state, root)
	if err := e.Init(); err != nil {
		t.Fatal(err)
	}
	defer e.Close()
	if _, err := e.AddReviewedDownloads(ReviewedDownloadsRequest{URLs: []string{srv.URL + "/a", "file:///bad"}, Directory: dest}); err == nil {
		t.Fatal("accepted invalid link")
	}
	if _, err := e.AddReviewedDownloads(ReviewedDownloadsRequest{URLs: []string{srv.URL + "/a", srv.URL + "/a#repeat"}, Directory: dest}); err == nil {
		t.Fatal("accepted duplicate batch")
	}
	if len(e.Snapshot().Items) != 0 || calls.Load() != 0 {
		t.Fatal("invalid batch made changes")
	}
	if err := os.Mkdir(state+".tmp", 0700); err != nil {
		t.Fatal(err)
	}
	if _, err := e.AddReviewedDownloads(ReviewedDownloadsRequest{URLs: []string{srv.URL + "/a", srv.URL + "/b"}, Directory: dest}); err == nil {
		t.Fatal("accepted IO failure")
	}
	if len(e.Snapshot().Items) != 0 || calls.Load() != 0 {
		t.Fatal("failed save started download")
	}
	if err := os.Remove(state + ".tmp"); err != nil {
		t.Fatal(err)
	}
	ids, err := e.AddReviewedDownloads(ReviewedDownloadsRequest{URLs: []string{srv.URL + "/v1/a.fixtureext", srv.URL + "/v2/a.fixtureext"}, Directory: dest, DuplicateAction: "keep"})
	if err != nil || len(ids) != 2 {
		t.Fatalf("saved links %v %v", ids, err)
	}
	waitQueueFile(t, filepath.Join(dest, "a.fixtureext"))
	waitQueueFile(t, filepath.Join(dest, "a (1).fixtureext"))
	s := e.Snapshot()
	if len(s.Items) != 2 || len(s.Queues) != 0 {
		t.Fatalf("expected only ordinary downloads; %+v", s)
	}
}
