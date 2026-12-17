package main

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"testing"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/downloader"
)

func historyFixture(t testing.TB, count int) *App {
	t.Helper()
	root := t.TempDir()
	path := filepath.Join(root, "downloads.json")
	items := make([]*downloader.Job, count)
	for i := range items {
		items[i] = &downloader.Job{
			ID:       fmt.Sprintf("job-%05d", i),
			FileName: fmt.Sprintf("Reference-library-archive-edition-2026.part%05d.rar", i),
			URL:      fmt.Sprintf("https://example.invalid/fixture/archive.part%05d.rar", i),
			Target:   filepath.Join(root, fmt.Sprintf("archive.part%05d.rar", i)),
			Status:   "completed",
		}
	}
	raw, err := json.Marshal(downloader.Snapshot{Items: items})
	if err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(path, raw, 0600); err != nil {
		t.Fatal(err)
	}
	a := NewApp()
	a.engine = downloader.New(path, root)
	a.engine.SetOnChange(a.publishDownloads)
	if err := a.engine.Init(); err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { a.Shutdown(context.Background()) })
	return a
}

func TestStartupHistorySharesStablePages(t *testing.T) {
	a := historyFixture(t, 330)
	seed, err := a.OpenHistory()
	if err != nil || len(seed.Items) != 32 || seed.Total != 330 || seed.Token == "" {
		t.Fatalf("unexpected seed count %d/%d, token %q: %v", len(seed.Items), seed.Total, seed.Token, err)
	}
	if _, err := a.HistoryPage(seed.Token, 32, 257); err == nil {
		t.Fatal("allowed an oversized page")
	}
	if _, err := a.HistoryPage(seed.Token, 331, 32); err == nil {
		t.Fatal("allowed an offset outside the snapshot")
	}
	if err := a.Remove("job-00039"); err != nil {
		t.Fatal(err)
	}
	if !a.history.dirty {
		t.Fatal("live mutation should schedule a final authoritative snapshot")
	}
	second, err := a.OpenHistory()
	if err != nil || second.Token != seed.Token || second.Total != seed.Total {
		t.Fatal("expected a shared seed bounded to one snapshot")
	}
	batch, err := a.HistoryPage(seed.Token, 32, 200)
	if err != nil || len(batch.Items) != 200 || batch.Items[7].ID != "job-00039" {
		t.Fatalf("history changed across pages: %v", err)
	}
	final, err := a.HistoryPage(seed.Token, 232, 200)
	if err != nil || len(final.Items) != 98 || final.Items[97].ID != "job-00329" {
		t.Fatalf("bad final page: %v", err)
	}
	a.CloseHistory(seed.Token)
	a.CloseHistory(seed.Token)
	if _, err := a.HistoryPage(seed.Token, 32, 200); err == nil {
		t.Fatal("expected closed token to reject")
	}
	finalState, err := a.State()
	if err != nil || len(finalState.Items) != 329 {
		t.Fatalf("expected live State after closing seed: %v", err)
	}
}

func TestStartupHistoryIncludesChangesBeforeTheFirstPage(t *testing.T) {
	a := historyFixture(t, 35)
	a.beginBootstrapHistory()
	if err := a.Remove("job-00000"); err != nil {
		t.Fatal(err)
	}
	a.history.mu.Lock()
	pending, dirty := a.history.bootPending, a.history.dirty
	a.history.mu.Unlock()
	if !pending || !dirty {
		t.Fatal("expected early mutations to be coalesced before the seed")
	}
	seed, err := a.OpenHistory()
	if err != nil || len(seed.Items) != 32 || seed.Total != 34 || seed.Items[0].ID != "job-00001" {
		t.Fatalf("seed did not incorporate the early mutation: %v", err)
	}
	a.history.mu.Lock()
	pending = a.history.bootPending
	a.history.mu.Unlock()
	if pending {
		t.Fatal("fresh seed did not clear the pre-seed hold")
	}
	// The engine's asynchronous pump may signal again after the seed returns.
	// Such an event is correctly marked dirty for this token. The item and
	// total assertions above verify absorption of the early remove itself.
	a.CloseHistory(seed.Token)
	a.history.mu.Lock()
	dirty, token := a.history.dirty, a.history.token
	a.history.mu.Unlock()
	if dirty || token != "" {
		t.Fatal("closing the snapshot did not drain its coalesced state")
	}
	jsonBody, err := json.Marshal(seed)
	if err != nil {
		t.Fatal(err)
	}
	var fields map[string]json.RawMessage
	if err := json.Unmarshal(jsonBody, &fields); err != nil {
		t.Fatal(err)
	}
	for _, name := range []string{"items", "settings", "version", "installedUpdateNotifications", "token", "total"} {
		if _, ok := fields[name]; !ok {
			t.Fatalf("missing top-level bridge field %q", name)
		}
	}
}

func TestStartupRecoveryErrorIsNotReportedAsEmptyHistory(t *testing.T) {
	root := t.TempDir()
	a := NewApp()
	a.startupReady = make(chan struct{})
	a.startupConfig = root
	path := filepath.Join(root, "YouWantDownload", "downloads.json")
	if err := os.MkdirAll(filepath.Dir(path), 0700); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(path, []byte("invalid json"), 0600); err != nil {
		t.Fatal(err)
	}
	a.engine = downloader.New(path, filepath.Join(root, "Downloads"))
	a.Startup(context.Background())
	if _, err := a.State(); err == nil {
		t.Fatal("State swallowed corrupted history")
	}
	if _, err := a.OpenHistory(); err == nil {
		t.Fatal("OpenHistory swallowed corrupted history")
	}
	a.Shutdown(context.Background())
	if got, err := os.ReadFile(path); err != nil || string(got) != "invalid json" {
		t.Fatalf("shutdown changed invalid source: %q, %v", got, err)
	}
}

func TestStartupMutationsWaitForRecovery(t *testing.T) {
	a := NewApp()
	a.startupReady = make(chan struct{})
	a.engine = downloader.New("", t.TempDir())
	recoveryErr := errors.New("test recovery failure")
	added := make(chan error, 1)
	go func() { _, err := a.Add(downloader.AddRequest{}); added <- err }()
	select {
	case err := <-added:
		t.Fatalf("Add returned before recovery: %v", err)
	case <-time.After(5 * time.Millisecond):
	}
	a.startupErr = recoveryErr
	close(a.startupReady)
	if err := <-added; !errors.Is(err, recoveryErr) {
		t.Fatalf("Add returned the wrong error: %v", err)
	}
}

func TestStartupBackgroundUsesCommittedThemeAndInterface(t *testing.T) {
	a := NewApp()
	a.startupConfig = t.TempDir()
	a.interfaceDesign.launchedV2 = true
	if got := a.loadStartupTheme(); got.R != 0x0b || got.G != 0x10 || got.B != 0x1b || got.A != 255 {
		t.Fatalf("wrong default V2 background: %+v", got)
	}
	a.SetCompanionTheme("light")
	if got := a.loadStartupTheme(); got.R != 0xf6 || got.G != 0xf7 || got.B != 0xf9 {
		t.Fatalf("wrong saved V2 background: %+v", got)
	}
	a.interfaceDesign.launchedV2 = false
	if got := a.loadStartupTheme(); got.R != 0xf4 || got.B != 0xfc {
		t.Fatalf("wrong Original light background: %+v", got)
	}
}

func BenchmarkStartupHistoryBridgeJSON(b *testing.B) {
	for _, count := range []int{0, 10, 100, 1000, 5000, 10000} {
		b.Run(fmt.Sprint(count), func(b *testing.B) {
			a := historyFixture(b, count)
			b.Run("legacy-full", func(b *testing.B) {
				b.ReportAllocs()
				for i := 0; i < b.N; i++ {
					state, _ := a.State()
					body, err := json.Marshal(state)
					if err != nil {
						b.Fatal(err)
					}
					b.ReportMetric(float64(len(body)), "response_bytes")
				}
			})
			b.Run("first-page", func(b *testing.B) {
				b.ReportAllocs()
				for i := 0; i < b.N; i++ {
					state, _ := a.OpenHistory()
					body, err := json.Marshal(state)
					if err != nil {
						b.Fatal(err)
					}
					a.CloseHistory(state.Token)
					b.ReportMetric(float64(len(body)), "response_bytes")
				}
			})
		})
	}
}
