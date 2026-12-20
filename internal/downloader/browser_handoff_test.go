package downloader

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/browserhandoff"
)

func testBrowserPreparation(t *testing.T) (*Engine, browserPreparation, BrowserCancellation, time.Time) {
	t.Helper()
	for _, name := range []string{"HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"} {
		t.Setenv(name, "")
	}
	root := t.TempDir()
	now := time.Now().UTC()
	p := browserPreparation{
		Transaction: "e1287da7-1866-4174-90ed-ad4390b31606",
		Browser:     browserhandoff.BrowserIdentity{Instance: "actual-instance", Profile: "consented-profile"},
		DownloadID:  17,
		Pin:         browserTransferPin{URL: "https://downloads.example/test.bin", ETag: `"known"`, Digest: "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad", Size: 3},
		Directory:   root,
		FileName:    "pinned.bin",
	}
	c := BrowserCancellation{
		Transaction: p.Transaction, Browser: p.Browser, DownloadID: p.DownloadID, URL: p.Pin.URL,
		ApprovedAt: now.Add(time.Second), CancelledAt: now.Add(time.Second * 2),
		ByExtension: true, CancelCallSucceeded: true, InterruptedEvent: true, TerminalUserCancelled: true, CannotResume: true,
	}
	return New(filepath.Join(root, "history.json"), root), p, c, now
}

func approveForBrowserTest(t *testing.T, e *Engine, proof BrowserCancellation) BrowserCancellation {
	t.Helper()
	approved, err := e.approveBrowserHandoff(proof.ApprovedAt, proof.Transaction, proof.Browser, proof.DownloadID)
	if err != nil {
		t.Fatal(err)
	}
	proof.ApprovalToken = approved.Token
	return proof
}

func TestBrowserHandoffPrepareIdempotentAndNonDownloading(t *testing.T) {
	e, p, c, now := testBrowserPreparation(t)
	if _, err := e.commitBrowserHandoff(now.Add(3*time.Second), c); err == nil {
		t.Fatal("proof without durable preparation accepted")
	}
	if err := e.prepareBrowserHandoff(now, p); err != nil {
		t.Fatal(err)
	}
	if err := e.prepareBrowserHandoff(now, p); err != nil {
		t.Fatal(err)
	}
	if len(e.jobs) != 0 || len(e.signal) != 0 || len(e.browserPreparations) != 1 {
		t.Fatal("preparation notified scheduler or created task")
	}
	raw, err := os.ReadFile(e.stateFile)
	if err != nil {
		t.Fatal(err)
	}
	var saved downloadState
	if err := json.Unmarshal(raw, &saved); err != nil || len(saved.Items) != 0 || len(saved.BrowserPreparations) != 1 {
		t.Fatalf("read durable preparation: %#v %v", saved, err)
	}
	restored := New(e.stateFile, e.downloadDir)
	if err := restored.Init(); err != nil {
		t.Fatal(err)
	}
	defer restored.Close()
	if len(restored.Snapshot().Items) != 0 || len(restored.browserPreparations) != 1 {
		t.Fatal("startup did not restore inert preparation")
	}
	p.Pin.ETag = `"changed"`
	if err := restored.prepareBrowserHandoff(now, p); err == nil {
		t.Fatal("conflicting receipt re-used")
	}
}

func TestBrowserHandoffCommitRequiresExplicitVerifiedTerminalProof(t *testing.T) {
	e, p, c, now := testBrowserPreparation(t)
	if err := e.prepareBrowserHandoff(now, p); err != nil {
		t.Fatal(err)
	}
	c = approveForBrowserTest(t, e, c)
	for _, mute := range []func(*BrowserCancellation){
		func(p *BrowserCancellation) { p.ApprovedAt = time.Time{} },
		func(p *BrowserCancellation) { p.ApprovalToken = strings.Repeat("0", 32) },
		func(p *BrowserCancellation) { p.CancelCallSucceeded = false },
		func(p *BrowserCancellation) { p.InterruptedEvent = false },
		func(p *BrowserCancellation) { p.TerminalUserCancelled = false },
		func(p *BrowserCancellation) { p.CannotResume = false },
		func(p *BrowserCancellation) { p.ByExtension = false },
		func(p *BrowserCancellation) { p.DownloadID++ },
		func(p *BrowserCancellation) { p.Browser.Profile = "different-profile" },
		func(p *BrowserCancellation) { p.URL += "/redirect" },
	} {
		bad := c
		mute(&bad)
		if _, err := e.commitBrowserHandoff(now.Add(3*time.Second), bad); err == nil {
			t.Fatal("wrong proof accepted")
		}
	}
	if len(e.jobs) != 0 || len(e.signal) != 0 {
		t.Fatal("invalid proof scheduled a task")
	}
	if err := e.AbortBrowserHandoff(p.Transaction); err != nil {
		t.Fatal(err)
	}
	if err := e.AbortBrowserHandoff(p.Transaction); err != nil {
		t.Fatal("abort replay:", err)
	}
	if _, err := e.commitBrowserHandoff(now.Add(3*time.Second), c); err == nil {
		t.Fatal("aborted reservation committed")
	}
}

func TestBrowserHandoffCommitPersistedOnceAcrossConcurrentRetries(t *testing.T) {
	e, p, c, now := testBrowserPreparation(t)
	if err := e.prepareBrowserHandoff(now, p); err != nil {
		t.Fatal(err)
	}
	c = approveForBrowserTest(t, e, c)
	expected := strings.ReplaceAll(p.Transaction, "-", "")
	var attempts sync.WaitGroup
	for i := 0; i < 10; i++ {
		attempts.Add(1)
		go func() {
			defer attempts.Done()
			id, err := e.commitBrowserHandoff(now.Add(3*time.Second), c)
			if err != nil || id != expected {
				t.Errorf("replayed commit: %q, %v", id, err)
			}
		}()
	}
	attempts.Wait()
	raw, err := os.ReadFile(e.stateFile)
	if err != nil {
		t.Fatal(err)
	}
	var saved downloadState
	if err := json.Unmarshal(raw, &saved); err != nil || len(saved.Items) != 1 || len(saved.BrowserPreparations) != 1 {
		t.Fatalf("durable atomic commit: %#v %v", saved, err)
	}
	j := saved.Items[0]
	if j.ID != expected || j.SHA256 != p.Pin.Digest || j.BrowserPin == nil || *j.BrowserPin != p.Pin ||
		saved.BrowserPreparations[0].JobID != j.ID || saved.BrowserPreparations[0].Stage != "committed" {
		t.Fatalf("unexpected pinned queue state: %#v, %#v", j, saved.BrowserPreparations)
	}
	// The receipt (not the presence of a job or its target) is authoritative
	// when the native acknowledgement was lost.
	restarted := New(e.stateFile, e.downloadDir)
	restarted.browserPreparations = saved.BrowserPreparations
	id, err := restarted.commitBrowserHandoff(now.Add(4*time.Second), c)
	if err != nil || id != expected || len(restarted.jobs) != 0 {
		t.Fatalf("replayed receipt created work: %q %v %#v", id, err, restarted.jobs)
	}
}

func TestBrowserHandoffCommitRollbackOnWriteFailure(t *testing.T) {
	e, p, c, now := testBrowserPreparation(t)
	if err := e.prepareBrowserHandoff(now, p); err != nil {
		t.Fatal(err)
	}
	c = approveForBrowserTest(t, e, c)
	state := e.stateFile
	e.stateFile = e.downloadDir // cannot atomically replace an existing directory
	if _, err := e.commitBrowserHandoff(now.Add(3*time.Second), c); err == nil {
		t.Fatal("failed commit should not acknowledge")
	}
	if len(e.jobs) != 0 || len(e.signal) != 0 || e.browserPreparations[0].Stage != "approved" {
		t.Fatal("failed save released or partially committed job")
	}
	e.stateFile = state
	if _, err := e.commitBrowserHandoff(now.Add(4*time.Second), c); err != nil {
		t.Fatalf("retry after no-commit did not succeed: %v", err)
	}
}

type testBrowserTransport func(*http.Request) (*http.Response, error)

func (f testBrowserTransport) RoundTrip(r *http.Request) (*http.Response, error) { return f(r) }

func TestPinnedBrowserTransferVerifiesRepresentationBeforeConsumingBody(t *testing.T) {
	_, p, _, _ := testBrowserPreparation(t)
	req, err := http.NewRequest("GET", p.Pin.URL, nil)
	if err != nil {
		t.Fatal(err)
	}
	req.Header.Set("Range", "bytes=0-0")
	for _, tc := range []struct {
		name   string
		mutate func(*http.Response)
		want   bool
	}{
		{"matching", func(*http.Response) {}, true},
		{"redirect", func(r *http.Response) { r.StatusCode = 302; r.Header.Set("Location", "https://else.example/a") }, false},
		{"weak", func(r *http.Response) { r.Header.Set("ETag", `W/"known"`) }, false},
		{"changed", func(r *http.Response) { r.Header.Set("ETag", `"changed"`) }, false},
		{"size", func(r *http.Response) { r.Header.Set("Content-Range", "bytes 0-0/5") }, false},
		{"encoded", func(r *http.Response) { r.Header.Set("Content-Encoding", "gzip") }, false},
		{"session", func(r *http.Response) { r.Header.Set("Set-Cookie", "server=value") }, false},
	} {
		t.Run(tc.name, func(t *testing.T) {
			transport := browserPinnedRoundTrip{pin: p.Pin, base: testBrowserTransport(func(actual *http.Request) (*http.Response, error) {
				if actual.Header.Get("If-Match") != p.Pin.ETag || actual.Header.Get("Accept-Encoding") != "identity" || actual.Header.Get("Range") != "bytes=0-0" {
					t.Fatalf("unprotected request: %v", actual.Header)
				}
				result := &http.Response{StatusCode: 206, ContentLength: 1, Header: http.Header{
					"Content-Range": []string{"bytes 0-0/3"},
				}, Body: io.NopCloser(bytes.NewBufferString("a"))}
				result.Header.Set("ETag", p.Pin.ETag)
				tc.mutate(result)
				return result, nil
			})}
			resp, err := transport.RoundTrip(req)
			if (err == nil) != tc.want || (err != nil && !errors.Is(err, errBrowserHandoff)) {
				t.Fatalf("unexpected response %v %v", resp, err)
			}
			if resp != nil {
				resp.Body.Close()
			}
		})
	}
}

func TestPinnedBrowserTransferPublishesOnlyTrustedHash(t *testing.T) {
	for _, tt := range []struct {
		body string
		want bool
	}{{"abc", true}, {"abd", false}} {
		t.Run(tt.body, func(t *testing.T) {
			e, p, c, now := testBrowserPreparation(t)
			if err := e.prepareBrowserHandoff(now, p); err != nil {
				t.Fatal(err)
			}
			c = approveForBrowserTest(t, e, c)
			if _, err := e.commitBrowserHandoff(now.Add(3*time.Second), c); err != nil {
				t.Fatal(err)
			}
			job := e.jobs[0]
			job.Status = "downloading"
			if err := prepareTransferCache(job); err != nil {
				t.Fatal(err)
			}
			matches := 0
			transport := browserPinnedRoundTrip{pin: p.Pin, base: testBrowserTransport(func(actual *http.Request) (*http.Response, error) {
				if actual.Header.Get("If-Match") != p.Pin.ETag {
					return nil, errBrowserHandoff
				}
				matches++
				return &http.Response{StatusCode: 200, ContentLength: int64(len(tt.body)),
					Header: http.Header{"Etag": {p.Pin.ETag}}, Body: io.NopCloser(strings.NewReader(tt.body))}, nil
			})}
			err := e.downloadWithRoutes(context.Background(), job, e.settings, []downloadRoute{{client: &http.Client{Transport: transport}}})
			contents, readErr := os.ReadFile(job.Target)
			if tt.want {
				if err != nil || !job.Verified || readErr != nil || string(contents) != tt.body {
					t.Fatalf("verified publish: %v %t %v %q", err, job.Verified, readErr, contents)
				}
			} else if err == nil || job.Verified || !os.IsNotExist(readErr) {
				t.Fatalf("wrong digest published: %v %t %v %q", err, job.Verified, readErr, contents)
			}
			if matches != 1 {
				t.Fatalf("unexpected duplicate full requests: %d", matches)
			}
		})
	}
}

func TestBrowserHandoffReadyOnlyAfterExactDurableApproval(t *testing.T) {
	e, p, c, now := testBrowserPreparation(t)
	if err := e.prepareBrowserHandoff(now, p); err != nil {
		t.Fatal(err)
	}
	check := func(at time.Time, proof BrowserCancellation) (BrowserHandoffReadiness, error) {
		return e.browserHandoffStatus(at, proof.Transaction, proof.Browser, proof.DownloadID, proof.URL,
			BrowserApproval{Token: proof.ApprovalToken, ApprovedAt: proof.ApprovedAt})
	}
	if got, err := check(now, c); err == nil || got.Ready {
		t.Fatal("preparation granted browser readiness")
	}
	c = approveForBrowserTest(t, e, c)
	at := now.Add(3 * time.Second)
	if got, err := check(at, c); err != nil || !got.Ready || !got.ExpiresAt.Equal(now.Add(browserHandoffTTL)) || got.CommittedJobID != "" {
		t.Fatalf("valid readiness: %+v %v", got, err)
	}
	for _, mutate := range []func(*BrowserCancellation){
		func(p *BrowserCancellation) { p.DownloadID++ },
		func(p *BrowserCancellation) { p.Browser.Profile = "another" },
		func(p *BrowserCancellation) { p.URL += "/different" },
		func(p *BrowserCancellation) { p.ApprovalToken = strings.Repeat("0", 32) },
	} {
		other := c
		mutate(&other)
		if got, err := check(at, other); err == nil || got.Ready {
			t.Fatal("wrong transaction accepted")
		}
	}
	if got, err := check(now.Add(browserHandoffTTL), c); err == nil || got.Ready {
		t.Fatal("expired lease accepted")
	}
	if err := os.WriteFile(filepath.Join(p.Directory, p.FileName), []byte("existing"), 0600); err != nil {
		t.Fatal(err)
	}
	if got, err := check(at, c); err == nil || got.Ready {
		t.Fatal("conflicting destination accepted")
	}
	if err := os.Remove(filepath.Join(p.Directory, p.FileName)); err != nil {
		t.Fatal(err)
	}
	if len(e.jobs) != 0 || len(e.signal) != 0 {
		t.Fatal("readiness scheduled a transfer")
	}
	id, err := e.commitBrowserHandoff(at, c)
	if err != nil {
		t.Fatal(err)
	}
	if got, err := check(now.Add(browserHandoffTTL), c); err != nil || got.Ready || got.CommittedJobID != id {
		t.Fatalf("committed recovery must never allow another browser action: %+v %v", got, err)
	}
}

func TestBrowserHandoffRecordsTerminalStopBeforeRecoveringCommit(t *testing.T) {
	e, p, c, now := testBrowserPreparation(t)
	if err := e.prepareBrowserHandoff(now, p); err != nil {
		t.Fatal(err)
	}
	c = approveForBrowserTest(t, e, c)
	at := now.Add(3 * time.Second)
	late := now.Add(10 * time.Minute)
	if err := e.recordBrowserHandoffStop(late, c); err == nil {
		t.Fatal("late first receipt accepted")
	}
	state := e.stateFile
	e.stateFile = e.downloadDir
	if err := e.recordBrowserHandoffStop(at, c); err == nil || !e.browserPreparations[0].StoppedAt.IsZero() {
		t.Fatal("failed receipt write mutated the in-memory state")
	}
	e.stateFile = state
	if err := e.recordBrowserHandoffStop(at, c); err != nil {
		t.Fatal(err)
	}
	if len(e.jobs) != 0 || len(e.signal) != 0 {
		t.Fatal("terminal receipt alone started a transfer")
	}
	if err := e.AbortBrowserHandoff(p.Transaction); err == nil {
		t.Fatal("abort discarded the only recovery receipt")
	}
	raw, err := os.ReadFile(state)
	if err != nil {
		t.Fatal(err)
	}
	var saved downloadState
	if err := json.Unmarshal(raw, &saved); err != nil || len(saved.Items) != 0 || len(saved.BrowserPreparations) != 1 {
		t.Fatalf("read durable terminal receipt: %#v %v", saved, err)
	}
	restarted := New(state, e.downloadDir)
	restarted.browserPreparations = saved.BrowserPreparations
	approval := BrowserApproval{Token: c.ApprovalToken, ApprovedAt: c.ApprovedAt}
	status, err := restarted.browserHandoffStatus(late, c.Transaction, c.Browser, c.DownloadID, c.URL, approval)
	if err != nil || status.Ready || !status.BrowserStopped || status.CommittedJobID != "" {
		t.Fatalf("wrong recovery status: %#v %v", status, err)
	}
	bad := c
	bad.CancelledAt = bad.CancelledAt.Add(time.Nanosecond)
	if _, err := restarted.commitBrowserHandoff(late, bad); err == nil {
		t.Fatal("changed terminal event committed")
	}
	if _, err := restarted.commitBrowserHandoff(now.Add(browserHandoffRecoveryTTL), c); err == nil {
		t.Fatal("expired recovery committed")
	}
	id, err := restarted.commitBrowserHandoff(late, c)
	if err != nil || id == "" || len(restarted.jobs) != 1 {
		t.Fatalf("could not recover exact stopped download: %q %v", id, err)
	}
	if replay, err := restarted.commitBrowserHandoff(late, c); err != nil || replay != id || len(restarted.jobs) != 1 {
		t.Fatalf("duplicate commit after recovery: %q %v", replay, err)
	}
}
