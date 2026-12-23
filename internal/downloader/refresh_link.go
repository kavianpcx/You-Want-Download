package downloader

import (
	"bytes"
	"context"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"os"
	"slices"
	"strings"
	"time"
)

// A validator is scoped to a resource. Do not equate tags from arbitrary URLs
// or let a redirect present a different resource after the check.
func sameRefreshResource(old, fresh string) bool {
	a, err := url.Parse(old)
	b, err2 := url.Parse(fresh)
	if err != nil || err2 != nil || a.Scheme != b.Scheme ||
		!strings.EqualFold(a.Host, b.Host) || a.EscapedPath() != b.EscapedPath() || a.RawQuery == b.RawQuery {
		return false
	}
	left, leftOK := refreshResourceQuery(a.RawQuery)
	right, rightOK := refreshResourceQuery(b.RawQuery)
	return leftOK && rightOK && slices.Equal(left, right)
}

// Preserve exact value, encoding and order for parameters that could select
// different content (e.g. id, file, versionId). Only known auth fields may vary.
func refreshResourceQuery(raw string) ([]string, bool) {
	var result []string
	if raw == "" {
		return result, true
	}
	for _, parameter := range strings.Split(raw, "&") {
		field, _, _ := strings.Cut(parameter, "=")
		name, err := url.QueryUnescape(field)
		if err != nil {
			return nil, false
		}
		switch strings.ToLower(name) {
		case "token", "access_token", "auth", "auth_token", "sig", "signature",
			"expire", "expires", "expiry", "exp", "hdnea", "hdnts", "hmac", "policy", "key-pair-id",
			"x-amz-algorithm", "x-amz-credential", "x-amz-date", "x-amz-expires", "x-amz-signedheaders", "x-amz-signature", "x-amz-security-token",
			"x-goog-algorithm", "x-goog-credential", "x-goog-date", "x-goog-expires", "x-goog-signedheaders", "x-goog-signature",
			"sp", "st", "se", "sv", "si", "spr", "skoid", "sktid", "skt", "ske", "sks", "skv":
		default:
			result = append(result, parameter)
		}
	}
	return result, true
}

func differentRefreshOrigin(old, fresh string) bool {
	a, err := url.Parse(old)
	b, err2 := url.Parse(fresh)
	return err == nil && err2 == nil && !strings.EqualFold(a.Host, b.Host)
}

func validRefreshETag(tag string) bool {
	if len(tag) < 2 || tag[0] != '"' || tag[len(tag)-1] != '"' {
		return false
	}
	for _, b := range []byte(tag[1 : len(tag)-1]) {
		if b != 0x21 && (b < 0x23 || b == 0x7f) {
			return false
		}
	}
	return true
}

func withoutRedirects(client *http.Client) *http.Client {
	copy := *client
	copy.CheckRedirect = func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }
	return &copy
}

type refreshProof struct {
	old         Job
	downloaded  int64
	mirrorTag   string
	clearMirror bool
}

func (p *refreshProof) matches(j *Job) bool {
	return j.URL == p.old.URL && j.MirrorURL == p.old.MirrorURL && j.MirrorValidator == p.old.MirrorValidator && j.SHA256 == p.old.SHA256 && j.Target == p.old.Target && j.Directory == p.old.Directory &&
		j.Status == p.old.Status && j.Validator == p.old.Validator && j.Downloaded == p.old.Downloaded &&
		j.Total != nil && *j.Total == *p.old.Total && slices.Equal(j.Parts, p.old.Parts)
}

func (e *Engine) verifyRefreshedURL(id, link, dir, name string) (*refreshProof, error) {
	e.mu.Lock()
	j, err := e.findLocked(id)
	if err != nil {
		e.mu.Unlock()
		return nil, err
	}
	if _, active := e.active[id]; (j.Status != "held" && j.Status != "paused" && j.Status != "error") || active {
		e.mu.Unlock()
		return nil, errors.New("pause the download and wait for it to stop before checking the new link")
	}
	if j.BrowserPin != nil {
		e.mu.Unlock()
		return nil, errBrowserHandoff
	}
	if j.BrowserCapture != nil {
		e.mu.Unlock()
		return nil, errCaptureRelink
	}
	if j.PublicMedia {
		e.mu.Unlock()
		return nil, errMediaRelink
	}
	if j.MirrorURL != "" && j.URL == link && j.FileName == name && j.Directory == dir {
		if j.Total == nil || *j.Total < 1 {
			e.mu.Unlock()
			return nil, errors.New("original file size is unavailable")
		}
		old := *j
		size := *j.Total
		old.Total = &size
		old.Parts = slices.Clone(j.Parts)
		e.mu.Unlock()
		return &refreshProof{old: old, downloaded: old.Downloaded, clearMirror: true}, nil
	}
	mirror := differentRefreshOrigin(j.URL, link)
	if j.Directory != dir || j.FileName != name || (!mirror && !sameRefreshResource(j.URL, link)) {
		e.mu.Unlock()
		return nil, errors.New("to keep progress, only change the signing or expiry fields of the original link; keep its server, file path, save folder, and file name")
	}
	if mirror && !trustedMirrorDigest(j.SHA256) {
		e.mu.Unlock()
		return nil, errors.New("changing download servers requires the trusted SHA-256 supplied when the download was added; saved progress was kept")
	}
	if j.Total == nil || *j.Total < 1 || (!mirror && !validRefreshETag(j.Validator)) {
		e.mu.Unlock()
		return nil, errors.New("the original download has no strong file validator; progress was kept but this link cannot be used to resume")
	}
	sizes, downloaded, err := e.partialSizes(j, j.Parts)
	if err != nil {
		e.mu.Unlock()
		return nil, err
	}
	if downloaded == 0 {
		e.mu.Unlock()
		return nil, errors.New("no partial bytes are saved on disk; add the new link as a separate download")
	}
	old := *j
	old.Parts = slices.Clone(j.Parts)
	size := *j.Total
	old.Total = &size
	settings := e.settings
	settings.Interfaces = slices.Clone(e.settings.Interfaces)
	// Sample the tail of the longest saved part and request those exact bytes.
	part := 0
	for i := range sizes {
		if sizes[i] > sizes[part] {
			part = i
		}
	}
	n := min(sizes[part], 16*1024)
	offset := sizes[part] - n
	start := j.Parts[part].Start + offset
	end := start + n - 1
	if start < 0 || end >= size || end < start {
		e.mu.Unlock()
		return nil, errors.New("saved part boundaries could not be verified")
	}
	f, err := os.Open(e.partPath(j, part))
	if err != nil {
		e.mu.Unlock()
		return nil, err
	}
	sample := make([]byte, n)
	_, err = f.ReadAt(sample, offset)
	f.Close()
	e.mu.Unlock()
	if err != nil {
		return nil, err
	}
	routes, clean, err := e.clientsFor(settings)
	if err != nil {
		return nil, err
	}
	defer clean()
	ctx, cancel := context.WithTimeout(context.Background(), 8*time.Second)
	defer cancel()
	headers := http.Header{}
	headers.Set("Range", fmt.Sprintf("bytes=%d-%d", start, end))
	if !mirror {
		headers.Set("If-Range", old.Validator)
	}
	failure := "the replacement server could not be reached"
	for _, route := range routes {
		reqCtx, stop := context.WithTimeout(ctx, 3*time.Second)
		response, err := e.clientRequest(reqCtx, withoutRedirects(route.client), http.MethodGet, link, headers)
		if err == nil {
			tag := old.Validator
			if mirror {
				// The alternate origin has its own validator; never compare it with the original's.
				tag = response.Header.Get("ETag")
			}
			reason := checkRefreshResponse(response, tag, size, start, end, sample)
			if reason == "" {
				stop()
				proof := &refreshProof{old: old, downloaded: downloaded}
				if mirror {
					proof.mirrorTag = tag
				}
				return proof, nil
			}
			failure = reason
		}
		stop()
		if ctx.Err() != nil {
			break
		}
	}
	return nil, errors.New(failure + "; saved progress was kept")
}

// Return a short, safe reason without including the replacement URL or signed token.
func checkRefreshResponse(response *http.Response, tag string, size, start, end int64, sample []byte) string {
	defer response.Body.Close()
	switch {
	case response.StatusCode == http.StatusUnauthorized || response.StatusCode == http.StatusForbidden:
		return fmt.Sprintf("the replacement server refused access (HTTP %d); check whether the new link has expired", response.StatusCode)
	case response.StatusCode == http.StatusNotFound:
		return "the replacement link was not found (HTTP 404)"
	case response.StatusCode >= 300 && response.StatusCode < 400:
		return "the replacement link redirects; use a direct link to the file"
	case response.StatusCode >= 400 && response.StatusCode != http.StatusRequestedRangeNotSatisfiable:
		return fmt.Sprintf("the replacement server returned HTTP %d", response.StatusCode)
	case response.StatusCode != http.StatusPartialContent:
		return "the replacement server did not accept the requested byte range"
	case !validRefreshETag(tag) || response.Header.Get("ETag") != tag:
		return "the replacement server did not confirm the same file version"
	}
	gotStart, gotEnd, total, rangeOK := parseContentRange(response.Header.Get("Content-Range"))
	encoding := response.Header.Get("Content-Encoding")
	if rangeOK && total != size {
		return "the replacement file has a different size"
	}
	if (encoding != "" && !strings.EqualFold(encoding, "identity")) ||
		!rangeOK || gotStart != start || gotEnd != end ||
		(response.ContentLength != -1 && response.ContentLength != int64(len(sample))) {
		return "the replacement server returned an unexpected byte range"
	}
	body, err := io.ReadAll(io.LimitReader(response.Body, int64(len(sample))+1))
	if err != nil {
		return "the connection ended before the replacement bytes could be checked"
	}
	if !bytes.Equal(body, sample) {
		return "the replacement file bytes do not match the saved download"
	}
	return ""
}
