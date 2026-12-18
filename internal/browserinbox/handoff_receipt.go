package browserinbox

import (
	"encoding/json"
	"errors"
	"io"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"time"
)

const receiptLifetime = 5 * time.Minute
const receiptLimit = 32
const receiptMaxBytes = 512

var fingerprintPattern = regexp.MustCompile(`^[a-f0-9]{64}$`)
var errHandoffReceipt = errors.New("invalid or unavailable browser handoff reservation")

// HandoffReservation handles only an inert receipt. Neither "reserved" nor
// "aborted" proves anything about the browser or desktop download. This
// protocol MUST NOT authorize browser cancellation. No Commit operation exists.
type HandoffReservation struct {
	Action      string `json:"action"`
	ID          string `json:"id"`
	Fingerprint string `json:"fingerprint"`
}

type handoffRecord struct {
	Created     time.Time `json:"created"`
	Fingerprint string    `json:"fingerprint"`
}

func HandleHandoffReservation(req HandoffReservation) (string, error) {
	return loadHandoffReservation(req, time.Now().UTC())
}

func loadHandoffReservation(req HandoffReservation, now time.Time) (string, error) {
	if !requestIDPattern.MatchString(req.ID) || !fingerprintPattern.MatchString(req.Fingerprint) {
		return "", errHandoffReceipt
	}
	if req.Action != "reserve" && req.Action != "status" && req.Action != "abort" {
		return "", errHandoffReceipt
	}
	base, err := folder(req.Action == "reserve")
	if err != nil {
		return "", err
	}
	dir := filepath.Join(base, "handoff-receipts")
	if req.Action == "reserve" {
		if err := os.Mkdir(dir, 0700); err != nil && !errors.Is(err, os.ErrExist) {
			return "", err
		}
	}
	st, err := os.Lstat(dir)
	if err != nil || st.Mode()&os.ModeSymlink != 0 || !st.IsDir() {
		return "", errHandoffReceipt
	}
	path := filepath.Join(dir, req.ID+".json")
	rec, err := readHandoffRecord(path)
	if errors.Is(err, os.ErrNotExist) && req.Action == "reserve" {
		n, err := pruneHandoffRecords(dir, now)
		if err != nil || n >= receiptLimit {
			return "", errHandoffReceipt
		}
		rec = handoffRecord{Created: now, Fingerprint: req.Fingerprint}
		if err := publishHandoffRecord(dir, path, rec); err != nil {
			if rec, err = readHandoffRecord(path); err != nil {
				return "", errHandoffReceipt
			}
		}
	} else if err != nil {
		return "", errHandoffReceipt
	}
	if rec.Fingerprint != req.Fingerprint || rec.Created.After(now.Add(time.Second)) || !now.Before(rec.Created.Add(receiptLifetime)) {
		return "", errHandoffReceipt
	}
	abortPath := path + ".abort"
	if req.Action == "abort" {
		err := publishHandoffRecord(dir, abortPath, rec)
		if err != nil && !errors.Is(err, os.ErrExist) {
			return "", err
		}
	}
	cancelled, err := readHandoffRecord(abortPath)
	switch {
	case errors.Is(err, os.ErrNotExist):
		if req.Action != "abort" {
			return "reserved", nil
		}
	case err == nil && cancelled == rec:
		return "aborted", nil
	}
	return "", errHandoffReceipt
}

func readHandoffRecord(path string) (handoffRecord, error) {
	var r handoffRecord
	st, err := os.Lstat(path)
	if err != nil {
		return r, err
	}
	if !st.Mode().IsRegular() || st.Size() > receiptMaxBytes {
		return r, errHandoffReceipt
	}
	f, err := os.Open(path)
	if err != nil {
		return r, err
	}
	defer f.Close()
	data, err := io.ReadAll(io.LimitReader(f, receiptMaxBytes+1))
	if err != nil || len(data) > receiptMaxBytes || json.Unmarshal(data, &r) != nil ||
		!fingerprintPattern.MatchString(r.Fingerprint) || r.Created.IsZero() {
		return r, errHandoffReceipt
	}
	return r, nil
}

func publishHandoffRecord(dir, path string, r handoffRecord) error {
	f, err := os.CreateTemp(dir, ".writing-")
	if err != nil {
		return err
	}
	defer os.Remove(f.Name())
	if err := json.NewEncoder(f).Encode(r); err != nil {
		_ = f.Close()
		return err
	}
	if err := f.Sync(); err != nil {
		_ = f.Close()
		return err
	}
	if err := f.Close(); err != nil {
		return err
	}
	// The receipt directory is local, where atomic no-replace Link is
	// required. Do not retry on filesystems that cannot guarantee this.
	return os.Link(f.Name(), path)
}

func pruneHandoffRecords(dir string, now time.Time) (int, error) {
	entries, err := os.ReadDir(dir)
	if err != nil {
		return 0, err
	}
	n := 0
	for _, ent := range entries {
		name := ent.Name()
		if !ent.Type().IsRegular() || !strings.HasSuffix(name, ".json") ||
			!requestIDPattern.MatchString(strings.TrimSuffix(name, ".json")) {
			continue
		}
		path := filepath.Join(dir, name)
		// Expired IDs are held for a full day to prevent a delayed resend
		// reopening its lease. The directory is deliberately small; full
		// means fail closed, not permission to discard an unread receipt.
		if rec, err := readHandoffRecord(path); err == nil && now.Sub(rec.Created) > 24*time.Hour {
			_ = os.Remove(path + ".abort")
			if err := os.Remove(path); err == nil {
				continue
			}
		}
		n++
	}
	return n, nil
}
