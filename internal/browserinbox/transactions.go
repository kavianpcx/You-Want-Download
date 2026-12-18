package browserinbox

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"io"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strings"
	"time"
)

// This is a receipt for delivery to user review, not a transfer commit.
// Browser-owned downloads must not be cancelled on the strength of this receipt.
const transactionTTL = 15 * time.Minute
const transactionLimit = 32

var requestIDPattern = regexp.MustCompile(`^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$`)
var errRequestID = errors.New("invalid or conflicting browser request")

type transaction struct {
	Created time.Time `json:"created"`
	Digest  string    `json:"digest"`
	Links   []string  `json:"links,omitempty"`
}

func transactionFolder(create bool) (string, error) {
	base, err := folder(create)
	if err != nil {
		return "", err
	}
	p := filepath.Join(base, "requests")
	if create {
		if err := os.Mkdir(p, 0700); err != nil && !errors.Is(err, os.ErrExist) {
			return "", err
		}
	}
	st, err := os.Lstat(p)
	if err != nil {
		return "", err
	}
	if !st.IsDir() || st.Mode()&os.ModeSymlink != 0 {
		return "", errRequestID
	}
	return p, nil
}

func readTransaction(path string) (transaction, error) {
	var tx transaction
	st, err := os.Lstat(path)
	if err != nil {
		return tx, err
	}
	if !st.Mode().IsRegular() || st.Size() > MaxBytes {
		return tx, errPacket
	}
	f, err := os.Open(path)
	if err != nil {
		return tx, err
	}
	defer f.Close()
	data, err := io.ReadAll(io.LimitReader(f, MaxBytes+1))
	if err != nil {
		return tx, err
	}
	if len(data) > MaxBytes || json.Unmarshal(data, &tx) != nil || len(tx.Digest) != 64 || tx.Created.IsZero() {
		return tx, errPacket
	}
	return tx, nil
}

func requestTemp(dir string, tx transaction) (string, error) {
	f, err := os.CreateTemp(dir, ".request-")
	if err != nil {
		return "", err
	}
	e := json.NewEncoder(f)
	e.SetEscapeHTML(false)
	err = e.Encode(tx)
	if cerr := f.Close(); err == nil {
		err = cerr
	}
	if err != nil {
		os.Remove(f.Name())
		return "", err
	}
	return f.Name(), nil
}

// PutRequest never uses a URL as a transaction key. A repeat with the same ID
// is acknowledged only if the submitted contents match; no second review opens.
func PutRequest(id string, links []string) error {
	if id == "" {
		return Put(links)
	}
	if !requestIDPattern.MatchString(id) {
		return errRequestID
	}
	links, err := Validate(links)
	if err != nil {
		return err
	}
	data, _ := json.Marshal(links)
	digest := sha256.Sum256(data)
	tx := transaction{Created: time.Now().UTC(), Digest: hex.EncodeToString(digest[:]), Links: links}
	dir, err := transactionFolder(true)
	if err != nil {
		return err
	}
	target := filepath.Join(dir, id+".json")
	matches := func(existing transaction) error {
		if existing.Digest != tx.Digest || time.Since(existing.Created) > transactionTTL {
			return errRequestID
		}
		return nil
	}
	if p, err := readTransaction(target); err == nil {
		return matches(p)
	} else if !errors.Is(err, os.ErrNotExist) {
		return err
	}
	// Clean up expired owned records on incoming traffic, not on every app tick.
	entries, err := os.ReadDir(dir)
	if err != nil {
		return err
	}
	remaining := 0
	for _, ent := range entries {
		if ent.Type().IsRegular() && requestIDPattern.MatchString(strings.TrimSuffix(ent.Name(), ".json")) && strings.HasSuffix(ent.Name(), ".json") {
			path := filepath.Join(dir, ent.Name())
			if info, err := ent.Info(); err == nil && time.Since(info.ModTime()) > transactionTTL+time.Minute {
				// Drop the claim first; expired packets can never be taken.
				os.Remove(path + ".claim")
				if os.Remove(path) == nil {
					continue
				}
			}
			remaining++
		}
	}
	if remaining >= transactionLimit {
		return errors.New("browser review queue is full")
	}
	tmp, err := requestTemp(dir, tx)
	if err != nil {
		return err
	}
	defer os.Remove(tmp)
	// Link is the cross-process atomic no-replace publication on the local
	// config volume. If the filesystem does not support it, fail closed.
	if err = os.Link(tmp, target); err != nil {
		if existing, readErr := readTransaction(target); readErr == nil {
			return matches(existing)
		}
		return err
	}
	return nil
}

func takeRequest() ([]string, error) {
	dir, err := transactionFolder(false)
	if errors.Is(err, os.ErrNotExist) {
		return nil, nil
	}
	if err != nil {
		return nil, err
	}
	entries, err := os.ReadDir(dir)
	if err != nil {
		return nil, err
	}
	claims := make(map[string]bool)
	for _, ent := range entries {
		if strings.HasSuffix(ent.Name(), ".claim") {
			claims[strings.TrimSuffix(ent.Name(), ".claim")] = true
		}
	}
	type pending struct {
		path string
		tx   transaction
	}
	var ready []pending
	for _, e := range entries {
		if !e.Type().IsRegular() || !strings.HasSuffix(e.Name(), ".json") || claims[e.Name()] || !requestIDPattern.MatchString(strings.TrimSuffix(e.Name(), ".json")) {
			continue
		}
		path := filepath.Join(dir, e.Name())
		p, err := readTransaction(path)
		if err != nil || len(p.Links) == 0 || time.Since(p.Created) > transactionTTL || time.Until(p.Created) > time.Minute {
			continue
		}
		ready = append(ready, pending{path, p})
	}
	sort.SliceStable(ready, func(i, j int) bool { return ready[i].tx.Created.Before(ready[j].tx.Created) })
	for _, p := range ready {
		links, err := Validate(p.tx.Links)
		if err != nil {
			continue
		}
		f, err := os.OpenFile(p.path+".claim", os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
		if errors.Is(err, os.ErrExist) {
			continue
		}
		if err != nil {
			return nil, err
		}
		f.Close()
		// Keep the receipt with no raw URLs after the review is claimed; the
		// separate claim also prevents replay if the process is interrupted here.
		p.tx.Links = nil
		if tmp, err := requestTemp(dir, p.tx); err == nil {
			_ = os.Rename(tmp, p.path)
			_ = os.Remove(tmp)
		}
		return links, nil
	}
	return nil, nil
}
