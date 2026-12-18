package downloader

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"io"
	"net/http"
	"os"
)

// continueBrowserPrefix is a non-wired continuation primitive. The caller must
// already hold immutable prefix evidence and authorize this exact transfer.
// It returns a verified, synced temporary file, not a published download or
// evidence of ownership. The caller owns cleanup of the returned file.
func continueBrowserPrefix(ctx context.Context, transport http.RoundTripper, pin browserTransferPin, prefix io.Reader, prefixSize int64, prefixDigest [32]byte, stageDir string) (string, error) {
	if !pin.valid() || prefix == nil || transport == nil || prefixSize <= 0 ||
		prefixSize >= pin.Size || prefixSize > 256<<20 || prefixDigest == ([32]byte{}) || ctx.Err() != nil {
		return "", errBrowserHandoff
	}
	stage, err := os.CreateTemp(stageDir, ".browser-continuation-")
	if err != nil {
		return "", err
	}
	keep := false
	defer func() {
		_ = stage.Close()
		if !keep {
			_ = os.Remove(stage.Name())
		}
	}()
	whole := sha256.New()
	prefixHash := sha256.New()
	checkedPrefix := browserContinuationReader{ctx, prefix}
	if _, err := io.CopyN(io.MultiWriter(stage, whole, prefixHash), checkedPrefix, prefixSize); err != nil {
		return "", err
	}
	if n, err := io.CopyN(io.Discard, checkedPrefix, 1); n != 0 || err != io.EOF ||
		[32]byte(prefixHash.Sum(nil)) != prefixDigest {
		return "", errBrowserHandoff
	}
	// Establish the exact local copy before any remote request.
	if err := stage.Sync(); err != nil {
		return "", err
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, pin.URL, nil)
	if err != nil {
		return "", errBrowserHandoff
	}
	req.Header.Set("Range", fmt.Sprintf("bytes=%d-%d", prefixSize, pin.Size-1))
	roundTrip := browserPinnedRoundTrip{base: transport, pin: pin}
	res, err := roundTrip.RoundTrip(req)
	if err != nil {
		return "", err
	}
	defer res.Body.Close()
	start, end, size, parsed := parseContentRange(res.Header.Get("Content-Range"))
	if res.StatusCode != http.StatusPartialContent || len(res.Header.Values("Content-Range")) != 1 ||
		!parsed || start != prefixSize || end != pin.Size-1 || size != pin.Size {
		return "", errBrowserHandoff
	}
	if _, err := io.CopyN(io.MultiWriter(stage, whole), res.Body, pin.Size-prefixSize); err != nil {
		return "", err
	}
	// Require the actual framing boundary, not just matching length.
	if n, err := io.CopyN(io.Discard, res.Body, 1); n != 0 || err != io.EOF ||
		hex.EncodeToString(whole.Sum(nil)) != pin.Digest || ctx.Err() != nil {
		return "", errBrowserHandoff
	}
	if err := stage.Sync(); err != nil {
		return "", err
	}
	if err := stage.Close(); err != nil {
		return "", err
	}
	keep = true
	return stage.Name(), nil
}

type browserContinuationReader struct {
	ctx    context.Context
	reader io.Reader
}

func (r browserContinuationReader) Read(p []byte) (int, error) {
	if err := r.ctx.Err(); err != nil {
		return 0, err
	}
	return r.reader.Read(p)
}
