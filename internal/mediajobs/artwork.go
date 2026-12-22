package mediajobs

import (
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"io"
	"os"
	"path/filepath"

	"github.com/kavianpcx/You-Want-Download/internal/media"
)

func artworkDigest(data []byte) string {
	hash := sha256.Sum256(data)
	return hex.EncodeToString(hash[:])
}
func artworkPath(j Job) string { return filepath.Join(j.SourceDirectory, "cover.jpg") }
func writeArtwork(j Job, data []byte) error {
	if len(data) == 0 {
		return nil
	}
	f, e := os.OpenFile(artworkPath(j), os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
	if e != nil {
		return e
	}
	n, e := f.Write(data)
	if e == nil && n != len(data) {
		e = io.ErrShortWrite
	}
	if e == nil {
		e = f.Sync()
	}
	closeErr := f.Close()
	if e = errors.Join(e, closeErr); e != nil {
		_ = os.Remove(artworkPath(j))
		return e
	}
	return nil
}
func readArtwork(j Job) ([]byte, error) {
	if j.ArtworkSHA256 == "" && j.ArtworkBytes == 0 {
		return nil, nil
	}
	if !media.SupportsArtwork(j.Mode, j.OutputFormat) || j.ArtworkBytes < 1 || j.ArtworkBytes > media.MaxArtworkBytes {
		return nil, errors.New("invalid retained artwork receipt")
	}
	if e := media.SafeJobDirectory(j.SourceDirectory, false); e != nil {
		return nil, e
	}
	path := artworkPath(j)
	st, e := os.Lstat(path)
	if e != nil || !st.Mode().IsRegular() || st.Size() != j.ArtworkBytes {
		return nil, errors.New("retained artwork is missing or changed")
	}
	f, e := os.Open(path)
	if e != nil {
		return nil, e
	}
	defer f.Close()
	opened, e := f.Stat()
	if e != nil || !os.SameFile(st, opened) {
		return nil, errors.New("retained artwork identity changed")
	}
	data, e := io.ReadAll(io.LimitReader(f, media.MaxArtworkBytes+1))
	if e != nil || int64(len(data)) != j.ArtworkBytes || artworkDigest(data) != j.ArtworkSHA256 {
		return nil, errors.New("retained artwork checksum changed")
	}
	if _, _, e = media.ValidateArtworkJPEG(data); e != nil {
		return nil, e
	}
	return data, nil
}
