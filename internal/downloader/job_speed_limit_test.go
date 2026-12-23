package downloader

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"testing"
	"time"
)

func TestNextDownloadSpeedLimitActuallyPacesAndKeepsCurrentAttempt(t *testing.T) {
	payload := bytes.Repeat([]byte{123}, 128*1024)
	digest := sha256.Sum256(payload)
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Length", fmt.Sprint(len(payload)))
		_, _ = w.Write(payload)
	}))
	defer srv.Close()
	e := newEngine(t, t.TempDir())
	cfg := e.Snapshot().Settings
	cfg.SpeedLimitKiB = 512
	if err := e.UpdateSettings(cfg); err != nil {
		t.Fatal(err)
	}
	p := e.TrafficState().Profiles
	p.Custom.SpeedLimitKiB = 128
	if err := e.SetTrafficProfiles(p); err != nil {
		t.Fatal(err)
	}
	if err := e.SetTrafficMode(TrafficCustom); err != nil {
		t.Fatal(err)
	}
	start := time.Now()
	id, err := e.Add(AddRequest{URL: srv.URL + "/first", SpeedLimitKiB: 64, SHA256: hex.EncodeToString(digest[:])})
	if err != nil {
		t.Fatal(err)
	}
	applied := func(id string, expected int) {
		t.Helper()
		waitAssignment(t, func() bool {
			j, err := e.Get(id)
			if err != nil {
				t.Fatal(err)
			}
			if j.Status != "downloading" || j.TransferDiagnostics == nil {
				return false
			}
			if got := j.TransferDiagnostics.AppliedSpeedLimitKiB; got != expected {
				t.Fatalf("actual attempt cap %d expected %d", got, expected)
			}
			return true
		}, "no active capped transfer")
	}
	applied(id, 64)
	// Raising a requested ceiling while this attempt is active must not
	// restart or silently increase the already-applied budget.
	if err = e.SetDownloadSpeedLimit([]string{id}, 1024); err != nil {
		t.Fatal(err)
	}
	applied(id, 64)
	j := await(t, e, id)
	if elapsed := time.Since(start); elapsed < 1800*time.Millisecond {
		t.Fatalf("64 KiB/s cap did not pace payload: %v", elapsed)
	}
	if j.SpeedLimitKiB != 1024 || j.ActualSHA256 != hex.EncodeToString(digest[:]) || !j.Verified {
		t.Fatalf("persisted requested cap/digest wrong: %+v", j)
	}
	if raw, err := os.ReadFile(j.Target); err != nil || !bytes.Equal(raw, payload) {
		t.Fatal("capped bytes corrupted", err)
	}
	secondStart := time.Now()
	second, err := e.Add(AddRequest{URL: srv.URL + "/second", SpeedLimitKiB: 1024})
	if err != nil {
		t.Fatal(err)
	}
	applied(second, 128)
	j2 := await(t, e, second)
	if elapsed := time.Since(secondStart); elapsed < 850*time.Millisecond {
		t.Fatalf("per-job request bypassed profile cap: %v", elapsed)
	}
	if j2.Verified || j2.ActualSHA256 != hex.EncodeToString(digest[:]) {
		t.Fatal("generated digest incorrectly marked verified")
	}
}

func TestNextDownloadSpeedLimitPersistsAndRollsBack(t *testing.T) {
	dir := t.TempDir()
	state := filepath.Join(dir, "state.json")
	e := New(state, dir)
	q, err := e.CreateQueue("Held", 1)
	if err != nil {
		t.Fatal(err)
	}
	if _, err = e.Add(AddRequest{URL: "https://example.test/invalid", SpeedLimitKiB: 1}); err == nil {
		t.Fatal("invalid speed accepted")
	}
	id, err := e.Add(AddRequest{URL: "https://example.test/file", QueueID: q, SpeedLimitKiB: 128})
	if err != nil {
		t.Fatal(err)
	}
	if err = e.SetDownloadSpeedLimit([]string{id, "missing"}, 256); err == nil {
		t.Fatal("partial speed update accepted")
	}
	if j, _ := e.Get(id); j.SpeedLimitKiB != 128 {
		t.Fatal("partial speed update changed file")
	}
	if err = os.Mkdir(state+".tmp", 0700); err != nil {
		t.Fatal(err)
	}
	if err = e.SetDownloadSpeedLimit([]string{id}, 256); err == nil {
		t.Fatal("failed speed save accepted")
	}
	if j, _ := e.Get(id); j.SpeedLimitKiB != 128 {
		t.Fatal("failed speed write changed file")
	}
	if err = os.Remove(state + ".tmp"); err != nil {
		t.Fatal(err)
	}
	if err = e.SetDownloadSpeedLimit([]string{id}, 256); err != nil {
		t.Fatal(err)
	}
	next := New(state, dir)
	if err = next.Init(); err != nil {
		t.Fatal(err)
	}
	defer next.Close()
	j, err := next.Get(id)
	if err != nil || j.SpeedLimitKiB != 256 || !j.QueueHeld || j.Status != "held" {
		t.Fatalf("saved cap or queue hold lost: %+v %v", j, err)
	}
	if err = next.SetDownloadSpeedLimit([]string{id}, 0); err != nil {
		t.Fatal(err)
	}
	if got, _ := next.Get(id); got.SpeedLimitKiB != 0 {
		t.Fatal("inherit did not clear local cap")
	}
}
