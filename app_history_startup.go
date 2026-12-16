package main

import (
	"errors"
	"strconv"
	"sync"
	"time"

	"github.com/kavianpcx/You-Want-Download/internal/downloader"
	wailsruntime "github.com/wailsapp/wails/v2/pkg/runtime"
)

const initialHistorySize = 32
const maxHistoryPageSize = 256
const historySeedLifetime = 30 * time.Second

type bootstrapHistory struct {
	mu          sync.Mutex
	counter     uint64
	token       string
	state       AppState
	timer       *time.Timer
	bootPending bool
	dirty       bool
	closing     bool
}

type HistorySeed struct {
	AppState
	Token string `json:"token"`
	Total int    `json:"total"`
}

type HistoryBatch struct {
	Items []*downloader.Job `json:"items"`
	Total int               `json:"total"`
}

// OpenHistory takes one consistent recovery snapshot. It crosses the
// WebView bridge incrementally; sorting/selection is still frontend-owned.
func (a *App) OpenHistory() (HistorySeed, error) {
	if err := a.waitForEngine(); err != nil {
		return HistorySeed{}, err
	}
	h := &a.history
	h.mu.Lock()
	defer h.mu.Unlock()
	if h.closing {
		return HistorySeed{}, errors.New("download manager is closing")
	}
	if h.token == "" {
		h.reset() // absorb pre-seed changes in the fresh recovery snapshot
		h.counter++
		h.token = strconv.FormatUint(h.counter, 10)
		h.state = appStateForSnapshot(a.engine.Snapshot())
		token := h.token
		h.timer = time.AfterFunc(historySeedLifetime, func() { a.CloseHistory(token) })
	}
	seed := HistorySeed{AppState: h.state, Token: h.token, Total: len(h.state.Items)}
	seed.Items = historySlice(h.state.Items, 0, initialHistorySize)
	return seed, nil
}

func (a *App) HistoryPage(token string, offset, limit int) (HistoryBatch, error) {
	h := &a.history
	h.mu.Lock()
	defer h.mu.Unlock()
	if token == "" || token != h.token {
		return HistoryBatch{}, errors.New("history snapshot expired")
	}
	if offset < 0 || offset > len(h.state.Items) || limit < 1 || limit > maxHistoryPageSize {
		return HistoryBatch{}, errors.New("invalid history page")
	}
	return HistoryBatch{Items: historySlice(h.state.Items, offset, limit), Total: len(h.state.Items)}, nil
}

func historySlice(items []*downloader.Job, offset, limit int) []*downloader.Job {
	out := make([]*downloader.Job, min(limit, len(items)-offset))
	copy(out, items[offset:])
	return out
}

func (a *App) CloseHistory(token string) {
	h := &a.history
	h.mu.Lock()
	defer h.mu.Unlock()
	if token == "" || token != h.token {
		return
	}
	dirty := h.dirty
	h.reset()
	if dirty {
		a.emitHistorySnapshot()
	}
}

func (h *bootstrapHistory) reset() {
	if h.timer != nil {
		h.timer.Stop()
		h.timer = nil
	}
	h.token, h.state, h.dirty, h.bootPending = "", AppState{}, false, false
}

// A resumed transfer may emit before the renderer has asked for a seed. Hold
// such early events only for V2, so the first bridge payload stays bounded.
func (a *App) beginBootstrapHistory() {
	h := &a.history
	h.mu.Lock()
	defer h.mu.Unlock()
	if h.closing || h.token != "" || h.bootPending {
		return
	}
	h.bootPending = true
	h.timer = time.AfterFunc(historySeedLifetime, func() {
		h.mu.Lock()
		defer h.mu.Unlock()
		if !h.bootPending {
			return
		}
		dirty := h.dirty
		h.reset()
		if dirty {
			a.emitHistorySnapshot()
		}
	})
}

func (a *App) stopBootstrapHistory() {
	h := &a.history
	h.mu.Lock()
	defer h.mu.Unlock()
	h.closing = true
	h.reset()
}

func (a *App) publishDownloads() {
	h := &a.history
	h.mu.Lock()
	defer h.mu.Unlock()
	if h.closing {
		return
	}
	if h.token != "" || h.bootPending {
		// Avoid re-serializing the whole history for each engine change
		// during first paint. Close or expiry emits current truth once.
		h.dirty = true
		return
	}
	a.emitHistorySnapshot()
}

func (a *App) emitHistorySnapshot() {
	if a.ctx != nil {
		// If an event reaches the renderer before its first RPC, it is
		// already a complete application-state replacement.
		wailsruntime.EventsEmit(a.ctx, "downloads:changed", appStateForSnapshot(a.engine.Snapshot()))
	}
}
