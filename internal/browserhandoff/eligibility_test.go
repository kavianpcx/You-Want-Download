package browserhandoff

import (
	"crypto/sha256"
	"net/http"
	"testing"
	"time"
)

type evidence struct {
	now time.Time
	c   Consent
	a   TrustedArtifact
	d   DownloadFact
	q   RequestFact
	p   ResponseFact
	r   ReplayFact
}

func knownArtifact() evidence {
	now := time.Date(2026, 12, 18, 8, 15, 0, 0, time.UTC)
	origin := "https://downloads.example"
	file := origin + "/sample.bin"
	id := BrowserIdentity{"browser-instance-a", "profile-a"}
	h := func() http.Header { return http.Header{"Content-Length": {"3"}, "ETag": {`"fixed-v1"`}} }
	return evidence{
		now: now,
		c:   Consent{true, id, origin},
		a:   TrustedArtifact{origin, file, 3, sha256.Sum256([]byte("abc"))},
		d:   DownloadFact{id, 11, now.Add(-8 * time.Second), file, file, "in_progress", "safe", false},
		q:   RequestFact{Browser: id, DownloadID: 11, RequestID: "req-a", Time: now.Add(-9 * time.Second), URL: file, Method: "GET", Headers: http.Header{"Accept": {"*/*"}}, AllHeaders: true, ExactBinding: true},
		p:   ResponseFact{"req-a", now.Add(-7 * time.Second), 200, h(), false, false},
		r:   ReplayFact{URL: file, At: now.Add(-2 * time.Second), VerifiedTLS: true, CredentialFree: true, NoRedirect: true, PublicRouting: true, IfMatch: `"fixed-v1"`, Status: 200, Headers: h()},
	}
}

func TestKnownArtifactIsPreparationOnly(t *testing.T) {
	e := knownArtifact()
	c, status := AssessReplay(e.now, e.c, e.a, e.d, e.q, e.p, e.r)
	if status != MayPrepare || c.ETag != `"fixed-v1"` || c.Size != 3 || c.URL != e.a.URL ||
		c.Digest() != "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad" {
		t.Fatalf("%#v %s", c, status)
	}
}

func TestEligibleCandidateSealRejectsCallerMutation(t *testing.T) {
	e := knownArtifact()
	c, status := AssessReplay(e.now, e.c, e.a, e.d, e.q, e.p, e.r)
	if status != MayPrepare || c.PreparedFor(e.now, e.d.Browser, e.d.ID) {
		t.Fatal("browser-reported replay facts must not mint a verified candidate")
	}
	c = protectedCandidateForTest(t, e)
	if !c.PreparedFor(e.now, e.d.Browser, e.d.ID) {
		t.Fatal("protected candidate did not bind to the exact browser item")
	}

	c.ETag = `"changed"`
	if c.PreparedFor(e.now, e.d.Browser, e.d.ID) {
		t.Fatal("mutable fields escaped the original evidence seal")
	}
}

func TestUnsupportedOrAmbiguousFactsNeverAllowPreparation(t *testing.T) {
	for _, tt := range []struct {
		name   string
		mutate func(*evidence)
		want   Result
	}{
		{"disabled", func(e *evidence) { e.c.Granted = false }, NoConsent},
		{"different profile", func(e *evidence) { e.c.Browser.Profile = "other" }, NoConsent},
		{"different origin", func(e *evidence) { e.c.Origin += ".other" }, Unsupported},
		{"POST", func(e *evidence) { e.q.Method = "POST" }, Unsupported},
		{"GET body", func(e *evidence) { e.q.BodyObserved = true }, Unsupported},
		{"blob", func(e *evidence) { e.d.URL = "blob:https://downloads.example/x" }, Unsupported},
		{"opaque", func(e *evidence) { e.d.URL = "data:application/pdf;base64,abc" }, Unsupported},
		{"signed query", func(e *evidence) { e.d.URL += "?token=x" }, Unsupported},
		{"fragment", func(e *evidence) { e.d.URL += "#segment" }, Unsupported},
		{"URL credentials", func(e *evidence) { e.d.URL = "https://user@downloads.example/file" }, Unsupported},
		{"URL literal local host", func(e *evidence) { e.d.URL = "https://127.0.0.1/file" }, Unsupported},
		{"browser redirect", func(e *evidence) { e.q.Redirected = true }, Unsupported},
		{"final URL changed", func(e *evidence) { e.d.FinalURL += "moved" }, Unsupported},
		{"cache", func(e *evidence) { e.p.FromCache = true }, Unsupported},
		{"private", func(e *evidence) { e.d.Incognito = true }, Unsupported},
		{"danger", func(e *evidence) { e.d.Danger = "accepted" }, Unsupported},
		{"authorization", func(e *evidence) { e.q.Headers["AUTHORIZATION"] = []string{"Bearer opaque"} }, Unsupported},
		{"cookie", func(e *evidence) { e.q.Headers["cookie"] = []string{"session=x"} }, Unsupported},
		{"referer", func(e *evidence) { e.q.Headers.Set("Referer", "https://downloads.example/gate") }, Unsupported},
		{"custom credential", func(e *evidence) { e.q.Headers.Set("X-Api-Key", "opaque") }, Unsupported},
		{"missing extraHeaders", func(e *evidence) { e.q.AllHeaders = false }, Unsupported},
		{"only guessed binding", func(e *evidence) { e.q.ExactBinding = false }, Uncorrelated},
		{"unmatched stream", func(e *evidence) { e.p.RequestID = "req-b" }, Uncorrelated},
		{"another download", func(e *evidence) { e.q.DownloadID++ }, Uncorrelated},
		{"wrong replay URL", func(e *evidence) { e.r.URL += ".orig" }, Uncorrelated},
		{"old browser receipt", func(e *evidence) { e.d.Started = e.now.Add(-time.Minute) }, Stale},
		{"future replay receipt", func(e *evidence) { e.r.At = e.now.Add(time.Second) }, Stale},
		{"wrong event ordering", func(e *evidence) { e.r.At = e.q.Time }, Stale},
		{"no trusted digest", func(e *evidence) { e.a.SHA256 = [sha256.Size]byte{} }, Untrusted},
		{"different trust entry", func(e *evidence) { e.a.URL += ".orig" }, Untrusted},
		{"range response", func(e *evidence) { e.p.Status = 206 }, Representation},
		{"weak tag", func(e *evidence) { e.p.Headers["ETag"] = []string{`W/"fixed-v1"`} }, Representation},
		{"two tag variants", func(e *evidence) { e.p.Headers["etag"] = []string{`"fixed-v1"`} }, Representation},
		{"encoded", func(e *evidence) { e.p.Headers.Set("Content-Encoding", "gzip") }, Representation},
		{"vary", func(e *evidence) { e.p.Headers.Set("Vary", "Cookie") }, Representation},
		{"set-cookie", func(e *evidence) { e.p.Headers.Set("Set-Cookie", "auth=x") }, Representation},
		{"replay redirect", func(e *evidence) { e.r.NoRedirect = false }, Representation},
		{"no trusted TLS", func(e *evidence) { e.r.VerifiedTLS = false }, Representation},
		{"different network zone", func(e *evidence) { e.r.PublicRouting = false }, Representation},
		{"unexpected recipient cookies", func(e *evidence) { e.r.CredentialFree = false }, Representation},
		{"wrong If-Match", func(e *evidence) { e.r.IfMatch = "" }, Representation},
		{"origin reports changed", func(e *evidence) { e.r.Status = 412 }, Representation},
		{"wrong size", func(e *evidence) { e.r.Headers.Set("Content-Length", "4") }, Representation},
	} {
		t.Run(tt.name, func(t *testing.T) {
			e := knownArtifact()
			tt.mutate(&e)
			c, status := AssessReplay(e.now, e.c, e.a, e.d, e.q, e.p, e.r)
			if status != tt.want || c != (Candidate{}) {
				t.Fatalf("got %#v %s, want zero Candidate with %s", c, status, tt.want)
			}
		})
	}
}
